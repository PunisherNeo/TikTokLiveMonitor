"""Rolagem, redimensionamento, temas e desempenho da interface."""
import time
from datetime import datetime, timezone

import fake_tiktok as fake
import pytest
from models.events import ChatMessage, GiftReceived
from PySide6.QtGui import QGuiApplication, QTextCursor
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.monitor import Monitor
from services.friendly_errors import KEY_HINT
from services.secret_store import SecretStore
from ui.main_window import MainWindow
from ui.widgets import HistoryView


def message(n):
    return ChatMessage(datetime.now(timezone.utc), "s", "live", f"Pessoa {n}", f"p{n}", f"mensagem {n}")


@pytest.fixture
def window(app, tmp_path):
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"))
    w.config.ask_history = False        # a pergunta ao conectar tem testes próprios
    w.config.show_summary = False       # o resumo ao desconectar tem testes próprios
    w.resize(1300, 800)
    w.show()
    app.processEvents()
    yield w
    w.close()


def feed(w, app, start, count):
    for n in range(start, start + count):
        w.monitor._handle_chat(message(n))
    w.refresh()
    app.processEvents()


def test_follows_end_only_when_at_end(window, app):
    view = window.chat_panel.view
    feed(window, app, 0, 200)
    assert view.at_bottom()
    view.verticalScrollBar().setValue(20)
    feed(window, app, 200, 50)
    assert view.verticalScrollBar().value() == 20
    assert window.chat_panel.jump.isVisible() and window.chat_panel.jump.text() == "50 novas"
    window.chat_panel.jump.click()
    assert view.at_bottom() and not window.chat_panel.jump.isVisible()


def test_auto_scroll_can_be_disabled(window, app):
    window.chat_panel.view.auto_scroll = False
    feed(window, app, 0, 200)
    assert window.chat_panel.view.verticalScrollBar().value() == 0


def test_selection_survives_new_messages(window, app):
    view = window.chat_panel.view
    feed(window, app, 0, 5)
    cursor = view.textCursor()
    cursor.movePosition(QTextCursor.Start)
    cursor.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
    view.setTextCursor(cursor)
    before = cursor.selectedText()
    feed(window, app, 5, 5)
    assert view.textCursor().selectedText() == before
    view.copy()
    assert "mensagem 4" in QGuiApplication.clipboard().text()


def test_gift_tooltip_and_counters(window, app):
    window.monitor._handle_gift(GiftReceived(datetime.now(), "s", "l", "Ana", "ana", 5655, "Rose", 1500, 1))
    window.refresh()
    assert window.stat_diamonds.value.text() == "1.500"
    assert str(window.monitor.stats.gift_events) == "1" and window.stat_units.value.text() == "1.500"
    assert "(@ana): enviou Rose × 1.500 — 1.500 moedas" in window.gift_panel.view.toPlainText()
    assert "5655" in window.gift_panel.view._shown[0].tooltip


def test_splitter_persistence_and_log_collapse(window, app, tmp_path):
    window.panels.setSizes([900, 350])
    window._remember_layout()
    expanded = window.panels.height()
    window.log_toggle.click()
    app.processEvents()
    assert not window.log_view.isVisible() and window.panels.height() > expanded
    window.log_toggle.click()
    app.processEvents()
    assert window.log_view.isVisible() and abs(window.panels.height() - expanded) <= 2
    window._save_config()
    saved = ConfigStore(tmp_path / "config.json").config.splitter_panels
    assert saved[0] > saved[1] * 2


def test_theme_switch_keeps_text(window, app):
    feed(window, app, 0, 30)
    before = window.chat_panel.view.toPlainText()
    window.theme_button.click()
    assert window.config.theme == "light" and window.chat_panel.view.toPlainText() == before


def test_line_breaks_do_not_break_format(window, app):
    window.monitor._handle_chat(ChatMessage(datetime.now(), "s", "l", "A\u202eB", "a", "x\ny\u2028z"))
    window.refresh()
    assert window.chat_panel.view.blockCount() == 1


