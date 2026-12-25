import gc
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")        # testes não tocam som de verdade
os.environ["TTLM_UPDATE_API"] = "http://127.0.0.1:9"     # nunca consulta o GitHub de verdade nos testes
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyle("Fusion")
    return instance


@pytest.fixture(autouse=True)
def drop_windows():
    """Apaga as janelas no fim de cada teste. Sem isso elas se acumulam, e cada janela nova fica mais lenta que a
    anterior (o estilo é reaplicado em todas): os testes chegaram a levar 57 minutos no Windows."""
    yield
    if QApplication.instance() is None:
        return
    for widget in QApplication.topLevelWidgets():
        widget.hide()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    gc.collect()


@pytest.fixture(autouse=True)
def never_resume(monkeypatch):
    """Reconectar nos testes começa do zero, sem abrir a pergunta (a continuação tem testes próprios)."""
    from ui.main_window import MainWindow
    monkeypatch.setattr(MainWindow, "_ask_resume", lambda self, saved: None)


@pytest.fixture
def server(monkeypatch):
    from fake_tiktok import FakeTikTok
    with FakeTikTok() as fake:
        monkeypatch.setenv("TTLM_TEST_SERVER", fake.url)
        yield fake


@pytest.fixture
def wait(app):
    import time

    def _wait(condition, timeout=15.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents()
            if condition():
                return True
            time.sleep(0.005)
        return False
    return _wait
