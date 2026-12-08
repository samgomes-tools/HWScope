"""Animações discretas, no ritmo do KDE (Kirigami: 100–250 ms, curva suave).

Tudo passa por aqui para poder ser desligado de uma vez:
HWSCOPE_NO_ANIM=1 desliga as animações (útil em máquinas lentas e nas capturas de tela).
"""
from __future__ import annotations

import os
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QVariantAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FAST = 120      # hover, realce que acompanha a seleção
NORMAL = 220    # troca de página, valores que mudam
SLOW = 350      # gráficos deslizando


def enabled() -> bool:
    return not os.environ.get("HWSCOPE_NO_ANIM")


def tween(owner: QObject, start: float, end: float, ms: int, on_value: Callable[[float], None],
          on_done: Optional[Callable[[], None]] = None,
          curve: QEasingCurve.Type = QEasingCurve.OutCubic) -> Optional[QVariantAnimation]:
    """Anima um número de start até end chamando on_value a cada quadro.
    Sem animação (desligada ou ms <= 0) chama on_value(end) direto."""
    if not enabled() or ms <= 0 or start == end:
        on_value(float(end))
        if on_done:
            on_done()
        return None
    a = QVariantAnimation(owner)
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.setDuration(ms)
    a.setEasingCurve(curve)
    a.valueChanged.connect(lambda v: on_value(float(v)))
    if on_done:
        a.finished.connect(on_done)
    a.start(QVariantAnimation.DeleteWhenStopped)
    return a


def stop(anim: Optional[QVariantAnimation]) -> None:
    """Para uma animação que pode já ter terminado (e sido apagada pelo Qt)."""
    if anim is None:
        return
    try:
        anim.stop()
    except RuntimeError:
        pass


def fade_in(widget: QWidget, ms: int = NORMAL) -> None:
    """Faz a página surgir suavemente. O efeito é removido no fim (não pesa depois)."""
    if not enabled():
        return
    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(0.0)
    widget.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b"opacity", widget)
    a.setDuration(ms)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)

    def done():
        try:
            if widget.graphicsEffect() is eff:
                widget.setGraphicsEffect(None)
        except RuntimeError:
            pass
    a.finished.connect(done)
    a.start(QPropertyAnimation.DeleteWhenStopped)


def reveal(widget: QWidget, show: bool, ms: int = NORMAL) -> None:
    """Abre/fecha um widget deslizando a altura (mensagens embutidas)."""
    if not enabled():
        widget.setVisible(show)
        return
    full = max(widget.sizeHint().height(), 1)
    if show:
        widget.setMaximumHeight(0)
        widget.show()
        start, end = 0, full
    else:
        if not widget.isVisible():
            return
        start, end = widget.height(), 0

    def done():
        widget.setMaximumHeight(16777215)
        if not show:
            widget.hide()
    tween(widget, start, end, ms, lambda v: widget.setMaximumHeight(int(v)), done)
