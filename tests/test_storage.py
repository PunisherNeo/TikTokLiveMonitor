"""Persistência, pastas diárias, meia-noite, erros de disco e configurações."""
import json
from datetime import datetime, timedelta, timezone

from models.events import ChatMessage, GiftReceived
from services.config_store import ConfigStore
from services.history_storage import HistoryStorage

TZ = timezone(timedelta(hours=-3))


def chat(text, when):
    return ChatMessage(when, "s1", "live", "Zé 😀", "ze", text)


def gift(when):
    return GiftReceived(when, "s1", "live", "Ana", "ana", 1, "Rose", 2, 10)


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_midnight_split_and_append(tmp_path):
    root = tmp_path / "historico_live"
    before = datetime(2026, 10, 24, 23, 59, 59, tzinfo=TZ)
    after = before + timedelta(seconds=1)
    for _ in range(2):      # "reinicia o programa": nada pode ser sobrescrito
        storage = HistoryStorage(root)
        for event in (chat("antes", before), gift(before), chat("depois", after), gift(after)):
            storage.save(event)
        storage.close()
    assert sorted(p.name for p in root.iterdir()) == ["2026-10-24", "2026-10-25"]
    assert [r["message"] for r in read(root / "2026-10-24/chat.jsonl")] == ["antes", "antes"]
    assert [r["message"] for r in read(root / "2026-10-25/chat.jsonl")] == ["depois", "depois"]
    record = read(root / "2026-10-25/presentes.jsonl")[0]
    assert record["diamond_total"] == 20 and record["timestamp"] == "2026-10-25T00:00:00-03:00"
    assert read(root / "2026-10-24/chat.jsonl")[0]["nickname"] == "Zé 😀"


def test_newline_and_broken_unicode(tmp_path):
    storage = HistoryStorage(tmp_path)
    now = datetime(2026, 1, 1, tzinfo=TZ)
    storage.save(chat("linha1\nlinha2 \ud83d", now))
    storage.close()
    assert len(read(tmp_path / "2026-01-01/chat.jsonl")) == 1


def test_truncated_last_line_is_isolated(tmp_path):
    folder = tmp_path / "2026-01-01"
    folder.mkdir()
    (folder / "chat.jsonl").write_bytes(b'{"mess')
    storage = HistoryStorage(tmp_path)
    storage.save(chat("ok", datetime(2026, 1, 1, tzinfo=TZ)))
    storage.close()
    assert json.loads((folder / "chat.jsonl").read_text(encoding="utf-8").splitlines()[1])["message"] == "ok"


def test_disk_error_reports_and_recovers(tmp_path):
    root = tmp_path / "historico_live"
    root.write_text("um arquivo no lugar da pasta impede a gravação")
    messages = []
    storage = HistoryStorage(root, on_message=lambda level, text: messages.append(level), retry_seconds=0.05)
    storage.save(chat("não posso sumir", datetime(2026, 1, 1, tzinfo=TZ)))
    storage.flush()
    assert messages == ["error"]
    root.unlink()
    import time
    end = time.monotonic() + 5
    while len(messages) < 2 and time.monotonic() < end:
        time.sleep(0.02)
    storage.close()
    assert messages == ["error", "info"]
    assert read(root / "2026-01-01/chat.jsonl")[0]["message"] == "não posso sumir"


def test_config_roundtrip_and_corruption(tmp_path):
    path = tmp_path / "config.json"
    store = ConfigStore(path)
    store.config.last_live_username = "fulano"
    store.save()
    assert ConfigStore(path).config.last_live_username == "fulano"
    path.write_text('{"theme": 5, "window_width": "x", "last_live_username": "b"}')
    config = ConfigStore(path).config
    assert (config.theme, config.window_width, config.last_live_username) == ("dark", 1400, "b")
    path.write_text("{quebrado")
    broken = ConfigStore(path)
    assert broken.warning and broken.config.theme == "dark"


def test_readable_text_files(tmp_path):
    now = datetime(2026, 10, 24, 20, 15, 22, tzinfo=TZ)
    storage = HistoryStorage(tmp_path)
    storage.save(chat("oi\ntudo bem?", now))
    storage.save(gift(now))
    storage.close()
    day = tmp_path / "2026-10-24"
    assert (day / "chat.txt").read_text(encoding="utf-8") == "[24/10/2026 20:15:22] Zé 😀 (@ze): oi tudo bem?\n"
    assert (day / "presentes.txt").read_text(encoding="utf-8") == (
        "[24/10/2026 20:15:22] Ana (@ana): enviou Rose × 2 — 20 moedas\n")


def test_text_created_for_older_history(tmp_path):
    now = datetime(2026, 10, 24, 20, 15, 22, tzinfo=TZ)
    storage = HistoryStorage(tmp_path)
    storage.save(chat("antiga", now))
    storage.save(gift(now))
    storage.close()
    day = tmp_path / "2026-10-24"
    expected = (day / "presentes.txt").read_text(encoding="utf-8")
    for name in ("chat.txt", "presentes.txt"):
        (day / name).unlink()
    with open(day / "chat.jsonl", "a", encoding="utf-8") as file:
        file.write("{quebrada\n")
    storage = HistoryStorage(tmp_path)
    storage.save(chat("nova", now))
    storage.close()
    lines = (day / "chat.txt").read_text(encoding="utf-8").splitlines()
    assert [line.split(": ")[1] for line in lines] == ["antiga", "nova"]
    assert (day / "presentes.txt").read_text(encoding="utf-8") == expected
