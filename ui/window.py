"""Janela principal."""
from __future__ import annotations

import os
import sys
import time

from PySide6.QtCore import QMetaObject, QSize, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from core import diagnose, hwinfo as hw
from ui import motion
from ui.about import AboutDialog
from ui.admin import AdminService, AdminTaskWorker, RaplService
from ui.collector import Collector
from ui.common import ADMIN
from ui.diag_dialog import show_diagnostics
from ui.kit import ScopeDialog, btn, message
from ui.meta import APP_NAME, HERE
from ui.nav import Sidebar
from ui.settings import load_settings, save_settings
from ui.tab_board import BoardTab, SystemTab
from ui.tab_cpu import CachesTab, CpuTab
from ui.tab_devices import DevicesTab
from ui.tab_diskbench import DiskBenchTab
from ui.tab_disks import DiskTab, DisksTab
from ui.tab_gpu import GpuTab
from ui.tab_memory import MemoryTab, SpdTab
from ui.tab_overview import OverviewTab
from ui.tab_stress import StressTab
from ui.tab_surface import SurfaceTab
from ui.theme import icon


INTERVALS = [500, 1000, 2000, 5000]   # opções de "Atualizar a cada", em ms


class MainWindow(QMainWindow):
    set_interval = Signal(int)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — Monitor de Hardware")
        self.resize(1360, 820)
        self.setMinimumSize(1260, 640)
        app_icon = os.path.join(HERE, "hwscope.png")
        if os.path.exists(app_icon):
            self.setWindowIcon(QIcon(app_icon))
        self.static = {}
        self.last = {}

        # ---- barra lateral (Configurações do Sistema do Plasma 6): busca, seções e páginas
        side = QWidget()
        side.setObjectName("Side")
        side.setFixedWidth(240)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        shead = QWidget()
        shead.setObjectName("SideHead")
        shead.setFixedHeight(52)
        shl = QHBoxLayout(shead)
        shl.setContentsMargins(14, 0, 10, 0)
        shl.setSpacing(8)
        logo = QLabel()
        icon_pm = QPixmap(os.path.join(HERE, "hwscope.png"))
        if not icon_pm.isNull():
            dpr = self.devicePixelRatioF() or 1
            pm = icon_pm.scaled(int(26 * dpr), int(26 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            logo.setPixmap(pm)
        shl.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setObjectName("appName")
        shl.addWidget(name)
        shl.addStretch(1)
        sl.addWidget(shead)
        self.search = QLineEdit()
        self.search.setObjectName("sideSearch")
        self.search.setPlaceholderText("Pesquisar…  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setFocusPolicy(Qt.ClickFocus)   # não rouba o foco ao abrir; Ctrl+F leva até ela
        self.search.addAction(icon("edit-find", "search"), QLineEdit.LeadingPosition)
        self.search.setToolTip("Procura páginas por nome ou assunto (ex.: “temperatura”, “SMART”, “Wi-Fi”)")
        self.search.textChanged.connect(self._filter_pages)
        self.search.returnPressed.connect(self._open_first_match)
        sw = QWidget()
        swl = QVBoxLayout(sw)
        swl.setContentsMargins(10, 10, 10, 4)
        swl.addWidget(self.search)
        sl.addWidget(sw)
        self.sidebar = Sidebar()
        sl.addWidget(self.sidebar, 1)
        self.no_match = QLabel("Nenhuma página encontrada.")
        self.no_match.setObjectName("sideEmpty")
        self.no_match.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.no_match.setWordWrap(True)
        self.no_match.hide()
        sl.addWidget(self.no_match)
        self.status_pill = btn("…", "status", self.show_diag)
        self.status_pill.setProperty("state", "ok")
        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(8, 4, 8, 8)
        fl.addWidget(self.status_pill, 1)
        sl.addWidget(foot)

        # ---- cabeçalho da página: título + ações principais + menu (padrão dos apps do Plasma 6)
        phead = QWidget()
        phead.setObjectName("PageHead")
        phead.setFixedHeight(52)
        phl = QHBoxLayout(phead)
        phl.setContentsMargins(18, 0, 10, 0)
        phl.setSpacing(4)
        self.page_title = QLabel("")
        self.page_title.setObjectName("pageTitle")
        phl.addWidget(self.page_title)
        phl.addSpacing(10)
        self.page_sub = QLabel("")
        self.page_sub.setObjectName("pageSub")
        phl.addWidget(self.page_sub, 0, Qt.AlignVCenter)
        phl.addStretch(1)
        self.diag_btn = btn("Diagnóstico", "tool", self.show_diag, icon_name="tools-report-bug")
        self.diag_btn.hide()   # só aparece quando há pendências
        phl.addWidget(self.diag_btn)
        self.refresh_btn = btn("Atualizar", "tool", self.refresh_now, icon_name="view-refresh")
        self.refresh_btn.setToolTip("Lê agora os sensores, as dependências e, no Modo administrador, "
                                    "o SMART dos discos  (F5)")
        phl.addWidget(self.refresh_btn)
        self.admin_btn = btn("Modo administrador", "tool", self.activate_admin, icon_name="object-locked")
        self.admin_btn.setToolTip("Pede a senha uma única vez e libera tudo que precisa de root: sensores de "
                                  "disco/RAM, SPD, dmidecode, SMART completo, potência RAPL e verificação de superfície")
        phl.addWidget(self.admin_btn)
        self.menu_btn = QToolButton()
        self.menu_btn.setObjectName("hamburger")
        self.menu_btn.setIcon(icon("application-menu", "open-menu"))
        if self.menu_btn.icon().isNull():
            self.menu_btn.setText("☰")
        self.menu_btn.setIconSize(QSize(18, 18))
        self.menu_btn.setToolTip("Menu")
        self.menu_btn.setPopupMode(QToolButton.InstantPopup)
        self.menu = QMenu(self.menu_btn)
        self.act_diag = self._action(self.menu, "Diagnóstico…", "tools-report-bug", self.show_diag, "Ctrl+D")
        self.act_export = self._action(self.menu, "Exportar relatório…", "document-export", self.export, "Ctrl+E")
        self.menu.addSeparator()
        self.act_keys = self._action(self.menu, "Atalhos de teclado", "configure-shortcuts", self.show_shortcuts,
                                     "Ctrl+/")
        self.act_about = self._action(self.menu, f"Sobre o {APP_NAME}", "help-about", self.about, "F1")
        self.menu.addSeparator()
        self._action(self.menu, "Sair", "application-exit", self.close, "Ctrl+Q")
        self.menu_btn.setMenu(self.menu)
        phl.addWidget(self.menu_btn)
        QTimer.singleShot(1500, self.check_deps)

        # ---- mensagem embutida (Modo administrador desligado), no estilo KMessageWidget
        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(12, 8, 8, 8)
        bl.setSpacing(10)
        bi = QLabel()
        bi.setPixmap(icon("dialog-warning").pixmap(22, 22))
        bl.addWidget(bi, 0, Qt.AlignVCenter)
        bt = QLabel("Temperatura de discos e RAM, SPD, SMART completo e potência da CPU precisam do "
                    "Modo administrador.")
        bt.setWordWrap(True)
        bl.addWidget(bt, 1)
        bl.addWidget(btn("Ativar Modo administrador", "green", self.activate_admin, icon_name="object-unlocked"))
        close = QToolButton()
        close.setIcon(icon("window-close", "dialog-close"))
        if close.icon().isNull():
            close.setText("✕")
        close.setObjectName("bannerClose")
        close.setToolTip("Fechar")
        close.clicked.connect(lambda: motion.reveal(self.banner_wrap, False))
        bl.addWidget(close)
        self.banner_wrap = QWidget()
        bwl = QVBoxLayout(self.banner_wrap)
        bwl.setContentsMargins(16, 12, 16, 2)
        bwl.addWidget(self.banner)
        self.banner.hideEvent = lambda e: self.banner_wrap.hide()
        self.banner.showEvent = lambda e: self.banner_wrap.show()

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().hide()
        self.overview = OverviewTab()
        self.cpu = CpuTab()
        self.caches = CachesTab()
        self.board = BoardTab()
        self.sysinfo = SystemTab()
        self.mem = MemoryTab()
        self.spdtab = SpdTab()
        self.gpu = GpuTab()
        self.disk = DiskTab()
        self.surface = SurfaceTab()
        self.diskbench = DiskBenchTab()
        self.disks_tab = DisksTab(self.disk, self.surface, self.diskbench)
        self.devices = DevicesTab()
        self.stress = StressTab()
        self.rapl = RaplService()
        self.rapl.changed.connect(lambda: (self.cpu.set_rapl(self.rapl), self.stress.set_rapl(self.rapl)))
        self.admin = AdminService()
        self.admin.state.connect(self._admin_state)
        self.surface.admin = self.admin
        self._admin_tasks = None
        self._smart_timer = QTimer(self)
        self._smart_timer.timeout.connect(lambda: self._run_admin_tasks(("smart",)))
        self.cpu.set_rapl(self.rapl)
        self.stress.set_rapl(self.rapl)
        # (página, nome, ícone, subtítulo, palavras para a busca)
        pages = (
            (None, "Hardware", None, None, None),
            (self.overview, "Visão geral", "computer", "Temperaturas e uso em tempo real",
             "resumo sensores temperatura uso painel todos"),
            (self.cpu, "CPU", "cpu", "Processador, clocks e núcleos",
             "processador clock nucleo thread frequencia potencia rapl tensao instrucoes codinome"),
            (self.caches, "Caches", "preferences-system-performance", "Memória cache do processador",
             "cache l1 l2 l3 processador"),
            (self.board, "Placa-mãe", "hwinfo", "Placa-mãe, BIOS e interface gráfica",
             "placa mae motherboard bios uefi chipset pcie super io"),
            (self.mem, "Memória", "memory", "Pentes de RAM e uso",
             "ram pentes timings dimm uso swap"),
            (self.spdtab, "SPD", "media-flash", "Dados gravados nos pentes de memória",
             "spd xmp expo jedec pentes ram eeprom smbus"),
            (self.gpu, "GPU", "video-display", "Placa de vídeo e sensores",
             "gpu placa de video vram monitor opengl vulkan cuda opencl"),
            (self.disks_tab, "Discos", "drive-harddisk", "Saúde, superfície e velocidade",
             "disco ssd hd nvme smart saude superficie velocidade benchmark particao"),
            (self.devices, "Dispositivos", "device-notifier", "Rede, bateria, ventoinhas, USB e áudio",
             "rede wifi wi-fi ethernet bateria ventoinha fan cooler usb audio som"),
            (None, "Ferramentas", None, None, None),
            (self.stress, "Estresse", "utilities-system-monitor", "Teste de estabilidade da CPU e da memória",
             "estresse stress teste estabilidade carga temperatura"),
            (self.sysinfo, "Sistema", "preferences-system", "Sistema operacional, swap e sessão",
             "sistema operacional distro kernel swap zram sessao"),
        )
        self._page_info = {}
        for w_, name, ic, sub, keys in pages:
            if w_ is None:
                self.sidebar.add_section(name)
                continue
            idx = self.tabs.addTab(w_, name)
            it = self.sidebar.add_page(idx, name, ic, f"{sub} {keys}")
            self._page_info[idx] = (name, sub, it)
        self.sidebar.page_selected.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self._page_changed)
        self._page_changed(0)
        self.spdtab.spd_loaded.connect(lambda mods: self.mem.set_spd(mods))
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addWidget(phead)
        rl.addWidget(self.banner_wrap)
        rl.addWidget(self.tabs, 1)
        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(side)
        vline = QFrame()
        vline.setObjectName("vline")
        vline.setFixedWidth(1)
        cl.addWidget(vline)
        cl.addWidget(right, 1)
        self.setCentralWidget(central)
        self.status = QLabel("Coletando informações…")
        self.statusBar().addWidget(self.status, 1)
        iv = QWidget()
        ivl = QHBoxLayout(iv)
        ivl.setContentsMargins(0, 0, 6, 0)
        ivl.setSpacing(6)
        ivl.addWidget(QLabel("Atualizar a cada"))
        self.interval = QComboBox()
        self.interval.addItems(["0,5 s", "1 s", "2 s", "5 s"])
        self.interval.setCurrentIndex(1)
        self.interval.currentIndexChanged.connect(
            lambda i: self.set_interval.emit(INTERVALS[i]))
        ivl.addWidget(self.interval)
        self.statusBar().addPermanentWidget(iv)

        self.thread = QThread(self)
        self.collector = Collector()
        self.collector.moveToThread(self.thread)
        self.thread.started.connect(self.collector.start)
        self.collector.static_ready.connect(self.on_static)
        self.collector.dynamic_ready.connect(self.on_dynamic)
        self.set_interval.connect(self.collector.set_interval)
        self.thread.start()
        self._setup_shortcuts()
        self._restore_settings()

    # ---------------------------------------------------------------- navegação
    def _page_changed(self, idx):
        info = self._page_info.get(idx)
        if not info:
            return
        name, sub, it = info
        self.page_title.setText(name)
        self.page_sub.setText(sub)
        if self.sidebar.currentItem() is not it:
            self.sidebar.setCurrentItem(it)
        if self.isVisible():
            motion.fade_in(self.tabs.currentWidget())

    def _filter_pages(self, text):
        n = self.sidebar.filter(text)
        self.no_match.setVisible(n == 0)

    def _open_first_match(self):
        it = self.sidebar.first_visible()
        if it is not None:
            self.sidebar.setCurrentItem(it)
            self.tabs.currentWidget().setFocus()

    def go_page(self, step):
        """Vai para a página anterior/seguinte (Ctrl+PgUp / Ctrl+PgDown)."""
        self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % self.tabs.count())

    def _action(self, menu, text, icon_name, slot, shortcut=None):
        a = QAction(icon(icon_name), text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.WindowShortcut)
        a.triggered.connect(slot)
        menu.addAction(a)
        self.addAction(a)   # o atalho funciona mesmo com o menu fechado
        return a

    SHORTCUTS = (
        ("Ctrl+F", "Pesquisar páginas"),
        ("Ctrl+1 … Ctrl+9", "Ir para a página 1 a 9"),
        ("Ctrl+PgDown / Ctrl+PgUp", "Página seguinte / anterior"),
        ("F5", "Atualizar agora"),
        ("Ctrl+D", "Diagnóstico"),
        ("Ctrl+E", "Exportar relatório"),
        ("Ctrl+/", "Atalhos de teclado"),
        ("F1", "Sobre"),
        ("Ctrl+Q", "Sair"),
    )

    def _setup_shortcuts(self):
        def sc(keys, slot):
            s_ = QShortcut(QKeySequence(keys), self)
            s_.activated.connect(slot)
            return s_
        sc("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll()))
        sc("F5", self.refresh_now)
        sc("Ctrl+R", self.refresh_now)
        sc("Ctrl+PgDown", lambda: self.go_page(1))
        sc("Ctrl+PgUp", lambda: self.go_page(-1))
        for i in range(min(9, self.tabs.count())):
            sc(f"Ctrl+{i + 1}", lambda i=i: self.tabs.setCurrentIndex(i))
        sc("Escape", self._escape)

    def _escape(self):
        if self.search.hasFocus() or self.search.text():
            self.search.clear()
            self.tabs.currentWidget().setFocus()

    def show_shortcuts(self):
        d = ScopeDialog(self, "Atalhos de teclado", width=460)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        for r, (keys, what) in enumerate(self.SHORTCUTS):
            k = QLabel(keys)
            k.setObjectName("fieldSmall")
            grid.addWidget(k, r, 0)
            grid.addWidget(QLabel(what), r, 1)
        grid.setColumnStretch(1, 1)
        d.body.addLayout(grid)
        d.add_button("Fechar", None, d.accept).setDefault(True)
        d.exec()

    # ---------------------------------------------------------------- preferências da janela
    def _restore_settings(self):
        st = load_settings()
        geo = st.get("window")
        if isinstance(geo, list) and len(geo) == 2:
            w_, h_ = geo
            if w_ >= self.minimumWidth() and h_ >= self.minimumHeight():
                self.resize(w_, h_)
        if st.get("maximized"):
            self.setWindowState(self.windowState() | Qt.WindowMaximized)
        page = st.get("page")
        if isinstance(page, int) and 0 <= page < self.tabs.count():
            self.tabs.setCurrentIndex(page)
        iv = st.get("interval")
        if iv in INTERVALS:
            self.interval.setCurrentIndex(INTERVALS.index(iv))

    def _save_settings(self):
        st = {"page": self.tabs.currentIndex(), "interval": INTERVALS[self.interval.currentIndex()],
              "maximized": self.isMaximized()}
        if not self.isMaximized():
            st["window"] = [self.width(), self.height()]
        save_settings(**st)

    def shutdown(self):
        self.surface.stop()
        self.diskbench.stop()
        self.stress.stop()
        self.rapl.stop()
        self.admin.stop()
        if self.thread.isRunning():
            QMetaObject.invokeMethod(self.collector, "stop", Qt.BlockingQueuedConnection)
            self.thread.quit()
            self.thread.wait(1500)

    def closeEvent(self, ev):
        self._save_settings()
        self.shutdown()
        super().closeEvent(ev)

    @Slot(object)
    def on_static(self, s):
        self.static = s
        self.cpu.set_static(s["cpu"])
        self.caches.set_static(s["cpu"])
        self.board.set_static(s["system"], s.get("chipset"), s["cpu"])
        self.sysinfo.set_static(s["system"])
        self.mem.set_static(s.get("dimms"), s.get("mem_array"), s.get("memgen"), s.get("spd"))
        self.spdtab.mem_type = ((s.get("memgen") or {}).get("type") or "").upper()
        self.spdtab.set_static(s.get("spd"), s.get("spd_msg", ""))
        self._kmsg = s.get("kmsg") or ""
        self._spd_mods = s.get("spd") or []
        self.disk.set_static(s.get("disks", []))
        self.surface.set_disks(s.get("disks", []))
        self.overview.set_static(s)
        self.update_causes()

    @Slot(object)
    def on_dynamic(self, d):
        if "gl" in d:
            self.gpu.set_gl(d["gl"], d.get("gpu_extra"))
            return
        if self.rapl.active and self.rapl.package is not None:
            d["cpu_power"] = self.rapl.package
        self.last = d
        cpu = d.get("cpu", {})
        t = d.get("cpu_temp")
        gpus = d.get("gpus") or []
        m = d.get("mem") or {}
        io = d.get("io", {})
        self.cpu.set_dynamic(cpu, t, d.get("core_temps"), d.get("vcore"), d.get("cpu_power"))
        if self.rapl.active:
            self.cpu.set_rapl(self.rapl)
        self.board.set_superio(d.get("superio"))
        if gpus:
            prim = next((g for g in gpus if g["boot_vga"]), gpus[0])
            self.board.set_gpu(prim)
        self.mem.set_dynamic(m)
        self.mem.set_temps(d.get("ram_temps"))
        self.gpu.set_dynamic(gpus, t, m)
        self.disk.set_dynamic(d["chips"], d.get("parts", {}), io, d.get("disk_health"))
        self.diskbench.set_parts(d.get("parts", {}))
        self.overview.set_dynamic(d, self.static, self.disk.worst_status())
        self.sysinfo.set_uptime(d.get("uptime"))
        self.sysinfo.set_swap(d.get("swap"))
        dv = self.devices
        if "net_glob" in d:
            self._net_glob = d["net_glob"]
        if "audio" in d:
            dv.set_audio(d["audio"])
        if "nets" in d:
            dv.set_net(d["nets"], getattr(self, "_net_glob", None))
            dv.set_usb(d.get("usb") or [])
        dv.set_net_counters(d.get("net_ctr") or {})
        dv.set_batteries(d.get("bats") or [], d.get("ac"))
        dv.set_fans(d.get("fans") or [])
        self.overview.fan_names = dv.tree_names(d.get("fans") or [])
        self.stress.feed(d)
        nsens = sum(len(c["sensors"]) for c in d["chips"])
        self.status.setText(f"{nsens} sensores · ligado há {hw.fmt_uptime(d.get('uptime'))} · "
                            f"atualizado às {time.strftime('%H:%M:%S')}")

    def activate_admin(self):
        if self.admin.active or self.admin.starting:
            return
        self.status.setText("Aguardando a senha de administrador…")
        self.admin.start()

    def _admin_state(self):
        a = self.admin
        ADMIN["on"] = a.active
        ADMIN["rapl"] = self.rapl.available
        if a.active:
            self.admin_btn.setText("Administrador ativo")
            self.admin_btn.setIcon(icon("object-unlocked"))
            self.admin_btn.setProperty("state", "on")
            self.admin_btn.setEnabled(False)
            self.banner.hide()
            self.admin_btn.setToolTip("Funções de root liberadas até fechar o HWScope")
            if self._admin_tasks is None:
                self._run_admin_tasks()
                self._smart_timer.start(10 * 60 * 1000)
                if not self.rapl.readable:
                    self.rapl.start(self.admin)
        elif a.starting:
            self.admin_btn.setText("Aguardando senha…")
            self.admin_btn.setEnabled(False)
        else:
            self.admin_btn.setText("Modo administrador")
            self.admin_btn.setIcon(icon("object-locked"))
            self.admin_btn.setProperty("state", "")
            self.admin_btn.setEnabled(True)
            self._admin_tasks = None
            self._smart_timer.stop()
            if a.error:
                self.status.setText(f"Modo administrador: {a.error}")
        self.admin_btn.style().unpolish(self.admin_btn)
        self.admin_btn.style().polish(self.admin_btn)
        self.cpu.set_rapl(self.rapl)
        self.surface.admin_changed()

    def _run_admin_tasks(self, tasks=("modules", "dmidecode", "spd", "kmsg", "serials", "smart")):
        if not self.admin.active:
            return
        mem_type = ((self.static.get("memgen") or {}).get("type") or "").upper()
        w_ = AdminTaskWorker(self.admin, self.static.get("disks", []), mem_type, tasks)
        w_.result.connect(self._admin_result)
        self._admin_tasks = w_
        w_.start()
        if "modules" in tasks:
            self.status.setText("Modo administrador ativo: carregando sensores, lendo SPD, dmidecode e SMART…")

    def _admin_result(self, kind, data):
        if kind == "modules":
            out = data.get("out", "")
            ok = [l.split()[1] for l in out.splitlines() if l.startswith("OK ")]
            board = [l.split(None, 1)[1] for l in out.splitlines() if l.startswith("BOARD ")]
            self.admin_mods = {}
            for l in out.splitlines():
                p = l.split(None, 2)
                if len(p) >= 2 and p[0] in ("OK", "FAIL"):
                    self.admin_mods[p[1]] = (p[0], p[2] if len(p) > 2 else "")
            self.admin_acpi = "ACPICONFLICT" in out
            self.status.setText("Drivers carregados: " + (", ".join(ok) or "nenhum") +
                                (f" · sensores da placa-mãe: {board[0]}" if board else ""))
            self.check_deps()
        elif kind == "dimms":
            if not data.get("dimms") and not self.static.get("dimms"):
                self.mem.note.setText("O dmidecode não retornou dados dos pentes: " + (data.get("err") or
                                      "o firmware desta placa não informa os módulos.").strip()[:200])
            if data.get("dimms"):
                self.mem.apply_dimms(data["dimms"])
                self.static["dimms"] = data["dimms"]
                self.static["memgen"] = hw.memory_general(data["dimms"])
        elif kind == "spd":
            mods, msg = data
            self.static["spd"] = mods
            self.spdtab.mem_type = ((self.static.get("memgen") or {}).get("type") or "").upper()
            self.spdtab.apply_admin(mods, msg)
            self._spd_mods = mods or []
            self.update_causes()
        elif kind == "serials":
            if data.get("board_serial"):
                self.board.board.set("Nº de série", data["board_serial"])
            if data.get("product_serial"):
                self.sysinfo.system.set("Nº de série", data["product_serial"])
            if data.get("product_uuid"):
                self.sysinfo.system.set("UUID", data["product_uuid"])
        elif kind == "kmsg":
            if data:
                self._kmsg = data
            self.update_causes()
        elif kind == "smart":
            dev, info = data
            self.disk.set_smart(dev, info)

    def update_causes(self):
        """Descobre por que o SPD e os sensores da placa não foram lidos e informa o erro na aba
        onde ele acontece (SPD e Dispositivos › Ventoinhas)."""
        dimms = [d for d in (self.static.get("dimms") or []) if d.get("present", True)]
        mem_type = ((self.static.get("memgen") or {}).get("type") or "")
        form = (dimms[0].get("form") if dimms else "") or ""
        admin = bool(self.admin.active)
        log = getattr(self, "_kmsg", "")
        try:
            spd_c = diagnose.spd_cause(log, getattr(self, "_spd_mods", []), mem_type, form, root=hw.ROOT, admin=admin)
            sen_c = diagnose.sensors_cause(log, root=hw.ROOT, admin=admin)
        except Exception as e:
            print("diagnóstico:", e, file=sys.stderr)
            return
        self.spdtab.show_cause(spd_c)
        self.devices.show_sensor_cause(sen_c)
        self.causes = [c for c in (spd_c, sen_c) if c]

    def check_deps(self):
        try:
            self.deps = hw.dependencies(self.last.get("gpus") if self.last else None)
        except Exception as e:
            print("deps:", e, file=sys.stderr)
            return
        miss = [d for d in self.deps["deps"] if not d["ok"] and d["level"] in ("essencial", "recomendado")]
        ess = [d for d in miss if d["level"] == "essencial"]
        if miss:
            self.diag_btn.setText(f"Diagnóstico ({len(miss)})")
            self.diag_btn.setIcon(icon("dialog-warning"))
            self.diag_btn.setProperty("state", "bad" if ess else "warn")
            self.status_pill.setText(f"{len(miss)} pendência{'s' if len(miss) > 1 else ''} no diagnóstico")
            self.status_pill.setIcon(icon("dialog-warning"))
            self.status_pill.setProperty("state", "bad" if ess else "warn")
            self.status_pill.setToolTip("Clique para ver o que instalar")
            self.diag_btn.setToolTip("Faltam programas: " + ", ".join(d["exe"] for d in miss) +
                                     "\nClique para ver o que instalar.")
            self.diag_btn.show()
            self.act_diag.setText(f"Diagnóstico ({len(miss)})…")
        else:
            self.diag_btn.setText("Diagnóstico")
            self.diag_btn.setIcon(icon("tools-report-bug"))
            self.diag_btn.setProperty("state", "")
            self.status_pill.setText("Tudo instalado")
            self.status_pill.setIcon(icon("dialog-positive", "security-high"))
            self.status_pill.setProperty("state", "ok")
            self.status_pill.setToolTip("Todas as dependências essenciais e recomendadas estão instaladas")
            self.diag_btn.setToolTip("Todas as dependências essenciais e recomendadas estão instaladas")
            self.diag_btn.hide()
            self.act_diag.setText("Diagnóstico…")
        for b in (self.diag_btn, self.status_pill):
            b.style().unpolish(b)
            b.style().polish(b)

    def show_diag(self):
        self.check_deps()
        show_diagnostics(self, getattr(self, "deps", None), self.static, self.last, self.admin.active,
                         getattr(self, "admin_mods", {}), getattr(self, "admin_acpi", False))

    def export(self):
        if not self.static or not self.last:
            return
        default = os.path.expanduser(f"~/hwscope-{time.strftime('%Y%m%d-%H%M')}.txt")
        path, _ = QFileDialog.getSaveFileName(self, "Exportar relatório", default, "Texto (*.txt)")
        if not path:
            return
        try:
            with open(path, "w") as f:
                f.write(hw.build_report(self.static, self.last))
            self.status.setText(f"Relatório salvo em {path}")
        except OSError as e:
            message(self, "Erro ao salvar", str(e), "error")

    def refresh_now(self):
        QMetaObject.invokeMethod(self.collector, "tick", Qt.QueuedConnection)
        self.check_deps()
        if self.admin.active:
            self._run_admin_tasks(("smart",))
        self.status.setText("Atualizando…")

    def about(self):
        AboutDialog(self, admin_active=self.admin.active).exec()
