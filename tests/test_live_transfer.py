"""Exportar uma live para um arquivo e importar em outro computador."""
import json
import zipfile
from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QDialog, QMessageBox

from models.events import Activity, BattleRecord, ChatMessage, GiftReceived, SessionStats
from services import live_transfer as transfer
from services.history_storage import HistoryStorage
from services.live_transfer import ADD, MERGE, REPLACE, SKIP, TransferError
from services.reports import GiftHistory, custom_span
from services.summary import LiveSummary, Ranked, load_summaries, save_summary
from services.summary_merge import read_sessions, recover_summaries
from test_overlay import window  # noqa: F401
from ui import theme
from ui.live_transfer import ImportDialog
from ui.summary_history import SummaryHistoryDialog

NIGHT = datetime(2026, 12, 25, 19, 30).astimezone()


def at(minutes, seconds=0):
    return NIGHT + timedelta(minutes=minutes, seconds=seconds)


def everything(room="r1"):
    """O que aconteceu de verdade na live, das 19h30 às 22h10: (minuto, evento)."""
    chat = [ChatMessage(at(n), "", "", f"Pessoa {n % 7}", f"p{n % 7}", f"mensagem {n}\u2028fim", room, f"c{n}") for n in range(0, 160, 2)]
    gifts = [GiftReceived(at(n, 5), "", "", f"Pessoa {n % 5}", f"p{n % 5}", 5655, "Rosa", 1 + n % 3, 1, room, f"g{n}") for n in range(1, 160, 10)]
    follows = [Activity(at(n, 9), "", "", "follow", f"Novo {n}", f"novo{n}", f"f{n}") for n in range(3, 160, 20)]
    joins = [Activity(at(n, 11), "", "", "join", f"Vi {n}", f"vi{n}", f"j{n}") for n in range(0, 160, 5)]
    battles = [BattleRecord(at(n), at(n - 5), "", "", f"b{n}", "Rival", "rival", 9, "r9", 100 + n, 50, "vitoria") for n in (30, 90, 150)]
    return [*chat, *gifts, *follows, *joins, *battles]


def monitor(root, start, end, user="fulano", events=None, chat=True, likes=0, room="r1", summary=True):
    """Um computador que monitorou de `start` a `end` minutos."""
    from dataclasses import replace
    storage, session = HistoryStorage(root), f"{at(start):%Y%m%d-%H%M%S}-{user}"
    seen = [replace(e, session_id=session, live_username=user) for e in (events or everything(room))
            if at(start) <= e.timestamp <= at(end)]
    for event in sorted(seen, key=lambda e: e.timestamp):
        if chat or not isinstance(event, ChatMessage):
            storage.save(event)
    storage.close()
    stats, coins, words = SessionStats(likes=likes, peak_viewers=10 + end), {}, {}
    for event in seen:
        if isinstance(event, GiftReceived):
            stats.add_gift(event)
            coins[event.username] = coins.get(event.username, 0) + event.diamond_total
        elif isinstance(event, ChatMessage):
            stats.add_message()
            words[event.username] = words.get(event.username, 0) + 1
        elif isinstance(event, Activity):
            stats.follows += event.kind == "follow"
            stats.joins += event.kind == "join"
    top = lambda found: [Ranked(f"Pessoa {u[1:]}", u, n) for u, n in sorted(found.items(), key=lambda i: (-i[1], i[0]))[:3]]
    result = LiveSummary(user, at(start), at(end), False, stats, top(coins), top(words), [],
                         sum(isinstance(e, BattleRecord) for e in seen), rooms=[room])
    if summary:
        save_summary(root, result)
    return result


def export(root, tmp_path, name="live.ttlm"):
    transfer.export_lives(root, load_summaries(root), tmp_path / name)
    return transfer.read_file(tmp_path / name)


def numbers(summary):
    s = summary.stats
    return (summary.started, summary.ended, s.messages, s.gift_events, s.gift_units, s.diamonds, s.follows, s.joins,
            s.likes, summary.wins, summary.top_gifts, summary.top_comments)


@pytest.fixture
def pcs(tmp_path):
    here, there = tmp_path / "aqui", tmp_path / "la"
    here.mkdir()
    there.mkdir()
    return here, there


