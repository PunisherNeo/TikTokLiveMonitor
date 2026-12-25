"""A peça "Batalha" do overlay: as duas fotos, os pontos ao vivo e as vitórias da série."""
from dataclasses import replace

import fake_tiktok as fake
import httpx
from PySide6.QtGui import QColor

from services.battle_series import BattleSeries
from services.config_store import Config, ConfigStore
from services.overlay import battle_state, example_battle, piece_size
from test_overlay import Listener, window  # noqa: F401

ME, RIVAL = "https://p16.tiktok/eu.webp?x-expires=1", "https://p16.tiktok/rival.webp?x-expires=2"


def test_what_goes_to_the_page():
    c = Config()
    assert battle_state(c, None) is None
    data = battle_state(c, example_battle(10, 25))
    assert (data["mine"], data["theirs"], data["ended"], data["layout"], data["names"]) == (10, 25, False, "fotos", False)
    assert (data["width"], data["height"]) == piece_size("batalha", c) == (700, 335)
    assert data["me"]["photo"].startswith("/arte/") and data["rival"]["more"] == 0 and data["colors"] == ["#FF4F7B", "#38B6FF"]
    c.overlay_battle_layout, c.overlay_battle_mine = "linha", "vermelho"           # arquivo mexido à mão
    data = battle_state(c, example_battle(ended=True))
    assert data["layout"] == "linha" and data["width"] == 900 and data["ended"] and data["colors"][0].startswith("#")


def test_series_against_the_same_opponent():
    series = BattleSeries()

    def play(number, mine, theirs, best=3, rival=2):
        battle = example_battle(mine, theirs, number=number)
        battle = replace(battle, opponents=(replace(battle.opponent, user_id=rival),))
        series.follow(replace(battle, phase="start"), best)
        for _again in range(2):                                         # o TikTok pode avisar o fim duas vezes
            series.follow(replace(battle, phase="end"), best)
        return series.mine, series.theirs

    assert [play(1, 10, 5), play(2, 5, 10), play(3, 7, 7), play(4, 9, 1)] == [(1, 0), (1, 1), (1, 1), (2, 1)]
    assert series.decided(3) and not series.decided(5) and not series.decided(0)
    assert play(5, 1, 9) == (0, 1)                                      # a série fechou: a seguinte é outra
    assert play(6, 9, 1, rival=3) == (1, 0)                             # outro oponente
    assert [play(n, 9, 1, best=0, rival=3) for n in (7, 8, 9)] == [(2, 0), (3, 0), (4, 0)]
    c = Config()
    assert battle_state(c, example_battle(), wins=(2, 1))["wins"] is None and piece_size("batalha", c) == (700, 335)
    c.overlay_battle_wins, c.overlay_battle_best_of = True, 5
    assert battle_state(c, example_battle(), wins=(2, 1))["wins"] == {"mine": 2, "theirs": 1, "best": 5}
    c.overlay_battle_best_of = 4                                        # arquivo mexido à mão
    assert battle_state(c, example_battle())["wins"]["best"] == 3 and piece_size("batalha", c) == (700, 367)


def test_battle_goes_to_the_live(window, server, wait):  # noqa: F811
    window.overlay_page.enabled.setChecked(True)
    window.config.battle_auto = False
    live = Listener(window.config.overlay_port)
    assert "function batalha" in httpx.get(f"http://127.0.0.1:{window.config.overlay_port}/batalha").text
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    score = lambda: (live.last("estado") or {}).get("battle")
    assert score() is None
    server.send(fake.battle(4, rival=("Rival", "outra_live", fake.ROOM2, ["https://p16.tiktok/a.heic", RIVAL]), photo=[ME]))
    assert wait(lambda: score() is not None)
    first = score()
    assert (first["me"], first["mine"], first["theirs"]) == ({"name": "Eu", "photo": ME}, 0, 0)
    assert first["rival"] == {"name": "Rival", "photo": RIVAL, "more": 0}
    server.send(fake.armies(300, 120))
    assert wait(lambda: (score()["mine"], score()["theirs"]) == (300, 120))
    window.config.overlay_battle_hold = 3
    server.send(fake.battle(5, scores=(310, 500)))
    assert wait(lambda: score() and score()["ended"] and score()["theirs"] == 500)
    assert score()["id"] == first["id"] and score()["me"]["photo"] == ME
    server.send(fake.battle(4, battle_id=901))                          # outra em seguida: troca na hora e não some
    assert wait(lambda: score()["id"] == "901" and not score()["ended"])
    assert not window._battle_off_timer.isActive()
    server.send(fake.battle(5, battle_id=901, scores=(7, 7)))
    assert wait(lambda: score()["ended"] and window._battle_off_timer.isActive())
    window._battle_off_timer.start(0)
    assert wait(lambda: score() is None)


