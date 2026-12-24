"""Batalhas, modo batalha com a live do adversário e metas de moedas."""
import json
from datetime import datetime, timedelta, timezone

import fake_tiktok as fake
import pytest
from models.events import BattleRecord, GiftReceived
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.event_processor import EventProcessor
from services.goals import GoalBoard, last_turn, parse_time
from services.monitor import Monitor
from services.secret_store import SecretStore
from ui.battle import load_battles
from ui.main_window import MainWindow

TZ = timezone(timedelta(hours=-3))


# ------------------------------------------------------------ batalhas
@pytest.fixture
def battles():
    out = []
    p = EventProcessor("s", "live_exemplo", lambda m: None, lambda g: None, on_battle=out.append)
    p.room_id = str(fake.ROOM)
    return p, out


def test_battle_start_score_end(battles):
    p, out = battles
    p.handle_battle(fake.battle(4))
    p.handle_armies(fake.armies(150, 90))
    p.handle_armies(fake.armies(150, 90))          # placar repetido não gera nada
    p.handle_battle(fake.battle(5, scores=(300, 200)))
    p.handle_battle(fake.battle(5, scores=(300, 200)))
    assert [(u.phase, u.my_score, u.opponent_score) for u in out] == [
        ("start", None, None), ("score", 150, 90), ("end", 300, 200)]
    rival = out[0].opponent
    assert (rival.nickname, rival.username, rival.room_id) == ("Rival", "outra_live", str(fake.ROOM2))
    assert out[-1].result == "vitoria"


def test_battle_cancelled_before_start_and_session_end(battles):
    p, out = battles
    p.handle_battle(fake.battle(3))
    assert out == []
    p.handle_battle(fake.battle(4, battle_id=1))
    p.handle_armies(fake.armies(10, 50, battle_id=1))
    p.flush_all()
    assert [u.phase for u in out] == ["start", "score", "end"] and out[-1].result == "derrota"


def test_new_battle_closes_previous(battles):
    p, out = battles
    p.handle_battle(fake.battle(4, battle_id=1))
    p.handle_battle(fake.battle(4, battle_id=2, rival=("Outro", "outro", 55)))
    assert [(u.phase, u.battle_id) for u in out] == [("start", "1"), ("end", "1"), ("start", "2")]
    assert out[-1].opponent.username == "outro"


def test_battle_record_text():
    record = BattleRecord(datetime(2026, 12, 17, 20, 0, tzinfo=TZ), None, "s", "eu", "9", "Rival", "rival",
                          22, "1", 1200, 800, "vitoria")
    assert record.display_text() == "[17/12/2026 20:00:00] Batalha contra Rival (@rival): vitória, 1.200 × 800"
    assert BattleRecord.from_record(json.loads(json.dumps(record.to_record()))) == record


# --------------------------------------------------------------- metas
def gift(user, total, when=None):
    return GiftReceived(when or datetime.now(TZ), "s", "live", user.title(), user, 1, "Rose", total, 1)


