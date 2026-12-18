"""Conexão de ponta a ponta com a TikTokLive real contra um servidor local."""
import json
import time
from pathlib import Path

import fake_tiktok as fake
import pytest
from services import tiktok_client
from services.monitor import Monitor


@pytest.fixture
def monitor(app, tmp_path, server):
    m = Monitor(tmp_path / "historico_live")
    m.states, m.logs, m.chats, m.gifts = [], [], [], []
    m.state_changed.connect(lambda s, u, r: m.states.append((s, u, r)))
    m.log.connect(lambda level, text: m.logs.append(text))
    m.chat_received.connect(m.chats.append)
    m.gift_received.connect(m.gifts.append)
    m.root = Path(tmp_path / "historico_live")
    yield m
    m.shutdown()


def connect(m, server, wait, name="live_exemplo"):
    assert m.start(name)
    assert wait(lambda: m.state == "connected" and server.connections == 1), m.logs


def disconnect(m, wait):
    m.stop()
    assert wait(lambda: m.state == "disconnected"), m.logs


def test_connect_receive_disconnect_and_switch(monitor, server, wait):
    connect(monitor, server, wait, " @live_exemplo ")
    assert monitor.states[-1] == ("connected", "live_exemplo", str(fake.ROOM))
    server.send(fake.comment("camila123", "Camila", "Oi!"), fake.gift("ana", "Ana", count=1, end=0, group=8))
    server.send(fake.gift("ana", "Ana", count=5, end=1, group=8), compress=False)
    assert wait(lambda: monitor.chats and monitor.gifts)
    s = monitor.stats
    assert (s.messages, s.gift_events, s.gift_units, s.diamonds) == (1, 1, 5, 5)
    disconnect(monitor, wait)
    assert wait(lambda: server.connections == 0)
    assert monitor.stats.messages == 1

    connect(monitor, server, wait, "outra_live")
    assert monitor.stats.messages == 0
    server.send(fake.comment("bia", "Bia", "Olá"), room=fake.ROOM2)
    assert wait(lambda: len(monitor.chats) == 2)
    disconnect(monitor, wait)
    monitor.storage.flush()
    records = [json.loads(line) for file in monitor.root.glob("*/chat.jsonl")
               for line in file.read_text(encoding="utf-8").splitlines()]
    assert [r["live_username"] for r in records] == ["live_exemplo", "outra_live"]
    assert records[0]["session_id"] != records[1]["session_id"]


@pytest.mark.parametrize("name,expected", [
    ("offline", "não está ao vivo"), ("nao_existe", "não foi encontrado"), ("bloqueada", "não informou a sala")])
def test_unavailable_lives(monitor, server, wait, name, expected):
    server.users["bloqueada"] = "blocked"
    monitor.start(name)
    assert wait(lambda: monitor.state == "disconnected")
    assert any(expected in text for text in monitor.logs), monitor.logs


@pytest.mark.parametrize("status,expected", [(429, "Limite de conexões"), (500, "código 500"), (401, "recusou")])
def test_sign_server_errors(monitor, server, wait, status, expected):
    server.sign_status = status
    monitor.start("live_exemplo")
    assert wait(lambda: monitor.state == "disconnected")
    assert any(expected in text for text in monitor.logs), monitor.logs


def test_network_error(monitor, wait, monkeypatch):
    monkeypatch.setenv("TTLM_TEST_SERVER", "http://127.0.0.1:9")
    monitor.start("live_exemplo")
    assert wait(lambda: monitor.state == "disconnected")
    assert any("Falha de rede" in text for text in monitor.logs), monitor.logs


def test_cancel_while_server_hangs(monitor, server, wait):
    server.hang = True
    monitor.start("live_exemplo")
    wait(lambda: False, 0.5)
    began = time.monotonic()
    disconnect(monitor, wait)
    assert time.monotonic() - began < 2


def test_live_end(monitor, server, wait):
    monitor.set_auto_reconnect(True)
    connect(monitor, server, wait)
    server.send(fake.gift("ana", "Ana", count=3, end=0, group=4), fake.live_end())
    assert wait(lambda: monitor.state == "disconnected"), monitor.logs
    assert any("foi encerrada" in text for text in monitor.logs)
    assert monitor.stats.diamonds == 3


def test_drop_without_auto_reconnect(monitor, server, wait):
    connect(monitor, server, wait)
    server.drop()
    assert wait(lambda: monitor.state == "disconnected"), monitor.logs
    assert any("Reconexão automática desligada" in text for text in monitor.logs)


def test_auto_reconnect_keeps_session_without_duplicates(monitor, server, wait, monkeypatch):
    monkeypatch.setattr(tiktok_client, "RECONNECT_DELAYS", (0.2,))
    monitor.set_auto_reconnect(True)
    connect(monitor, server, wait)
    first = fake.comment("ana", "Ana", "um", msg_id=501)
    server.send(first)
    assert wait(lambda: len(monitor.chats) == 1)
    server.initial_events = [first, fake.comment("ana", "Ana", "durante a queda", msg_id=502)]
    server.drop()
    assert wait(lambda: server.sign_calls == 2 and monitor.state == "connected" and len(monitor.chats) == 2), monitor.logs
    assert monitor.stats.messages == 2
    assert len({c.session_id for c in monitor.chats}) == 1


def test_cancel_reconnection(monitor, server, wait):
    monitor.set_auto_reconnect(True)
    connect(monitor, server, wait)
    server.drop()
    assert wait(lambda: any("Nova tentativa em 5 s" in text for text in monitor.logs))
    began = time.monotonic()
    disconnect(monitor, wait)
    assert time.monotonic() - began < 2


def test_broken_event_does_not_stop_monitoring(monitor, server, wait):
    connect(monitor, server, wait)
    server.send(("WebcastChatMessage", b"\x1a\x02\xff\xfe"), ("WebcastDesconhecido", b"abc"),
                fake.comment("ana", "Ana", "sigo aqui"))
    assert wait(lambda: monitor.chats)
    assert any("não pôde ser interpretado" in text for text in monitor.logs), monitor.logs
    assert not any("Traceback" in text or "\\xff" in text for text in monitor.logs)


def test_api_key_is_sent(monitor, server, wait):
    monitor.sign_api_key = "chave-teste"
    connect(monitor, server, wait)
    assert server.api_keys == ["chave-teste"]
