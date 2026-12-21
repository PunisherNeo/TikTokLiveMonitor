"""Ranking de comentários: conta por pessoa, zera ao conectar e destaca o top 3."""
import fake_tiktok as fake
import pytest
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.goals import GoalBoard
from services.monitor import Monitor
from services.secret_store import SecretStore


@pytest.fixture
def window(app, tmp_path, server):
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.config.ask_history = False
    w.config.show_summary = False
    w.resize(1400, 850)
    w.show()
    yield w
    w.close()


def rows(page):
    return [[page.table.item(r, c).text() for c in range(4)] for r in range(page.table.rowCount())]


def test_comment_ranking(window, server, wait, app):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    chats = [("ana", "Ana")] * 5 + [("bia", "Bia")] * 3 + [("caio", "Caio")] * 4 + [("dani", "Dani")]
    server.send(*[fake.comment(u, n, f"oi {i}") for i, (u, n) in enumerate(chats)])
    server.send(fake.comment("rival_fan", "Fã", "do outro lado"), room=fake.ROOM2)
    assert wait(lambda: window.monitor.stats.messages == 13)
    window.rankings_button.click()
    window.rankings_page.tab_buttons[window.comments_page].click()
    page = window.comments_page
    assert window.pages.currentWidget() is window.rankings_page and window.rankings_page.current() is page
    assert rows(page) == [["1", "Ana", "@ana", "5"], ["2", "Caio", "@caio", "4"], ["3", "Bia", "@bia", "3"],
                          ["4", "Dani", "@dani", "1"]]
    assert page.table.horizontalHeaderItem(3).text() == "Comentários"
    assert all(not page.table.item(r, 0).icon().isNull() for r in range(3))
    assert page.table.item(3, 0).icon().isNull()
    assert "13 comentários" in page.summary.text()
    page.copy.click()
    from PySide6.QtGui import QGuiApplication
    assert QGuiApplication.clipboard().text().splitlines()[:2] == ["1. Ana (@ana): 5 comentários",
                                                                  "2. Caio (@caio): 4 comentários"]
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")
    assert page.table.rowCount() == 4                                    # desconectar não zera
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    window.refresh()
    assert page.table.rowCount() == 0                                    # nova conexão zera


def test_likes_page_still_says_likes(window):
    window.rankings_button.click()
    window.rankings_page.tab_buttons[window.likes_page].click()
    page = window.likes_page
    assert page.table.horizontalHeaderItem(3).text() == "Curtidas"
    assert "curtida" in page.note.text()
