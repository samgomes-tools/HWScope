"""Tema visual no estilo Breeze (KDE).

As cores, a cor de destaque, a fonte e o tema de ícones são lidos do próprio KDE
(~/.config/kdeglobals), então o HWScope acompanha o esquema claro ou escuro que o usuário
escolheu. Fora do KDE (ou sem esquema salvo) usa o Breeze padrão.

Para testar um esquema específico: HWSCOPE_THEME=light ou HWSCOPE_THEME=dark.
"""
from __future__ import annotations

import configparser
import os

from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QWidget


class Theme:
    """Paleta ativa. Os widgets leem T.<cor> na hora de desenhar."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def apply(self, other):
        self.__dict__.update(other.__dict__)


# Breeze do Plasma 6 (valores do esquema padrão do KDE)
BREEZE_LIGHT = dict(
    window="#eff0f1", window_alt="#e3e5e7", view="#ffffff", view_alt="#f7f7f7", button="#fcfcfc",
    header="#dee0e2", text="#232629", muted="#707d8a", sel="#3daee9", sel_text="#ffffff",
    accent="#3daee9", tooltip_bg="#f7f7f7", tooltip_fg="#232629",
    good="#27ae60", warn="#f67400", bad="#da4453", link="#2980b9")
BREEZE_DARK = dict(
    window="#202326", window_alt="#292c30", view="#141618", view_alt="#1d1f22", button="#292c30",
    header="#2e3236", text="#fcfcfc", muted="#a1a9b1", sel="#3daee9", sel_text="#fcfcfc",
    accent="#3daee9", tooltip_bg="#292c30", tooltip_fg="#fcfcfc",
    good="#27ae60", warn="#f67400", bad="#da4453", link="#1d99f3")

# cores dos gráficos (legíveis no claro e no escuro)
CHART = dict(cpu="#3daee9", gpu="#1abc9c", ram="#f39c1f", disk="#9b59b6", swap="#2980b9",
             write="#e6a700", temp="#da4453")


def _kdeglobals():
    paths = [os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kdeglobals")]
    paths += [os.path.join(d, "kdeglobals") for d in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":")]
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    for p in reversed(paths):  # o do usuário vence
        try:
            cp.read(p, encoding="utf-8")
        except (configparser.Error, OSError, UnicodeDecodeError):
            pass
    return cp


def _rgb(v):
    try:
        parts = [int(x) for x in v.split(",")[:3]]
        return QColor(*parts).name() if len(parts) == 3 else None
    except (ValueError, AttributeError):
        return None


def mix(a, b, t):
    """Cor entre a e b (t=0 → a, t=1 → b)."""
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t)).name()


def rgba(c, alpha):
    c = QColor(c)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def _is_dark(c):
    return QColor(c).lightnessF() < 0.5


def load_palette():
    """Monta as cores a partir do KDE. Devolve (cores, fonte, tema de ícones)."""
    cp = _kdeglobals()
    forced = (os.environ.get("HWSCOPE_THEME") or "").lower()

    def g(section, key):
        return _rgb(cp.get(section, key, fallback=None)) if cp.has_section(section) else None

    win_bg = g("Colors:Window", "BackgroundNormal")
    if forced in ("light", "dark"):
        base = dict(BREEZE_DARK if forced == "dark" else BREEZE_LIGHT)
        use_kde = False
    else:
        scheme = cp.get("General", "ColorScheme", fallback="") if cp.has_section("General") else ""
        dark = _is_dark(win_bg) if win_bg else ("dark" in scheme.lower())
        if not win_bg and not scheme and not os.environ.get("KDE_FULL_SESSION"):
            dark = True  # fora do KDE e sem pista nenhuma: Breeze Escuro
        base = dict(BREEZE_DARK if dark else BREEZE_LIGHT)
        use_kde = True
    if use_kde:
        for key, sec, k in (("window", "Colors:Window", "BackgroundNormal"),
                            ("window_alt", "Colors:Window", "BackgroundAlternate"),
                            ("view", "Colors:View", "BackgroundNormal"),
                            ("view_alt", "Colors:View", "BackgroundAlternate"),
                            ("button", "Colors:Button", "BackgroundNormal"),
                            ("header", "Colors:Header", "BackgroundNormal"),
                            ("text", "Colors:Window", "ForegroundNormal"),
                            ("muted", "Colors:Window", "ForegroundInactive"),
                            ("sel", "Colors:Selection", "BackgroundNormal"),
                            ("sel_text", "Colors:Selection", "ForegroundNormal"),
                            ("accent", "Colors:View", "DecorationFocus"),
                            ("tooltip_bg", "Colors:Tooltip", "BackgroundNormal"),
                            ("tooltip_fg", "Colors:Tooltip", "ForegroundNormal"),
                            ("good", "Colors:View", "ForegroundPositive"),
                            ("warn", "Colors:View", "ForegroundNeutral"),
                            ("bad", "Colors:View", "ForegroundNegative"),
                            ("link", "Colors:View", "ForegroundLink")):
            v = g(sec, k)
            if v:
                base[key] = v
        acc = g("General", "AccentColor")
        if acc:
            base["accent"] = base["sel"] = acc
        if not g("Colors:Header", "BackgroundNormal") and win_bg:
            base["header"] = mix(base["window"], base["text"], 0.06)
    font = cp.get("General", "font", fallback="") if cp.has_section("General") else ""
    icons = cp.get("Icons", "Theme", fallback="") if cp.has_section("Icons") else ""
    return base, font, icons


def _build_theme():
    c, font, icons = load_palette()
    dark = _is_dark(c["window"])
    border = mix(c["window"], c["text"], 0.20 if dark else 0.22)
    return Theme(
        name="Breeze", dark=dark, font_spec=font, icon_theme=icons or ("breeze-dark" if dark else "breeze"),
        # nomes novos
        window=c["window"], window_alt=c["window_alt"], view=c["view"], view_alt=c["view_alt"],
        button=c["button"], header=c["header"], sel=c["sel"], sel_text=c["sel_text"],
        tooltip_bg=c["tooltip_bg"], tooltip_fg=c["tooltip_fg"], good=c["good"], warn=c["warn"],
        bad=c["bad"], link=c["link"], border_soft=mix(c["window"], c["text"], 0.12),
        # nomes usados pelas abas
        bg=c["window"], panel=c["view"], panel2=c["window_alt"], alt=c["view_alt"], border=border,
        toolbar=c["header"], text=c["text"], muted=c["muted"], accent=c["accent"],
        highlight=c["sel"], radius="4px",
        **CHART)


T = _build_theme()


def reload_theme():
    """Relê o esquema do KDE (usado nos testes e nas capturas)."""
    T.apply(_build_theme())


_THEMED = []   # (weakref do widget, função que reaplica as cores)


def themed(widget, fn):
    """Registra um widget cujas cores dependem do tema e aplica agora."""
    import weakref
    fn(widget)
    _THEMED.append((weakref.ref(widget), fn))
    return widget


def retheme_widgets():
    alive = []
    for ref, fn in _THEMED:
        w = ref()
        if w is None:
            continue
        try:
            fn(w)
            alive.append((ref, fn))
        except RuntimeError:  # widget C++ já destruído
            pass
    _THEMED[:] = alive


def tcolor(c):
    """Aceita uma chave do tema ("cpu") ou uma cor ("#ff0000")."""
    if isinstance(c, QColor):
        return c
    if isinstance(c, str) and not c.startswith("#") and hasattr(T, c):
        return QColor(getattr(T, c))
    return QColor(c)


def app_font():
    """Fonte do KDE (General/font em kdeglobals) ou Noto Sans 10."""
    f = QFont()
    ok = bool(T.font_spec) and f.fromString(T.font_spec) and bool(f.family())
    if not ok:
        f = QFont("Noto Sans", 10)
    if f.pointSizeF() <= 0:
        f.setPointSizeF(10)
    return f


def icon(name, fallback=None):
    """Ícone do tema do KDE; o conjunto Breeze embutido cobre o que faltar."""
    ic = QIcon.fromTheme(name)
    if ic.isNull() and fallback:
        ic = QIcon.fromTheme(fallback)
    return ic


def setup_icons():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bundled = os.path.join(here, "data", "icons")
    paths = list(QIcon.themeSearchPaths())
    for p in (os.path.expanduser("~/.local/share/icons"), "/usr/share/icons", bundled):
        if os.path.isdir(p) and p not in paths:
            paths.append(p)
    QIcon.setThemeSearchPaths(paths)
    own = "hwscope-breeze-dark" if T.dark else "hwscope-breeze"
    want = T.icon_theme
    if not any(os.path.isfile(os.path.join(p, want, "index.theme")) for p in paths):
        want = own
    QIcon.setThemeName(want)
    QIcon.setFallbackThemeName(own)


MONO = '"JetBrains Mono", "Hack", "DejaVu Sans Mono", monospace'


def build_style():
    from ui.kit import arrow_png
    ARROW = arrow_png(T.text)
    hover = rgba(T.accent, 0.16)
    pressed = rgba(T.accent, 0.30)
    field = T.view
    track = mix(T.window, T.text, 0.18)
    off = mix(T.text, T.window, 0.55)
    return f"""
