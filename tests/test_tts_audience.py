"""Quem pode ser lido em voz alta: seguidores, super fãs e fã-clube (Heart Me) por nível."""
from datetime import datetime

import fake_tiktok as fake
import pytest

from models.events import GiftReceived, Identity
from services import tts
from services.config_store import Config
from services.event_processor import _identity
from services.likes import FanBook, FollowBook
from test_tts import fake_downloads, window  # noqa: F401


def club(level, status=1):
    return {"fansClub": {"data": {"clubName": "Fãs", "level": level, "userFansClubStatus": status}}}


def badge(scene, level="1"):
    return {"badgeList": [{"sceneType": scene, "privilegeLogExtra": {"level": str(level)}}]}


def who(**person):
    return _identity(fake.comment("ana", "Ana", "oi", **person))


def test_fan_level_from_every_place():
    assert who(**club(12)).fan_level == 12
    assert who(**club(12, status=2)).fan_level == 0                         # selo inativo
    assert who(fansClubInfo={"fansLevel": "7"}).fan_level == 7
    assert who(fansClubInfo={"fansLevel": "7", "isSleeping": True}).fan_level == 0
    assert who(**badge(10, 23)).fan_level == 23
    assert who(**badge(8, 40)).fan_level == 0                               # nível de presenteador é outra coisa
    assert who(follows=True).fan_level is None and who() is None
    only_fan = who(**club(3))
    assert not only_fan.follow_known and only_fan.describe() == "Fã-clube nível 3"
    book = FollowBook()
    book.learn("ana", only_fan)
    assert book.follows("ana") is None                                      # não vira "não segue"


def test_super_fan():
    assert who(**badge(4)).subscriber and who(**badge(7)).subscriber
    assert who(subscribeInfo={"isSubscribedToAnchor": True}).subscriber
    assert not who(**badge(10, 9)).subscriber


def test_fan_book():
    book = FanBook()
    book.learn("Ana", Identity(fan_level=5))
    book.learn("ana", Identity(subscriber=True))                            # mensagem sem o nível: vale o que se sabia
    assert book.level("ANA") == 5 and book.super_fan("ana") and book.level("bia") == 0
    now = datetime.now().astimezone()
    book.gift(GiftReceived(now, "s", "l", "Bia", "bia", 5655, "Rose", 1, 1))
    assert book.level("bia") == 0
    book.gift(GiftReceived(now, "s", "l", "Bia", "bia", 7934, "Heart Me", 1, 1, identity=Identity(fan_level=0)))
    assert book.level("bia") == 1


def test_groups():
    c = Config()
    assert tts.may_be_read(c, None, False, 0) and tts.audience_text(c) == "todo mundo"
    c.tts_everyone = False
    assert tts.may_be_read(c, True, False, 0) and not tts.may_be_read(c, None, True, 50)
    c.tts_followers, c.tts_superfans, c.tts_fans, c.tts_fan_level = False, True, True, 5
    assert tts.may_be_read(c, False, True, 0) and tts.may_be_read(c, False, False, 5)
    assert not tts.may_be_read(c, True, False, 4)
    assert tts.audience_text(c) == "super fãs ou fã-clube nível 5+"
    c.tts_superfans = c.tts_fans = False
    assert tts.audience_text(c) == "" and not tts.may_be_read(c, True, True, 50)


def test_live_reads_only_the_chosen(window, server, wait, monkeypatch):  # noqa: F811
    page, said, logs = window.tts_page, [], []
    monkeypatch.setattr(window.tts, "speak", lambda voice, text, *a: said.append(text) or True)
    window.monitor.log.connect(lambda level, text: logs.append(text))
    window.config.tts_voice = tts.GOOGLE.key
    page.enabled.setChecked(True)
    page.prefix.setText("")
    page.read_name.setChecked(False)
    assert not page.followers.isEnabled()
    page.everyone.setChecked(False)
    page.followers.setChecked(False)
    page.fans.setChecked(True)
    page.fan_level.setValue(5)
    assert page.fan_level.isEnabled() and "fã-clube nível 5+" in page.status.text()
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.comment("ana", "Ana", "um", **club(5)), fake.comment("bia", "Bia", "dois", **club(4)),
                fake.comment("caio", "Caio", "três", follows=True), fake.comment("live_exemplo", "Eu", "quatro"),
                fake.comment("ana", "Ana", "cinco"))
    assert wait(lambda: len(said) == 3)
    assert said == ["um", "quatro", "cinco"]
    assert sum("só vale para fã-clube nível 5+" in text for text in logs) == 1
    page.fan_level.setValue(1)
    server.send(fake.gift("dani", "Dani", gift_id=7934, name="Heart Me"), fake.comment("dani", "Dani", "seis"))
    assert wait(lambda: said[-1] == "seis")