def test_goal_board(tmp_path):
    board = GoalBoard(tmp_path / "metas.json")
    assert [(t.coins, t.repeat) for t in board.tiers] == [(300, True), (1000, False)]
    assert board.add_gift(gift("ana", 299)) == []
    assert [(r.tier.coins, r.times, r.new) for r in board.add_gift(gift("ana", 1))] == [(300, 1, 1)]
    assert [(r.tier.coins, r.times, r.new) for r in board.add_gift(gift("ana", 600))] == [(300, 3, 2)]
    assert [(r.tier.coins, r.times) for r in board.add_gift(gift("bia", 1000))] == [(300, 3), (1000, 1)]
    assert board.add_gift(gift("bia", 5000))[0].times == 20 and len(board.add_gift(gift("bia", 1))) == 0
    assert board.add_gift(GiftReceived(datetime.now(TZ), "s", "l", "Zé", "ze", 1, "X", 3, None)) == []
    assert [p.username for p in board.supporters()] == ["bia", "ana"]
    ana = board.get("ANA")
    assert board.pending(ana) == 3 and board.next_goal(ana) == (1000, board.tiers[1])
    board.deliver_one(["ana"])
    assert [(r.earned, r.delivered) for r in board.rewards(ana)] == [(3, 1)]
    board.mark_delivered(["ana"])
    assert board.pending(ana) == 0
    board.add_gift(gift("ana", 300))
    # 1.200: quarta vez do mural (só ela a entregar) e, agora, a faixa única de 1.000
    assert board.pending(ana) == 2 and [(r.earned, r.pending) for r in board.rewards(ana)] == [(4, 1), (1, 1)]
    board.set_tier(200, "Shoutout")
    board.save()
    again = GoalBoard(tmp_path / "metas.json")
    assert [(t.coins, t.reward, t.repeat) for t in again.tiers] == [
        (200, "Shoutout", False), (300, "Nome no mural", True), (1000, "Recompensa especial", False)]
    assert again.get("ana").coins == 1200 and again.pending(again.get("ana")) == 1 + 1 + 1   # nova faixa de 200
    again.reset()
    assert again.supporters() == [] and again.pending_count() == 0


def test_goal_file_from_previous_version(tmp_path):
    (tmp_path / "metas.json").write_text(json.dumps({
        "since": "2026-12-17T20:00:00-03:00", "tiers": [{"coins": 300, "reward": "Mural"}],
        "supporters": [{"username": "ana", "coins": 700, "delivered": [300]}]}), encoding="utf-8")
    board = GoalBoard(tmp_path / "metas.json")
    assert board.tiers[0].repeat is False and board.pending_count() == 0
    board.set_tier(300, "Mural", repeat=True)
    assert [(r.earned, r.delivered) for r in board.rewards(board.get("ana"))] == [(2, 1)]


def test_goal_file_corruption(tmp_path):
    (tmp_path / "metas.json").write_text("{x")
    board = GoalBoard(tmp_path / "metas.json")
    assert board.warning and list(tmp_path.glob("*.bak"))


# ---------------------------------------------------- tela e conexões
@pytest.fixture
def window(app, tmp_path, server):
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.config.ask_history = False        # a pergunta ao conectar tem testes próprios
    w.config.show_summary = False       # o resumo ao desconectar tem testes próprios
    w.resize(1500, 900)
    w.show()
    app.processEvents()
    yield w
    w.close()


def text(view):
    return view.toPlainText()


def name_role(view, username):
    line = next(line for line in reversed(view._shown)
                if line.username == username and not line.message.startswith("meta "))
    return next(role for part, role in line.parts if username in part)


