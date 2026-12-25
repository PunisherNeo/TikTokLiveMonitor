"""Pote de presentes do overlay."""
import json

import fake_tiktok as fake
import pytest

from services.config_store import Config
from services.gift_jar import ROOM, GiftJar, radius, space
from services.live_session import SavedLive
from test_overlay import Listener, window  # noqa: F401


def test_bigger_gifts_fall_bigger():
    sizes = [radius(coins, 100) for coins in (1, 10, 100, 1000, 30000)]
    assert sizes == sorted(sizes) and sizes[0] == 13 and 27 < sizes[2] < 28 and sizes[-1] < 60
    assert radius(1, 200) == 26 and radius(0, 100) == 13


def test_fills_empties_and_counts():
    c, jar = Config(), GiftJar()
    fits = int(ROOM / space(1, 100)) + 1                           # rosas até encher
    first = jar.add("rosa", 1, 5, c)
    assert first == [{"img": "rosa", "r": 13.0, "n": 5, "drop": 0, "full": False, "coins": 5, "filled": 0}]
    messages = jar.add("rosa", 1, fits, c)                         # enche no meio do combo: o resto cai no pote novo
    assert [(m["n"], m["full"], m["filled"]) for m in messages] == [(fits - 5, True, 1), (5, False, 1)]
    assert len(jar) == 5 and jar.coins == fits + 5
    assert jar.snapshot(c) == {"images": ["rosa"], "items": [[0, 13.0]] * 5, "coins": fits + 5, "filled": 1}
    jar.add("rosa", 1, 100_000, c)                                 # chuva absurda: conta tudo sem travar
    assert jar.coins == fits + 5 + 100_000 and jar.filled < 5
    jar.clear()
    assert jar.snapshot(c) == {"images": [], "items": [], "coins": 0, "filled": 0}


def test_keeps_going_when_asked():
    c, jar = Config(), GiftJar()
    c.overlay_jar_full = "continuar"
    jar.add("rosa", 1, 150, c)
    before = len(jar)
    message, = jar.add("leão", 20_000, 3, c)
    assert not message["full"] and message["drop"] > 0 and len(jar) == before + 3 - message["drop"]
    assert jar.filled == 0 and jar.snapshot(c)["images"] == ["rosa", "leão"]
    c.overlay_jar_size = 200                                       # presentes maiores: não cabem mais todos
    jar.fit(c)
    assert sum(space(coins, 200) for _i, coins in jar._items) <= ROOM


def test_survives_a_power_cut():
    c, jar, again = Config(), GiftJar(), GiftJar()
    jar.add("rosa", 1, 4, c)
    jar.add("leão", 500, 1, c)
    again.restore(json.loads(json.dumps(jar.dump())))
    assert again.snapshot(c) == jar.snapshot(c)
    for bad in ({}, {"items": [["x"]]}, {"items": 3}, {"coins": "muitas"}):
        again.restore(bad)
        assert len(again) == 0 and again.coins == 0


@pytest.fixture
def live(window, server, wait):  # noqa: F811
    window.overlay_page.enabled.setChecked(True)
    listener = Listener(window.config.overlay_port)
    assert wait(lambda: listener.last("pote") is not None)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    return listener


ROSE = "https://p16.tiktok/rosa.png"


def test_live_gifts_fall_in_the_jar(window, server, wait, live):  # noqa: F811
    assert live.last("pote")["items"] == []
    for n in (1, 4, 6):                                            # combo: só as unidades novas caem
        server.send(fake.gift("ana", "Ana", count=n, end=int(n == 6), group=4, image=ROSE))
    assert wait(lambda: [d["n"] for d in live.all("cai")] == [1, 3, 2])
    assert live.last("cai")["img"] == ROSE and live.last("cai")["coins"] == 6
    late = Listener(window.config.overlay_port)                    # o OBS recarregou a fonte: o pote volta cheio
    assert wait(lambda: late.last("pote") is not None)
    assert late.last("pote")["items"] == [[0, 13.0]] * 6 and late.all("cai") == []

    window.open_overlay_page()
    page = window.overlay_page
    page.piece_buttons["pote"].click()
    assert page.jar_size.isVisible() and not page.theme.isVisible() and page.size_label.text().startswith("500 × 700")
    page.jar_size.setValue(150)                                    # muda na hora, com a pilha refeita
    assert wait(lambda: live.last("pote")["items"] == [[0, 19.5]] * 6)
    page.jar_title.setText("Doces")
    page.jar_min.setValue(10)
    assert wait(lambda: live.last("estado")["jar"]["title"] == "Doces")
    server.send(fake.gift("bia", "Bia", gift_type=2, price=5), fake.gift("bia", "Bia", gift_type=2, price=10, name="Bolo", gift_id=6003))
    assert wait(lambda: live.last("cai")["coins"] == 16)
    assert live.last("cai")["img"] == "Bolo"                       # sem imagem: a página desenha um docinho
    window._keep_live(finished=True)
    saved = SavedLive.from_json(window.live_file.path.read_text("utf-8"))
    assert saved.jar["coins"] == 16 and len(saved.jar["items"]) == 7
    page.jar_empty.click()
    assert wait(lambda: live.last("pote") == {"images": [], "items": [], "coins": 0, "filled": 0})
    assert len(window.jar) == 0


def test_full_jar_and_example(window, server, wait, live):  # noqa: F811
    server.send(fake.gift("ana", "Ana", gift_type=2, price=1, count=200))
    assert wait(lambda: any(d["full"] for d in live.all("cai")))
    assert wait(lambda: any(r["text"] == "Enchemos o pote!" for r in live.all("reacao")))
    left, coins = len(window.jar), window.jar.coins
    window.show_overlay_example()                                  # teste na live: não mexe no pote de verdade
    assert wait(lambda: live.last("cai")["coins"] != coins)
    window._end_overlay_example()
    assert wait(lambda: len(live.last("pote")["items"]) == left and live.last("pote")["coins"] == coins)


def test_new_live_starts_empty(window, server, wait, live):  # noqa: F811
    server.send(fake.gift("ana", "Ana", count=3))
    assert wait(lambda: len(window.jar) == 3)
    window.connect_button.click()
    assert wait(lambda: window.monitor.state != "connected" and not window.monitor.active)
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    assert len(window.jar) == 0 and wait(lambda: live.last("pote")["items"] == [])


def test_preview_drops_examples(window, wait):  # noqa: F811
    window.open_overlay_page()
    page = window.overlay_page
    page.piece_buttons["pote"].click()
    shown = Listener(page.preview.server.port)
    assert wait(lambda: len(shown.all("cai")) >= 2)
    assert len(window.jar) == 0                                    # os exemplos ficam só na prévia
