"""Poderes da batalha: quem usou, a favor de quem, e a cena que o mascote faz."""
import re

import fake_tiktok as fake
import pytest

from services import mascot, mascot_rig
from services.battle_powers import read_power
from services.config_store import Config, ConfigStore
from services.event_processor import EventProcessor
from services.overlay_page import PAGE
from test_overlay import Listener, window  # noqa: F401


@pytest.mark.parametrize("event, kind", [
    (lambda: fake.power(2, "pm_mt_boost_crit_name"), "luva"),            # como veio numa batalha de verdade
    (lambda: fake.power(12), "luva"), (lambda: fake.power(3), "nevoa"), (lambda: fake.power(6), "martelo"),
    (lambda: fake.power(8), "musica"), (lambda: fake.card(10), "raio"), (lambda: fake.card(11), "raio"),
    (lambda: fake.power(7, "pm_mt_song_surge_name"), "musica"),          # o nome diz mais do que o tipo
    (lambda: fake.power(2, "pm_mt_song_surge_name"), "musica"),
    (lambda: fake.new_power("pm_mt_song_surge_name"), "musica"),         # tipo que a biblioteca ainda não conhece
    (lambda: fake.power(7), None), (lambda: fake.new_power("pm_mt_segredo"), None),
    (lambda: fake.power(5), None),                                       # tempo extra não tem cena
    (lambda: fake.power(6, communityHeartMeInfo={}), None)])             # efeito do Coração em Mim, não é o martelo
def test_reads_each_power(event, kind):
    found = read_power(event())
    assert (found.kind if found else None) == kind
    assert found is None or (found.helped, found.who, found.battle_id) == (11, "Paulo", "900")


def test_broken_power_is_ignored():
    event = fake.new_power("pm_mt_song_surge_name")
    event._unknown_fields = event._unknown_fields[:-9]
    assert read_power(event) is None
    assert read_power(fake.card(1)) is None and read_power(fake.card(4)) is None and read_power(fake.card(3)) is None
    assert read_power(fake.card(10)).multiple == 0 and read_power(fake.card(11)).multiple == 2       # só o do 3º lugar é sabido


def test_only_powers_that_help_this_live():
    used = []
    p = EventProcessor("s", "live_exemplo", lambda m: None, lambda g: None, on_power=lambda power: used.append(power.kind))
    p.handle_card(fake.power(2))                                         # ainda não sabe de quem é a live
    p.handle_battle(fake.battle(4))
    p.handle_card(fake.power(2, to=22))                                  # a favor do adversário
    p.handle_card(fake.power(3, to=0))                                   # não disse de quem
    assert used == []
    p.handle_card(fake.power(2, msg_id=5))
    p.handle_card(fake.power(2, msg_id=5))                               # repetido
    p.handle_card(fake.card(11, to=11))
    # O martelo diz de quem partiu e quem levou: vale quem usou.
    pair = lambda source, target: [{"sourceAnchorId": str(source), "targetAnchorId": str(target)}]  # noqa: E731
    p.handle_card(fake.power(6, to=22, affectedAnchorPairs=pair(11, 22)))
    p.handle_card(fake.power(6, to=11, affectedAnchorPairs=pair(22, 11)))
    assert used == ["luva", "raio", "martelo"]
    p.handle_battle(fake.battle(5, scores=(9, 2)))
    p.handle_card(fake.power(6))                                         # depois do fim, na hora do castigo
    assert used[-1] == "martelo" and len(used) == 4


def test_scenes_match_the_engine():
    found = re.search(r"^const PODER = \{$(.*?)\}\]\};$", mascot_rig.ENGINE, re.M | re.S).group(1)
    engine = {key: float(seconds) for key, seconds in re.findall(r"^  (\w+): \[([\d.]+), t => \{", found, re.M)}
    assert engine == {key: seconds for key, (_name, seconds, _t, _d) in mascot.POWERS.items()}
    assert not set(mascot.POWERS) & (set(mascot.FACES) | set(mascot.HABITS))
    c = Config()
    assert mascot.power(c, "luva", "Ana") == {"face": "luva", "text": "Ana mandou a luva!", "detail": "Presente pode valer 5x",
                                              "seconds": 7.7, "key": "", "power": True}
    assert mascot.power(c, "raio", "", 2)["detail"] == "Valendo 2x" and mascot.power(c, "raio")["text"] == "Alguém mandou o raio!"
    c.mascot_powers_off, c.mascot_bubble = ["luva", "sumiu"], False
    assert mascot.power(c, "luva") is None and mascot.power(c, "luva", test=True)["text"] == ""
    assert mascot.power(c, "nevoa")["detail"] == "" and mascot.power(c, "sumiu", test=True) is None
    c.mascot_powers_off = "luva"                                         # arquivo estragado: ficam todos
    assert mascot.powers_on(c) == list(mascot.POWERS)
    assert mascot.reaction(c, "win")["result"] and "result" not in mascot.reaction(c, "gift")
    assert "if (r.power) {" in PAGE and "if (r.result) {" in PAGE


def test_mascot_plays_the_power_on_air(window, server, wait):  # noqa: F811
    window.open_overlay_page()
    page = window.overlay_page
    page.piece_buttons["mascote"].click()
    page.enabled.setChecked(True)
    on_air = Listener(window.config.overlay_port)
    assert wait(lambda: on_air.last("estado") is not None)
    faces = lambda: [r["face"] for r in on_air.all("reacao")]  # noqa: E731
    panel = page.mascot
    assert list(panel.power_checks) == list(mascot.POWERS) and all(c.isChecked() for c in panel.power_checks.values())
    panel.power_checks["nevoa"].setChecked(False)
    assert ConfigStore(window.store.path).config.mascot_powers_off == ["nevoa"]
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.battle(4))
    assert wait(lambda: window.rival.state == "connected" and server.connections == 2)
    # As duas lives recebem os mesmos avisos; ele só faz uma vez, e só os do seu lado.
    server.send(fake.power(2, to=22, who="Rival"), fake.power(3, who="Bia"), fake.power(2, "pm_mt_boost_crit_name", who="Bia"))
    assert wait(lambda: "luva" in faces())
    server.send(fake.battle(5, scores=(9, 2)), fake.comment("ana", "Ana", "acabou"))
    assert wait(lambda: "festa" in faces())
    assert faces().count("luva") == 1 and "nevoa" not in faces()
    shown = next(r for r in on_air.all("reacao") if r["face"] == "luva")
    assert shown["text"] == "Bia mandou a luva!" and shown["power"]
    panel.power_buttons["nevoa"].click()                                 # desligado também pode ser visto no botão, sem balão na live
    assert wait(lambda: "nevoa" in faces())
    assert on_air.last("reacao")["text"] == ""
