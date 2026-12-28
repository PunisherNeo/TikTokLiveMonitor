"""Overlay para OBS / LIVE Studio: servidor local, alertas, top e meta."""
import json
import re
import socket
import threading
import urllib.error
import urllib.request
from datetime import datetime

import fake_tiktok as fake
import httpx
import pytest
from PySide6.QtGui import QGuiApplication

from models.events import GiftReceived, SessionStats
from services.blacklist import Blacklist
from services.config_store import Config, ConfigStore
from services.goals import GoalBoard
from services.likes import GiftBoard
from services.mascot_rig import ENGINE
from services.monitor import Monitor
from services.overlay import OverlayServer, build_state, gift_alert, overlay_url, piece_size
from services.overlay_page import PAGE
from services.secret_store import SecretStore


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Listener:
    """Faz o papel do OBS: lê os eventos da página."""
    def __init__(self, port, query=""):
        self.events, self.error = [], None
        self._url = f"http://127.0.0.1:{port}/eventos{query}"
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            with httpx.stream("GET", self._url, timeout=20) as response:
                name = ""
                for line in response.iter_lines():
                    if line.startswith("event: "):
                        name = line[7:]
                    elif line.startswith("data: "):
                        self.events.append((name, json.loads(line[6:])))
        except httpx.HTTPError as ex:
            self.error = ex

    def last(self, kind):
        return next((data for name, data in reversed(self.events) if name == kind), None)

    def all(self, kind):
        return [data for name, data in self.events if name == kind]


def gift(name="Ana", gift_name="Rosa", count=1, price=1, image=None, gift_type=1):
    return GiftReceived(datetime.now().astimezone(), "s", "l", name, name.lower(), 5655, gift_name, count, price,
                        image_url=image, gift_type=gift_type)


def test_server_pages_and_protection(wait):
    server = OverlayServer()
    port = free_port()
    server.start(port)
    base = f"http://127.0.0.1:{port}"
    for view in ("alerta", "top", "meta", "tudo"):
        page = httpx.get(f"{base}/{view}")
        assert page.status_code == 200 and "EventSource" in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert httpx.get(f"{base}/config.json").status_code == 404
    assert httpx.get(f"{base}/../main.py").status_code == 404
    assert httpx.get(f"{base}/top", headers={"Host": f"site-malicioso.com:{port}"}).status_code == 403
    assert httpx.get(f"{base}/top", headers={"Host": f"localtest.me:{port}"}).status_code == 200    # LIVE Studio
    assert httpx.get(f"{base}/top", headers={"Host": f"x.localtest.me:{port}"}).status_code == 403
    with pytest.raises(OSError):                                    # porta ocupada: avisa em vez de dividir
        OverlayServer().start(port)
    server.set_state({"a": 1})
    listener = Listener(port)
    assert wait(lambda: listener.last("estado") == {"a": 1})      # quem chega depois recebe o estado atual
    server.alert({"user": "linha\nquebrada"})
    assert wait(lambda: listener.last("alerta") == {"user": "linha\nquebrada"})
    server.set_state({"a": 1})                                      # igual: não reenvia
    server.set_state({"a": 2})
    assert wait(lambda: listener.last("estado") == {"a": 2}) and len(listener.all("estado")) == 2
    server.stop()
    assert wait(lambda: server.clients() == 0)
    with pytest.raises(httpx.HTTPError):
        httpx.get(f"{base}/top", timeout=2)
    server.start(port)                                              # liga de novo na mesma porta
    assert httpx.get(f"{base}/top").status_code == 200
    server.stop()


def test_page_never_names_two_things_the_same():
    """Tudo vive na mesma página: uma função de outra peça com o mesmo nome toma o lugar da primeira sem erro nenhum."""
    script = PAGE.split("<script>", 1)[1].replace(ENGINE, "")            # o motor do mascote tem o seu próprio espaço
    names = re.findall(r"^(?:async )?(?:function|const|let|class) (\w+)", script, re.M)
    assert len(names) > 60 and sorted(names) == sorted(set(names))