def test_live_goes_whole_to_the_other_computer(pcs, tmp_path):
    here, there = pcs
    monitor(here, 200, 210, user="outra")
    whole = monitor(there, 0, 160, likes=900)
    data, = export(there, tmp_path)
    arrival, = transfer.analyse(here, [data])
    assert (arrival.here, arrival.choice, arrival.known) == ([], ADD, False)
    saved, = transfer.apply(here, [arrival])
    assert numbers(saved) == numbers(whole)
    day = "2026-12-25"
    for kind in transfer.KINDS:                               # o histórico chega igual, para ler e para o programa
        mine = [line for line in (here / day / f"{kind}.jsonl").read_text("utf-8").split("\n") if '"fulano"' in line]
        assert mine == [line for line in (there / day / f"{kind}.jsonl").read_text("utf-8").split("\n") if line]
        assert set((there / day / f"{kind}.txt").read_text("utf-8").split("\n")) <= set((here / day / f"{kind}.txt").read_text("utf-8").split("\n"))
    assert {s.username for s in load_summaries(here)} == {"fulano", "outra"}
    assert recover_summaries(here, at(0).date()) == []
    history = GiftHistory(here)
    history.refresh()
    assert sum(g.coins for g in history.givers(custom_span(at(0).date(), at(0).date()), "fulano")) == whole.stats.diamonds
    again, = transfer.analyse(here, [data])                   # importar de novo não muda nada
    assert again.known and again.choice == SKIP and transfer.apply(here, [again]) == []


def test_join_two_recordings_of_the_same_live(pcs, tmp_path):
    here, there = pcs
    truth = monitor(tmp_path / "verdade", 0, 160, likes=900)
    monitor(here, 60, 160, likes=900)                         # aqui a pessoa lembrou de ligar só no meio
    monitor(there, 0, 130, likes=700)
    arrival, = transfer.analyse(here, export(there, tmp_path))
    assert arrival.same_live and arrival.choice == MERGE and not arrival.known
    assert numbers(arrival.merged) == numbers(truth)
    saved, = transfer.apply(here, [arrival])
    assert numbers(saved) == numbers(truth) == numbers(load_summaries(here)[0]) and len(load_summaries(here)) == 1
    days = here / "2026-12-25"
    for kind in transfer.KINDS:                               # cada evento uma vez, em ordem de horário
        records = [json.loads(line) for line in (days / f"{kind}.jsonl").read_text("utf-8").split("\n") if line]
        assert [r["timestamp"] for r in records] == sorted(r["timestamp"] for r in records)
        codes = [r.get("event_id") or r.get("battle_id") for r in records]
        assert len(codes) == len(set(codes)) == len([line for line in (days / f"{kind}.txt").read_text("utf-8").split("\n") if line])
    assert "Resumo da live de @fulano" in (days / "resumos.txt").read_text("utf-8")
    assert len(list((here / transfer.BACKUPS).iterdir())) == 1


def test_keep_only_the_one_arriving(pcs, tmp_path):
    here, there = pcs
    monitor(here, 60, 80)
    monitor(here, 60, 80, user="outra")
    whole = monitor(there, 65, 160)
    arrival, = transfer.analyse(here, export(there, tmp_path))
    arrival.choice = REPLACE
    transfer.apply(here, [arrival])
    assert [numbers(s) for s in load_summaries(here) if s.username == "fulano"] == [numbers(whole)]
    first, = (s for s in read_sessions(here, at(0).date(), at(0).date()) if s.username == "fulano")
    assert first.first >= at(65) and first.stats.messages == whole.stats.messages
    assert [s.stats.messages for s in read_sessions(here, at(0).date(), at(0).date()) if s.username == "outra"] == [11]


def test_same_day_but_another_live(pcs, tmp_path):
    here, there = pcs
    morning, night = monitor(here, 0, 40, room="manha"), monitor(there, 100, 160)
    data = export(there, tmp_path)
    arrival, = transfer.analyse(here, data)
    assert arrival.here == [morning] and not arrival.same_live and arrival.choice == ADD
    assert arrival.merged.stats.messages == morning.stats.messages + night.stats.messages
    transfer.apply(here, [arrival])
    assert [numbers(s) for s in load_summaries(here)] == [numbers(night), numbers(morning)]
    other = tmp_path / "terceiro"                             # e quem prefere um relatório só do dia
    monitor(other, 0, 40, room="manha", likes=50)
    arrival, = transfer.analyse(other, data)
    arrival.choice = MERGE
    one, = transfer.apply(other, [arrival])
    assert (one.started, one.ended) == (at(0), at(160)) and len(load_summaries(other)) == 1


