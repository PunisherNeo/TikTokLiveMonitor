"""Mascote do overlay: guarda-roupa, visuais salvos e reações ao que acontece na live."""
import json
import random
import re

import fake_tiktok as fake
import httpx
import pytest
from PySide6.QtGui import QColor

from services import mascot, mascot_rig
from services.config_store import Config, ConfigStore
from services.overlay_page import PAGE
from services.paths import resource_path
from test_overlay import Listener, window  # noqa: F401


def test_every_piece_has_its_art():
    for path in mascot.art().values():
        assert resource_path(path).stat().st_size > 500, path
    names = [f"{slot}-{item}" for slot, (_n, items) in mascot.SLOTS.items() for item in items]
    assert all(resource_path(mascot.thumbnail(name)).exists() for name in names)
    assert all(resource_path(mascot.face_thumbnail(face)).exists() for face in mascot.FACES)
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


def test_item_colors():
    assert {slot: list(tints) for slot, tints in mascot.TINTS.items()} == {slot: list(items) for slot, (_n, items) in mascot.SLOTS.items()}
    look = mascot.clean_look({"cabeca": {"item": "natal", "hue": 90, "color": "#00FF7F"}, "rosto": {"item": "redondos", "hue": 0, "color": "verde"}})
    assert look == {"cabeca": {"item": "natal", "hue": 0, "color": "#00ff7f"}, "rosto": {"item": "redondos", "hue": 0}}
    assert mascot.item_color("cabeca", look["cabeca"]) == "#00ff7f"
    assert mascot.item_color("costas", {"item": "capa", "hue": 0}) == mascot.TINTS["costas"]["capa"]
    r, g, b = (int(mascot.item_color("costas", {"item": "capa", "hue": 120})[i:i + 2], 16) for i in (1, 3, 5))
    assert g > r and g > b                                               # vermelho girado 120 graus é verde
    for name in ("fotoCor", "pintaItem"):                                # o desenho vivo e a foto usam a mesma pintura
        assert PAGE.count(f"function {name}(") == 1
    assert PAGE.count('fotoCor("m-" + arquivo, u.base, u.color)') == 2


def test_bubble_stays_close_to_the_head():
    """O balão mede o chapéu na própria imagem (medeChapeu); sem chapéu, fica logo acima das orelhas."""
    assert 'medeChapeu(m.look.cabeca ? m.look.cabeca.item : "")' in PAGE and "Math.max(22.7, boneco.topo + 1.2)" in PAGE
    assert all(f"m-cabeca-{item}.webp" in mascot.art() for item in mascot.SLOTS["cabeca"][1])


def test_helmets_hide_the_ears():
    helmets = [item for item in mascot.SLOTS["cabeca"][1] if item.startswith("capacete")]
    assert helmets == ["capacete", "capacete-orelhas"]                   # ehCapacete, na página, vale para os dois
    assert 'u.item.startsWith("capacete")' in PAGE and PAGE.count("const CASCO = ") == 1
    assert "m-capacete-so-orelhas.webp" in mascot.art()                  # as que voltam por cima, no segundo
    assert 'fotoArte("m-capacete-so-orelhas")' in PAGE and 'l.push(["capacete-so-orelhas"])' in PAGE


def test_new_mascot_knows_every_face_and_eye():
    """O motor atua em todas as expressões e tem as medidas dos dois olhos."""
    for face in mascot.FACES:
        assert re.search(rf"^  {face}\(t\) {{", mascot_rig.ENGINE, re.M), face
    eyes = json.loads(mascot_rig.EYES)
    assert len(eyes) == 2 and all(len(eye["topo"]) == len(eye["base"]) == 65 for eye in eyes)
    assert "/*EYES*/" not in PAGE and "/*PIECES*/" not in PAGE and "function gatoVivo" in PAGE
    # a conta do movimento nunca divide por um tempo zero (dois quadros no mesmo instante)
    assert "if (!(sobra > 1 / 1000)) return;" in mascot_rig.ENGINE