QMainWindow, QDialog {{ background: {T.window}; }}
QWidget {{ color: {T.text}; }}
QWidget#page, QWidget#dlgBody, QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget, QTabWidget > QWidget {{ background: {T.window}; }}
QLabel {{ background: transparent; }}

/* cabeçalhos (barra lateral e página) */
QWidget#SideHead, QWidget#PageHead {{ background: {T.header}; border-bottom: 1px solid {T.border_soft}; }}
QLabel#appName {{ font-weight: 600; }}
QLabel#pageTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#pageSub, QLabel#appVer {{ color: {T.muted}; }}
QFrame#vline, QFrame#vsep {{ background: {T.border_soft}; border: none; }}

/* barra lateral */
QWidget#Side {{ background: {T.view}; }}
QListWidget#Sidebar {{ background: {T.view}; border: none; outline: 0; padding: 6px 0; }}
QListWidget#Sidebar::item {{ border-radius: 4px; padding: 5px 8px; margin: 1px 6px; color: {T.text}; }}
QListWidget#Sidebar::item:hover {{ background: {hover}; }}
QListWidget#Sidebar::item:selected {{ background: {T.sel}; color: {T.sel_text}; }}

/* mensagem embutida (estilo KMessageWidget) */
QFrame#Banner {{ background: {rgba(T.warn, 0.14)}; border: 1px solid {rgba(T.warn, 0.55)}; border-radius: 4px; }}
QFrame#Cause {{ background: {rgba(T.accent, 0.10)}; border: 1px solid {rgba(T.accent, 0.50)}; border-radius: 4px; }}
QFrame#Cause[level="warn"] {{ background: {rgba(T.warn, 0.12)}; border-color: {rgba(T.warn, 0.55)}; }}
QFrame#Cause[level="bad"] {{ background: {rgba(T.bad, 0.12)}; border-color: {rgba(T.bad, 0.55)}; }}
QFrame#Cause QLabel, QFrame#Cause QWidget {{ background: transparent; }}
QLabel#causeTitle {{ font-weight: 600; }}
QLabel#causeEvidence {{ color: {T.muted}; font-family: {MONO}; font-size: 8.5pt; }}
QToolButton#bannerClose {{ color: {T.muted}; min-height: 24px; min-width: 24px; padding: 0; }}

