"""Aba Visão geral: cartões de CPU, GPU, RAM e discos e a árvore de todos os sensores."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from core import health, hwinfo as hw
from core.hwinfo import human_bytes
from ui.common import StatCard, fmt, need_admin, set_css, temp_color
from ui.kit import btn
from ui.theme import T, icon


class OverviewTab(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        lay.setSpacing(12)
        cards = QGridLayout()
        cards.setSpacing(14)
        self.cpu = StatCard("Processador", "cpu")
        self.gpu = StatCard("Placa de vídeo", "gpu")
        self.ram = StatCard("Memória RAM", "ram", fixed_max=100)
        self.disk = StatCard("Armazenamento", "disk")
        for i, c in enumerate((self.cpu, self.gpu, self.ram, self.disk)):
            c.setMinimumHeight(200)
            cards.addWidget(c, 0, i)
            cards.setColumnStretch(i, 1)
        lay.addLayout(cards)

        head = QHBoxLayout()
        head.setSpacing(8)
        t = QLabel("Todos os sensores")
        t.setObjectName("section")
        head.addWidget(t)
        self.count = QLabel("")
        self.count.setObjectName("badge")
        head.addWidget(self.count)
        head.addStretch()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar sensores…")
        self.filter.setClearButtonEnabled(True)
        self.filter.addAction(icon("edit-find", "search"), QLineEdit.LeadingPosition)
        self.filter.setFixedWidth(240)
        self.filter.setToolTip("Mostra só os sensores cujo nome ou chip contém o texto (ex.: “temp”, “fan”, “nvme”)")
        self.filter.textChanged.connect(self.apply_filter)
        head.addWidget(self.filter)
        self.reset_btn = btn("Zerar mín/máx", "tool", icon_name="edit-clear-history")
        self.reset_btn.setToolTip("Recomeça o registro de mínimo e máximo de todos os sensores")
        head.addWidget(self.reset_btn)
        lay.addLayout(head)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Sensor", "Atual", "Mínimo", "Máximo", "Limite"])
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(True)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setDefaultAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.tree.headerItem().setTextAlignment(0, Qt.AlignLeft | Qt.AlignVCenter)
        for i in range(1, 5):
            h.setSectionResizeMode(i, QHeaderView.Fixed)
            h.resizeSection(i, 110)
        lay.addWidget(self.tree, 1)
        self.items = {}
        self.groups = {}
        self.minmax = {}
        self.reset_btn.clicked.connect(self.reset)
        self.empty = QLabel("Nenhum sensor hwmon encontrado. Em máquinas virtuais isso é normal; "
                            "em PCs reais, rode 'sudo sensors-detect' (pacote lm-sensors) e carregue os módulos sugeridos.")
        self.empty.setWordWrap(True)
        self.empty.setObjectName("muted")
        self.empty.hide()
        lay.addWidget(self.empty)

    def reset(self):
        self.minmax.clear()

    def apply_filter(self, text=None):
        """Esconde os sensores que não combinam com o filtro (o nome do chip também conta)."""
        q = (self.filter.text() if text is None else text).strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            grp = self.tree.topLevelItem(i)
            grp_hit = bool(q) and q in grp.text(0).lower()
            shown = 0
            for j in range(grp.childCount()):
                ch = grp.child(j)
                hit = not q or grp_hit or q in ch.text(0).lower()
                ch.setHidden(not hit)
                shown += hit
            grp.setHidden(shown == 0)

    # ---------------------------------------------------------------- dados
    def set_static(self, s):
        c = s["cpu"]
        self.cpu.name.setText(c.get("name", "—"))
        self.cpu.badge.setText(f"{c.get('cores')}C / {c.get('threads')}T")
        dimms = [d for d in (s.get("dimms") or []) if d["present"]]
        if dimms:
            t = dimms[0].get("type") or ""
            sp = dimms[0].get("configured") or dimms[0].get("speed")
            self.ram.badge.setText(f"{t} {sp + ' MT/s' if sp else ''}".strip())
        disks = s.get("disks", [])
        self.disk.badge.setText(f"{len(disks)} disco(s)")
        self.disk.name.setText(
            human_bytes(sum(d["size"] for d in disks), binary=False) + " no total" if disks else "—")

    def set_dynamic(self, d, static, disk_status=None):
        """Atualiza os quatro cartões e a árvore com uma leitura do coletor."""
        self.update_sensors(d["chips"])
        self._cpu(d)
        self._gpu(d.get("gpus") or [])
        self._ram(d.get("mem") or {}, d.get("ram_temps") or [])
        self._disk(d, static, disk_status)

    def _cpu(self, d):
        card, cpu, t = self.cpu, d.get("cpu", {}), d.get("cpu_temp")
        tot = cpu.get("total")
        if t is not None:
            card.set_value(t, "°C", temp_color(t))
            card.spark.add(t)
            card.side.setText(f"uso <b>{tot:.0f}%</b>" if tot is not None else "")
        else:
            card.set_value(tot, "%")
            card.spark.fixed_max = 100
            card.spark.add(tot)
            card.side.setText("sem sensor de\ntemperatura")
        fr = cpu.get("freqs") or []
        card.foot.setText(f"Clock médio {sum(fr) / len(fr):.0f} MHz · máx {max(fr):.0f} MHz" if fr else "")

    def _gpu(self, gpus):
        card = self.gpu
        if not gpus:
            card.name.setText("Nenhuma GPU detectada")
            return
        g = gpus[0]
        card.name.setText(g["name"])
        card.badge.setText(g["driver"] or "")
        if g["temp"] is not None:
            card.set_value(g["temp"], "°C", temp_color(g["temp"]))
            card.spark.add(g["temp"])
        else:
            card.set_value(g["busy"], "%")
            card.spark.fixed_max = 100
            card.spark.add(g["busy"])
        side = []
        if g["busy"] is not None and g["temp"] is not None:
            side.append(f"uso <b>{g['busy']:.0f}%</b>")
        if g["power"] is not None:
            side.append(f"{g['power']:.0f} W")
        card.side.setText("<br>".join(side))
        foot = []
        if g["sclk"] is not None:
            foot.append(f"GPU {g['sclk']:.0f} MHz")
        if g["vram_used"] is not None and g["vram_total"]:
            foot.append(f"VRAM {human_bytes(g['vram_used'])} / {human_bytes(g['vram_total'])}")
        card.foot.setText(" · ".join(foot))

    def _ram(self, m, rt):
        if not m:
            return
        card = self.ram
        card.set_value(m["percent"], "%")
        card.name.setText(f"{human_bytes(m['total'])} instalados")
        if rt:
            hot = max(t for _, t in rt)
            card.side.setText(f"<span style='font-size:18pt;font-weight:300;color:{temp_color(hot)}'>{hot:.0f}°C</span>"
                              f"<br>{human_bytes(m['used'])} em uso")
        else:
            card.side.setText(f"{human_bytes(m['used'])}<br>em uso")
        card.spark.add(m["percent"])
        card.foot.setText(f"Disponível {human_bytes(m['available'])} · Swap {m['swap_percent']:.0f}%")

    def _disk(self, d, static, status):
        card = self.disk
        dtemps = [s["value"] for c in d["chips"] if c["kind"] == "disk" for s in c["sensors"] if s["type"] == "temp"]
        names = {x["name"] for x in static.get("disks", [])}
        io = d.get("io", {})
        rd_ = sum(v[0] for k, v in io.items() if k in names)
        wr_ = sum(v[1] for k, v in io.items() if k in names)
        if dtemps:
            card.set_value(max(dtemps), "°C", temp_color(max(dtemps)))
            card.spark.add(max(dtemps))
        else:
            card.set_value((rd_ + wr_) / 1e6, " MB/s", nd=1)
            card.spark.add((rd_ + wr_) / 1e6)
        card.side.setText(f"↓ {rd_ / 1e6:.1f} MB/s<br>↑ {wr_ / 1e6:.1f} MB/s")
        root = next((p for ps in d.get("parts", {}).values() for p in ps if p["mount"] == "/"), None)
        foot = (f"Raiz (/): {root['percent']:.0f}% usado de {human_bytes(root['total'], binary=False)}"
                if root and root["total"] else "")
        if not dtemps:
            foot = need_admin("Sem temperatura — use o “Modo administrador”", "Os discos não informam temperatura")
        card.foot.setText(foot)
        if status:
            card.badge.setText(f"{len(static.get('disks', []))} disco(s) · {status}")
            set_css(card.badge, f"color:{health.COLORS.get(status, T.muted)};")

    fan_names = {}

    def update_sensors(self, chips):
        self.empty.setVisible(not chips)
        kinds_order = ["cpu", "gpu", "mem", "disk", "board", "other"]
        alive = set()
        for chip in sorted(chips, key=lambda c: kinds_order.index(c["kind"])):
            gkey = chip["id"]
            alive.add(gkey)
            grp = self.groups.get(gkey)
            if grp is None:
                grp = QTreeWidgetItem([f"{hw.KIND_LABEL[chip['kind']]} — {chip['title']}"])
                f = grp.font(0)
                f.setBold(True)
                grp.setFont(0, f)
                grp.setToolTip(0, f"{chip['name']}  ({chip['path']})")
                self.tree.addTopLevelItem(grp)
                grp.setExpanded(True)
                grp.setFirstColumnSpanned(False)
                self.groups[gkey] = grp
            grp.setForeground(0, QBrush(QColor({"cpu": T.cpu, "gpu": T.gpu, "disk": T.disk,
                                                 "mem": T.ram}.get(chip["kind"], T.text))))
            for s in chip["sensors"]:
                k = s["key"]
                alive.add(k)
                mn, mx = self.minmax.get(k, (s["value"], s["value"]))
                mn, mx = min(mn, s["value"]), max(mx, s["value"])
                self.minmax[k] = (mn, mx)
                nd = 0 if s["unit"] in ("RPM", "MHz") else (3 if s["unit"] in ("V", "A") else 1)
                lim = s["crit"] or s["max"]
                lab = s["label"]
                if k in self.fan_names:
                    lab = f"{self.fan_names[k]}  ({s['label']})"
                vals = [lab, fmt(s["value"], s["unit"], nd), fmt(mn, s["unit"], nd),
                        fmt(mx, s["unit"], nd), fmt(lim, s["unit"], nd) if lim else ""]
                it = self.items.get(k)
                if it is None:
                    it = QTreeWidgetItem(vals)
                    for i in range(1, 5):
                        it.setTextAlignment(i, Qt.AlignRight | Qt.AlignVCenter)
                    grp.addChild(it)
                    self.items[k] = it
                else:
                    for i, v in enumerate(vals):
                        if it.text(i) != v:
                            it.setText(i, v)
                if s["type"] == "temp":
                    it.setForeground(1, QBrush(QColor(temp_color(s["value"]))))
                    it.setForeground(3, QBrush(QColor(temp_color(mx))))
        # remove sensores que sumiram
        for k in list(self.items):
            if k not in alive:
                it = self.items.pop(k)
                (it.parent() or self.tree.invisibleRootItem()).removeChild(it)
        for k in list(self.groups):
            if k not in alive:
                self.tree.invisibleRootItem().removeChild(self.groups.pop(k))
        n = len(self.items)
        self.count.setText(f"{n} sensor{'es' if n != 1 else ''}" if n else "")
        if self.filter.text():
            self.apply_filter()