def test_only_one_mascot(window, wait, monkeypatch):  # noqa: F811
    """O V1 saiu: configurações antigas que o usavam passam para o gatinho de agora, com as mesmas roupas."""
    path = window.store.path
    look = {"cabeca": {"item": "natal", "hue": 40}}
    path.write_text(json.dumps({"mascot_version": "v1", "mascot_look": look, "mascot_sleep": 9}), encoding="utf-8")
    old = ConfigStore(path)
    assert not hasattr(old.config, "mascot_version") and old.config.mascot_look == look and old.config.mascot_sleep == 9
    assert mascot.mascot_state(old.config) == {"look": look, "sleep": 9, "habits": list(mascot.HABITS), "every": 120}
    old.save()
    assert "mascot_version" not in json.loads(path.read_text(encoding="utf-8"))
    assert not [name for name in mascot.art() if name.startswith("m-cara-")] and "poeVersao" not in PAGE
    # a página avisa quando o desenho vivo não rodou e ficou a foto
    window.open_overlay_page()
    base = f"http://127.0.0.1:{window.overlay_page.preview.server.port}"
    notes = []
    monkeypatch.setattr("services.overlay.logger.warning", lambda text, *args: notes.append(text % args))
    assert httpx.get(f"{base}/mascote-parado/lento").status_code == 204
    assert httpx.get(f"{base}/mascote-parado/qualquer").status_code == 204
    assert "lento demais" in notes[0] and "motivo desconhecido" in notes[1]
    for name in ("m2-tronco", "m-parado-corpo", "m-parado-cabeca"):
        assert httpx.get(f"{base}/arte/{name}.webp").headers["content-type"] == "image/webp"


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
    asked = []
    monkeypatch.setattr("ui.mascot_panel.QColorDialog.getColor", lambda start, _parent, title: asked.append((start.name(), title)) or QColor("#3366CC"))
    panel.color.click()
    assert asked == [("#d6a94f", "Cor do item: Coroa")] and panel.color_reset.isEnabled()
    monkeypatch.setattr("ui.mascot_panel.QColorDialog.getColor", lambda *_a: QColor())       # cancelou: fica como estava
    panel.color.click()
    assert c.mascot_look["cabeca"]["color"] == "#3366cc"
    panel.slot_buttons["roupa"].click()
    assert not panel.color.isEnabled() and not panel.color_reset.isEnabled()
    panel.item_buttons["roupa"]["camisa"].click()
    look = {"cabeca": {"item": "coroa", "hue": 0, "color": "#3366cc"}, "roupa": {"item": "camisa", "hue": 0}}
    assert wait(lambda: shown.last("estado")["mascot"]["look"] == look | {"cabeca": look["cabeca"] | {"base": "#d6a94f"}})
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
    panel.slot_buttons["cabeca"].click()
    panel.color_reset.click()
    assert c.mascot_look["cabeca"] == {"item": "coroa", "hue": 0} and not panel.color_reset.isEnabled()
    panel.item_buttons["roupa"][""].click()
    panel.dice.click()
    assert mascot.clean_look(c.mascot_look) == c.mascot_look

    box = panel.face_boxes["lose"]
    box.setCurrentIndex(box.findData("bravo"))                          # trocar já mostra na prévia
    assert wait(lambda: (shown.last("reacao") or {}).get("face") == "bravo")
    assert ConfigStore(window.store.path).config.mascot_reactions == {"lose": {"face": "bravo"}}
    page.piece_buttons["tudo"].click()
    assert panel.isHidden() and page.theme.isVisible()


