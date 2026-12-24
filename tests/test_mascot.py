"""Mascote do overlay: guarda-roupa, visuais salvos e reações ao que acontece na live."""
import random

import fake_tiktok as fake
import httpx
import pytest

from services import mascot
from services.config_store import Config, ConfigStore
from services.paths import resource_path
from test_overlay import Listener, window  # noqa: F401


def test_every_piece_has_its_art():
    for path in mascot.art().values():
        assert resource_path(path).stat().st_size > 3000, path
    names = [f"cara-{face}" for face in mascot.FACES] + [f"{slot}-{item}" for slot, (_n, items) in mascot.SLOTS.items()
                                                         for item in items]
    assert all(resource_path(mascot.thumbnail(name)).exists() for name in names)
    assert all(face in mascot.FACES for _n, face, _t, _d in mascot.EVENTS.values())
    assert all(mascot.clean_look(look) == look for look in mascot.READY.values())


def test_look_and_reactions_survive_bad_settings():
    assert mascot.clean_look({"cabeca": {"item": "natal", "hue": 400}, "rosto": {"item": "sumiu"}, "asa": {"item": "x"},
                              "roupa": "moletom", "costas": {"item": "capa", "hue": "azul"}}) == \
        {"cabeca": {"item": "natal", "hue": 40}, "costas": {"item": "capa", "hue": 0}}
    assert mascot.clean_look(None) == {}
    random.seed(3)
    assert all(mascot.clean_look(look) == look for look in (mascot.random_look() for _ in range(50)))
    c = Config()
    assert mascot.reaction(c, "gift", "Ana", "Rosa ×5", "k") == {
        "face": "feliz", "text": "Valeu, Ana!", "detail": "Rosa ×5", "seconds": 5, "key": "k"}
    assert mascot.reaction(c, "lose")["detail"] == "Bora pra próxima!"
    c.mascot_reactions = {"gift": {"face": ""}, "win": {"face": "voando"}, "lose": {"face": "bravo"}}
    c.mascot_bubble = False
    assert mascot.reaction(c, "gift", "Ana") is None
    assert mascot.reaction(c, "win")["face"] == "festa" and mascot.reaction(c, "lose")["face"] == "bravo"
    assert mascot.reaction(c, "win")["text"] == "" == mascot.reaction(c, "lose")["detail"]


def test_wardrobe(window, wait, monkeypatch):  # noqa: F811
    window.open_overlay_page()
    page, c = window.overlay_page, window.config
    panel = page.mascot
    page.piece_buttons["mascote"].click()
    assert panel.isVisible() and not page.theme.isVisible() and page.size_label.text().startswith("500 × 700")
    assert page.link("mascote", False).endswith("/mascote")
    shown = Listener(page.preview.server.port)
    assert wait(lambda: shown.last("estado") is not None)
    base = f"http://127.0.0.1:{page.preview.server.port}"
    assert "function reagir" in httpx.get(f"{base}/mascote").text
    assert httpx.get(f"{base}/arte/m-cabeca-natal.webp").headers["content-type"] == "image/webp"
    panel.item_buttons["cabeca"]["coroa"].click()
    panel.hue.setValue(120)
    panel.slot_buttons["roupa"].click()
    assert not panel.hue.isEnabled() and panel.hue.value() == 0
    panel.item_buttons["roupa"]["camisa"].click()
    look = {"cabeca": {"item": "coroa", "hue": 120}, "roupa": {"item": "camisa", "hue": 0}}
    assert wait(lambda: shown.last("estado")["mascot"]["look"] == look)
    assert panel.looks.currentText() == "Personalizado" and panel.delete.isHidden()

    monkeypatch.setattr("ui.mascot_panel.QInputDialog.getText", lambda *a: ("  Meu   rei ", True))
    panel.save.click()
    assert panel.looks.currentText() == "Meu rei (seu)" and not panel.delete.isHidden()
    panel.looks.setCurrentIndex(panel.looks.findData("Natal"))
    panel.looks.activated.emit(panel.looks.currentIndex())
    assert c.mascot_look["cabeca"]["item"] == "natal" and panel.item_buttons["roupa"]["sueter"].isChecked()
    again = ConfigStore(window.store.path).config
    assert again.mascot_looks == {"Meu rei": look} and again.mascot_look == c.mascot_look
    panel.looks.setCurrentIndex(panel.looks.findData("own:Meu rei"))
    panel.looks.activated.emit(panel.looks.currentIndex())
    assert c.mascot_look == look
    panel.delete.click()
    assert c.mascot_looks == {} and panel.looks.currentText() == "Personalizado" and c.mascot_look == look
    panel.item_buttons["roupa"][""].click()
    panel.dice.click()
    assert mascot.clean_look(c.mascot_look) == c.mascot_look

    box = panel.face_boxes["lose"]
    box.setCurrentIndex(box.findData("bravo"))                          # trocar já mostra na prévia
    assert wait(lambda: (shown.last("reacao") or {}).get("face") == "bravo")
    assert ConfigStore(window.store.path).config.mascot_reactions == {"lose": {"face": "bravo"}}
    page.piece_buttons["tudo"].click()
    assert panel.isHidden() and page.theme.isVisible()


