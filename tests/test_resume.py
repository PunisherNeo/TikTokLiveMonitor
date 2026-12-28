"""Versão 1.20: continuar a mesma live depois de uma queda, juntar resumos e recuperar lives sem resumo."""
import json
from datetime import datetime, timedelta

import fake_tiktok as fake
import pytest

from models.events import SessionStats
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.goals import GoalBoard
from services.live_session import LiveFile
from services.monitor import Monitor
from services.secret_store import SecretStore
from services.summary import LiveSummary, Ranked, load_summaries, save_summary
from services.summary_merge import can_merge, merge_summaries, recover_summaries, replace_with_merged


@pytest.fixture
def open_window(app, tmp_path, server):
    from ui.main_window import MainWindow
    opened = []

    def _open():
        history = tmp_path / "historico_live"
        w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                       Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
        w.config.ask_history = w.config.show_summary = False
        w.show()
        opened.append(w)
        return w
    yield _open
    for w in opened:
        w.sound_player._mixer = None       # o som é um só para todas as janelas do teste
        w.close()


def connect(window, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")


def disconnect(window, wait):
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "disconnected")
    wait(lambda: False, timeout=0.2)


def power_cut(window):
    """O computador desligou: nada do que roda ao fechar o programa acontece."""
    window._live_timer.stop()
    window._keep_live()                          # a última gravação automática antes da queda
    window.live_file._thread.join(5)
    window._keep_live = lambda finished=False: None
    window._live_finished = lambda: None
    window._was_connected = False
    window.monitor.shutdown()


def first_half(window, server, wait):
    connect(window, wait)
    server.send(fake.gift("ana", "Ana", gift_type=2, price=300, name="Pena"),
                fake.comment("bia", "Bia", "oi", msg_id=555), fake.comment("bia", "Bia", "tudo bem?"),
                fake.like("caio", "Caio", 20, total=500), fake.follow("dani", "Dani"), fake.viewers(40),
                fake.battle(4), fake.battle(5, scores=(900, 100)))
    assert wait(lambda: window.monitor.stats.messages == 2 and window.monitor.stats.likes == 500
                and window.monitor.stats.follows == 1 and window.monitor.stats.diamonds == 300
                and window.monitor.stats.peak_viewers == 40 and len(window._session_battles) == 1)


@pytest.mark.parametrize("new_room", [False, True])
def test_continue_after_power_cut(open_window, server, wait, monkeypatch, new_room):
    first = open_window()
    first_half(first, server, wait)
    started = first._session_start
    power_cut(first)

    again = open_window()
    # O que já tinha chegado vira resumo assim que o programa abre.
    recovered, = load_summaries(again.history_root)
    assert recovered.stats.diamonds == 300 and recovered.wins == 1 and recovered.started == started.replace(microsecond=0)
    assert "interrompida" in again.log_view.toPlainText() or any(
        "interrompida" in part[0] for line in again._log_buffer for part in line.parts)

    asked = []
    monkeypatch.setattr(type(again), "_ask_resume", lambda self, saved: asked.append(saved) or saved)
    if new_room:
        monkeypatch.setitem(fake.ROOMS, "live_exemplo", 7300000000000000009)
    connect(again, wait)
    assert len(asked) == 1 and again.monitor.stats.diamonds == 300 and again.monitor.stats.viewers == 0
    kwargs = {"room": 7300000000000000009} if new_room else {}
    server.send(fake.comment("bia", "Bia", "oi", msg_id=555),            # o TikTok repetiu uma já contada
                fake.comment("bia", "Bia", "voltou!"), fake.follow("dani", "Dani"), fake.follow("edu", "Edu"),
                fake.gift("bia", "Bia", gift_type=2, price=50, name="Rose"),
                fake.like("caio", "Caio", 5, total=30 if new_room else 530),
                fake.battle(4, battle_id=901), fake.battle(5, battle_id=901, scores=(1, 2)), **kwargs)
    assert wait(lambda: again.monitor.stats.diamonds == 350 and again.monitor.stats.follows == 2
                and len(again._session_battles) == 1 and again.monitor.stats.likes == 530)
    assert again.monitor.stats.messages == 3
    assert [(p.username, p.likes) for p in again.gifters.ranking()] == [("ana", 300), ("bia", 50)]
    assert again.likes.ranking()[0].likes == 25

    disconnect(again, wait)
    whole, = load_summaries(again.history_root)                          # um resumo só
    assert whole.started == recovered.started and whole.ended >= recovered.ended
    assert (whole.stats.diamonds, whole.stats.messages, whole.stats.likes, whole.stats.follows) == (350, 3, 530, 2)
    assert (whole.wins, whole.losses, whole.stats.peak_viewers) == (1, 1, 40)
    assert whole.top_comments[0].amount == 3 and len(whole.rooms) == (2 if new_room else 1)
    text = next(again.history_root.glob("*/resumos.txt")).read_text("utf-8")
    assert text.count("Resumo da live") == 1
    sessions = {json.loads(line)["session_id"] for path in again.history_root.glob("????-??-??/chat.jsonl")
                for line in path.read_text("utf-8").splitlines()}
    assert len(sessions) == 1


