"""Widgets e funções compartilhados entre as abas."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ui import motion
from ui.theme import T, mix, tcolor


ADMIN = {"on": False, "rapl": False}


def need_admin(off_text, on_text):
    """Texto de dica conforme o Modo administrador esteja ou não ativo."""
    return on_text if ADMIN["on"] else off_text


def temp_color(t):
    if t is None:
        return T.muted
    if t < 60:
        return T.good
    if t < 80:
        return T.warn
    return T.bad


def fmt(v, unit="", nd=0, none="—"):
    if v is None:
        return none
    try:
        return f"{v:.{nd}f}{(' ' + unit) if unit else ''}"
    except (TypeError, ValueError):
        return f"{v}{(' ' + unit) if unit else ''}"



def set_css(w, css):
    """setStyleSheet só quando muda: reaplicar o mesmo estilo a cada atualização obriga o Qt
    a refazer o estilo do widget e redesenhá-lo à toa."""
    if w.styleSheet() != css:
        w.setStyleSheet(css)

class Sparkline(QWidget):
    """Gráfico de linha dos últimos N valores, no estilo do Monitor do Sistema do Plasma:
    curva suave com preenchimento em degradê, que desliza para a esquerda quando chega um valor novo.

    data2 (opcional): segunda série tracejada (ex.: temperatura sobre o uso)."""

    def __init__(self, color, maxlen=120, fixed_max=None, parent=None):
        super().__init__(parent)
        self.color = color
        self.data = deque(maxlen=maxlen)
        self.data2 = deque(maxlen=maxlen)
        self.color2 = "temp"
        self.fixed_max = fixed_max
        self._shift = 0.0      # 1 → 0 enquanto o gráfico desliza um passo
        self._anim = None
        self._mx = None        # escala exibida (acompanha a real com suavidade)
        self.setMinimumHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def add(self, v, v2=None):
        self.data.append(v if v is not None else float("nan"))
        if v2 is not None or self.data2:
            self.data2.append(v2 if v2 is not None else float("nan"))
        motion.stop(self._anim)
        self._anim = None
        if self.isVisible() and len(self.data) > 1 and self.data.maxlen <= 300:
            self._anim = motion.tween(self, 1.0, 0.0, motion.SLOW, self._set_shift,
                                      curve=QEasingCurve.OutQuad)
        else:
            self._shift = 0.0
            self.update()

    def _set_shift(self, v):
        self._shift = v
        self.update()

    def clear(self):
        self.data.clear()
        self.data2.clear()
        self._mx = None
        self.update()

    def _points(self, data, w, h, top, mx):
        n = self.data.maxlen
        step = w / (n - 1)
        pts = list(data)
        out, run = [], []
        for i, v in enumerate(pts):
            if v != v:  # NaN interrompe a linha
                if run:
                    out.append(run)
                run = []
                continue
            x = w - (len(pts) - 1 - i - self._shift) * step
            y = top + h - v / (mx or 1) * h
            run.append(QPointF(x, max(top, min(top + h, y))))
        if run:
            out.append(run)
        return out

    @staticmethod
    def _smooth(run):
        """Curva que passa por todos os pontos (Catmull-Rom convertida em Bézier)."""
        path = QPainterPath(run[0])
        if len(run) == 2:
            path.lineTo(run[1])
            return path
        for i in range(len(run) - 1):
            p0 = run[i - 1] if i > 0 else run[i]
            p1, p2 = run[i], run[i + 1]
            p3 = run[i + 2] if i + 2 < len(run) else p2
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6, p1.y() + (p2.y() - p0.y()) / 6)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6, p2.y() - (p3.y() - p1.y()) / 6)
            # não deixa a curva passar do topo/base por "exagero" da interpolação
            lo, hi = min(p1.y(), p2.y()), max(p1.y(), p2.y())
            c1.setY(max(lo, min(hi, c1.y())))
            c2.setY(max(lo, min(hi, c2.y())))
            path.cubicTo(c1, c2, p2)
        return path

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        frame = QPainterPath()
        frame.addRoundedRect(r, 6, 6)
        p.fillPath(frame, QColor(mix(T.window, T.text, 0.035 if T.dark else 0.025)))
        p.setClipPath(frame)
        grid = QPen(QColor(T.border_soft), 1, Qt.DotLine)
        p.setPen(grid)
        for i in range(1, 4):
            y = round(r.height() * i / 4) + 0.5
            p.drawLine(QPointF(0, y), QPointF(r.width(), y))
        vals = [v for v in list(self.data) + list(self.data2) if v == v]
        if not vals:
            p.end()
            return
        target = self.fixed_max or max(max(vals) * 1.15, 1)
        # a escala acompanha a real aos poucos (sem pulos quando aparece um pico)
        self._mx = target if self._mx is None or self.fixed_max else self._mx + (target - self._mx) * 0.35
        if abs(self._mx - target) > target * 0.01:
            QTimer.singleShot(16, self.update)
        mx = self._mx
        top, h, w = 6, r.height() - 8, r.width()
        if self.data2:
            pen2 = QPen(tcolor(self.color2), 1.4, Qt.DashLine)
            pen2.setCapStyle(Qt.RoundCap)
            p.setPen(pen2)
            for run in self._points(self.data2, w, h, top, mx):
                if len(run) > 1:
                    p.drawPath(self._smooth(run))
        col = tcolor(self.color)
        last = None
        for run in self._points(self.data, w, h, top, mx):
            if len(run) < 2:
                last = run[-1]
                continue
            path = self._smooth(run)
            fill = QPainterPath(path)
            fill.lineTo(run[-1].x(), top + h + 2)
            fill.lineTo(run[0].x(), top + h + 2)
            fill.closeSubpath()
            g = QLinearGradient(0, top, 0, top + h)
            c1, c2 = QColor(col), QColor(col)
            c1.setAlpha(95)
            c2.setAlpha(0)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.fillPath(fill, QBrush(g))
            pen = QPen(col, 2)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPath(path)
            last = run[-1]
        if last is not None and self.data and self.data[-1] == self.data[-1]:
            halo = QColor(col)
            halo.setAlpha(60)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(last, 6, 6)
            p.setBrush(col)
            p.drawEllipse(last, 3, 3)
        p.end()


class ElidedLabel(QLabel):
    """Rótulo de uma linha que termina em "…" quando não cabe (o texto inteiro fica na dica)."""

    def __init__(self, text=""):
        super().__init__()
        self._full = ""
        self.setMinimumWidth(10)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text):
        text = text or ""
        if text == self._full:
            return
        self._full = text
        self._elide()

    def text(self):
        return self._full

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(self.width(), 10))
        super().setText(shown)
        self.setToolTip(self._full if shown != self._full else "")

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._elide()


class _Badge(QLabel):
    """Etiqueta que some quando está vazia (sem caixinha sem texto)."""

    def __init__(self, text=""):
        super().__init__(text)
        self.setVisible(bool(text))

    def setText(self, text):
        super().setText(text)
        self.setVisible(bool(text))


class StatCard(QFrame):
    """Cartão da Visão geral: título, nome do componente, valor grande, gráfico e rodapé.
    O valor "conta" até o novo número e a borda acende suavemente sob o mouse."""

    def __init__(self, title, color, fixed_max=None):
        super().__init__()
        self.setObjectName("card")
        self.color = color
        self._hover = 0.0
        self._hover_anim = None
        self._num = None          # número exibido agora (para animar a contagem)
        self._num_anim = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        dot = _Dot(color)
        t = QLabel(title)
        t.setObjectName("cardTitle")
        top.addWidget(dot, 0, Qt.AlignVCenter)
        top.addWidget(t)
        top.addStretch()
        self.badge = _Badge("")
        self.badge.setObjectName("badge")
        top.addWidget(self.badge)
        lay.addLayout(top)
        self.name = ElidedLabel("—")
        self.name.setObjectName("cardName")
        lay.addWidget(self.name)
        row = QHBoxLayout()
        self.big = QLabel("—")
        self.big.setObjectName("big")
        self.big.setTextFormat(Qt.RichText)
        row.addWidget(self.big)
        row.addStretch()
        self.side = QLabel("")
        self.side.setObjectName("cardSide")
        self.side.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.side)
        lay.addLayout(row)
        lay.addSpacing(4)
        self.spark = Sparkline(color, fixed_max=fixed_max)
        lay.addWidget(self.spark, 1)
        self.foot = ElidedLabel("")
        self.foot.setObjectName("muted")
        lay.addWidget(self.foot)

    # ---- valor grande
    def set_big(self, text, color=None):
        """Texto livre (sem animação)."""
        motion.stop(self._num_anim)
        self._num_anim = self._num = None
        self.big.setText(text)
        set_css(self.big, f"color:{color or T.text};")

    def set_value(self, value, unit="", color=None, nd=0):
        """Número com a unidade menor ao lado; anima a contagem a partir do valor anterior."""
        if value is None:
            self.set_big("—")
            return
        set_css(self.big, f"color:{color or T.text};")
        start = self._num if self._num is not None else value
        motion.stop(self._num_anim)
        self._num_anim = None
        self._unit, self._nd = unit, nd

        def show(v):
            self._num = v
            u = f"<span style='font-size:13pt; color:{T.muted}'>{unit}</span>" if unit else ""
            self.big.setText(f"{v:.{nd}f}{u}")
        if not self.isVisible() or abs(value - start) < 10 ** -nd:
            show(value)
        else:
            self._num_anim = motion.tween(self, start, value, motion.SLOW, show)

    # ---- realce sob o mouse
    def enterEvent(self, ev):
        self._animate_hover(1.0)
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self._animate_hover(0.0)
        super().leaveEvent(ev)

    def _animate_hover(self, to):
        motion.stop(self._hover_anim)
        self._hover_anim = motion.tween(self, self._hover, to, motion.FAST * 2,
                                        lambda v: (setattr(self, "_hover", v), self.update()))

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self._hover <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = tcolor(self.color)
        c.setAlphaF(0.55 * self._hover)
        p.setPen(QPen(c, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.6, 0.6, -0.6, -0.6), 10, 10)
        p.end()


class _Dot(QWidget):
    """Bolinha colorida do cartão (desenhada: nítida em qualquer escala)."""

    def __init__(self, color):
        super().__init__()
        self.color = color
        self.setFixedSize(10, 10)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(tcolor(self.color))
        p.drawEllipse(QRectF(1, 1, 8, 8))
        p.end()


class InfoGroup(QGroupBox):
    """Caixa estilo CPU-Z: rótulo à esquerda, campo à direita."""

    def __init__(self, title, cols=1):
        super().__init__(title)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(14, 18, 14, 12)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(6)
        self.cols = cols
        self.fields = {}
        self._n = 0

    def add(self, key, label=None, span=1):
        r, c = divmod(self._n, self.cols)
        lab = QLabel(label or key)
        lab.setObjectName("fieldLabel")
        val = QLabel("—")
        val.setObjectName("field")
        val.setTextInteractionFlags(Qt.TextSelectableByMouse)
        val.setMinimumWidth(40)
        val.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.grid.addWidget(lab, r, c * 2)
        self.grid.addWidget(val, r, c * 2 + 1, 1, span * 2 - 1)
        for i in range(self.cols):
            self.grid.setColumnStretch(i * 2 + 1, 1)
        self._n += span if span > 1 else 1
        if span > 1:
            self._n = (r + 1) * self.cols
        self.fields[key] = val
        return val

    def set(self, key, value, color=None):
        if key not in self.fields:
            self.add(key)
        w = self.fields[key]
        txt = "—" if value in (None, "") else str(value)
        if w.text() != txt:
            w.setText(txt)
            w.setToolTip(txt)
        if color:
            set_css(w, f"color:{color};")

    def set_many(self, d):
        for k, v in d.items():
            self.set(k, v)


def bar(color=None, h=None, usage=False):
    """Barra fina de 8 px (gradiente azul) com o texto ao lado.
    usage=True: barras de uso, que ficam vermelhas acima de 90 %. color/h mantidos por compatibilidade."""
    from ui.kit import UsageBar
    b = UsageBar(usage=usage)
    b.setRange(0, 1000)
    return b


def animate_tabs(tabs):
    """A página de um QTabWidget surge suavemente ao trocar de aba."""
    tabs.currentChanged.connect(lambda _i: tabs.isVisible() and motion.fade_in(tabs.currentWidget()))
    tabs.setDocumentMode(True)
    return tabs


def scroll(widget):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setWidget(widget)
    return s


def hexdec(v):
    try:
        i = int(v)
        return f"{i} (0x{i:X})"
    except (TypeError, ValueError):
        return v


def rate_text(bps):
    if bps >= 1e6:
        return f"{bps / 1e6:.2f} MB/s"
    return f"{bps / 1e3:.1f} KB/s"


def fmt_duration(s):
    s = max(0, int(s))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}h {m:02d}min {s:02d}s" if h else f"{m:02d}min {s:02d}s"