@pytest.fixture
def live(window, server, wait):  # noqa: F811
    window.overlay_page.enabled.setChecked(True)
    window.config.mascot_big_gift = 50
    listener = Listener(window.config.overlay_port)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    return listener


def test_reacts_to_gifts_and_followers(window, server, wait, live):  # noqa: F811
    for n in (1, 2, 60):                                                # o combo cresce até virar presente grande
        server.send(fake.gift("ana", "Ana", count=n, end=int(n == 60), group=4))
    server.send(fake.follow("bia", "Bia"), fake.share("caio", "Caio"))
    assert wait(lambda: len(live.all("reacao")) == 5)
    seen = [(r["face"], r["text"], r["detail"]) for r in live.all("reacao")]
    assert seen[:3] == [("feliz", "Valeu, Ana!", "Rose"), ("feliz", "Valeu, Ana!", "Rose ×2"),
                        ("festa", "UAU! Valeu, Ana!", "Rose ×60")]
    assert len({r["key"] for r in live.all("reacao")[:3]}) == 1         # a página só atualiza o balão
    assert {"Oi, Bia!", "Valeu, Caio!"} == {text for _f, text, _d in seen[3:]}


def test_celebrates_the_goal_once(window, server, wait, live):  # noqa: F811
    page = window.overlay_page
    page.goal_target.setValue(100)
    window.config.mascot_reactions = {"gift": {"face": ""}, "big": {"face": ""}}
    server.send(fake.gift("ana", "Ana", price=60, gift_type=2))
    assert wait(lambda: live.last("estado")["goal"]["value"] == 60)
    assert live.all("reacao") == []
    server.send(fake.gift("ana", "Ana", price=60, gift_type=2))
    assert wait(lambda: [r["text"] for r in live.all("reacao")] == ["Batemos a meta!"])
    server.send(fake.gift("ana", "Ana", price=60, gift_type=2))
    assert wait(lambda: live.last("estado")["goal"]["value"] == 180)
    page.goal_target.setValue(150)                                      # mudar a meta não é bater
    assert wait(lambda: live.last("estado")["goal"]["target"] == 150)
    wait(lambda: False, timeout=.4)
    assert len(live.all("reacao")) == 1


def test_reacts_to_the_battle(window, server, wait, live):  # noqa: F811
    window.config.battle_auto = False
    server.send(fake.battle(4))
    server.send(fake.armies(300, 120))
    server.send(fake.battle(5, scores=(300, 120)))
    assert wait(lambda: [r["text"] for r in live.all("reacao")] == ["Bora pra batalha!", "Ganhamos a batalha!"])
    server.send(fake.battle(4, battle_id=901))
    server.send(fake.battle(5, battle_id=901, scores=(10, 90)))
    assert wait(lambda: live.last("reacao")["face"] == "triste")
