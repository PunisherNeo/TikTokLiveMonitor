"""Versão 1.10: selo de seguidor no chat, ranking de presenteadores, atividade e resumo da live."""
from pathlib import Path

import fake_tiktok as fake
import pytest
from PySide6.QtGui import QGuiApplication

from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.goals import GoalBoard
from services.interactions import FOLLOW_ID, SHARE_ID
from services.monitor import Monitor
from services.secret_store import SecretStore
from ui.widgets import BADGE, without_icons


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
    if w.summary_dialog is not None:
        w.summary_dialog.close()
    w.close()


def connect(window, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")


def disconnect(window, wait):
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")


def lines(view):
    return list(view._shown)


def test_follower_badge_and_filter(window, server, wait):
    connect(window, wait)
    server.send(fake.comment("ana", "Ana", "oi", follows=True),
                fake.comment("bia", "Bia", "olá", follows=False),
                fake.comment("caio", "Caio", "salve", follows=True, mutual=True, moderator=True),
                fake.comment("dani", "Dani", "sem selo"))                 # o TikTok não mandou a identidade
    assert wait(lambda: window.monitor.stats.messages == 4)
    window.refresh()
    view = window.chat_panel.view
    by_name = {line.username: line for line in lines(view) if line.kind == "chat"}
    assert by_name["ana"].follows is True and ("segue", BADGE) in by_name["ana"].parts
    assert by_name["bia"].follows is False and not any(role == BADGE for _, role in by_name["bia"].parts)
    assert ("mutuo", BADGE) in by_name["caio"].parts and ("moderador", BADGE) in by_name["caio"].parts
    assert by_name["dani"].follows is None
    assert "Segue você" in by_name["ana"].tooltip and "Não segue você" in by_name["bia"].tooltip
    assert "Vocês se seguem" in by_name["caio"].tooltip and "Moderador" in by_name["caio"].tooltip
    text = without_icons(view.toPlainText())
    assert "Ana (@ana): oi" in text and "Caio (@caio): salve" in text      # selos não sujam o texto copiado

    panel = window.chat_panel
    panel.set_follow_mode("no")
    assert [line.username for line in lines(view)] == ["bia"]
    assert "1 encontrada" in panel.found.text()
    panel.set_follow_mode("yes")
    assert [line.username for line in lines(view)] == ["ana", "caio"]
    panel.search.setText("salve")
    view.set_filter("salve")
    assert [line.username for line in lines(view)] == ["caio"]
    panel.search.clear()
    view.set_filter("")
    panel.set_follow_mode("all")
    assert len([line for line in lines(view) if line.kind == "chat"]) == 4
    server.send(fake.comment("eva", "Eva", "nova", follows=False))        # chega com o filtro desligado
    assert wait(lambda: (window.refresh(), "Eva (@eva): nova" in view.toPlainText())[1])

    window.rankings_button.click()
    window.rankings_page.tab_buttons[window.comments_page].click()
    table = window.comments_page.table
    follows = {table.item(r, 2).text(): table.item(r, 4).text() for r in range(table.rowCount())}
    assert follows == {"@ana": "Sim", "@bia": "Não", "@caio": "Sim", "@dani": "—", "@eva": "Não"}


def test_gift_ranking(window, server, wait):
    connect(window, wait)
    server.send(fake.gift("ana", "Ana", gift_type=2, price=100, name="Pena"),
                fake.gift("bia", "Bia", gift_type=2, price=500, name="Coroa"),
                fake.gift("ana", "Ana", gift_type=2, price=1, name="Rose"),
                fake.gift("ana", "Ana", gift_type=2, price=1, name="Rose"),
                fake.gift("caio", "Caio", gift_type=2, price=30, name="Pena"))
    assert wait(lambda: window.monitor.stats.gift_events == 5)
    window.rankings_button.click()
    page = window.gifts_page
    assert window.rankings_page.current() is page                       # Presentes é a primeira divisão
    rows = [[page.table.item(r, c).text() for c in range(4)] for r in range(page.table.rowCount())]
    assert rows == [["1", "Bia", "@bia", "500"], ["2", "Ana", "@ana", "102"], ["3", "Caio", "@caio", "30"]]
    assert page.table.horizontalHeaderItem(3).text() == "Moedas"
    assert "632 moedas" in page.summary.text()
    assert window.gifters.most_sent() in (("Pena", 2), ("Rose", 2))
    page.copy.click()
    assert QGuiApplication.clipboard().text().splitlines()[0] == "1. Bia (@bia): 500 moedas"
    disconnect(window, wait)
    connect(window, wait)
    window.refresh()
    assert page.table.rowCount() == 0                                    # nova conexão: do zero


def test_activity_follow_share_join(window, server, wait, monkeypatch):
    played = []
    monkeypatch.setattr(window.sound_player, "play", lambda path, volume: played.append(path.name))
    sounds = window.interactions.library_folder / "Meus áudios"
    sounds.mkdir(parents=True)
    (sounds / "seguiu.wav").write_bytes(b"RIFF")
    window.interactions.set_sound(FOLLOW_ID, "biblioteca/Meus áudios/seguiu.wav")
    connect(window, wait)
    server.send(fake.follow("ana", "Ana"), fake.share("bia", "Bia"), fake.join("caio", "Caio"),
                fake.join("dani", "Dani"), fake.follow("ana", "Ana"),            # seguiu de novo: conta 1 vez
                fake.viewers(37), fake.viewers(25))
    stats = window.monitor.stats
    assert wait(lambda: (stats.follows, stats.shares, stats.joins, stats.viewers) == (1, 1, 2, 25))
    assert stats.peak_viewers == 37
    assert played == ["seguiu.wav"]                                    # compartilhamento não tem som
    window.refresh()
    chat = window.chat_panel.view.toPlainText()
    assert "Ana (@ana) começou a seguir você" in chat and "Bia (@bia) compartilhou a live" in chat
    assert "entrou" not in chat                                         # entradas só na aba Atividade
    assert window.monitor.stats.messages == 0                           # não contam como comentários

    window.activity_button.click()
    page = window.activity_page
    assert window.pages.currentWidget() is page and window.activity_button.property("current")
    assert (page.follows.value.text(), page.shares.value.text(), page.joins.value.text(),
            page.viewers.value.text()) == ("1", "1", "2", "25")
    assert "Pico de 37" in page.summary.text()
    kinds = [line.kind for line in lines(page.view) if line.kind]
    assert kinds == ["follow", "share", "join", "join"]
    page.chips["join"].setChecked(False)
    assert [line.kind for line in lines(page.view)] == ["follow", "share"]
    page.chips["join"].setChecked(True)

    window.monitor.storage.flush()
    saved = next(window.history_root.glob("*/atividade.txt")).read_text("utf-8")
    assert "Caio (@caio) entrou na live" in saved and saved.count("começou a seguir") == 1

    window.config.social_in_chat = False
    server.send(fake.follow("eva", "Eva"))
    assert wait(lambda: stats.follows == 2)
    window.refresh()
    assert "Eva" not in window.chat_panel.view.toPlainText()

    window.rankings_button.click()                                      # quem seguiu aparece como "Sim"
    window.comments.add_count("ana", "Ana", 1, window.comments.since)
    window.rankings_page.show_tab(window.comments_page)
    assert window.comments_page.table.item(0, 4).text() == "Sim"


def test_share_sound_and_special_entries(window, server, wait, monkeypatch):
    played = []
    monkeypatch.setattr(window.sound_player, "play", lambda path, volume: played.append(path.name))
    folder = window.interactions.library_folder / "Meus áudios"
    folder.mkdir(parents=True)
    (folder / "share.wav").write_bytes(b"RIFF")
    window.interactions.set_sound(SHARE_ID, "biblioteca/Meus áudios/share.wav")
    window.interactions_button.click()
    page = window.interactions_page
    page.select(SHARE_ID)
    assert page.gift_name.text() == "Compartilhamento" and "compartilha" in page.gift_info.text()
    connect(window, wait)
    server.send(fake.share("bia", "Bia"))
    assert wait(lambda: played == ["share.wav"])
    window.interactions.save_catalog()                                  # especiais não vão para o arquivo
    saved = (window.interactions.folder / "presentes_catalogo.json").read_text("utf-8")
    assert "Compartilhamento" not in saved


def test_summary_after_live(window, server, wait, tmp_path):
    window.config.show_summary = True
    connect(window, wait)
    server.send(fake.gift("ana", "Ana", gift_type=2, price=300, name="Pena"),
                fake.gift("bia", "Bia", gift_type=2, price=50, name="Rose"),
                fake.comment("bia", "Bia", "oi"), fake.comment("bia", "Bia", "tudo bem?"),
                fake.comment("ana", "Ana", "eae"), fake.like("caio", "Caio", 20, total=500),
                fake.follow("dani", "Dani"), fake.viewers(12),
                fake.battle(4), fake.battle(5, scores=(900, 100)))
    assert wait(lambda: window.monitor.stats.gift_events == 2 and window.monitor.stats.follows == 1
                and len(window._session_battles) == 1 and window.monitor.stats.likes == 500)
    window.show_summary()                                               # durante a live: parcial
    assert window.summary_dialog.summary.live_now and "(parcial)" in window.summary_dialog.text()
    window.summary_dialog.close()

    disconnect(window, wait)
    assert wait(lambda: window.summary_dialog is not None and window.summary_dialog.isVisible())
    dialog = window.summary_dialog
    text = dialog.text()
    assert not dialog.summary.live_now
    assert "Resumo da live de @live_exemplo" in text and "350 diamantes" in text
    assert "3 comentários" in text and "500 curtidas" in text and "1 novo seguidor" in text
    assert "pico de 12 espectadores" in text and "Batalhas: 1 vitória, 0 derrotas, 0 empates" in text
    top = text[text.index("Top presenteadores:"):].splitlines()
    assert top[1:3] == ["1. Ana (@ana) — 300 moedas", "2. Bia (@bia) — 50 moedas"]
    assert "Top comentários:\n1. Bia (@bia) — 2 comentários\n2. Ana (@ana) — 1 comentário" in text
    assert "Top curtidas:\n1. Caio (@caio) — 20 curtidas" in text
    dialog.copy.click()
    assert QGuiApplication.clipboard().text() == text
    image = tmp_path / "resumo"
    assert dialog.save_image(image) and Path(f"{image}.png").stat().st_size > 1000
    assert dialog.default_image_name().startswith("resumo-live_exemplo-")
    saved = next(window.history_root.glob("*/resumos.txt")).read_text("utf-8")
    assert "Top presenteadores" in saved

    window.config.show_summary = False                                  # opção desligada: não abre sozinho
    dialog.close()
    assert wait(lambda: window.summary_dialog is None)
    connect(window, wait)
    disconnect(window, wait)
    wait(lambda: False, timeout=0.3)
    assert window.summary_dialog is None
    assert next(window.history_root.glob("*/resumos.txt")).read_text("utf-8").count("Resumo da live") == 2


def test_summary_without_live(window, monkeypatch):
    shown = []
    monkeypatch.setattr(window, "_info", lambda title, text: shown.append(text))
    window.summary_action.trigger()
    assert shown and "Conecte numa live" in shown[0]


def test_cancelled_connection_has_no_summary(window, server, wait):
    window.config.show_summary = True
    server.hang = True
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connecting")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")
    wait(lambda: False, timeout=0.3)
    assert window.summary_dialog is None


def test_nothing_recorded_means_no_summary_file(window, server, wait):
    from ui.record_dialog import RecordChoice
    window.config.history_choices["live_exemplo"] = {"chat": False, "gifts": False, "battles": False,
                                                     "activity": False, "ask": False}
    connect(window, wait)
    assert window._recording == RecordChoice(False, False, False, ask=False, activity=False)
    disconnect(window, wait)
    wait(lambda: False, timeout=0.3)
    assert not list(window.history_root.glob("*/resumos.txt"))