def test_start_over_cancel_and_window_of_time(open_window, server, wait, monkeypatch):
    from ui.main_window import CANCELLED
    window = open_window()
    first_half(window, server, wait)
    disconnect(window, wait)
    answers = []
    monkeypatch.setattr(type(window), "_ask_resume", lambda self, saved: answers.append(1) or CANCELLED)
    window.connect_button.click()
    assert answers == [1] and not window.monitor.active                   # cancelou: não conecta
    window._saved_live.last_alive -= timedelta(hours=4)                   # muito tempo depois: nem pergunta
    connect(window, wait)
    assert answers == [1] and window.monitor.stats.diamonds == 0
    disconnect(window, wait)
    window.config.resume_minutes = 0
    connect(window, wait)
    assert answers == [1]
    disconnect(window, wait)
    window.config.resume_minutes = 180
    window.user_input.setText("outra_live")                               # outra pessoa: nem pergunta
    window.connect_button.click()
    assert answers == [1]


def test_closing_mid_live_keeps_summary(open_window, server, wait):
    window = open_window()
    first_half(window, server, wait)
    window.close()
    saved = LiveFile(window.live_file.path).load()
    assert saved.finished and saved.stats.diamonds == 300
    summary, = load_summaries(window.history_root)
    assert summary.stats.diamonds == 300


def test_nothing_recorded_leaves_no_trace(open_window, server, wait):
    window = open_window()
    window.config.history_choices["live_exemplo"] = {"chat": False, "gifts": False, "battles": False,
                                                     "activity": False, "ask": False}
    connect(window, wait)
    window._keep_live_tick()
    disconnect(window, wait)
    assert not window.live_file.path.exists()


def test_damaged_file_falls_back(tmp_path, open_window, server, wait):
    window = open_window()
    first_half(window, server, wait)
    window._keep_live()
    window.live_file._thread.join()
    window._keep_live()
    window.live_file._thread.join()
    window.live_file.path.write_bytes(b"\0" * 300)                         # corte de luz durante a gravação
    assert LiveFile(window.live_file.path).load().stats.diamonds == 300
    window.live_file.path.with_suffix(".bak").write_text("{}")
    assert LiveFile(window.live_file.path).load() is None


def part(start, minutes, **stats):
    rooms = stats.pop("rooms", [])
    return LiveSummary("live_exemplo", start, start + timedelta(minutes=minutes), False, SessionStats(**stats),
                       [Ranked("Ana", "ana", stats.get("diamonds", 0))], wins=1, most_sent=("Rosa", 5), rooms=rooms)