def test_battle_mode_end_to_end(window, server, wait, tmp_path):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.comment("fiel", "Fiel", "to aqui"))
    server.send(fake.battle(4))
    assert wait(lambda: window.rival.state == "connected" and server.connections == 2), window.log_view.toPlainText()
    assert window.battle_button.isChecked() and window.battle_bar.isVisible()
    assert window.rival.username == "outra_live" and window.battle_bar.rival_input.text() == "outra_live"

    server.send(fake.comment("viajante", "Viajante", "vim do rival"), fake.comment("fiel", "Fiel", "oi rival"),
                fake.gift("doador", "Doador", count=2, end=1, price=10), room=fake.ROOM2)
    assert wait(lambda: "oi rival" in text(window.rival_chat.view) and "Doador" in text(window.rival_gifts.view))
    server.send(fake.comment("viajante", "Viajante", "agora aqui"))
    assert wait(lambda: "agora aqui" in text(window.chat_panel.view))
    assert "vim do rival" not in text(window.chat_panel.view)
    assert window.monitor.stats.messages == 2 and window.rival.stats.messages == 2
    assert name_role(window.chat_panel.view, "viajante") == "rival"
    assert name_role(window.rival_chat.view, "fiel") == "ally"
    assert wait(lambda: "20 moedas" in window.rival_gifts.title_label.text())
    assert window.goals.supporters() == []          # presentes do adversário não entram nas suas metas

    server.send(fake.armies(150, 90))
    assert wait(lambda: "150" in window.battle_bar.score.text() and "Em andamento" in window.battle_bar.score.text())
    server.send(fake.battle(5, scores=(300, 500)))
    assert wait(lambda: "Derrota" in window.battle_bar.score.text())
    window.monitor.storage.flush()
    records = load_battles(window.history_root)
    assert [(r.opponent_username, r.my_score, r.opponent_score, r.result) for r in records] == [
        ("outra_live", 300, 500, "derrota")]
    day = next(window.history_root.iterdir())
    assert "Batalha contra Rival (@outra_live): derrota, 300 × 500" in (day / "batalhas.txt").read_text("utf-8")
    window.rival.storage.flush()
    assert "vim do rival" in (day / "adversarios" / "outra_live" / "chat.txt").read_text("utf-8")
    assert "vim do rival" not in (day / "chat.txt").read_text("utf-8")

    window.battle_button.click()
    assert wait(lambda: window.rival.state == "disconnected" and server.connections == 1)
    assert window.chat_panel.parent() is window.panels and window.chat_panel.isVisible()
    assert window.chat_panel.title_label.text() == "Histórico do Chat"


def test_battle_switches_opponent(window, server, wait):
    server.users["outro"] = "live"
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.battle(4, battle_id=1))
    assert wait(lambda: window.rival.state == "connected" and window.rival.username == "outra_live")
    server.send(fake.battle(4, battle_id=2, rival=("Outro", "outro", 7300000000000000003)))
    assert wait(lambda: window.rival.state == "connected" and window.rival.username == "outro"), \
        window.log_view.toPlainText()


def test_manual_opponent_and_no_auto(window, server, wait):
    window.battle_bar.auto.setChecked(False)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.battle(4))
    assert wait(lambda: window.battle_bar.rival_input.text() == "outra_live")
    assert not window.battle_button.isChecked() and window.rival.state == "disconnected"
    window.battle_button.click()
    window.battle_bar.rival_input.setText("@outra_live")
    window.battle_bar.rival_button.click()
    assert wait(lambda: window.rival.state == "connected")
    window.battle_bar.rival_button.click()
    assert wait(lambda: window.rival.state == "disconnected")
    assert window.battle_button.isChecked()


def test_goals_in_window(window, app, wait):
    window.goals.tiers.clear()
    window.goals.set_tier(50, "Nome no mural", repeat=True)
    for _ in range(3):
        window.monitor._handle_gift(gift("ana", 20))
    window.monitor._handle_gift(gift("ana", 50))
    window.refresh()
    assert "Meta atingida: Ana (@ana) somou 60 moedas — Nome no mural" in text(window.gift_panel.view)
    assert "Ana (@ana) somou 110 moedas — Nome no mural (2ª vez)" in text(window.gift_panel.view)
    assert window.goals_button.text() == "2"
    window.goals_button.click()
    page = window.goals_page
    assert window.pages.currentWidget() is page and not window.battle_bar.isVisible()
    row = [page.table.item(0, c).text() for c in range(6)]
    assert row == ["1", "Ana", "@ana", "110", "faltam 40 para Nome no mural", "Nome no mural ×2 (a entregar)"]
    page.table.selectRow(0)
    page.deliver_one.click()
    assert window.goals_button.text() == "1"
    assert page.table.item(0, 5).text() == "Nome no mural ×2 (1 entregue, 1 a entregar)"
    page.deliver.click()
    assert window.goals_button.text() == "" and page.table.item(0, 5).text() == "Nome no mural ×2 (tudo entregue)"
    page.only_pending.setChecked(True)
    assert page.table.rowCount() == 0
    page.only_pending.setChecked(False)
    page.coins.setValue(100)
    page.reward.setText("Obrigado na live")
    page.repeat.setChecked(False)
    page.add_tier.click()
    assert [(t.coins, t.repeat) for t in window.goals.tiers] == [(50, True), (100, False)]
    assert window.goals_button.text() == "1" and page.tiers.item(0, 0).text() == "a cada 50"
    window.blacklist_button.click()
    assert window.pages.currentWidget() is window.blacklist_page and not window.goals_button.isChecked()
    window.close()
    assert GoalBoard(window.goals.path).get("ana").coins == 110