def test_limit_and_speed(window, app):
    slowest, n = 0.0, 0
    for _ in range(120):                    # 120 atualizações de 100 ms com 1.000 msg/s
        for _ in range(100):
            window.monitor._handle_chat(message(n))
            n += 1
        began = time.perf_counter()
        window.refresh()
        app.processEvents()
        slowest = max(slowest, time.perf_counter() - began)
    view = window.chat_panel.view
    assert view.blockCount() == view.line_count <= HistoryView.MAX_LINES + HistoryView.TRIM_STEP
    assert view.toPlainText().endswith(f"mensagem {n - 1}")
    assert window.stat_messages.value.text() == "12.000"
    print(f"atualização mais lenta: {slowest * 1000:.0f} ms")
    assert slowest < 0.25


def test_ui_stays_responsive_in_busy_live(window, app, server, wait):
    window.user_input.setText("@live_exemplo")
    window.connect_button.click()
    assert wait(lambda: server.connections == 1 and window.monitor.state == "connected")
    assert window.connect_button.text() == "Desconectar" and window.user_input.isReadOnly()
    for block in range(20):
        server.send(*[fake.comment(f"u{i}", f"U{i}", f"{block}-{i}") for i in range(100)])
    gaps, last = [], time.perf_counter()
    while window.monitor.stats.messages < 2000 and len(gaps) < 20000:
        app.processEvents()
        time.sleep(0.001)
        gaps.append(time.perf_counter() - last)
        last = time.perf_counter()
    assert window.monitor.stats.messages == 2000
    print(f"maior pausa da interface: {max(gaps) * 1000:.0f} ms")
    assert max(gaps) < 1.0     # 2.000 mensagens de uma só vez, com folga para PCs lentos
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")
    assert window.connect_button.text() == "Conectar"


def test_open_folder(window, monkeypatch):
    opened = []
    monkeypatch.setattr("ui.main_window.QDesktopServices.openUrl", lambda url: opened.append(url) or True)
    window.folder_button.click()
    assert window.history_root.is_dir() and opened[0].toLocalFile().endswith("historico_live")


def test_last_username_restored(window, tmp_path):
    window.user_input.setText("")
    window.user_input.textEdited.emit("@fulano")
    window._save_config()
    assert ConfigStore(tmp_path / "config.json").config.last_live_username == "@fulano"


def say(w, username, nickname, text):
    w.monitor._handle_chat(ChatMessage(datetime.now(timezone.utc), "s", "live_x", nickname, username, text))


def test_settings_menu_stays_open(window, app):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    menu = window.settings_button.menu()
    menu.popup(window.mapToGlobal(QPoint(300, 100)))
    app.processEvents()
    for _ in range(2):
        for action in [a for a in menu.actions() if a.isCheckable()]:
            before = action.isChecked()
            QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(action).center())
            assert action.isChecked() != before and menu.isVisible()
    menu.setActiveAction(window.reconnect_action)
    QTest.keyClick(menu, Qt.Key_Space)
    assert window.config.auto_reconnect and menu.isVisible()
    QTest.keyClick(menu, Qt.Key_Escape)
    assert not menu.isVisible()


def test_search_by_name_or_message(window, app, wait):
    view, search = window.chat_panel.view, window.chat_panel.search
    window._session_started("live_x")
    say(window, "joao1", "João", "boa noite")
    say(window, "bia", "Bia", "o JOAO chegou?")
    say(window, "caio", "Caio", "oi 😀 pessoal")
    window.refresh()
    search.setText("joão")
    assert wait(lambda: view.blockCount() == 2)
    assert window.chat_panel.found.text() == "2 encontradas"
    say(window, "ze", "Zé", "nada a ver")
    say(window, "joao1", "João", "voltei")
    window.refresh()
    assert view.blockCount() == 3 and "nada a ver" not in view.toPlainText()
    search.setText("joao voltei")
    assert wait(lambda: view.blockCount() == 1)
    search.setText("pessoal")                 # emoji antes do trecho não desloca o texto
    assert wait(lambda: view.toPlainText().endswith("Caio (@caio): oi 😀 pessoal"))
    search.setText("xyz")
    assert wait(lambda: view.toPlainText() == "")
    search.clear()
    assert wait(lambda: view.blockCount() == 6) and window.chat_panel.found.text() == ""


