"""Teste de fumaça da interface: abre a janela no modo offscreen, percorre as abas,
e garante que nenhum erro aconteceu."""
import sys

import pytest

pytest.importorskip("PySide6")


def test_main_window_runs():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from ui import theme
    from ui.window import MainWindow

    errors = []
    old_hook = sys.excepthook
    sys.excepthook = lambda *a: errors.append(a)
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    theme.apply_theme(app)
    w = MainWindow()
    w.resize(1240, 800)
    w.show()

    steps = []
    for i in range(w.tabs.count()):
        steps.append(lambda i=i: w.tabs.setCurrentIndex(i))

    def run(k=0):
        if k < len(steps):
            steps[k]()
            QTimer.singleShot(250, lambda: run(k + 1))
        else:
            app.quit()
    QTimer.singleShot(3000, run)
    app.exec()
    assert w.last, "o coletor não enviou dados"
    assert not hasattr(w, "theme_box"), "não deve haver seletor de tema"
    # barra lateral: 11 páginas + 2 títulos de seção; o título da página acompanha a seleção
    assert w.sidebar.count() == w.tabs.count() + 2
    w.tabs.setCurrentIndex(1)
    assert w.page_title.text() == "CPU" and w.sidebar.currentItem().text() == "CPU"
    assert "Vermeer" in w.cpu.proc.fields["Codinome"].text()
    w.shutdown()
    sys.excepthook = old_hook
    assert not errors, errors


def test_about_dialog(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from ui import theme
    from ui.about import AboutDialog

    monkeypatch.setenv("APPIMAGE", "/home/teste/HWScope-x86_64.AppImage")
    app = QApplication.instance() or QApplication([])
    theme.apply_theme(app)
    d = AboutDialog(None, admin_active=True)
    f = d.sysbox.fields
    assert f["Executando"].text() == "/home/teste/HWScope-x86_64.AppImage"
    assert f["Modo admin"].text() == "ativo"
    assert f["Kernel"].text() not in ("", "—")
    d.close()


def test_sidebar_search_and_navigation(monkeypatch, tmp_path):
    """Busca na barra lateral (sem acento), atalhos de página e a última página lembrada."""
    from PySide6.QtWidgets import QApplication
    from ui import theme
    from ui.window import MainWindow

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("HWSCOPE_NO_ANIM", "1")
    app = QApplication.instance() or QApplication([])
    theme.apply_theme(app)
    w = MainWindow()
    try:
        visible = lambda: [it.text() for it in w.sidebar.pages() if not it.isHidden()]  # noqa: E731
        w.search.setText("memoria")          # sem acento; também acha pelo assunto
        assert "Memória" in visible() and "CPU" not in visible()
        w.search.setText("ventoinha")
        assert visible() == ["Dispositivos"]
        w.search.setText("smart")
        assert visible() == ["Discos"]
        w._open_first_match()
        assert w.page_title.text() == "Discos"
        w.search.setText("nada disso")
        assert visible() == [] and not w.no_match.isHidden()
        w.search.clear()
        assert len(visible()) == w.tabs.count()

        w.tabs.setCurrentIndex(0)
        w.go_page(-1)
        assert w.tabs.currentIndex() == w.tabs.count() - 1
        w.go_page(1)
        assert w.tabs.currentIndex() == 0

        w.tabs.setCurrentIndex(3)
        w.interval.setCurrentIndex(2)
        w._save_settings()
    finally:
        w.shutdown()
    w2 = MainWindow()
    try:
        assert w2.tabs.currentIndex() == 3 and w2.interval.currentIndex() == 2
    finally:
        w2.shutdown()


def test_overview_filter_and_animated_widgets(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from ui import theme
    from ui.common import Sparkline, StatCard
    from ui.kit import UsageBar
    from ui.tab_overview import OverviewTab

    monkeypatch.setenv("HWSCOPE_NO_ANIM", "1")
    app = QApplication.instance() or QApplication([])
    theme.apply_theme(app)
    ov = OverviewTab()
    chips = [{"id": "k10", "kind": "cpu", "title": "k10temp", "name": "k10temp", "path": "/x",
              "sensors": [{"key": "t1", "label": "Tctl", "value": 50.0, "unit": "°C", "type": "temp",
                           "crit": None, "max": None}]},
             {"id": "nv", "kind": "disk", "title": "nvme", "name": "nvme", "path": "/y",
              "sensors": [{"key": "t2", "label": "Composite", "value": 40.0, "unit": "°C", "type": "temp",
                           "crit": None, "max": None}]}]
    ov.update_sensors(chips)
    assert ov.count.text() == "2 sensores"
    ov.filter.setText("nvme")
    assert ov.tree.topLevelItem(0).isHidden() and not ov.tree.topLevelItem(1).isHidden()
    ov.filter.clear()
    assert not ov.tree.topLevelItem(0).isHidden()

    card = StatCard("Teste", "cpu")
    card.set_value(54.4, "°C")
    assert card.big.text().startswith("54")
    card.set_value(None)
    assert card.big.text() == "—"
    bar = UsageBar()
    bar.setRange(0, 1000)
    bar.setValue(500)
    assert bar.shown_frac() == 0.5
    sp = Sparkline("cpu")
    for v in (1, 5, None, 3):
        sp.add(v)
    sp.resize(200, 60)
    sp.grab()   # desenha sem erro, com buraco (None) no meio