def test_only_open_tab_is_highlighted(window, app):
    def current():
        return [b.property("current") for b in (window.battle_button, window.goals_button, window.blacklist_button)]
    window.battle_button.click()
    assert current() == [True, False, False]
    window.goals_button.click()
    assert current() == [False, True, False] and window.battle_button.isChecked()
    window.blacklist_button.click()
    assert current() == [False, False, True]
    window.battle_button.click()                   # volta para a batalha sem desligá-la
    assert current() == [True, False, False] and window.battle_button.isChecked()
    assert window.pages.currentWidget() is window.body and window.battle_bar.isVisible()
    window.goals_button.click()
    window.goals_button.click()                    # fechar a aba de metas volta ao monitor
    assert current() == [True, False, False] and not window.goals_button.hasFocus()
    window.battle_button.click()
    assert current() == [False, False, False] and not window.battle_button.isChecked()


def test_edit_tier_value(window, app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    window.goals_button.click()
    page = window.goals_page
    assert page.coins.text() == "300" and page.add_tier.text() == "Adicionar faixa"
    page.tiers.selectRow(0)
    assert page.add_tier.text() == "Salvar alterações" and page.new_tier.isVisible()
    window.monitor._handle_gift(gift("ana", 20))       # presente no meio da edição
    window.refresh()
    page.reload()
    assert page.tiers.selectedItems()
    QTest.mouseClick(page.coins.lineEdit(), Qt.LeftButton)
    app.processEvents()
    QTest.keyClicks(page.coins, "500")                  # o valor estava selecionado: digita por cima
    assert page.coins.value() == 500
    page.add_tier.click()
    assert [(t.coins, t.reward, t.repeat) for t in window.goals.tiers] == [
        (500, "Nome no mural", True), (1000, "Recompensa especial", False)]
    assert not page.tiers.selectedItems() and page.add_tier.text() == "Adicionar faixa"
    page.tiers.selectRow(1)
    page.new_tier.click()
    assert not page.tiers.selectedItems() and page.reward.text() == ""


def test_battle_already_running_when_connecting(window, server, wait):
    server.initial_events = [fake.comment("antigo", "Antigo", "mensagem de antes"), fake.battle(4),
                             fake.gift("antigo", "Antigo", price=50)]
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.rival.state == "connected"), window.log_view.toPlainText()
    assert window.battle_button.isChecked()
    window.refresh()
    assert "mensagem de antes" not in text(window.chat_panel.view)
    assert window.monitor.stats.messages == 0 and window.monitor.stats.gift_events == 0


def test_clear_panel_keeps_files_and_counters(window, app, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.comment("ana", "Ana", "primeira"))
    assert wait(lambda: "primeira" in text(window.chat_panel.view))
    view = window.chat_panel.view
    labels = []

    def read_and_close():
        popup = app.activePopupWidget()
        if popup:
            labels.extend(action.text() for action in popup.actions())
            popup.close()
    from PySide6.QtCore import QPoint, QTimer
    from PySide6.QtGui import QContextMenuEvent
    QTimer.singleShot(150, read_and_close)
    view.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), view.mapToGlobal(QPoint(5, 5))))
    assert "Limpar chat" in labels
    view.clear_lines()
    assert text(view) == "" and window.monitor.stats.messages == 1
    window.chat_panel.search.setText("primeira")
    assert wait(lambda: window.chat_panel.found.text() == "0 encontradas")   # a busca também esquece
    window.chat_panel.search.clear()
    server.send(fake.comment("ana", "Ana", "segunda"))
    assert wait(lambda: text(view).endswith("segunda") and "primeira" not in text(view))
    window.monitor.storage.flush()
    saved = next(window.history_root.glob("*/chat.txt")).read_text("utf-8")
    assert "primeira" in saved and "segunda" in saved


