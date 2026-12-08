"""Atualização automática: consulta o GitHub em segundo plano, mostra as novidades, baixa o
AppImage novo com barra de progresso e oferece reiniciar."""
from __future__ import annotations

import os
import subprocess

from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QLabel, QTextBrowser

from core import updater
from ui.kit import ScopeDialog, UsageBar, btn, message
from ui.meta import APP_NAME, APP_VERSION


class UpdateCheck(QThread):
    """Consulta a última release. found(info) se houver versão mais nova; uptodate(info ou None)
    se não houver; failed(texto) em caso de erro de rede."""

    found = Signal(object)
    uptodate = Signal(object)
    failed = Signal(str)

    def run(self):
        try:
            info = updater.latest_release(APP_VERSION)
        except updater.UpdateError as e:
            self.failed.emit(str(e))
            return
        if info and updater.is_newer(info["version"], APP_VERSION):
            self.found.emit(info)
        else:
            self.uptodate.emit(info)


class _Download(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, info, target):
        super().__init__()
        self.info, self.target = info, target
        self.stop = False

    def run(self):
        try:
            path = updater.download(self.info, self.target, APP_VERSION,
                                    progress=lambda a, b: self.progress.emit(a, b),
                                    cancelled=lambda: self.stop)
        except updater.UpdateError as e:
            self.failed.emit(str(e))
            return
        except OSError as e:
            self.failed.emit(f"Não foi possível gravar o arquivo: {e.strerror or e}")
            return
        self.done.emit(path)


def _mb(n):
    return f"{n / 1e6:.1f} MB"


class UpdateDialog(ScopeDialog):
    """Novidades da versão e o botão para baixar e instalar.
    skip(versão) é emitido quando o usuário escolhe "Ignorar esta versão"."""

    skip = Signal(str)

    def __init__(self, parent, info):
        super().__init__(parent, f"{APP_NAME} {info['version']} disponível",
                         f"Você está usando a versão {APP_VERSION}.", width=560)
        self.info = info
        self.worker = None
        self.restart_to = None
        self.target = updater.running_appimage()
        self.setMinimumHeight(420)

        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(info["notes"] or "_Sem notas para esta versão._")
        notes.setMinimumHeight(200)
        self.body.addWidget(notes, 1)
        self.bar = UsageBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.body.addWidget(self.bar)
        self.note = QLabel("")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.body.addWidget(self.note)

        # "Ignorar" fica à esquerda (antes do espaço); as ações, à direita
        self.skip_btn = btn("Ignorar esta versão", "tool", self._skip)
        self.footer.insertWidget(0, self.skip_btn)
        if self.target and updater.can_replace(self.target) and info["asset_url"]:
            self.go = self.add_button("Baixar e instalar", "green", self._start)
            self.note.setText(f"O arquivo {os.path.basename(self.target)} será substituído pela versão nova "
                              f"({_mb(info['asset_size'])}). O {APP_NAME} continua aberto até você reiniciar.")
        else:
            self.go = self.add_button("Abrir página de download", "green", self._open_page)
            if not info["asset_url"]:
                why = "O AppImage desta versão ainda não foi anexado à release."
            elif not self.target:
                why = f"O {APP_NAME} não está rodando como AppImage; baixe a versão nova pela página."
            else:
                why = "Sem permissão para substituir o arquivo do AppImage; baixe a versão nova pela página."
            self.note.setText(why)
        self.go.setDefault(True)
        self.later = self.add_button("Agora não", None, self.reject)

    def _skip(self):
        self.skip.emit(self.info["version"])
        self.reject()

    def _open_page(self):
        QDesktopServices.openUrl(QUrl(self.info["page"]))
        self.accept()

    def _start(self):
        if self.restart_to:
            self.accept()
            return
        self.go.setEnabled(False)
        self.skip_btn.setEnabled(False)
        self.later.setText("Cancelar")
        self.bar.show()
        self.note.setText("Baixando…")
        self.worker = _Download(self.info, self.target)
        self.worker.progress.connect(self._progress)
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _progress(self, got, total):
        if total:
            self.bar.setValue(int(got * 1000 / total))
            self.bar.setFormat(f"{_mb(got)} de {_mb(total)}")
        else:
            self.bar.setFormat(_mb(got))

    def _done(self, path):
        self.restart_to = path
        self.bar.setValue(1000)
        self.bar.setFormat("concluído")
        self.note.setText(f"Versão {self.info['version']} instalada. Reinicie o {APP_NAME} para usá-la.")
        self.go.setText("Reiniciar agora")
        self.skip_btn.hide()
        self.go.setEnabled(True)
        self.later.setText("Depois")

    def _failed(self, text):
        self.bar.hide()
        self.note.setText(text)
        self.go.setEnabled(True)
        self.skip_btn.setEnabled(True)
        self.go.setText("Tentar de novo")
        self.later.setText("Fechar")

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop = True
            self.worker.wait(3000)
        super().reject()


def restart(path):
    """Abre o AppImage novo num processo separado (o chamador fecha a janela em seguida)."""
    subprocess.Popen([path], env=updater.restart_env(), cwd=os.environ.get("OWD") or os.path.expanduser("~"),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def show_uptodate(parent, info):
    if info is None:
        message(parent, "Atualizações", "Ainda não há nenhuma versão publicada na página de releases.", "info")
    else:
        message(parent, "Atualizações", f"Você já está usando a versão mais recente ({APP_VERSION}).", "ok")

