"""Diálogo de Diagnóstico: dependências, drivers de sensores do kernel e o relatório dos sensores."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLayout, QLineEdit, QPlainTextEdit, QScrollArea, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from core import hwinfo as hw
from ui.kit import ScopeDialog, btn
from ui.theme import T


def _table(headers, rows, stretch):
    tbl = QTableWidget(len(rows), len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.verticalHeader().setVisible(False)
    tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tbl.setSelectionMode(QAbstractItemView.NoSelection)
    tbl.setShowGrid(False)
    hh = tbl.horizontalHeader()
    hh.setSectionResizeMode(QHeaderView.ResizeToContents)
    hh.setSectionResizeMode(stretch, QHeaderView.Stretch)
    for r, cells in enumerate(rows):
        for c, (text, color, center) in enumerate(cells):
            it = QTableWidgetItem(text)
            if color:
                it.setForeground(QBrush(QColor(color)))
            if center:
                it.setTextAlignment(Qt.AlignCenter)
            tbl.setItem(r, c, it)
        tbl.setRowHeight(r, 28)
    tbl.setFixedHeight(40 + 28 * max(len(rows), 1))
    return tbl


def _kmod_state(m, tried, admin_active, acpi):
    if m["loaded"]:
        return "carregado", T.good
    if tried and tried[0] == "FAIL":
        why = tried[1].lower()
        if m["name"] in ("nct6775", "it87") and acpi:
            return "bloqueado pelo firmware da placa (conflito ACPI)", T.muted
        if "no such device" in why or "no such" in why:
            return "testado: este chip não existe nesta placa", T.muted
        if "not found" in why:
            return "não existe neste kernel", T.muted
        return (f"falhou: {tried[1][:80]}" if tried[1] else "testado: não carregou"), T.muted
    if tried and tried[0] == "OK":
        return "carregado e descarregado (sem hardware compatível)", T.muted
    if m["available"]:
        return ("disponível — será usado pelo Modo administrador" if not admin_active else "disponível"), T.warn
    return "não existe neste kernel", T.muted


def show_diagnostics(parent, deps, static, last, admin_active=False, admin_mods=None, admin_acpi=False):
    """Abre o diálogo. deps vem de hwinfo.dependencies()."""
    deps = deps or {"deps": [], "kmods": [], "install": "", "family": "apt"}
    admin_mods = admin_mods or {}
    miss = sum(1 for d in deps["deps"] if not d["ok"] and d["level"] in ("essencial", "recomendado"))
    dlg = ScopeDialog(parent, "Diagnóstico",
                      f"Faltam {miss} programa(s) recomendado(s)" if miss else
                      "Todos os programas necessários estão instalados")
    dlg.resize(920, 760)
    dlg.setMinimumSize(760, 560)
    # conteúdo numa área com rolagem: as tabelas mantêm a altura e nada se sobrepõe
    inner = QWidget()
    inner.setObjectName("dlgBody")
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 8, 0)
    lay.setSpacing(10)
    lay.setSizeConstraint(QLayout.SetMinimumSize)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(inner)
    dlg.body.addWidget(sa, 1)

    def section(text):
        t = QLabel(text)
        t.setObjectName("section")
        lay.addWidget(t)

    section("Dependências")
    rows = []
    for d in deps["deps"]:
        col = T.good if d["ok"] else (T.bad if d["level"] == "essencial" else
                                      T.warn if d["level"] == "recomendado" else T.muted)
        rows.append([("✔" if d["ok"] else "✖", col, True), (d["exe"], None, False), (d["why"], None, False),
                     (d["level"], None if d["ok"] else col, False),
                     (d["pkg"] if not d["ok"] else "instalado", col, False)])
    lay.addWidget(_table(["", "Programa", "Para que serve", "Nível", "Pacote"], rows, 2))
    row = QHBoxLayout()
    if deps["install"]:
        row.addWidget(QLabel("Para instalar o que falta:"))
        cmd = QLineEdit(deps["install"])
        cmd.setReadOnly(True)
        cmd.setFont(QFont("monospace", 10))
        row.addWidget(cmd, 1)
        cbtn = btn("Copiar comando", "blue", icon_name="edit-copy")
        cbtn.clicked.connect(lambda: QApplication.clipboard().setText(deps["install"]))
        row.addWidget(cbtn)
    else:
        ok = QLabel("✔ Todos os programas necessários estão instalados.")
        ok.setStyleSheet(f"color:{T.good}; font-weight:600;")
        row.addWidget(ok)
    lay.addLayout(row)
    if any(d["exe"] == "nvidia-smi" and not d["ok"] for d in deps["deps"]):
        nv = QLabel("GPU NVIDIA sem o driver proprietário: instale-o pela ferramenta de drivers da sua distro "
                    "(ex.: “Drivers adicionais” no Ubuntu/Mint).")
        nv.setWordWrap(True)
        nv.setStyleSheet(f"color:{T.warn};")
        lay.addWidget(nv)

    section("Drivers de sensores do kernel")
    rows = []
    for m in deps["kmods"]:
        st, col = _kmod_state(m, admin_mods.get(m["name"]), admin_active, admin_acpi)
        rows.append([(m["name"], None, False), (m["why"], None, False), (st, col, False)])
    lay.addWidget(_table(["Driver", "Para que serve", "Estado"], rows, 1))

    section("Sensores e discos")
    txt = hw.diagnostics(static, last)
    dep_txt = "Dependências:\n" + "\n".join(
        f"  {'OK ' if d['ok'] else 'FALTA'}  {d['exe']:<15} {d['level']:<12} {d['pkg']}" for d in deps["deps"])
    if deps["install"]:
        dep_txt += f"\n  Instalar: {deps['install']}"
    dep_txt += "\n\nDrivers do kernel:\n" + "\n".join(
        f"  {m['name']:<10} {'carregado' if m['loaded'] else 'disponível' if m['available'] else 'ausente'}"
        for m in deps["kmods"])
    full = dep_txt + "\n\n" + txt
    ed = QPlainTextEdit(txt)
    ed.setReadOnly(True)
    ed.setMinimumHeight(220)
    lay.addWidget(ed, 1)
    dlg.add_button("Copiar tudo", None, lambda: QApplication.clipboard().setText(full), icon_name="edit-copy")
    dlg.add_button("Fechar", None, dlg.reject).setDefault(True)
    dlg.exec()