def test_play_shows_the_animation_on_the_live_too(window, wait):  # noqa: F811
    window.open_overlay_page()
    page = window.overlay_page
    panel, events = page.mascot, list(mascot.EVENTS)
    page.piece_buttons["mascote"].click()
    preview = Listener(page.preview.server.port)
    assert wait(lambda: preview.last("estado") is not None)
    panel.play_buttons[events.index("lose")].click()                    # overlay desligado: só na prévia
    assert wait(lambda: len(preview.all("reacao")) == 1) and not page.server.running
    page.enabled.setChecked(True)
    on_air = Listener(window.config.overlay_port)
    assert wait(lambda: on_air.last("estado") is not None)
    panel.play_buttons[events.index("big")].click()
    assert wait(lambda: on_air.last("reacao") is not None and len(preview.all("reacao")) == 2)
    assert preview.last("reacao")["text"] == "UAU! Valeu, Ana!"
    shown = on_air.last("reacao")
    assert (shown["face"], shown["text"], shown["detail"], shown["seconds"]) == ("festa", "", "", preview.last("reacao")["seconds"])
    box = panel.face_boxes["gift"]
    box.setCurrentIndex(box.findData("surpreso"))                       # trocar a expressão mostra só na prévia
    assert wait(lambda: preview.last("reacao")["face"] == "surpreso")
    wait(lambda: False, timeout=.3)
    assert len(on_air.all("reacao")) == 1


def test_habits_match_the_engine():
    """Cada mania do painel existe no motor, com a mesma duração, e a página recebe a lista."""
    found = re.search(r"^const MANIA = \{$(.*?)\}\]\};$", mascot_rig.ENGINE, re.M | re.S).group(1)
    engine = {key: float(seconds) for key, seconds in re.findall(r"^  (\w+): \[([\d.]+), t => \{", found, re.M)}
    assert engine == {key: seconds for key, (_name, seconds) in mascot.HABITS.items()}
    assert not set(mascot.HABITS) & set(mascot.FACES)
    assert "boneco.vivo.manias(m.habits, m.every);" in PAGE and "vigia.vivo.manias(m.habits, m.every);" in PAGE
    config = Config(mascot_habits_off=["rabo", "sumiu"])
    assert mascot.habits_on(config) == [key for key in mascot.HABITS if key != "rabo"]
    assert mascot.habit("pao")["habit"] and "if (!reagindo || reagindo.habit) proxima();" in PAGE       # o presente não espera
    config.mascot_habits_off = "pao"                                    # arquivo estragado: ficam todas
    assert mascot.habits_on(config) == list(mascot.HABITS)


@pytest.mark.parametrize("saved, minutes", [
    ({}, 2), ({"mascot_habit_every": 40}, 2), ({"mascot_habit_every": 30}, 1), ({"mascot_habit_every": 61}, 2),
    ({"mascot_habit_every": 600}, 10), ({"mascot_habit_every": "x"}, 2), ({"mascot_habit_every": 600, "mascot_habit_minutes": 45}, 45)])
def test_habit_time_moved_to_minutes(tmp_path, saved, minutes):
    """Quem ajustou o tempo em segundos na 1.45.0 fica com o minuto mais próximo, para cima."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    assert ConfigStore(path).config.mascot_habit_minutes == minutes


def test_habits_panel(window, wait):  # noqa: F811
    window.open_overlay_page()
    page = window.overlay_page
    panel = page.mascot
    page.piece_buttons["mascote"].click()
    preview = Listener(page.preview.server.port)
    assert wait(lambda: preview.last("estado") is not None)
    assert all(check.isChecked() for check in panel.habit_checks.values()) and panel.every.value() == 2
    panel.habit_checks["vagalume"].setChecked(False)
    panel.every.setValue(15)
    assert wait(lambda: preview.last("estado")["mascot"]["every"] == 15 * 60)
    assert "vagalume" not in preview.last("estado")["mascot"]["habits"] and "pao" in preview.last("estado")["mascot"]["habits"]
    saved = ConfigStore(window.store.path).config
    assert (saved.mascot_habits_off, saved.mascot_habit_minutes) == (["vagalume"], 15)
    panel.habit_buttons["pao"].click()                                  # overlay desligado: só na prévia
    assert wait(lambda: (preview.last("reacao") or {}).get("face") == "pao") and not page.server.running
    page.enabled.setChecked(True)
    on_air = Listener(window.config.overlay_port)
    assert wait(lambda: on_air.last("estado") is not None)
    panel.habit_buttons["vagalume"].click()                             # desligada também pode ser vista no botão
    assert wait(lambda: (on_air.last("reacao") or {}).get("face") == "vagalume")
    assert on_air.last("reacao")["text"] == "" and on_air.last("reacao")["seconds"] == mascot.HABITS["vagalume"][1]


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
