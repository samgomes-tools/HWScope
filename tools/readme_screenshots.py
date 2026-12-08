#!/usr/bin/env python3
"""Gera as capturas da galeria do README (docs/img) com o PC simulado dos testes.

Uso:  python3 tools/readme_screenshots.py [pasta_de_saida]     (padrão: docs/img)

Gera o tema escuro e o claro do Breeze, sem o aviso do Modo administrador.
"""
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (arquivo, aba, sub-aba ou None)
DARK = [
    ("visao-geral", "overview", None), ("cpu", "cpu", None), ("memoria", "mem", None),
    ("spd", "spdtab", None), ("gpu", "gpu", 0), ("gpu-sensores", "gpu", 2),
    ("discos", "disks_tab", 0), ("discos-superficie", "disks_tab", 1), ("discos-velocidade", "disks_tab", 2),
    ("rede", "devices", 0), ("ventoinhas", "devices", 2), ("estresse", "stress", None),
    ("placa-mae", "board", None), ("sistema", "sysinfo", None),
]
LIGHT = [("visao-geral-claro", "overview", None), ("discos-claro", "disks_tab", 0), ("cpu-claro", "cpu", None)]


def run_theme(out, theme, shots, about):
    """Roda numa instância separada do Python (o tema é lido na abertura)."""
    env = dict(os.environ, HWSCOPE_THEME=theme, HWSCOPE_NO_ANIM="1", HWSCOPE_NO_UPDATE="1", QT_QPA_PLATFORM=os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    code = f"""
import os, sys, tempfile
sys.path.insert(0, {BASE!r}); sys.path.insert(0, {os.path.join(BASE, "tests")!r})
import fakesys
tmp = tempfile.mkdtemp(prefix="hwscope-readme-")
os.environ["HWSCOPE_ROOT"] = fakesys.build(tmp + "/root")
os.environ["XDG_CONFIG_HOME"] = tmp + "/config"
os.environ["APPIMAGE"] = "/home/usuario/Aplicativos/HWScope-x86_64.AppImage"
from core import hwinfo
_deps = hwinfo.dependencies
def _all_ok(*a, **k):  # galeria: como num PC com todos os programas instalados
    r = _deps(*a, **k)
    for d in r.get("deps", []):
        d["ok"] = True
    return r
hwinfo.dependencies = _all_ok
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import QTimer
from ui import theme
from ui.window import MainWindow
app = QApplication([]); app.setStyle("Fusion"); theme.apply_theme(app)
w = MainWindow(); w.resize(1360, 820); w.show()
shots = {shots!r}
out = {out!r}
def step(i=0):
    w.banner.hide()
    if i >= len(shots):
        if {about!r}:
            def grab_about(self):
                self.show(); app.processEvents(); self.grab().save(out + "/sobre.png"); self.close(); return 0
            QDialog.exec = grab_about
            w.about()
        w.shutdown(); app.quit(); return
    name, tab, sub = shots[i]
    w.tabs.setCurrentWidget(getattr(w, tab))
    if sub is not None:
        getattr(w, tab).sub.setCurrentIndex(sub)
    QTimer.singleShot(500, lambda: (w.grab().save(f"{{out}}/{{name}}.png"), step(i + 1)))
QTimer.singleShot(4500, step)
app.exec()
"""
    subprocess.run([sys.executable, "-c", code], env=env, check=True)


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "docs", "img"))
    os.makedirs(out, exist_ok=True)
    run_theme(out, "dark", DARK, about=True)
    run_theme(out, "light", LIGHT, about=False)
    print("capturas em", out)


if __name__ == "__main__":
    main()
