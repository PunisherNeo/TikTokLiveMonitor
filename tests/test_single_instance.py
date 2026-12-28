"""Só um programa aberto por vez."""
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QWidget

import main
from services.single_instance import FIRST, NO_ANSWER, SHOWN, SingleInstance

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="a trava é do Windows")
ROOT = Path(__file__).resolve().parent.parent
OPEN = """
import sys, threading, time
sys.path.insert(0, sys.argv[1])
from services.single_instance import SingleInstance
one = SingleInstance(sys.argv[2])
print(one.acquire(20), flush=True)
def ring():
    print("campainha", flush=True)
    if sys.argv[3] == "responde":
        one.answer()
one.listen(ring)
for line in sys.stdin:                       # "solta" passa a vez; fechar a entrada termina
    one.release()
    print("soltou", flush=True)
"""


@pytest.fixture
def another(tmp_path):
    """Abre outro processo de verdade, como o programa aberto duas vezes."""
    running = []

    def start(mode="responde", folder=tmp_path):
        process = subprocess.Popen([sys.executable, "-c", OPEN, str(ROOT), str(folder), mode], text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        running.append(process)
        return process
    yield start
    for process in running:
        process.kill()
        process.wait()


@windows_only
def test_second_one_only_shows_the_first(another, tmp_path):
    first = another()
    assert first.stdout.readline().strip() == FIRST
    for _ in range(3):                                      # clicar várias vezes dá sempre no mesmo
        assert SingleInstance(tmp_path).acquire(20) == SHOWN
        assert first.stdout.readline().strip() == "campainha"
    other = another(folder=tmp_path / "outra")              # outra pasta de dados: não atrapalha
    assert other.stdout.readline().strip() == FIRST


@windows_only
def test_lock_never_outlives_the_program(another, tmp_path):
    first = another()
    assert first.stdout.readline().strip() == FIRST
    first.kill()                                            # caiu ou foi encerrado: o próximo abre normalmente
    first.wait()
    second = another()
    assert second.stdout.readline().strip() == FIRST
    second.stdin.write("solta\n")
    second.stdin.flush()
    assert second.stdout.readline().strip() == "soltou"
    third = another()                                       # como na atualização: o antigo ainda está vivo, mas já passou a vez
    assert third.stdout.readline().strip() == FIRST and second.poll() is None
    assert SingleInstance(tmp_path).acquire(20) == SHOWN and third.stdout.readline().strip() == "campainha"


@windows_only
def test_waits_for_the_one_that_is_closing(another, tmp_path):
    closing = another("mudo")
    assert closing.stdout.readline().strip() == FIRST
    assert SingleInstance(tmp_path).acquire(.5) == NO_ANSWER
    assert closing.stdout.readline().strip() == "campainha"
    following = another()
    assert closing.stdout.readline().strip() == "campainha"
    closing.stdin.write("solta\n")
    closing.stdin.flush()
    assert following.stdout.readline().strip() == FIRST     # entrou assim que o outro terminou


@pytest.mark.skipif(sys.platform == "win32", reason="no Windows a trava funciona de verdade")
def test_other_systems_always_open(tmp_path):
    one, two = SingleInstance(tmp_path), SingleInstance(tmp_path)
    assert one.acquire() == two.acquire() == FIRST
    one.listen(lambda: None)
    one.answer()
    one.release()


def test_bring_to_front(app):
    window = QWidget()
    assert not main.bring_to_front(window)                  # ainda não apareceu, ou já está fechando
    window.show()
    window.showMinimized()
    assert window.isMinimized() and main.bring_to_front(window) and not window.isMinimized()
    window.showMaximized()
    window.showMinimized()
    assert main.bring_to_front(window) and window.isMaximized()          # volta como estava
    window.close()
    assert not main.bring_to_front(window)


class _Lock:
    """No lugar da trava: anota a ordem das coisas."""
    def __init__(self, state, steps):
        self.state, self.steps = state, steps

    def __call__(self, folder):
        return self

    def acquire(self):
        return self.state

    def listen(self, ring):
        self.steps.append("ouve")

    def release(self):
        self.steps.append("solta")


@pytest.mark.parametrize("state, anyway, opens", [
    (FIRST, None, True), (SHOWN, None, False), (NO_ANSWER, False, False), (NO_ANSWER, True, True)])
def test_main_opens_once_and_hands_over_after_an_update(app, tmp_path, monkeypatch, state, anyway, opens):
    from PySide6.QtCore import QProcess
    steps = []

    class Window(QWidget):
        restart_path = "nova.exe"

        def __init__(self, *_):
            super().__init__()
            steps.append("janela")

        def continue_after_update(self):
            pass
    monkeypatch.setenv("TTLM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PYINSTALLER_RESET_ENVIRONMENT", "0")
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(main, "QApplication", lambda argv: app)
    monkeypatch.setattr(type(app), "exec", lambda *_: 0)
    monkeypatch.setattr(main, "setup_file_log", lambda folder: None)
    monkeypatch.setattr(main, "cleanup_previous", lambda: None)
    monkeypatch.setattr(main, "_preload", lambda: None)
    monkeypatch.setattr(main, "MainWindow", Window)
    monkeypatch.setattr(main, "show", lambda window: None)
    monkeypatch.setattr(main, "SingleInstance", _Lock(state, steps))
    monkeypatch.setattr(main, "_open_anyway", lambda: anyway)
    monkeypatch.setattr(QProcess, "startDetached", lambda path, args: steps.append(path))
    assert main.main() == 0
    assert steps == (["janela", "ouve", "solta", "nova.exe"] if opens else [])