def test_search_reaches_beyond_screen_and_is_fast(window, app):
    say(window, "perdida", "Perdida", "achei")
    for n in range(HistoryView.MEMORY_LINES - 1):
        window.monitor._handle_chat(message(n))
        if n % 1000 == 0:
            window.refresh()
    window.refresh()
    view = window.chat_panel.view
    began = time.perf_counter()
    view.set_filter("perdida")
    first = time.perf_counter() - began
    assert view.blockCount() == 1
    began = time.perf_counter()
    view.set_filter("mensagem")
    second = time.perf_counter() - began
    began = time.perf_counter()
    view.set_filter("")
    print(f"busca: {first * 1000:.0f} ms, muitas: {second * 1000:.0f} ms, limpar: "
          f"{(time.perf_counter() - began) * 1000:.0f} ms")
    assert max(first, second) < 1.0


def test_blacklist_flow(window, app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMenu
    say(window, "chato", "Chato & Cia", "ofensa")
    window.refresh()
    line = window.chat_panel.view._shown[0]

    def labels():
        menu = QMenu()
        window._person_actions(menu, line)
        return menu, [a.text() for a in menu.actions()]
    menu, texts = labels()
    assert texts[0] == "Chato && Cia (@chato)"
    next(a for a in menu.actions() if a.text() == "Adicionar à blacklist").trigger()
    assert window.blacklist_button.text() == "1"
    assert "Ver na blacklist (pendente)" in labels()[1]

    window.blacklist_button.click()
    page = window.blacklist_page
    assert window.pages.currentWidget() is page and not page.remove.isEnabled()
    row = [page.table.item(0, c).text() for c in range(6)]
    assert row[:5] == ["Pendente", "Chato & Cia", "@chato", "ofensa", "@live_x"]
    page.select("chato")
    page.status_buttons["banido"].click()
    assert page.table.item(0, 0).text() == "Banido" and page.selected() == ["chato"]
    assert window.blacklist_button.text() == ""
    saved = Blacklist(tmp_path / "blacklist.json").get("CHATO")
    assert saved.status == "banido" and saved.status_changed_at
    opened = []
    monkeypatch.setattr("ui.blacklist_page.QDesktopServices.openUrl", lambda url: opened.append(url.toString()))
    page.profile.click()
    assert opened == ["https://www.tiktok.com/@chato"]
    page.back.click()
    assert window.pages.currentWidget() is window.body


def test_click_on_name_opens_actions(window, app, wait):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    say(window, "ana", "Ana", "oi")
    window.refresh()
    app.processEvents()
    view, calls = window.chat_panel.view, []

    def close_popup():
        popup = app.activePopupWidget()
        if popup:
            calls.append([a.text() for a in popup.actions()])
            popup.close()

    def click(offset):
        cursor = QTextCursor(view.document())
        cursor.setPosition(view.toPlainText().index(offset) + 1)
        QTimer.singleShot(150, close_popup)
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=view.cursorRect(cursor).center())
        wait(lambda: False, 0.3)
    click("oi")
    assert calls == []
    click("Ana")
    assert len(calls) == 1 and "Adicionar à blacklist" in calls[0]


def test_blacklist_file_corruption_is_preserved(tmp_path):
    path = tmp_path / "blacklist.json"
    path.write_text("{quebrado")
    blacklist = Blacklist(path)
    assert blacklist.warning and len(list(tmp_path.glob("*.bak"))) == 1
    blacklist.add("a", "A", "m", "l")
    assert not blacklist.add("A", "A", "m", "l")
    assert len(Blacklist(path).entries()) == 1


def test_settings_menu_is_short(window, tmp_path):
    def shown():
        return [a.text() for a in window.settings_button.menu().actions() if a.isVisible() and a.text()]
    assert shown()[:4] == ["Reconectar automaticamente", "Perguntar o que gravar ao conectar",
                           "Mostrar novos seguidores e compartilhamentos no chat",
                           "Continuar a mesma live depois de uma queda"]
    assert not any(word in text for text in shown() for word in ("Rolagem", "Overlay", "Chave", "adversário"))
    window.monitor.log.emit("error", f"Informe uma {KEY_HINT}.")       # só quando a conexão pede
    assert "Chave da Euler Stream…" in shown()


def test_hidden_options_are_always_on(tmp_path):
    path = tmp_path / "antigo.json"
    path.write_text('{"auto_scroll_chat": false, "check_updates": false, "show_summary": false, '
                    '"battle_disconnect": false, "auto_reconnect": false}', encoding="utf-8")
    config = ConfigStore(path).config
    assert config.auto_scroll_chat and config.check_updates and config.show_summary and config.battle_disconnect
    assert not config.auto_reconnect