def test_state_top_and_goal():
    config, stats, board = Config(), SessionStats(), GiftBoard()
    config.overlay_goal_target = 100
    now = datetime.now().astimezone()
    for index, coins in enumerate((50, 300, 20, 90)):
        board.add_count(f"p{index}", "" if index == 1 else f"Pessoa {index}", coins, now)
    stats.diamonds, stats.follows = 460, 7
    state = build_state(config, stats, board)
    assert state["top"] == [{"name": "@p1", "coins": 300}, {"name": "Pessoa 3", "coins": 90},
                            {"name": "Pessoa 0", "coins": 50}]
    assert state["goal"] == {"title": "Meta de moedas", "value": 460, "target": 100, "laps": 0}
    config.overlay_goal_repeat = True
    assert build_state(config, stats, board)["goal"] == {"title": "Meta de moedas", "value": 460, "target": 500,
                                                         "laps": 4}
    config.overlay_goal_kind, config.overlay_goal_title, config.overlay_color = "follows", " Rumo aos 100 ", "red;}"
    state = build_state(config, stats, board)
    assert state["goal"]["value"] == 7 and state["goal"]["title"] == "Rumo aos 100" and state["color"] == "#22D3EE"
    assert gift_alert(gift(image="http://inseguro/x.png"))["image"] == ""
    assert gift_alert(gift(image="https://p16.tiktok/x.png"))["image"] == "https://p16.tiktok/x.png"


