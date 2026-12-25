"""Pote de presentes do overlay."""
import json

import fake_tiktok as fake
import pytest
from PySide6.QtGui import QColor

from services.config_store import Config, ConfigStore
from services.gift_jar import BRIM, FLOOR, ROOM, GiftJar, jar_state, radius, space
from services.jar_page import CSS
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
    assert first == [{"img": "rosa", "r": 13.0, "n": 5, "drop": 0, "full": False, "over": False, "coins": 5, "filled": 0}]
    messages = jar.add("rosa", 1, fits, c)                         # enche no meio do combo: o resto cai no pote novo
    assert [(m["n"], m["full"], m["filled"]) for m in messages] == [(fits - 5, True, 1), (5, False, 1)]
    assert len(jar) == 5 and jar.coins == fits + 5
    assert jar.snapshot(c) == {"images": ["rosa"], "items": [[0, 13.0]] * 5, "outside": [], "coins": fits + 5,
                               "filled": 1}
    jar.add("rosa", 1, 100_000, c)                                 # chuva absurda: conta tudo sem travar
    assert jar.coins == fits + 5 + 100_000 and jar.filled < 5
    jar.clear()
    assert jar.snapshot(c) == {"images": [], "items": [], "outside": [], "coins": 0, "filled": 0}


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


def test_spills_over_the_rim():
    """Transbordar: o pote fica cheio até a borda, os novos caem para fora e o chão não acumula sem fim."""
    c, jar = Config(), GiftJar()
    c.overlay_jar_full = "transbordar"
    fits = int(BRIM / space(1, 100))
    messages = jar.add("rosa", 1, fits + 4, c)
    assert [(m["n"], m["full"], m["over"], m["drop"]) for m in messages] == [(fits + 1, True, True, 0), (3, False, False, 0)]
    shot = jar.snapshot(c)
    assert (len(shot["items"]), len(shot["outside"]), jar.filled, len(jar)) == (fits, 4, 1, fits + 4)
    assert not any(m["full"] for m in jar.add("rosa", 1, 300, c))      # comemora só na primeira vez
    assert sum(space(coins, 100) for _i, coins in jar._outside) <= FLOOR and len(jar.snapshot(c)["items"]) == fits
    again = GiftJar()
    again.restore(json.loads(json.dumps(jar.dump())))
    assert again.snapshot(c) == jar.snapshot(c)
    c.overlay_jar_full = "esvaziar"                                # mudou de ideia: o chão é limpo e o pote volta ao nível normal
    jar.fit(c)
    assert jar.snapshot(c)["outside"] == [] and sum(space(coins, 100) for _i, coins in jar._items) <= ROOM
    example = GiftJar()
    example.almost_full([("rosa", 1), ("perfume", 20), ("leão", 30_000)], c)
    assert BRIM * .8 < sum(space(coins, 100) for _i, coins in example._items) < BRIM


def test_notice_survives_bad_settings():
    c = Config()
    assert [jar_state(c)[k] for k in ("notice", "notice_font", "notice_color")] == ["Pote cheio!", "Fredoka", "#FFD35C"]
    c.overlay_jar_notice, c.overlay_jar_notice_font, c.overlay_jar_notice_color = "  Encheu! ", "", "url(x)"
    assert [jar_state(c)[k] for k in ("notice", "notice_font", "notice_color")] == ["Encheu!", "Fredoka", "#FFD35C"]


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
    assert wait(lambda: live.last("pote") == {"images": [], "items": [], "outside": [], "coins": 0, "filled": 0})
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


def test_notice_options_and_overflow_preview(window, wait, monkeypatch):  # noqa: F811
    window.open_overlay_page()
    page, c = window.overlay_page, window.config
    page.piece_buttons["pote"].click()
    shown = Listener(page.preview.server.port)
    assert wait(lambda: shown.last("estado") is not None)
    assert page.jar_notice.isVisible() and page.jar_notice_font.currentData() == "Fredoka"
    page.jar_notice.setText("Encheu, gente!")
    page.jar_notice_font.setCurrentIndex(page.jar_notice_font.findData("Grandstander"))
    monkeypatch.setattr("ui.overlay_page.QColorDialog.getColor", lambda *a: QColor("#ff4d8d"))
    page.jar_notice_color.click()
    assert wait(lambda: shown.last("estado")["jar"]["notice_color"] == "#ff4d8d")
    assert (shown.last("estado")["jar"]["notice"], shown.last("estado")["jar"]["notice_font"]) == ("Encheu, gente!", "Grandstander")
    assert wait(lambda: shown.last("avisopote") is not None)            # mudou: a prévia já mostra o aviso
    saved = ConfigStore(window.store.path).config
    assert (saved.overlay_jar_notice, saved.overlay_jar_notice_color) == ("Encheu, gente!", "#ff4d8d")
    page.jar_full.setCurrentIndex(page.jar_full.findData("transbordar"))
    assert c.overlay_jar_full == "transbordar"
    assert wait(lambda: shown.last("estado")["jar"]["mode"] == "transbordar" and len(shown.last("pote")["items"]) > 50)
    assert wait(lambda: any(d["over"] for d in shown.all("cai")), timeout=20)
    page.piece_buttons["tudo"].click()
    assert not page.jar_notice.isVisible()


def test_no_style_paints_the_notice_black():
    """O aviso tem a sua própria sombra: a dos estilos Clean e Ano Novo cobria a cor das letras."""
    rule = CSS.split("#pote .aviso2 {", 1)[1].split("}", 1)[0]
    assert "text-shadow:" in rule and "color: var(--aviso" in rule and "background-clip" not in CSS


def test_preview_drops_examples(window, wait):  # noqa: F811
    window.open_overlay_page()
    page = window.overlay_page
    page.piece_buttons["pote"].click()
    shown = Listener(page.preview.server.port)
    assert wait(lambda: len(shown.all("cai")) >= 2)
    assert len(window.jar) == 0                                    # os exemplos ficam só na prévia