/* botões */
QPushButton {{ background: {T.button}; color: {T.text}; border: 1px solid {T.border}; border-radius: 4px; padding: 0 12px; min-height: 26px; }}
QPushButton:hover {{ border-color: {T.accent}; background: {mix(T.button, T.accent, 0.10)}; }}
QPushButton:pressed {{ background: {pressed}; }}
QPushButton:focus {{ border-color: {T.accent}; }}
QPushButton:disabled {{ color: {off}; border-color: {T.border_soft}; background: {T.window}; }}
QPushButton[kind="green"], QPushButton[kind="blue"] {{ background: {mix(T.button, T.accent, 0.22)}; border-color: {T.accent}; }}
QPushButton[kind="green"]:hover, QPushButton[kind="blue"]:hover {{ background: {mix(T.button, T.accent, 0.34)}; }}
QPushButton[kind="green"]:disabled, QPushButton[kind="blue"]:disabled {{ background: {T.window}; border-color: {T.border_soft}; }}
QPushButton[kind="danger"] {{ background: {mix(T.button, T.bad, 0.16)}; border-color: {T.bad}; }}
QPushButton[kind="danger"]:hover {{ background: {mix(T.button, T.bad, 0.28)}; }}
QPushButton[kind="danger"]:disabled {{ background: {T.window}; border-color: {T.border_soft}; }}
QPushButton[kind="tool"], QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 0 8px; min-height: 28px; }}
QPushButton[kind="tool"]:hover, QToolButton:hover {{ background: {hover}; border-color: {rgba(T.accent, 0.6)}; }}
QPushButton[kind="tool"]:pressed, QToolButton:pressed {{ background: {pressed}; }}
QPushButton[kind="tool"]:disabled {{ background: transparent; border-color: transparent; }}
QPushButton[kind="tool"][state="on"], QPushButton[kind="tool"][state="on"]:disabled {{ color: {T.good}; }}
QPushButton[kind="tool"][state="warn"] {{ color: {T.warn}; }}
QPushButton[kind="tool"][state="bad"] {{ color: {T.bad}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QPushButton[kind="status"] {{ background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 0 8px; min-height: 26px; text-align: left; color: {T.muted}; }}
QPushButton[kind="status"]:hover {{ background: {hover}; border-color: transparent; }}
QPushButton[kind="status"][state="warn"] {{ color: {T.warn}; }}
QPushButton[kind="status"][state="bad"] {{ color: {T.bad}; }}

/* abas internas */
QTabWidget::pane {{ border: none; border-top: 1px solid {T.border_soft}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {T.text}; padding: 7px 14px; border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ border-bottom: 2px solid {T.accent}; }}
QTabBar::tab:hover:!selected {{ background: {hover}; border-radius: 4px; }}

/* cartões e grupos */
QFrame#card {{ background: {T.view}; border: 1px solid {T.border_soft}; border-radius: 6px; }}
QLabel#cardTitle {{ color: {T.muted}; font-weight: 600; }}
QLabel#cardName {{ font-weight: 600; }}
QLabel#cardSide {{ color: {T.muted}; }}
QLabel#badge {{ background: {T.window_alt}; color: {T.muted}; border-radius: 4px; padding: 1px 7px; }}
QLabel#big {{ font-size: 24pt; font-weight: 300; }}
QLabel#muted {{ color: {T.muted}; }}
QLabel#section {{ font-weight: 600; }}
QLabel#hero {{ font-size: 15pt; font-weight: 400; padding: 2px 0 4px 2px; }}
QGroupBox {{ background: {T.view}; border: 1px solid {T.border_soft}; border-radius: 6px; margin-top: 22px; padding-top: 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 4px; top: 2px; padding: 0 2px; font-weight: 600; }}
QGroupBox QWidget {{ background: transparent; }}
QLabel#fieldLabel {{ color: {T.muted}; }}
QLabel#field {{ background: {T.window}; border: 1px solid {T.border_soft}; border-radius: 4px; padding: 3px 7px; }}
QLabel#fieldSmall {{ background: {T.window}; border: 1px solid {T.border_soft}; border-radius: 4px; padding: 2px 7px; }}
QLabel#barText {{ color: {T.muted}; }}

/* console / log */
QPlainTextEdit {{ background: {T.view}; color: {T.text}; border: 1px solid {T.border}; border-radius: 4px; font-family: {MONO}; font-size: 9pt; }}

/* listas e tabelas */
QTreeWidget, QTableWidget, QListWidget {{ background: {T.view}; alternate-background-color: {T.view_alt}; border: 1px solid {T.border_soft};
    border-radius: 4px; gridline-color: {T.border_soft}; selection-background-color: {T.sel}; selection-color: {T.sel_text}; outline: 0; }}
QTableWidget QWidget {{ background: transparent; }}
QHeaderView {{ background: {T.view}; }}
QHeaderView::section {{ background: {T.view}; color: {T.text}; border: none; border-bottom: 1px solid {T.border_soft};
    border-right: 1px solid {T.border_soft}; padding: 4px 8px; }}
QHeaderView::section:last {{ border-right: none; }}
QTableCornerButton::section {{ background: {T.view}; border: none; }}
QTreeWidget::item, QTableWidget::item, QListWidget::item {{ padding: 2px; }}
QTreeWidget::item:hover, QTableWidget::item:hover, QListWidget::item:hover {{ background: {hover}; }}
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected {{ background: {T.sel}; color: {T.sel_text}; }}
QListWidget#diskList::item {{ padding: 8px; border-radius: 4px; margin: 1px 4px; }}

/* campos */
QComboBox {{ background: {T.button}; color: {T.text}; border: 1px solid {T.border}; border-radius: 4px; padding: 0 8px; min-height: 26px; }}
QComboBox:hover, QComboBox:focus {{ border-color: {T.accent}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({ARROW}); width: 9px; height: 5px; }}
QComboBox QAbstractItemView {{ background: {T.view}; color: {T.text}; border: 1px solid {T.border}; outline: 0;
    selection-background-color: {T.sel}; selection-color: {T.sel_text}; }}
QLineEdit, QSpinBox, QDoubleSpinBox {{ background: {field}; color: {T.text}; border: 1px solid {T.border}; border-radius: 4px; padding: 3px 7px; min-height: 20px; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {T.accent}; }}
QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px; background: {field}; border: 1px solid {T.border}; }}
QCheckBox::indicator {{ border-radius: 3px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {T.accent}; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {T.accent}; border-color: {T.accent}; }}