def test_record_question_on_connect(window, app, server, wait, monkeypatch):
    from ui.record_dialog import RecordDialog
    window.config.ask_history = True
    asked = []

    def answer(dialog):
        asked.append(dialog.windowTitle())
        for box in (dialog.chat, dialog.gifts, dialog.battles, dialog.activity, dialog.goals):
            box.setChecked(False)
        dialog.remember.setChecked(len(asked) == 2)
        return RecordDialog.Accepted
    monkeypatch.setattr(RecordDialog, "exec", answer)

    window.user_input.setText("@live_exemplo")
    window.connect_button.click()
    assert asked == ["Conectar a @live_exemplo"]
    assert wait(lambda: window.monitor.state == "connected")
    assert "sem gravar" in window.status_detail.text()
    server.send(fake.comment("ana", "Ana", "não grave"), fake.gift("ana", "Ana", price=500))
    assert wait(lambda: window.monitor.stats.gift_events == 1)
    window.monitor.storage.flush()
    assert not list(window.history_root.glob("*/*.jsonl")) and window.goals.supporters() == []
    assert "nada é gravado" in window.log_view.toPlainText()
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")

    window.connect_button.click()                       # pergunta de novo; agora marca "não perguntar"
    assert len(asked) == 2 and wait(lambda: window.monitor.state == "connected")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")
    window.connect_button.click()                       # lembrou: conecta sem perguntar
    assert len(asked) == 2 and wait(lambda: window.monitor.state == "connected")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")

    window.ask_action.trigger()                         # desliga e religa: volta a perguntar em todas
    window.ask_action.trigger()
    monkeypatch.setattr(RecordDialog, "exec", lambda dialog: RecordDialog.Rejected)
    window.connect_button.click()
    assert window.monitor.state == "disconnected" and not window.monitor.active


def test_record_choice_defaults(window, app, monkeypatch):
    from ui.record_dialog import RecordDialog
    window.config.ask_history = True
    seen = []
    monkeypatch.setattr(RecordDialog, "exec", lambda d: seen.append(
        [b.isChecked() for b in (d.chat, d.gifts, d.battles, d.goals)]) or RecordDialog.Rejected)
    window.user_input.setText("nova_live")
    window.connect_button.click()
    window.config.save_history = False                  # quem tinha desligado a gravação nas versões antigas
    window.user_input.setText("outra")
    window.connect_button.click()
    assert seen == [[True] * 4, [False, False, False, True]]


def test_battle_gifts_go_to_the_right_host(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.battle(4))
    assert wait(lambda: window.rival.state == "connected" and server.connections == 2)
    me, rival = ("live_exemplo", 11), ("outra_live", 22)
    # Da sua live para o adversário; o mesmo aviso também chega pela live dele.
    to_rival = fake.gift("fiel", "Fiel", 99, "Perfume", gift_type=2, price=20, to=rival, msg_id=901)
    server.send(to_rival)
    assert wait(lambda: len(window._crossed) == 1)              # a sua live avisa primeiro: a cor do nome depende disso
    server.send(to_rival, room=fake.ROOM2)
    # Da live do adversário para você, e um presente normal para você.
    server.send(fake.gift("visita", "Visita", 98, "Leão", gift_type=2, price=500, to=me, msg_id=902), room=fake.ROOM2)
    server.send(fake.gift("ana", "Ana", 97, "Rosa", gift_type=2, price=1, to=me, msg_id=903))
    assert wait(lambda: window.monitor.stats.gift_events == 2 and window.rival.stats.gift_events == 1)
    window.refresh()
    assert window.monitor.stats.diamonds == 501 and window.rival.stats.diamonds == 20
    assert "Perfume" not in text(window.gift_panel.view) and "Perfume" in text(window.rival_gifts.view)
    assert name_role(window.rival_gifts.view, "fiel") == "ally"          # veio da sua live
    assert name_role(window.gift_panel.view, "visita") == "rival"        # veio da live dele
    assert [p.username for p in window.goals.supporters()] == ["visita", "ana"]
    window.monitor.storage.flush()
    window.rival.storage.flush()
    day = next(window.history_root.iterdir())
    assert "Perfume" not in (day / "presentes.txt").read_text("utf-8")
    assert "Perfume" in (day / "adversarios" / "outra_live" / "presentes.txt").read_text("utf-8")