def test_two_lives_of_the_file_fall_on_the_same_one_here(pcs, tmp_path):
    here, there = pcs
    monitor(here, 20, 120)
    first, second = monitor(there, 0, 50), monitor(there, 70, 160)
    data = export(there, tmp_path)
    arrivals = transfer.analyse(here, data)
    one, = transfer.apply(here, arrivals)
    assert numbers(one)[:8] == numbers(monitor(tmp_path / "verdade", 0, 160))[:8] and len(load_summaries(here)) == 1
    other = tmp_path / "troca"
    monitor(other, 20, 120)
    arrivals = transfer.analyse(other, data)
    for arrival in arrivals:
        arrival.choice = REPLACE
    transfer.apply(other, arrivals)
    assert [numbers(s) for s in load_summaries(other)] == [numbers(second), numbers(first)]
    assert {s.stats.messages for s in read_sessions(other, at(0).date(), at(0).date())} == {26, 45}


def test_without_history_the_overlap_is_not_counted_twice(pcs, tmp_path):
    here, there = pcs
    mine = monitor(here, 0, 160, chat=False)                  # aqui o chat não estava sendo gravado
    monitor(there, 100, 160)
    arrival, = transfer.analyse(here, export(there, tmp_path))
    assert arrival.merged.stats.messages == mine.stats.messages and arrival.merged.stats.diamonds == mine.stats.diamonds


def test_live_across_midnight(pcs, tmp_path):
    here, there = pcs
    late = [ChatMessage(at(n), "", "", "Ana", "ana", f"oi {n}", "r1", f"m{n}") for n in range(240, 300, 5)]
    whole = monitor(there, 240, 300, events=late)
    transfer.apply(here, transfer.analyse(here, export(there, tmp_path)))
    assert load_summaries(here)[0].stats.messages == whole.stats.messages == 12
    assert sorted(p.parent.name for p in here.glob("????-??-??/chat.jsonl")) == ["2026-12-25", "2026-12-26"]


def test_failure_puts_everything_back(pcs, tmp_path, monkeypatch):
    here, there = pcs
    monitor(here, 60, 100)
    monitor(there, 0, 160)
    arrival, = transfer.analyse(here, export(there, tmp_path))
    before = {p.name: p.read_bytes() for p in (here / "2026-12-25").iterdir()}
    monkeypatch.setattr(transfer, "save_summary", lambda *_a: (_ for _ in ()).throw(OSError(28, "Disco cheio")))
    with pytest.raises(OSError):
        transfer.apply(here, [arrival])
    assert {p.name: p.read_bytes() for p in (here / "2026-12-25").iterdir()} == before