def test_merge(tmp_path):
    start = datetime(2026, 12, 22, 20, 0).astimezone()
    one = part(start, 60, diamonds=100, messages=10, likes=500, peak_viewers=40, rooms=["1"])
    two = part(start + timedelta(minutes=70), 30, diamonds=50, messages=5, likes=700, peak_viewers=20, rooms=["1"])
    other = part(start + timedelta(hours=3), 5, likes=900, rooms=["2"])
    merged = merge_summaries([two, one], tmp_path)
    assert (merged.stats.diamonds, merged.stats.messages, merged.stats.likes) == (150, 15, 700)
    assert merged.stats.peak_viewers == 40 and merged.wins == 2 and merged.most_sent == ("Rosa", 10)
    assert merged.started == start and merged.ended == start + timedelta(minutes=100)
    assert merged.top_gifts == [Ranked("Ana", "ana", 150)]
    assert merge_summaries([one, two, other], tmp_path).stats.likes == 1600    # sala nova: soma
    assert not can_merge([one]) and not can_merge([one, LiveSummary("x", start, start, False, SessionStats())])
    for summary in (one, two, other):
        save_summary(tmp_path, summary)
    replace_with_merged(tmp_path, [one, two], merged)
    assert [s.stats.likes for s in load_summaries(tmp_path)] == [900, 700]


def test_recover_and_merge_from_the_list(open_window, monkeypatch):
    """O que aconteceu de verdade: a primeira parte ficou sem resumo e a segunda virou uma live curta."""
    window = open_window()
    root, now = window.history_root, datetime.now().astimezone().replace(microsecond=0)
    start = now - timedelta(minutes=50)
    save_summary(root, LiveSummary("live_exemplo", now - timedelta(minutes=10), now, False,
                                   SessionStats(diamonds=5, gift_events=1, gift_units=5, messages=1, likes=800),
                                   [Ranked("Bia", "bia", 5)]))

    def write(kind, when, session, **record):
        folder = root / when.date().isoformat()
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / f"{kind}.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps({"timestamp": when.isoformat(), "session_id": session,
                                   "live_username": "live_exemplo", "room_id": "77", **record}) + "\n")
    for index, name in enumerate(("ana", "bia", "caio", "dani")):
        write("presentes", start + timedelta(minutes=index), "s1", username=name, nickname=name.title(),
              gift_name="Rosa", quantity=10 - index, diamond_total=10 - index)
        write("chat", start + timedelta(minutes=index), "s1", username=name, nickname=name.title(), message="oi")
    write("batalhas", start + timedelta(minutes=20), "s1", result="vitoria")
    write("atividade", start + timedelta(minutes=21), "s1", username="edu", nickname="Edu", tipo="follow")
    write("presentes", now - timedelta(minutes=5), "s2", username="dani", nickname="Dani", gift_name="Rosa",
          quantity=5, diamond_total=5)
    write("chat", now - timedelta(minutes=5), "s2", username="ana", nickname="Ana", message="voltou")
    write("chat", now, "agora", username="ana", nickname="Ana", message="live de agora")
    with open(root / start.date().isoformat() / "chat.jsonl", "a", encoding="utf-8") as file:
        file.write('{"timestamp": "2026-12')                               # linha cortada

    told = []
    window.show_summary_history()
    dialog = window.history_dialog
    dialog.live_now = "agora"
    monkeypatch.setattr(dialog, "_tell", lambda title, text: told.append(text))
    assert dialog.table.rowCount() == 1 and not dialog.merge_button.isEnabled()
    dialog.recover_button.click()
    assert "1 resumo montado" in told[0] and dialog.table.rowCount() == 2
    dialog.recover_button.click()
    assert "já têm resumo" in told[1] and dialog.table.rowCount() == 2     # não repete

    dialog.table.selectAll()
    assert dialog.merge_button.isEnabled()
    monkeypatch.setattr(dialog, "confirm_merge", lambda chosen, merged: False)
    assert dialog.merge_selected() is None and dialog.table.rowCount() == 2
    monkeypatch.setattr(dialog, "confirm_merge", lambda chosen, merged: True)
    dialog.merge_button.click()
    assert dialog.table.rowCount() == 1
    whole, = load_summaries(root)
    assert (whole.stats.diamonds, whole.stats.messages, whole.stats.likes, whole.stats.follows) == (39, 5, 800, 1)
    # Dani não estava no top 3 de nenhuma parte sozinha, mas soma 12: o histórico tem todo mundo.
    assert [(p.username, p.amount) for p in whole.top_gifts] == [("dani", 12), ("ana", 10), ("bia", 9)]
    assert whole.wins == 1 and whole.most_sent == ("Rosa", 39)
    dialog.close()