def test_gift_to_unknown_user_stays_as_before(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.gift("ana", "Ana", 97, "Rosa", gift_type=2, price=3, to=("convidado", 55)))
    assert wait(lambda: window.monitor.stats.diamonds == 3)          # fora de batalha: conta para você


def test_gift_for_rival_is_kept_when_rival_is_not_monitored(window, server, wait):
    window.battle_bar.auto.setChecked(False)          # batalha detectada, mas sem conectar o adversário
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.battle(4))
    assert wait(lambda: window.monitor.other_hosts == {"outra_live"})
    server.send(fake.gift("fiel", "Fiel", 99, "Perfume", gift_type=2, price=20, to=("outra_live", 22)))
    assert wait(lambda: window.monitor.stats.diamonds == 20)       # não se perde: conta como antes
    window.refresh()
    assert "Perfume" in text(window.gift_panel.view)


def test_battle_score_unchanged_by_gift_routing(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.battle(4))
    assert wait(lambda: window.rival.state == "connected")
    server.send(fake.gift("fiel", "Fiel", 99, "Perfume", gift_type=2, price=20, to=("outra_live", 22)),
                fake.armies(1200, 800))
    assert wait(lambda: "1.200" in window.battle_bar.score.text() and "800" in window.battle_bar.score.text())


def test_leaves_rival_after_battle(window, server, wait):
    timer = window._rival_off_timer
    assert timer.interval() == 60_000
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")

    def fight(battle_id):
        server.send(fake.battle(4, battle_id=battle_id))
        assert wait(lambda: window.rival.state == "connected" and window._battle.phase != "end")
        assert not timer.isActive()

    def finish(battle_id):
        server.send(fake.battle(5, battle_id=battle_id, scores=(300, 500)))
        assert wait(lambda: window._battle.phase == "end")

    fight(1)
    server.send(fake.comment("rui", "Rui", "do rival"), room=fake.ROOM2)
    assert wait(lambda: "do rival" in text(window.rival_chat.view))
    finish(1)
    assert timer.isActive() and window.rival.state == "connected"          # ainda não: espera 1 minuto
    fight(2)                                                                # revanche: a contagem para
    finish(2)
    timer.setInterval(50)
    timer.start()
    assert wait(lambda: window.rival.state == "disconnected")
    assert window.monitor.state == "connected" and window.battle_button.isChecked()
    assert "do rival" in text(window.rival_chat.view)                       # o que já chegou continua na tela
    fight(3)                                                                # outra batalha: conecta de novo

    timer.setInterval(60_000)
    finish(3)
    window.battle_bar.rival_button.click()                                  # desconectou e voltou à mão:
    assert wait(lambda: window.rival.state == "disconnected")
    window.battle_bar.rival_button.click()
    assert wait(lambda: window.rival.state == "connected")
    assert not timer.isActive()                                             # não é desfeito sozinho
    fight(4)
    window.config.battle_disconnect = False
    finish(4)
    assert not timer.isActive()


# ------------------------------------------------- zerar o placar todo dia
def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute).astimezone()