@pytest.fixture
def window(app, tmp_path, server):
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    store = ConfigStore(tmp_path / "config.json")
    store.config.overlay_port = free_port()
    w = MainWindow(Monitor(history), store, SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.config.ask_history = False
    w.config.show_summary = False
    w.resize(1200, 800)
    w.show()
    yield w
    w.close()


def test_overlay_follows_the_live(window, server, wait):
    window.open_overlay_page()
    page = window.overlay_page
    assert window.pages.currentWidget() is page and window.overlay_button.isChecked()
    assert not window.overlay.running and not page.copy_obs.isEnabled()       # desligado por padrão
    page.enabled.setChecked(True)
    assert window.overlay.running and "funcionam" in page.status.text()
    page.piece_buttons["top"].click()
    page.top_count.setValue(5)
    assert page.size_label.text().startswith("500 × 360") and not page.min_coins.isVisible()
    page.piece_buttons["alerta"].click()
    assert page.size_label.text().startswith("800 × 300") and page.min_coins.isVisible()
    page.copy_obs.click()
    assert QGuiApplication.clipboard().text() == f"http://localhost:{window.config.overlay_port}/alerta"
    page.copy_studio.click()                          # o LIVE Studio recusa "localhost"
    assert QGuiApplication.clipboard().text() == f"http://localtest.me:{window.config.overlay_port}/alerta"
    assert overlay_url("top", 80, studio=True) == "http://localtest.me/top"
    page.min_coins.setValue(3)
    page.goal_target.setValue(200)
    page.goal_kind.setCurrentIndex(page.goal_kind.findData("diamonds"))
    listener = Listener(window.config.overlay_port)
    assert wait(lambda: listener.last("estado") is not None)
    assert listener.last("estado")["goal"]["target"] == 200

    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    for n in range(1, 6):                                           # combo de 5 rosas: alerta a partir de 3
        server.send(fake.gift("ana", "Ana", count=n, end=int(n == 5), group=9))
    server.send(fake.follow("bia", "Bia"), fake.share("caio", "Caio"),
                fake.gift("rival", "Rival", gift_type=2, price=500, name="Coroa", gift_id=6001), )
    server.send(fake.gift("fora", "Fora", gift_type=2, price=900, name="Leão", gift_id=6002), room=fake.ROOM2)
    assert wait(lambda: len(listener.all("alerta")) == 5)
    alerts = listener.all("alerta")
    assert [(a["user"], a["count"]) for a in alerts if a.get("gift") == "Rose" or a.get("combo")] == \
        [("Ana", 3), ("Ana", 4), ("Ana", 5)]
    assert ("follow", "Bia", "começou a seguir!") in [(a["kind"], a["user"], a.get("text")) for a in alerts]
    assert not any(a["user"] in ("Caio", "Fora") for a in alerts)   # compartilhamento desligado; outra live
    assert wait(lambda: listener.last("estado")["goal"]["value"] == 505)
    assert listener.last("estado")["top"] == [{"name": "Rival", "coins": 500}, {"name": "Ana", "coins": 5}]

    page.test.click()                                               # exemplo, e depois volta ao de verdade
    assert wait(lambda: listener.last("estado")["top"][0]["name"] == "Ana"
                and listener.last("estado")["goal"]["value"] == 130)
    window._end_overlay_example()
    assert wait(lambda: listener.last("estado")["goal"]["value"] == 505)

    old = window.config.overlay_port
    page.port.setValue(free_port())
    assert wait(lambda: window.overlay.running and window.overlay.port == page.port.value() != old)
    page.enabled.setChecked(False)
    assert not window.overlay.running
    again = ConfigStore(window.store.path).config
    assert (again.overlay_alert_min, again.overlay_goal_target, again.overlay_enabled) == (3, 200, False)
    page.back.click()
    assert window.pages.currentWidget() is window.body


def test_port_in_use_is_explained(window):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        window.config.overlay_port = busy.getsockname()[1]
        window.config.overlay_enabled = True
        window.overlay_page.apply_server()
        assert not window.overlay.running and "já está em uso" in window.overlay_page.status.text()


def test_preview_uses_examples_and_never_reaches_the_live(window, wait):
    window.open_overlay_page()
    page, preview = window.overlay_page, window.overlay_page.preview
    assert preview.server.running and not window.overlay.running       # funciona com o overlay desligado
    page.enabled.setChecked(True)
    live, shown = Listener(window.config.overlay_port), Listener(preview.server.port)
    assert wait(lambda: shown.last("estado") is not None and live.last("estado") is not None)
    assert shown.last("estado")["top"][0]["name"] == "Ana" and shown.last("estado")["fundo"] == "live"
    assert live.last("estado")["top"] == [] and "fundo" not in live.last("estado")
    assert wait(lambda: shown.last("alerta") is not None)               # o alerta de exemplo vem sozinho
    page.share.setChecked(True)
    for _ in range(3):
        page.replay.click()
    assert wait(lambda: {a["kind"] for a in shown.all("alerta")} == {"gift", "follow", "share"})
    page.goal_title.setText("Rumo ao topo")                             # as opções aparecem na hora
    page.background.setCurrentIndex(page.background.findData("claro"))
    assert wait(lambda: shown.last("estado")["goal"]["title"] == "Rumo ao topo"
                and shown.last("estado")["fundo"] == "claro")
    assert live.all("alerta") == []
    page.back.click()
    assert window.pages.currentWidget() is window.body and not window.overlay_button.isChecked()
    window.interactions_button.click()                                  # os sons continuam na aba deles
    assert window.pages.currentWidget() is window.interactions_page
    preview.release()
    assert not preview.server.running
    window.open_overlay_page()
    assert preview.server.running


def test_preview_keeps_the_proportion():
    from PySide6.QtCore import QRect, QSize
    from ui.overlay_preview import fit
    assert fit(QSize(1080, 1920), QRect(0, 0, 900, 480)) == QRect(315, 0, 270, 480)
    assert fit(QSize(800, 300), QRect(0, 0, 400, 480)) == QRect(0, 165, 400, 150)


def test_ready_made_layout(window, wait):
    from services.overlay import ART, THEMES
    window.open_overlay_page()
    page, c = window.overlay_page, window.config
    shown = Listener(page.preview.server.port)
    assert wait(lambda: shown.last("estado") is not None)
    assert shown.last("estado")["theme"] == "padrao"
    page.piece_buttons["meta"].click()
    assert page.theme.isVisible() and page.size_label.text().startswith("800 × 130")
    page.theme.setCurrentIndex(page.theme.findData("gatinhos"))          # traz a cor do layout
    assert c.overlay_theme == "gatinhos" and c.overlay_color.upper() == THEMES["gatinhos"][1]
    assert page.size_label.text().startswith("800 × 200")
    assert wait(lambda: shown.last("estado")["theme"] == "gatinhos")
    page.theme.setCurrentIndex(page.theme.findData("fofo"))
    assert c.overlay_color.upper() == THEMES["fofo"][1] and page.size_label.text().startswith("800 × 200")
    page.theme.setCurrentIndex(page.theme.findData("fofoneon"))
    assert c.overlay_color.upper() == THEMES["fofoneon"][1]
    assert wait(lambda: shown.last("estado")["theme"] == "fofoneon")
    page.piece_buttons["top"].click()
    page.theme.setCurrentIndex(page.theme.findData("clean"))
    assert page.size_label.text().startswith("500 × 398")
    assert wait(lambda: shown.last("estado")["top_title"] == "Top gifters")
    page.set_color("#123456")                                            # o Ano Novo é dourado; a cor volta depois
    page.theme.setCurrentIndex(page.theme.findData("anonovo"))
    assert c.overlay_color.upper() == THEMES["anonovo"][1] and page.size_label.text().startswith("500 × 458")
    assert wait(lambda: shown.last("estado")["top_title"] == "Top gifters" and shown.last("estado")["theme"] == "anonovo")
    page.theme.setCurrentIndex(page.theme.findData("clean"))
    assert c.overlay_color == "#123456"
    page.set_color("#ff0000")                                            # cor escolhida: não muda com o layout
    page.theme.setCurrentIndex(page.theme.findData("padrao"))
    assert c.overlay_theme == "padrao" and c.overlay_color == "#ff0000"
    assert wait(lambda: shown.last("estado")["top_title"] == "Top presenteadores")

    base = f"http://127.0.0.1:{page.preview.server.port}/arte/"
    for name in ART:
        with urllib.request.urlopen(base + name, timeout=5) as answer:
            assert answer.headers["Content-Type"] in ("image/webp", "font/woff2") and len(answer.read()) > 500
    for bad in ("../version.py", "FREDOKA-LICENSE.txt", "%2e%2e/version.py"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + bad, timeout=5)


def test_alert_sounds(window, server, wait, monkeypatch, tmp_path):
    from services.interactions import FOLLOW_ID
    played = []
    monkeypatch.setattr(window.sound_player, "play",
                        lambda path, volume, now=False, times=1: played.append((path.name, volume)))
    names = lambda: [name for name, _volume in played]
    miado = window.interactions.library_folder / "Padrão" / "miado-1.mp3"
    miado.parent.mkdir(parents=True)
    miado.write_bytes(b"x")
    window.open_overlay_page()
    page = window.overlay_page
    page.piece_buttons["alerta"].click()
    assert page.sound_boxes["gift"].isVisible() and page.sound_boxes["gift"].currentText() == "Som genérico"
    page.listen_buttons["gift"].click()
    assert names() == ["alerta.mp3"]                                   # o genérico de fábrica
    box = page.sound_boxes["follow"]
    box.setCurrentIndex(box.findText("miado-1"))
    assert window.config.overlay_sound_follow == "biblioteca/Padrão/miado-1.mp3"
    page.sound_volume.setValue(50)
    page.enabled.setChecked(True)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")

    played.clear()                                                      # sem página aberta: toca na hora
    server.send(fake.gift("ana", "Ana", gift_type=2, price=5, name="Rosa"), fake.follow("bia", "Bia"))
    assert wait(lambda: len(played) == 2)
    assert sorted(played) == [("alerta.mp3", .5), ("miado-1.mp3", .5)]
    for count in (1, 2, 3):                                             # combo: um som só
        server.send(fake.gift("caio", "Caio", gift_type=1, price=1, name="Rose", gift_id=5655, count=count, group=9))
    wait(lambda: False, timeout=.4)
    assert len(played) == 3

    played.clear()                                                      # com a página: espera ela avisar
    port = window.config.overlay_port
    obs = Listener(port, "?alertas=1")
    assert wait(lambda: window.overlay.shows_alerts())
    server.send(fake.gift("ana", "Ana", gift_type=2, price=5, name="Rosa"))
    assert wait(lambda: obs.last("alerta") is not None)
    assert played == []
    number = obs.last("alerta")["id"]
    for _ in range(2):                                                  # duas fontes avisando: um som só
        assert httpx.get(f"http://127.0.0.1:{port}/mostrou/{number}").status_code == 204
    assert httpx.get(f"http://127.0.0.1:{port}/mostrou/abc").status_code == 404
    assert wait(lambda: names() == ["alerta.mp3"])
    wait(lambda: False, timeout=.2)
    assert len(played) == 1

    played.clear()                                                      # o aviso não chega: toca pelo tempo
    window._alerts_until = 0
    server.send(fake.gift("ana", "Ana", gift_type=2, price=5, name="Rosa"))
    assert wait(lambda: names() == ["alerta.mp3"], timeout=3)
    window.config.overlay_alert_seconds = 2                              # e respeita a fila da tela
    window._alerts_until = 0
    played.clear()
    server.send(fake.gift("ana", "Ana", gift_type=2, price=5, name="Rosa"),
                fake.gift("bia", "Bia", gift_type=2, price=5, name="Rosa"))
    assert wait(lambda: len(played) == 1)
    wait(lambda: False, timeout=1.2)
    assert len(played) == 1
    assert wait(lambda: len(played) == 2, timeout=3)
    window._recording.sounds = False                                     # essa opção é só da aba de sons
    window._alerts_until = 0
    server.send(fake.gift("ana", "Ana", gift_type=2, price=5, name="Rosa"))
    assert wait(lambda: len(played) == 3)
    window._recording.sounds = True

    played.clear()                                                      # som próprio: só o dele
    own = tmp_path / "seguiu.wav"
    own.write_bytes(b"x")
    window.interactions.set_sound(FOLLOW_ID, window.interactions.import_audio(own))
    server.send(fake.follow("davi", "Davi"))
    assert wait(lambda: obs.last("alerta")["user"] == "Davi" and names() == ["seguiu.wav"])
    httpx.get(f"http://127.0.0.1:{port}/mostrou/{obs.last('alerta')['id']}")
    wait(lambda: False, timeout=.2)
    assert names() == ["seguiu.wav"]

    page.sound_boxes["gift"].setCurrentIndex(page.sound_boxes["gift"].findText("Sem som"))
    page.listen_buttons["gift"].click()
    assert len(played) == 1
    assert page.use_sound("generic", own) and page.sound_boxes["generic"].currentText().startswith("seguiu")
    miado.unlink()                                                      # o arquivo sumiu: volta ao de fábrica
    assert window.alert_sounds.path("follow").name == "alerta.mp3"
    window.config.overlay_sound_follow = "../../config.json"
    assert window.alert_sounds.path("follow").name == "alerta.mp3"
    page.sound.setChecked(False)
    server.send(fake.gift("ana", "Ana", gift_type=2, price=5, name="Rosa"))
    wait(lambda: False, timeout=.3)
    assert len(played) == 1 and not window.config.overlay_sound


def test_factory_sound_plays(app):
    from services.alert_sounds import FACTORY_FILE
    from services.paths import resource_path
    from services.sound_player import SoundPlayer
    player = SoundPlayer()
    try:
        if not player.available:
            pytest.skip("sem áudio")
        assert 0.5 < player._sound(resource_path(FACTORY_FILE)).get_length() < 2
        for path in resource_path("biblioteca").glob("miado-*.mp3"):
            assert 0.3 < player._sound(path).get_length() < 2
    finally:
        player.shutdown()


def test_profile_photo_in_the_top(window, server, wait):
    heic, webp = "https://p16.tiktok/a.heic?x=1", "https://p16.tiktok/a.webp?x=1"
    window.overlay_page.enabled.setChecked(True)
    listener = Listener(window.config.overlay_port)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.gift("ana", "Ana", count=9, photo=["http://sem-https/a.webp", heic, webp]),
                fake.gift("bia", "Bia", count=5))
    top = [{"name": "Ana", "coins": 9, "photo": webp}, {"name": "Bia", "coins": 5}]
    assert wait(lambda: listener.last("estado")["top"] == top)
    server.send(fake.gift("ana", "Ana"))                       # presente sem foto não apaga a que já se sabia
    assert wait(lambda: listener.last("estado")["top"][0] == {"name": "Ana", "coins": 10, "photo": webp})
    window.overlay_page.top_photos.setChecked(False)
    assert wait(lambda: not listener.last("estado")["photos"] and "photo" not in listener.last("estado")["top"][0])