# ---- atualizar no meio de uma live
@pytest.fixture
def no_questions(monkeypatch):
    from ui import main_window

    def fail(*_args, **_kwargs):
        raise AssertionError("perguntou alguma coisa")
    monkeypatch.setattr(main_window.MainWindow, "_ask_resume", fail)
    monkeypatch.setattr(main_window, "RecordDialog", fail)


@pytest.mark.parametrize("recording", [True, False])
def test_update_in_the_middle_of_a_live(open_window, server, wait, monkeypatch, recording):
    first = open_window()
    first.config.save_history = recording
    first_half(first, server, wait)
    started, note, session = first._session_start, first.update_note, first.live_file.path
    first._restart_into("nova.exe")                       # baixou e instalou: fecha sozinho
    assert not first.isVisible() and note.exists() and first.restart_path == "nova.exe"

    again = open_window()
    again.config.ask_history, again.config.resume_minutes = True, 0       # nem as perguntas nem o "Nunca" atrapalham
    from ui import main_window
    monkeypatch.setattr(main_window.MainWindow, "_ask_resume", lambda *_: pytest.fail("perguntou"))
    monkeypatch.setattr(main_window, "RecordDialog", lambda *_: pytest.fail("perguntou"))
    again.continue_after_update()
    assert not note.exists() and again.user_input.text() == "live_exemplo"
    assert wait(lambda: again.monitor.state == "connected")
    stats = again.monitor.stats
    assert (stats.diamonds, stats.messages, stats.likes, stats.follows) == (300, 2, 500, 1)
    assert again._session_start == started and again._recording.chat is recording
    server.send(fake.comment("bia", "Bia", "oi", msg_id=555), fake.comment("bia", "Bia", "voltou!"),
                fake.gift("bia", "Bia", gift_type=2, price=50, name="Rose"))
    assert wait(lambda: stats.messages == 3 and stats.diamonds == 350)     # a repetida não conta de novo
    assert [(p.username, p.likes) for p in again.gifters.ranking()] == [("ana", 300), ("bia", 50)]
    assert session.exists() is recording                                   # "não gravar" continua valendo
    disconnect(again, wait)
    summaries = load_summaries(again.history_root)
    assert [s.stats.diamonds for s in summaries] == ([350] if recording else [])       # um resumo só
    assert session.exists() is recording


def test_update_only_returns_to_a_live_that_was_on(open_window, server, wait, no_questions):
    first = open_window()
    connect(first, wait)
    disconnect(first, wait)
    first._restart_into("nova.exe")                       # já tinha desconectado: a versão nova só abre
    assert not first.update_note.exists()
    again = open_window()
    again.continue_after_update()
    assert not again.monitor.active

    from services.live_session import UpdateNote
    now = datetime.now().astimezone()
    for moment, text in ((now - timedelta(hours=2), None), (now, "{estragado")):       # velho demais, ou ilegível
        UpdateNote("live_exemplo", moment, True, {}).leave(again.update_note)
        if text:
            again.update_note.write_text(text, encoding="utf-8")
        again.continue_after_update()
        assert not again.monitor.active
    again.update_note.unlink(missing_ok=True)
    UpdateNote("live_exemplo", now, True, {"chat": True}).leave(again.update_note)     # sem os números guardados
    again._saved_live = None
    again.continue_after_update()
    assert wait(lambda: again.monitor.state == "connected") and not again._resumed


def test_banner_explains_the_return(open_window, server, wait, monkeypatch):
    from ui import main_window
    monkeypatch.setattr(main_window, "current_executable", lambda: "TikTokLiveMonitor.exe")
    window = open_window()
    window.update_banner.offer("v99.0.0", window._update_detail())
    assert "volta sozinho" not in window.update_banner.detail.text()
    connect(window, wait)
    assert "volta sozinho para a live" in window.update_banner.detail.text()
    disconnect(window, wait)
    assert "volta sozinho" not in window.update_banner.detail.text()
    window.update_banner.downloading(40)
    connect(window, wait)
    assert window.update_banner.detail.text() == "Baixando… 40%"
