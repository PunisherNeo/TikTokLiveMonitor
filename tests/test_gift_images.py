"""Imagens dos presentes: endereço do evento, download, cache em disco e exibição na linha."""
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import fake_tiktok as fake
import pytest
from models.events import GiftReceived
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage
from services import gift_images
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.event_processor import EventProcessor
from services.gift_images import GiftImages
from services.goals import GoalBoard
from services.monitor import Monitor
from services.secret_store import SecretStore


def png(color="red", size=64):
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


@pytest.fixture
def cdn(app, monkeypatch):
    files = {"/rose.png": png(), "/quebrada.png": b"isto nao e imagem"}
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            hits.append(self.path)
            body = files.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(gift_images, "_safe_url", lambda url: bool(url) and url.startswith("http://127.0.0.1"))
    server.url = f"http://127.0.0.1:{server.server_port}"
    server.hits = hits
    yield server
    server.shutdown()
    server.server_close()


def test_processor_takes_first_https_image():
    gifts = []
    p = EventProcessor("s", "live", lambda m: None, gifts.append)
    p.handle_gift(fake.gift("ana", "Ana", gift_type=2, image="https://cdn.tiktok/rose.webp"))
    assert gifts[0].image_url == "https://cdn.tiktok/rose.webp"
    assert gifts[0].to_record()["gift_image_url"] == "https://cdn.tiktok/rose.webp"
    p.handle_gift(fake.gift("ana", "Ana", gift_type=2))
    assert gifts[1].image_url is None


def test_download_once_then_disk(cdn, tmp_path, wait):
    images = GiftImages(tmp_path)
    arrived = []
    images.ready.connect(lambda key, image: arrived.append((key, image.width())))
    assert images.image("gift-1", cdn.url + "/rose.png") is None
    assert images.image("gift-1", cdn.url + "/rose.png") is None      # não baixa duas vezes ao mesmo tempo
    assert wait(lambda: arrived == [("gift-1", 40)])
    assert cdn.hits == ["/rose.png"] and (tmp_path / "gift-1.png").exists()
    again = GiftImages(tmp_path)                                         # programa reaberto: vem do disco
    assert again.image("gift-1", cdn.url + "/rose.png").width() == 40 and cdn.hits == ["/rose.png"]


def test_broken_images_are_not_retried_right_away(cdn, tmp_path, wait):
    images = GiftImages(tmp_path)
    for path in ("/quebrada.png", "/nao-existe.png"):
        images.image("k" + path, cdn.url + path)
    assert wait(lambda: len(cdn.hits) == 2 and not images._pending)
    images.image("k/quebrada.png", cdn.url + "/quebrada.png")
    time.sleep(0.2)
    assert len(cdn.hits) == 2 and list(tmp_path.iterdir()) == []
    assert images.image("x", "ftp://servidor/x.png") is None and len(cdn.hits) == 2


@pytest.fixture
def window(app, tmp_path):
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.show()
    yield w
    w.close()


def red_pixels(view):
    image = view.viewport().grab().toImage()
    return sum(1 for x in range(0, image.width(), 2) for y in range(0, min(image.height(), 60), 2)
               if QColor(image.pixel(x, y)).red() > 200 and QColor(image.pixel(x, y)).green() < 80)


def test_icon_in_gift_line(window, cdn, wait, app):
    view = window.gift_panel.view
    gift = GiftReceived(datetime.now().astimezone(), "s", "l", "Ana", "ana", 5655, "Rose", 2, 1,
                        image_url=cdn.url + "/rose.png")
    window.monitor._handle_gift(gift)
    window.monitor._handle_gift(GiftReceived(datetime.now().astimezone(), "s", "l", "Bia", "bia", 7, "Sem foto", 1, 1))
    window.refresh()
    app.processEvents()
    assert red_pixels(view) == 0                                  # ainda baixando: só o espaço reservado
    assert wait(lambda: "gift-5655" in view._icons)
    app.processEvents()
    assert red_pixels(view) > 20                                  # o ícone aparece na linha
    view.selectAll()
    copied = view.createMimeDataFromSelection().text()
    assert "Ana (@ana): enviou Rose × 2 — 2 moedas" in copied and "Bia (@bia): enviou Sem foto" in copied
    window.gift_panel.view.set_filter("rose")
    assert view.blockCount() == 1
    window.theme_button.click()                       # redesenhar mantém a imagem, sem baixar de novo
    app.processEvents()
    assert red_pixels(view) > 20 and cdn.hits == ["/rose.png"]