def test_daily_turn(tmp_path):
    six = parse_time("06:00")
    assert parse_time("x") == six and parse_time("25:00") == six and parse_time("23:30").hour == 23
    assert last_turn(at(20, 5, 59), six) == at(19, 6) and last_turn(at(20, 6), six) == at(20, 6)
    board = GoalBoard(tmp_path / "metas.json")
    board.since = at(20, 22).isoformat()
    assert not board.is_due(six, at(21, 5, 59))           # live que atravessa a meia-noite não é cortada
    assert board.is_due(six, at(21, 6)) and board.is_due(six, at(25, 1))
    assert not board.is_due(six, at(21, 9), at(21, 8).isoformat())      # ligou às 8h: só no dia seguinte
    assert board.is_due(six, at(22, 6), at(21, 8).isoformat())


def test_store_and_reset_keeps_everything(tmp_path):
    board = GoalBoard(tmp_path / "metas.json")
    assert board.store_and_reset() is None and board.previous() == []         # vazio não gera arquivo
    board.add_gift(gift("ana", 900))
    board.deliver_one(["ana"])
    tiers = list(board.tiers)
    board.store_and_reset()
    assert board.supporters() == [] and board.tiers == tiers
    old, = board.previous()
    assert old.get("ana").coins == 900 and old.pending_count() == 2 and old.until_text() and old.since_text()
    old.mark_delivered(["ana"])
    old.save()
    again, = board.previous()
    assert again.pending_count() == 0 and again.until == old.until


def test_store_failure_does_not_reset(tmp_path):
    board = GoalBoard(tmp_path / "metas.json")
    board.add_gift(gift("ana", 900))
    (tmp_path / "metas_anteriores").write_text("não é pasta")
    with pytest.raises(OSError):
        board.store_and_reset()
    assert board.get("ana").coins == 900


def test_daily_reset_on_page(window, monkeypatch):
    page, config = window.goals_page, window.config
    assert not config.goals_daily and page.which.isHidden()
    window.goals.add_gift(gift("ana", 900))
    window.goals.since = at(20, 22).isoformat()
    page.check_day(at(21, 7))
    assert window.goals.get("ana")                          # desligado: nunca zera
    config.goals_daily = True
    page.check_day(at(21, 5))
    assert window.goals.get("ana")
    page.check_day(at(21, 7))
    assert not window.goals.supporters() and not page.which.isHidden() and page.which.count() == 2
    assert json.loads((window.store.path.parent / "metas.json").read_text("utf-8"))["supporters"] == []
    window.goals.add_gift(gift("bia", 300))
    page.which.setCurrentIndex(1)                           # placar guardado: entregas ainda valem
    assert page.table.rowCount() == 1 and page.table.item(0, 3).text() == "900"
    assert page.reset.isHidden() and not page._tier_box.isEnabled()
    page.table.selectRow(0)
    page._mark(True)
    assert page.board is not page.current and page.board.pending_count() == 0
    assert page.current.previous()[0].pending_count() == 0 and "entregar" not in page.which.currentText()
    page.which.setCurrentIndex(0)
    assert page.board is window.goals and page.table.item(0, 3).text() == "300"


@pytest.mark.parametrize("answer,on,kept", [(True, True, False), (False, True, True), (None, False, True)])
def test_turning_on_with_old_board_asks(window, monkeypatch, answer, on, kept):
    page = window.goals_page
    window.goals.add_gift(gift("ana", 900))
    now = datetime.now().astimezone()
    window.goals.since = (now - timedelta(days=5)).isoformat()
    monkeypatch.setattr(page, "_ask_first_reset", lambda: answer)
    page.daily.click()
    page.check_day()
    assert page.daily.isChecked() == window.config.goals_daily == on
    assert bool(window.goals.get("ana")) == kept
    assert len(window.goals.previous()) == (0 if kept else 1)
    assert ConfigStore(window.store.path).config.goals_daily == on
