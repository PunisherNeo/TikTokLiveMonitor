"""Sons padrão vindos do repositório e áudios enviados guardados na biblioteca."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import pytest
from services import library_sync, updater
from services.interactions import InteractionStore
from services.library_sync import git_blob_sha, sync


class FakeRepo:
    def __init__(self):
        self.files = {"biblioteca/aplausos.mp3": b"ID3 aplausos", "biblioteca/Memes/uau.wav": b"RIFF uau",
                      "biblioteca/LEIA-ME.md": b"texto", "README.md": b"x"}
        self.corrupt = set()
        self.downloads = []

    def __enter__(self):
        repo = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, status, body):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = unquote(urlparse(self.path).path)
                if path.startswith("/repos/") and "/git/trees/" in path:
                    tree = [{"path": p, "type": "blob", "sha": git_blob_sha(d), "size": len(d)}
                            for p, d in repo.files.items()]
                    tree.append({"path": "biblioteca", "type": "tree", "sha": "x"})
                    return self.send(200, json.dumps({"tree": tree}).encode())
                prefix = "/PunisherNeo/TikTokLiveMonitor/main/"
                if path.startswith(prefix) and path[len(prefix):] in repo.files:
                    name = path[len(prefix):]
                    repo.downloads.append(name)
                    return self.send(200, b"adulterado" if name in repo.corrupt else repo.files[name])
                self.send(404, b"")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def repo(monkeypatch):
    with FakeRepo() as fake:
        url = f"http://127.0.0.1:{fake.server.server_port}"
        monkeypatch.setattr(updater, "API", url)
        monkeypatch.setattr(library_sync, "RAW", url)
        yield fake


def test_sync_downloads_new_and_changed_only(repo, tmp_path):
    library = tmp_path / "interacoes" / "biblioteca"
    (library / "Meus áudios").mkdir(parents=True)
    (library / "Meus áudios" / "meu.mp3").write_bytes(b"meu")
    assert sorted(sync(library)) == ["Memes/uau.wav", "aplausos.mp3"]
    assert (library / "Padrão" / "Memes" / "uau.wav").read_bytes() == b"RIFF uau"
    assert not (library / "Padrão" / "LEIA-ME.md").exists()
    assert sync(library) == [] and len(repo.downloads) == 2                    # nada novo: não baixa
    repo.files["biblioteca/aplausos.mp3"] = b"ID3 aplausos v2"                   # som atualizado
    repo.files["biblioteca/novo.ogg"] = b"OggS novo"
    (library / "Padrão" / "Memes" / "uau.wav").unlink()                          # apagado: volta
    assert sorted(sync(library)) == ["Memes/uau.wav", "aplausos.mp3", "novo.ogg"]
    assert (library / "Meus áudios" / "meu.mp3").read_bytes() == b"meu"          # seus áudios intactos


def test_corrupted_download_is_skipped(repo, tmp_path):
    library = tmp_path / "biblioteca"
    repo.corrupt.add("biblioteca/aplausos.mp3")
    assert sync(library) == ["Memes/uau.wav"] and not (library / "Padrão" / "aplausos.mp3").exists()
    assert not list(library.rglob("*.part"))


def test_empty_or_missing_repo(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "API", "http://127.0.0.1:9")
    with pytest.raises(updater.UpdateError):
        sync(tmp_path / "biblioteca")


def test_old_uploads_move_into_library(tmp_path):
    folder = tmp_path / "interacoes"
    (folder / "audios").mkdir(parents=True)
    (folder / "audios" / "rosa.mp3").write_bytes(b"rosa")
    (folder / "interacoes.json").write_text(json.dumps(
        {"rules": {"5655": {"file": "audios/rosa.mp3", "volume": 70}}}), encoding="utf-8")
    store = InteractionStore(folder)
    assert store.rule(5655).file == "biblioteca/Meus áudios/rosa.mp3" and store.path(store.rule(5655)).exists()
    assert not (folder / "audios").exists()
    assert InteractionStore(folder).rule(5655).file == "biblioteca/Meus áudios/rosa.mp3"       # já gravado


def test_library_menu_and_button(app, tmp_path, repo, wait, monkeypatch):
    from services.blacklist import Blacklist
    from services.config_store import ConfigStore
    from services.goals import GoalBoard
    from services.monitor import Monitor
    from services.secret_store import SecretStore
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    window = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                        Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    shown = []
    monkeypatch.setattr(window, "_info", lambda title, text: shown.append(text))
    window.show()
    page = window.interactions_page
    page.sync_button.click()
    assert wait(lambda: shown and window._library_worker is None)
    assert shown == ["2 sons novos baixados para a pasta Padrão da biblioteca."]
    page._fill_library_menu()
    menus = {a.text(): a.menu() for a in page.from_library.menu().actions() if a.menu()}
    assert sorted(a.text() for a in menus["Padrão"].actions()) == ["Memes/uau.wav", "aplausos.mp3"]
    page.sync_button.click()
    assert wait(lambda: len(shown) == 2) and shown[1] == "A biblioteca padrão já está em dia."
    window.close()


def test_update_check_also_fetches_sounds(app, tmp_path, repo, wait, monkeypatch):
    from services.blacklist import Blacklist
    from services.config_store import ConfigStore
    from services.goals import GoalBoard
    from services.monitor import Monitor
    from services.secret_store import SecretStore
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    window = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                        Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    shown = []
    monkeypatch.setattr(window, "_info", lambda title, text: shown.append((title, text)))
    window.check_updates(manual=True)
    assert wait(lambda: window._library_worker is None and window._update_worker is None)
    assert ("Sons padrão", "2 sons novos baixados para a pasta Padrão da biblioteca.") in shown
    shown.clear()
    window.check_updates(manual=True)                   # nada novo: só a resposta sobre o programa
    assert wait(lambda: window._library_worker is None and window._update_worker is None and shown)
    assert all(title != "Sons padrão" for title, _ in shown)
    window.close()
