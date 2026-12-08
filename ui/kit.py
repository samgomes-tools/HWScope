"""Componentes visuais reutilizáveis no padrão KDE: botões, barra de uso, diálogos e mensagens."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from ui import motion
from ui.theme import T, icon, mix


# ---------------------------------------------------------------- botões
def set_kind(button, kind):
    """Muda o tipo visual de um botão (padrão, green/blue = ação sugerida, danger, tool, status)."""
    button.setProperty("kind", kind or "")
    button.style().unpolish(button)
    button.style().polish(button)
    return button


def btn(text, kind=None, slot=None, parent=None, icon_name=None):
    b = QPushButton(text, parent)
    if kind:
        b.setProperty("kind", kind)
    if icon_name:
        b.setIcon(icon(icon_name))
        b.setIconSize(QSize(16, 16))
    if slot:
        b.clicked.connect(slot)
    return b


def vsep():
    s = QFrame()
    s.setObjectName("vsep")
    s.setFixedWidth(1)
    s.setFixedHeight(20)
    return s


def polish_tree(root):
    """Mantida por compatibilidade (o estilo KDE não precisa de ajustes por widget)."""


def install_hand_cursor(app):
    """Mantida por compatibilidade."""


# ---------------------------------------------------------------- seta do combobox (PNG em tempo de execução)
def arrow_png(color):
    path = os.path.join(tempfile.gettempdir(), f"hwscope-arrow-{QColor(color).name().strip('#')}.png")
    if not os.path.exists(path):
        img = QImage(18, 10, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        pen = p.pen()
        pen.setColor(QColor(color))
        pen.setWidthF(2.0)
        p.setPen(pen)
        p.drawPolyline(QPolygonF([QPointF(2, 2), QPointF(9, 8), QPointF(16, 2)]))
        p.end()
        img.save(path)
    return path.replace(os.sep, "/")


# ---------------------------------------------------------------- barra de uso
class UsageBar(QWidget):
    """Barra fina com o texto à direita. Mesma interface do QProgressBar
    (setRange/setValue/setFormat). Em barras de uso, acima de 90 % fica vermelha."""

    def __init__(self, usage=False, parent=None):
        super().__init__(parent)
        self.usage = usage
        self._min, self._max, self._val = 0, 1000, 0
        self._shown = 0.0          # valor desenhado (acompanha _val com animação)
        self._anim = None
        self._colors = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self._track = _Track(self)
        lay.addWidget(self._track, 1)
        self._label = QLabel("")
        self._label.setObjectName("barText")
        self._label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        lay.addWidget(self._label)
        self.setMinimumHeight(16)

    # interface compatível com QProgressBar
    def setRange(self, a, b):
        self._min, self._max = a, max(b, a + 1)
        self._track.update()

    def setValue(self, v):
        v = max(self._min, min(self._max, int(v)))
        if v == self._val and self._anim is None:
            return
        self._val = v
        motion.stop(self._anim)
        if not self.isVisible():
            self._shown = float(v)
            self._anim = None
            self._track.update()
            return
        self._anim = motion.tween(self, self._shown, v, motion.NORMAL, self._step, self._done)

    def _step(self, v):
        self._shown = v
        self._track.update()

    def _done(self):
        self._anim = None

    def value(self):
        return self._val

    def maximum(self):
        return self._max

    def setFormat(self, text):
        self._label.setText(text)

    def format(self):
        return self._label.text()

    def setTextVisible(self, on):
        self._label.setVisible(on)

    def set_colors(self, c1, c2=None):
        """Cor fixa para o preenchimento (ex.: bateria). None volta ao padrão."""
        self._colors = (c1, c2 or c1) if c1 else None
        self._track.update()

    def frac(self):
        return (self._val - self._min) / (self._max - self._min)

    def shown_frac(self):
        return max(0.0, min(1.0, (self._shown - self._min) / (self._max - self._min)))


class _Track(QWidget):
    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(mix(T.window, T.text, 0.13)))
        p.drawRoundedRect(r, 3, 3)
        f = self.bar.shown_frac()
        if f <= 0.001:
            return
        if self.bar._colors:
            c = self.bar._colors[0]
        else:
            c = T.bad if self.bar.usage and self.bar.frac() > 0.9 else T.accent
        p.setBrush(QColor(c))
        p.drawRoundedRect(QRectF(r.x(), r.y(), max(r.width() * f, 6), r.height()), 3, 3)


# ---------------------------------------------------------------- diálogos
class ScopeDialog(QDialog):
    """Diálogo padrão do app no estilo KDE: título com ícone opcional no topo do conteúdo,
    corpo e botões alinhados à direita no rodapé."""

    def __init__(self, parent=None, title="", subtitle="", icon=None, width=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.body_w = QWidget()
        self.body_w.setObjectName("dlgBody")
        self.body = QVBoxLayout(self.body_w)
        self.body.setContentsMargins(18, 16, 18, 10)
        self.body.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(12)
        if icon is not None:
            ic = QLabel()
            ic.setObjectName("dlgIcon")
            pm = icon if isinstance(icon, QPixmap) else None
            if pm is not None:
                ic.setPixmap(pm.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                ic.setText(str(icon))
            head.addWidget(ic, 0, Qt.AlignVCenter)
        tl = QVBoxLayout()
        tl.setSpacing(1)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("dlgTitle")
        tl.addWidget(self.title_lbl)
        self.subtitle_lbl = QLabel(subtitle)
        self.subtitle_lbl.setObjectName("dlgSub")
        self.subtitle_lbl.setWordWrap(True)
        self.subtitle_lbl.setVisible(bool(subtitle))
        tl.addWidget(self.subtitle_lbl)
        head.addLayout(tl, 1)
        self.head = head
        self.body.addLayout(head)
        outer.addWidget(self.body_w, 1)

        foot = QWidget()
        foot.setObjectName("dlgBody")
        self.footer = QHBoxLayout(foot)
        self.footer.setContentsMargins(18, 6, 18, 14)
        self.footer.setSpacing(6)
        self.footer.addStretch()
        outer.addWidget(foot)
        if width:
            self.setFixedWidth(width)

    def add_button(self, text, kind=None, slot=None, icon_name=None):
        b = btn(text, kind, slot, icon_name=icon_name)
        b.setMinimumWidth(96)
        self.footer.addWidget(b)
        return b


ICONS = {"info": "dialog-information", "warn": "dialog-warning", "error": "dialog-error",
         "ok": "dialog-positive", "danger": "dialog-warning"}
GLYPH = {"info": ("i", "accent"), "warn": ("!", "warn"), "error": ("✕", "bad"), "ok": ("✓", "good"),
         "danger": ("!", "bad")}


def _msg_icon(kind):
    lb = QLabel()
    lb.setFixedSize(48, 48)
    lb.setAlignment(Qt.AlignCenter)
    ic = icon(ICONS.get(kind, "dialog-information"))
    if not ic.isNull():
        lb.setPixmap(ic.pixmap(48, 48))
        return lb
    ch, key = GLYPH.get(kind, GLYPH["info"])
    col = getattr(T, key)
    lb.setText(ch)
    lb.setStyleSheet(f"color:{col}; border:2px solid {col}; border-radius:22px; font-size:20px; font-weight:700;")
    return lb


def _message_dialog(parent, title, text, kind):
    d = ScopeDialog(parent, title)
    d.setMinimumWidth(440)
    d.head.insertWidget(0, _msg_icon(kind), 0, Qt.AlignTop)
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setObjectName("msgText")
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
    # texto alinhado ao título (48 px do ícone + 12 de espaço)
    row = QHBoxLayout()
    row.setContentsMargins(60, 0, 0, 0)
    row.addWidget(lb, 1)
    d.body.addLayout(row)
    d._indent = row
    return d, lb


def message(parent, title, text, kind="info", button="OK"):
    """Substitui QMessageBox.information/warning/critical."""
    d, _ = _message_dialog(parent, title, text, kind)
    d.add_button(button, None, d.accept).setDefault(True)
    d.exec()


def ask(parent, title, text, confirm="Confirmar", kind="warn", confirm_kind="green",
        cancel="Cancelar", danger_text=None, check_text=None):
    """Pergunta com o botão de confirmação à esquerda do Cancelar (ordem do KDE).
    Retorna True se confirmado.

    danger_text: aviso extra em vermelho. check_text: exige marcar a caixa para liberar."""
    d, _ = _message_dialog(parent, title, text, kind)
    for extra in (danger_text, check_text):
        if not extra:
            continue
        if extra is danger_text:
            w = QLabel(danger_text)
            w.setWordWrap(True)
            w.setObjectName("dangerText")
        else:
            w = chk = QCheckBox(check_text)
        row = QHBoxLayout()
        row.setContentsMargins(60, 0, 0, 0)
        row.addWidget(w, 1)
        d.body.addLayout(row)
    chk = d.findChild(QCheckBox)
    ok = d.add_button(confirm, confirm_kind, d.accept)
    d.add_button(cancel, None, d.reject)
    if chk is not None:
        ok.setEnabled(False)
        chk.toggled.connect(ok.setEnabled)
    else:
        ok.setDefault(True)
    return d.exec() == QDialog.Accepted


# ---------------------------------------------------------------- causa de um problema + solução
class CauseBox(QFrame):
    """Mensagem embutida (estilo KMessageWidget) que informa o erro detectado e a linha do log do
    kernel que o comprova. Só informa: não sugere mudanças no sistema."""

    ICON = {"info": "dialog-information", "warn": "dialog-warning", "bad": "dialog-error"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Cause")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(12)
        self.icon = QLabel()
        self.icon.setFixedSize(32, 32)
        lay.addWidget(self.icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.title = QLabel()
        self.title.setObjectName("causeTitle")
        self.title.setWordWrap(True)
        col.addWidget(self.title)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self.text)
        self.evidence = QLabel()
        self.evidence.setObjectName("causeEvidence")
        self.evidence.setWordWrap(True)
        self.evidence.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self.evidence)
        lay.addLayout(col, 1)
        self.cause = None
        self.hide()

    def set_cause(self, c):
        self.cause = c
        if not c:
            self.hide()
            return
        self.setProperty("level", c.get("level", "info"))
        self.style().unpolish(self)
        self.style().polish(self)
        ic = icon(self.ICON.get(c.get("level"), "dialog-information"))
        self.icon.setPixmap(ic.pixmap(32, 32) if not ic.isNull() else QPixmap())
        self.title.setText(c["title"])
        self.text.setText(c["text"])
        ev = c.get("evidence") or []
        self.evidence.setText("Do log do kernel: " + ev[0] if ev else "")
        self.evidence.setVisible(bool(ev))
        self.show()