def test_photo_survives_resume():
    from services.likes import RankBoard
    from services.live_session import dump_board, restore_board
    board, again = GiftBoard(), RankBoard()
    board.add_count("ana", "Ana", 5, datetime.now().astimezone(), "https://p16.tiktok/a.webp")
    board.add_count("bia", "Bia", 3, datetime.now().astimezone())
    restore_board(again, json.loads(json.dumps(dump_board(board))))
    assert [p.avatar_url for p in again.ranking()] == ["https://p16.tiktok/a.webp", None]


def test_top_likes(window, server, wait):
    photo = "https://p16.tiktok/a.webp"
    window.open_overlay_page()
    page = window.overlay_page
    page.enabled.setChecked(True)
    page.piece_buttons["curtidas"].click()
    page.likes_count.setValue(2)
    assert page.likes_count.isVisible() and not page.top_count.isVisible()
    assert page.size_label.text().startswith("500 × 204") and page.link("curtidas", False).endswith("/curtidas")
    assert httpx.get(page.link("curtidas", False)).status_code == 200
    listener = Listener(window.config.overlay_port)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.like("ana", "Ana", 10, avatarThumb={"urlList": [photo]}), fake.like("bia", "Bia", 30),
                fake.like("caio", "Caio", 5), fake.like("ana", "Ana", 15))
    assert wait(lambda: listener.last("estado")["likes"] == [{"name": "Bia", "coins": 30},
                                                             {"name": "Ana", "coins": 25, "photo": photo}])
    assert listener.last("estado")["top"] == [] and not listener.last("estado")["likes_in_all"]
    page.likes_in_all.setChecked(True)
    assert wait(lambda: listener.last("estado")["likes_in_all"])


def test_hide_the_cats(window, wait):
    """O mascote já está na cena: os outros gatinhos saem, e o painel não muda de tamanho."""
    window.open_overlay_page()
    page = window.overlay_page
    preview = Listener(page.preview.server.port)
    assert wait(lambda: preview.last("estado") is not None) and preview.last("estado")["cats"] is True
    page.theme.setCurrentIndex(page.theme.findData("padrao"))
    assert page.cats.isHidden()                             # este estilo não tem gatinho
    page.theme.setCurrentIndex(page.theme.findData("gatinhos"))
    assert not page.cats.isHidden() and page.cats.isChecked()
    sizes = [piece_size(piece, window.config) for piece in ("alerta", "top", "curtidas", "meta", "tudo")]
    page.cats.setChecked(False)
    assert wait(lambda: preview.last("estado")["cats"] is False)
    assert [piece_size(piece, window.config) for piece in ("alerta", "top", "curtidas", "meta", "tudo")] == sizes
    assert ConfigStore(window.store.path).config.overlay_cats is False
    assert window.config.overlay_jar_cat                    # o do pote é outra opção
    page.theme.setCurrentIndex(page.theme.findData("anonovo"))
    assert window.config.overlay_cats is False              # vale para todos os estilos
