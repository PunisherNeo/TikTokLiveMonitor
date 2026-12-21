"""Curtidas: total da live, ranking por pessoa e zerar a cada conexão."""
import fake_tiktok as fake
import pytest
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.event_processor import EventProcessor
from services.goals import GoalBoard
from services.likes import LikeBoard
from services.monitor import Monitor
from services.secret_store import SecretStore


def test_like_batches():
    batches = []
    p = EventProcessor("s", "live", lambda m: None, lambda g: None, on_like=batches.append)
    p.handle_like(fake.like("ana", "Ana", 15, total=1200, msg_id=1))
    p.handle_like(fake.like("ana", "Ana", 15, total=1200, msg_id=1))     # repetido
    p.handle_like(fake.like("bia", "Bia", 0))                             # sem número: vale 1
    assert [(b.username, b.count, b.room_total) for b in batches] == [("ana", 15, 1200), ("bia", 1, None)]
    board = LikeBoard()
    for b in batches + batches[:1]:
        board.add(b)
    assert [(p.username, p.likes) for p in board.ranking()] == [("ana", 30), ("bia", 1)] and board.counted() == 31
    board.reset()
    assert board.ranking() == []


def test_opponent_likes_are_ignored():
    p = EventProcessor("s", "live", lambda m: None, lambda g: None)
    p.handle_like(fake.like("ana", "Ana", 15))                            # sem destino: nada acontece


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


def connect(window, wait, name="live_exemplo"):
    window.user_input.setText(name)
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")


def disconnect(window, wait):
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")


def test_likes_page_and_reset_on_new_connection(window, server, wait, app):
    connect(window, wait)
    server.send(fake.like("ana", "Ana", 15, total=5000), fake.like("bia", "Bia", 40, total=5040),
                fake.like("ana", "Ana", 30, total=5070))
    assert wait(lambda: window.monitor.stats.likes == 5070)
    window.refresh()
    assert window.stat_likes.value.text() == "5.070"
    window.rankings_button.click()
    window.rankings_page.tab_buttons[window.likes_page].click()
    page = window.likes_page
    assert window.pages.currentWidget() is window.rankings_page and window.rankings_button.property("current")
    assert window.rankings_page.current() is page
    assert [[page.table.item(r, c).text() for c in range(4)] for r in range(2)] == [
        ["1", "Ana", "@ana", "45"], ["2", "Bia", "@bia", "40"]]
    assert "5.070 curtidas na live" in page.summary.text()
    server.send(fake.like("bia", "Bia", 10, total=5080))
    assert wait(lambda: (window.refresh(), page.table.item(0, 2).text())[1] == "@bia")
    page.search.setText("ana")
    assert page.table.rowCount() == 1
    page.search.clear()
    assert window.chat_panel.view.toPlainText().count("curt") == 0         # curtidas não poluem o chat

    disconnect(window, wait)
    assert page.table.rowCount() == 2                                     # desconectar não zera
    connect(window, wait)                                                 # nova conexão: ranking do zero
    window.refresh()
    assert page.table.rowCount() == 0 and window.stat_likes.value.text() == "0"
    server.send(fake.like("caio", "Caio", 3, total=10))
    assert wait(lambda: (window.refresh(), page.table.rowCount())[1] == 1)


def test_reconnection_keeps_ranking(window, server, wait, monkeypatch):
    from services import tiktok_client
    monkeypatch.setattr(tiktok_client, "RECONNECT_DELAYS", (0.2,))
    window.monitor.set_auto_reconnect(True)
    connect(window, wait)
    server.send(fake.like("ana", "Ana", 15, total=100))
    assert wait(lambda: window.likes.counted() == 15)
    server.drop()
    assert wait(lambda: server.sign_calls == 2 and window.monitor.state == "connected")
    server.send(fake.like("ana", "Ana", 5, total=120))
    assert wait(lambda: window.likes.counted() == 20)
