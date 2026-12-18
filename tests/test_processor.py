"""Formatação, presentes comuns, sequências, duplicidade e contagem."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import fake_tiktok as fake
import pytest
from models.events import SessionStats
from services.event_processor import STREAK_TIMEOUT, EventProcessor
from services.usernames import clean_username

TZ = timezone(timedelta(hours=-3))


class Bench:
    def __init__(self):
        self.chat, self.gifts, self.clock = [], [], 1000.0
        self.now = datetime(2026, 10, 24, 20, 15, 22, tzinfo=TZ)
        self.p = EventProcessor("s1", "live_exemplo", self.chat.append, self.gifts.append,
                                now=lambda: self.now, monotonic=lambda: self.clock)

    def stats(self):
        stats = SessionStats()
        for gift in self.gifts:
            stats.add_gift(gift)
        return stats.diamonds, stats.gift_events, stats.gift_units


@pytest.fixture
def b():
    return Bench()


def test_comment_format(b):
    b.p.handle_comment(fake.comment("camila123", "Camila", "Oi, pessoal!"))
    assert b.chat[0].display_text() == "[24/10/2026 20:15:22] Camila (@camila123): Oi, pessoal!"
    record = b.chat[0].to_record()
    assert record["timestamp"] == "2026-10-24T20:15:22-03:00"
    assert (record["nickname"], record["username"]) == ("Camila", "camila123")
    assert record["tiktok_timestamp"]


def test_comment_missing_fields(b):
    b.p.handle_comment(SimpleNamespace(content="sem usuário"))
    assert b.chat[0].display_text() == "[24/10/2026 20:15:22] Usuário não identificado: sem usuário"
    b.p.handle_comment(SimpleNamespace(content=""))
    assert len(b.chat) == 1


def test_duplicate_comment(b):
    for _ in range(2):
        b.p.handle_comment(fake.comment("a", "A", "oi", msg_id=77))
    assert len(b.chat) == 1


def test_common_gift(b):
    b.p.handle_gift(fake.gift("pedro123", "Pedro", 99, "Perfume", count=2, end=0, price=20, gift_type=2))
    assert b.gifts[0].display_text() == "[24/10/2026 20:15:22] Pedro (@pedro123): enviou Perfume × 2 — 40 moedas"
    assert b.stats() == (40, 1, 2)


def test_singular(b):
    b.p.handle_gift(fake.gift("maria_02", "Maria"))
    assert b.gifts[0].display_text() == "[24/10/2026 20:15:22] Maria (@maria_02): enviou Rose × 1 — 1 moeda"


def test_streak_counts_only_final(b):
    for n in range(1, 11):
        b.p.handle_gift(fake.gift("ana", "Ana", count=n, end=0, group=5))
    assert b.gifts == []
    b.p.handle_gift(fake.gift("ana", "Ana", count=10, end=1, group=5))
    assert b.stats() == (10, 1, 10)


def test_two_streaks_and_two_people(b):
    for who, group, total in (("ana", 1, 3), ("bia", 2, 5), ("ana", 3, 4)):
        b.p.handle_gift(fake.gift(who, who, count=1, end=0, group=group))
        b.p.handle_gift(fake.gift(who, who, count=total, end=1, group=group))
    assert b.stats() == (12, 3, 12)


def test_streaks_without_group_id(b):
    for _ in range(2):
        b.p.handle_gift(fake.gift("ana", "Ana", count=3, end=1, group=0))
    assert b.stats() == (6, 2, 6)


def test_duplicate_final_same_event_id_and_same_streak(b):
    b.p.handle_gift(fake.gift("ana", "Ana", count=3, group=5, msg_id=10))
    b.p.handle_gift(fake.gift("ana", "Ana", count=3, group=5, msg_id=10))
    b.p.handle_gift(fake.gift("ana", "Ana", count=3, group=5, msg_id=11))
    b.p.handle_gift(fake.gift("ana", "Ana", count=2, end=0, group=5, msg_id=12))
    b.p.flush_all()
    assert b.stats() == (3, 1, 3)


def test_lost_final_is_recovered_once(b):
    b.p.handle_gift(fake.gift("ana", "Ana", count=4, end=0, group=5))
    b.p.flush_stale_streaks()
    assert not b.gifts
    b.clock += STREAK_TIMEOUT + 1
    b.p.flush_stale_streaks()
    assert b.stats() == (4, 1, 4)
    b.p.handle_gift(fake.gift("ana", "Ana", count=6, end=1, group=5))   # final atrasado: só a diferença
    assert b.stats() == (6, 2, 6)


def test_session_end_flushes_streak(b):
    b.p.handle_gift(fake.gift("ana", "Ana", count=7, end=0, group=5))
    b.p.flush_all()
    assert b.stats() == (7, 1, 7)


def test_unknown_price_is_never_invented(b):
    b.p.handle_gift(fake.gift("ana", "Ana", 321, "Novo", price=0))
    assert "valor não informado" in b.gifts[0].display_text()
    assert b.gifts[0].to_record()["diamond_total"] is None
    assert b.stats() == (0, 1, 1)


def test_gift_without_details(b):
    b.p.handle_gift(fake.gift("ana", "Ana", 321, gift_type=None, count=2))
    assert "Presente #321 × 2" in b.gifts[0].display_text()


@pytest.mark.parametrize("raw", ["nome", "@nome", "  @ nome ", "https://www.tiktok.com/@nome/live?x=1",
                                 "tiktok.com/@nome"])
def test_usernames(raw):
    assert clean_username(raw) == "nome"