/* rolagem, menus, dicas, barra de status */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {track}; border-radius: 3px; min-height: 30px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {track}; border-radius: 3px; min-width: 30px; margin: 2px; }}
QScrollBar::handle:hover {{ background: {T.accent}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {T.view}; color: {T.text}; border: 1px solid {T.border}; border-radius: 4px; padding: 4px; }}
QMenu::item {{ padding: 5px 24px 5px 10px; background: transparent; border-radius: 3px; }}
QMenu::item:selected {{ background: {hover}; }}
QMenu::separator {{ height: 1px; background: {T.border_soft}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 6px; }}
QToolTip {{ background: {T.tooltip_bg}; color: {T.tooltip_fg}; border: 1px solid {T.border}; padding: 4px 6px; }}
QStatusBar {{ background: {T.window}; color: {T.muted}; border-top: 1px solid {T.border_soft}; }}
QStatusBar QLabel {{ color: {T.muted}; }}
QStatusBar::item {{ border: none; }}

/* diálogos */
QLabel#dlgTitle {{ font-size: 12pt; font-weight: 600; }}
QLabel#dlgSub {{ color: {T.muted}; }}
QLabel#msgText {{ color: {T.text}; }}
QLabel#dangerText {{ color: {T.bad}; }}
QLabel#aboutCredit {{ color: {T.muted}; }}
QWidget#dlgFoot {{ background: {T.window}; border-top: 1px solid {T.border_soft}; }}
"""


def apply_theme(app):
    from core import health
    health.COLORS.update({health.GOOD: T.good, health.CAUTION: T.warn, health.BAD: T.bad,
                          health.UNKNOWN: T.muted})
    app.setFont(app_font())
    setup_icons()
    pal = QPalette()
    for role, col in ((QPalette.Window, T.window), (QPalette.Base, T.view), (QPalette.AlternateBase, T.view_alt),
                      (QPalette.Text, T.text), (QPalette.WindowText, T.text), (QPalette.Button, T.button),
                      (QPalette.ButtonText, T.text), (QPalette.Highlight, T.sel),
                      (QPalette.HighlightedText, T.sel_text), (QPalette.ToolTipBase, T.tooltip_bg),
                      (QPalette.ToolTipText, T.tooltip_fg), (QPalette.PlaceholderText, T.muted),
                      (QPalette.Link, T.link), (QPalette.Mid, T.border), (QPalette.Midlight, T.border_soft)):
        pal.setColor(role, QColor(col))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(T.muted))
    app.setPalette(pal)
    app.setStyleSheet(build_style())
    retheme_widgets()
    for w in app.allWidgets():
        QWidget.update(w)
