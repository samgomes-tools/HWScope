"""Barra lateral no estilo das Configurações do Sistema do Plasma 6: busca no topo, seções e um
realce translúcido que desliza até o item escolhido."""
from __future__ import annotations

import unicodedata
from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem

from ui import motion
from ui.theme import T, icon


def fold(text: str) -> str:
    """Minúsculas e sem acentos ("Memória" combina com "memoria")."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


class Sidebar(QListWidget):
    """Lista de páginas. add_section() cria um título; add_page() uma página com palavras-chave
    para a busca. page_selected(índice) é emitido quando o usuário escolhe uma página."""

    page_selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setIconSize(QSize(22, 22))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self._keywords: dict[int, str] = {}
        self._from: Optional[tuple[float, float]] = None   # (y, altura) de onde o realce saiu
        self._t = 1.0                                       # progresso da animação (1 = parado)
        self._anim = None
        self.currentItemChanged.connect(self._current_changed)

    # ---------------------------------------------------------------- montagem
    def add_section(self, title: str) -> QListWidgetItem:
        it = QListWidgetItem(title.upper())
        it.setFlags(Qt.NoItemFlags)
        f = it.font()
        f.setBold(True)
        f.setPointSizeF(max((f.pointSizeF() if f.pointSizeF() > 0 else 10) * 0.78, 7))
        f.setLetterSpacing(QFont.PercentageSpacing, 108)
        it.setFont(f)
        it.setForeground(QBrush(QColor(T.muted)))
        it.setSizeHint(QSize(0, 32))
        it.setData(Qt.UserRole + 1, "section")
        self.addItem(it)
        return it

    def add_page(self, index: int, title: str, icon_name: str, keywords: str = "") -> QListWidgetItem:
        it = QListWidgetItem(icon(icon_name), title)
        it.setData(Qt.UserRole, index)
        it.setSizeHint(QSize(0, 36))
        self._keywords[index] = fold(f"{title} {keywords}")
        self.addItem(it)
        return it

    def item_for(self, index: int) -> Optional[QListWidgetItem]:
        for i in range(self.count()):
            it = self.item(i)
            if it.data(Qt.UserRole) == index:
                return it
        return None

    def pages(self) -> list[QListWidgetItem]:
        return [self.item(i) for i in range(self.count()) if self.item(i).data(Qt.UserRole) is not None]

    # ---------------------------------------------------------------- busca
    def filter(self, text: str) -> int:
        """Mostra só as páginas que combinam com o texto. Devolve quantas ficaram visíveis."""
        q = fold(text.strip())
        visible = 0
        section = None
        section_has = False
        for i in range(self.count()):
            it = self.item(i)
            if it.data(Qt.UserRole + 1) == "section":
                if section is not None:
                    section.setHidden(not section_has)
                section, section_has = it, False
                continue
            idx = it.data(Qt.UserRole)
            hit = not q or all(w in self._keywords.get(idx, "") for w in q.split())
            it.setHidden(not hit)
            section_has |= hit
            visible += hit
        if section is not None:
            section.setHidden(not section_has)
        # sem animação: o realce pula para a nova posição do item atual
        motion.stop(self._anim)
        self._t = 1.0
        self.viewport().update()
        return visible

    def first_visible(self) -> Optional[QListWidgetItem]:
        return next((it for it in self.pages() if not it.isHidden()), None)

    # ---------------------------------------------------------------- realce animado
    def _content_rect(self, it) -> Optional[QRectF]:
        if it is None or it.isHidden():
            return None
        r = QRectF(self.visualItemRect(it))
        if r.isEmpty():
            return None
        return r.translated(0, self.verticalOffset())

    def _current_changed(self, cur, prev):
        if cur is not None and cur.data(Qt.UserRole) is not None:
            self.page_selected.emit(cur.data(Qt.UserRole))
        old = self._content_rect(prev)
        if old is None or not self.isVisible():
            self._t = 1.0
            self.viewport().update()
            return
        # se uma animação estava no meio, parte de onde o realce está agora
        if self._t < 1.0 and self._from is not None:
            fy, fh = self._from
            tgt = self._content_rect(prev)
            if tgt is not None:
                old = QRectF(0, fy + (tgt.y() - fy) * self._t, 0, fh + (tgt.height() - fh) * self._t)
        self._from = (old.y(), old.height())
        motion.stop(self._anim)
        self._t = 0.0
        self._anim = motion.tween(self, 0.0, 1.0, motion.NORMAL, self._step, self._done)

    def _step(self, t):
        self._t = t
        self.viewport().update()

    def _done(self):
        self._anim = None
        self._t = 1.0
        self.viewport().update()

    def paintEvent(self, ev):
        tgt = self._content_rect(self.currentItem())
        if tgt is not None:
            y, h = tgt.y(), tgt.height()
            if self._t < 1.0 and self._from is not None:
                fy, fh = self._from
                y = fy + (y - fy) * self._t
                h = fh + (h - fh) * self._t
            y -= self.verticalOffset()
            r = QRectF(8, y + 1, self.viewport().width() - 16, h - 2)
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            fill = QColor(T.accent)
            fill.setAlphaF(0.24 if T.dark else 0.17)
            p.setBrush(fill)
            p.drawRoundedRect(r, 6, 6)
            # marcador na borda esquerda
            p.setBrush(QColor(T.accent))
            p.drawRoundedRect(QRectF(r.x() + 3, r.y() + h * 0.25, 3, h * 0.5 - 2), 1.5, 1.5)
            p.end()
        super().paintEvent(ev)