def test_wins_on_the_live(window, server, wait):  # noqa: F811
    page, c = window.overlay_page, window.config
    page.enabled.setChecked(True)
    c.battle_auto = False
    page.battle_wins.setChecked(True)
    page.battle_hold.setValue(0)                                        # até a próxima
    live = Listener(c.overlay_port)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    battle = lambda: (live.last("estado") or {}).get("battle") or {}
    server.send(fake.battle(4), fake.battle(5, scores=(90, 10)))
    assert wait(lambda: battle().get("ended") and battle()["wins"] == {"mine": 1, "theirs": 0, "best": 3})
    assert (page.wins_mine.value(), page.wins_theirs.value()) == (1, 0) and not window._battle_off_timer.isActive()
    page.wins_theirs.setValue(1)                                        # acerto à mão: uma que o programa não viu
    assert wait(lambda: battle()["wins"]["theirs"] == 1)
    server.send(fake.battle(4, battle_id=901), fake.battle(5, battle_id=901, scores=(10, 90)))
    assert wait(lambda: battle()["wins"] == {"mine": 1, "theirs": 2, "best": 3})
    server.send(fake.battle(4, battle_id=902))
    assert wait(lambda: battle()["id"] == "902" and battle()["wins"]["theirs"] == 0)
    page.wins_mine.setValue(2)
    page.wins_clear.click()
    assert wait(lambda: battle()["wins"] == {"mine": 0, "theirs": 0, "best": 3}) and page.wins_mine.value() == 0
    server.send(fake.battle(5, battle_id=902, scores=(3, 1)))
    assert wait(lambda: battle().get("ended"))
    window.connect_button.click()                                       # parou de monitorar: não fica preso na tela
    assert wait(lambda: window._battle_off_timer.isActive())


def test_options_and_preview(window, wait, monkeypatch):  # noqa: F811
    window.open_overlay_page()
    page, c = window.overlay_page, window.config
    page.piece_buttons["batalha"].click()
    shown = Listener(page.preview.server.port)
    battle = lambda: (shown.last("estado") or {}).get("battle")
    assert wait(lambda: battle() is not None) and page.battle_layout.isVisible() and not page.theme.isVisible()
    assert page.size_label.text().startswith("700 × 335") and page.link("batalha", False).endswith("/batalha")
    page.battle_layout.setCurrentIndex(page.battle_layout.findData("linha"))
    page.battle_names.setChecked(True)
    monkeypatch.setattr("ui.overlay_page.QColorDialog.getColor", lambda *_a: QColor("#22c55e"))
    page.battle_rival.click()
    assert wait(lambda: battle()["layout"] == "linha" and battle()["names"] and battle()["colors"][1] == "#22c55e")
    assert page.size_label.text().startswith("900 × 215") and not page.battle_best.isEnabled() and battle()["wins"] is None
    page.battle_wins.setChecked(True)
    page.battle_best.setCurrentIndex(page.battle_best.findData(5))
    assert page.battle_best.isEnabled() and wait(lambda: battle()["wins"] and battle()["wins"]["best"] == 5)
    saved = ConfigStore(window.store.path).config
    assert (saved.overlay_battle_layout, saved.overlay_battle_names, saved.overlay_battle_rival) == ("linha", True, "#22c55e")
    before = battle()["mine"] + battle()["theirs"]
    assert wait(lambda: battle()["mine"] + battle()["theirs"] > before)             # os pontos do exemplo andam sozinhos
    page.battle_replay.click()
    assert wait(lambda: battle()["ended"])