def test_strange_files(pcs, tmp_path):
    here, there = pcs
    monitor(there, 0, 30)
    transfer.export_lives(there, load_summaries(there), tmp_path / "boa.ttlm")
    (tmp_path / "foto.ttlm").write_bytes(b"\xff\xd8 nada a ver")
    good = (tmp_path / "boa.ttlm").read_bytes()
    (tmp_path / "cortado.ttlm").write_bytes(good[:len(good) // 2])
    for name in ("foto.ttlm", "cortado.ttlm"):
        with pytest.raises(TransferError, match="não é de lives exportadas"):
            transfer.read_file(tmp_path / name)

    def forge(change, lines=()):
        with zipfile.ZipFile(tmp_path / "boa.ttlm") as pack:
            head = json.loads(pack.read("lives.json"))
        change(head)
        with zipfile.ZipFile(tmp_path / "x.ttlm", "w") as pack:
            pack.writestr("lives.json", json.dumps(head))
            pack.writestr("0/chat.jsonl", "\n".join(lines))
            pack.writestr("../../fora.txt", "x")
        return transfer.read_file(tmp_path / "x.ttlm")

    with pytest.raises(TransferError, match="versão mais nova"):
        forge(lambda head: head.update(format=99))
    with pytest.raises(TransferError):
        forge(lambda head: head["lives"][0].update(username="../../inicio"))
    with pytest.raises(TransferError):
        forge(lambda head: head["lives"][0].update(ended="2030-01-01T00:00:00-03:00"))
    good = {"timestamp": at(1).isoformat(), "live_username": "outra", "username": "ana", "message": "oi", "extra": {"x": 1},
            "identidade": {"segue": True, "y": [1]}, "event_id": 7}
    data, = forge(lambda head: head["lives"][0]["stats"].update(diamonds=-5), [
        json.dumps(good), "[1, 2]", "{", json.dumps(good | {"message": None}), json.dumps(good | {"timestamp": at(900).isoformat()}),
        json.dumps(good | {"timestamp": "ontem"})])
    line, = data.of("chat")
    assert data.summary.stats.diamonds == 0 and line["live_username"] == "fulano" and "extra" not in line
    assert line["identidade"] == {"segue": True} and line["event_id"] is None
    assert not (tmp_path.parent / "fora.txt").exists()


def test_import_dialog_offers_the_choices(app, pcs, tmp_path):
    here, there = pcs
    monitor(here, 60, 100)
    monitor(there, 0, 160)
    data = export(there, tmp_path)
    arrivals = transfer.analyse(here, data)
    dialog = ImportDialog(arrivals, theme.palette("dark"))
    options, = dialog.options
    assert list(options) == [MERGE, REPLACE, SKIP] and options[MERGE].isChecked()      # as duas se cruzam: não dá para separar
    options[SKIP].setChecked(True)
    assert arrivals[0].choice == SKIP and not dialog.ok.isEnabled()
    options[REPLACE].setChecked(True)
    assert arrivals[0].choice == REPLACE and dialog.ok.isEnabled()
    now = LiveSummary("Fulano", at(150), at(170), True, SessionStats())
    busy, = transfer.analyse(here, data, now)
    assert busy.busy and busy.choice == SKIP and not ImportDialog([busy], theme.palette("light")).ok.isEnabled()


def test_buttons_from_one_computer_to_the_other(app, pcs, tmp_path, monkeypatch):
    here, there = pcs
    monitor(there, 0, 160)
    monitor(here, 60, 100)
    told, target = [], tmp_path / "para a ana"
    monkeypatch.setattr("ui.live_transfer.QFileDialog.getSaveFileName", lambda _p, _t, name, _f: told.append(name) or (str(target), ""))
    monkeypatch.setattr("ui.live_transfer.show_exported", lambda _p, path, lives: told.append((path.name, len(lives[0].of("chat")))))
    out = SummaryHistoryDialog(load_summaries(there), theme.palette("dark"), root=there)
    assert out.export_button.isEnabled()
    out.export_button.click()
    assert told[0].endswith("live-fulano-2026-12-25-19h30.ttlm") and told[1] == ("para a ana.ttlm", 80)
    monkeypatch.setattr("ui.live_transfer.QFileDialog.getOpenFileName", lambda *_a: (str(tmp_path / "para a ana.ttlm"), ""))
    monkeypatch.setattr("ui.live_transfer.ImportDialog.exec", lambda self: QDialog.Accepted)
    into = SummaryHistoryDialog(load_summaries(here), theme.palette("dark"), root=here)
    into.import_button.click()
    assert [s.stats.messages for s in into.summaries] == [80] and into.table.rowCount() == 1
    monkeypatch.setattr("ui.live_transfer.QFileDialog.getOpenFileName", lambda *_a: (str(target), ""))
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, title, text: warned.append(text))
    (tmp_path / "para a ana").write_text("oi")
    into.import_button.click()
    assert "não é de lives exportadas" in warned[0] and len(into.summaries) == 1


def test_import_while_another_live_is_recorded(pcs, tmp_path):
    """A importação roda entre uma gravação e outra: nada do que está chegando se perde."""
    here, there = pcs
    monitor(there, 0, 160)
    data = export(there, tmp_path)
    storage = HistoryStorage(here)
    for n in range(300):
        storage.save(ChatMessage(at(0, n), "s", "agora", "Bia", "bia", f"m{n}", "r2", f"x{n}"))
        if n == 150:
            assert storage.run(lambda: transfer.apply(here, transfer.analyse(here, data)))
    with pytest.raises(ZeroDivisionError):
        storage.run(lambda: 1 / 0)
    storage.close()
    assert storage.run(lambda: 5) == 5
    lines = [json.loads(line) for line in (here / "2026-12-25/chat.jsonl").read_text("utf-8").split("\n") if line]
    assert sum(r["live_username"] == "agora" for r in lines) == 300 and sum(r["live_username"] == "fulano" for r in lines) == 80


def test_finished_live_can_be_exported_from_its_summary(window, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr("ui.main_window.ask_export", lambda parent, root, summaries, log, run: asked.append((root, summaries)))
    done = LiveSummary("fulano", at(0), at(30), False, SessionStats())
    window.show_summary(done)
    window.summary_dialog.export.click()
    assert asked == [(window.history_root, [done])]
    window.show_summary(LiveSummary("fulano", at(0), at(30), True, SessionStats()))
    assert window.summary_dialog.export is None                       # ainda no ar: exporta quando terminar
    window.show_summary_history()
    assert window.history_dialog.import_button.isEnabled() and not window.history_dialog.export_button.isEnabled()
