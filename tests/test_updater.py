"""Atualização pelo GitHub: consulta, download conferido, troca do .exe e aviso na janela."""
import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from services import updater
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.goals import GoalBoard
from services.monitor import Monitor
from services.secret_store import SecretStore

NEW_EXE = b"MZ versao nova " * 5000


class FakeGitHub:
    def __init__(self):
        self.release = None
        self.payload = NEW_EXE
        self.calls = 0

    def __enter__(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, status, body, kind="application/json"):
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                fake.calls += 1
                if self.path.endswith("/releases/latest"):
                    if fake.release is None:
                        return self.send(404, b"{}")
                    return self.send(200, json.dumps(fake.release).encode())
                if self.path == "/download/exe":
                    return self.send(200, fake.payload, "application/octet-stream")
                if self.path == "/download/sha":
                    return self.send(200, f"{hashlib.sha256(NEW_EXE).hexdigest()}  TikTokLiveMonitor.exe\n".encode())
                self.send(404, b"")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def publish(self, tag, digest=True, sha_file=False, notes="Novidades da versão"):
        exe = {"name": "TikTokLiveMonitor.exe", "size": len(NEW_EXE), "browser_download_url": self.url + "/download/exe"}
        if digest:
            exe["digest"] = "sha256:" + hashlib.sha256(NEW_EXE).hexdigest()
        assets = [exe]
        if sha_file:
            assets.append({"name": "TikTokLiveMonitor.exe.sha256", "browser_download_url": self.url + "/download/sha"})
        self.release = {"tag_name": tag, "body": notes, "html_url": self.url + "/release", "assets": assets}


@pytest.fixture
def github(monkeypatch):
    with FakeGitHub() as fake:
        monkeypatch.setattr(updater, "API", fake.url)
        yield fake


def test_versions():
    assert updater.is_newer("v1.6.1", "1.6.0") and updater.is_newer("2.0", "1.10.3")
    assert not updater.is_newer("v1.6.0", "1.6.0") and not updater.is_newer("1.5.9", "1.6.0")


def test_fetch_latest(github):
    assert updater.fetch_latest("x/y") is None                     # ainda sem versões publicadas
    github.publish("v1.7.0")
    release = updater.fetch_latest("x/y")
    assert release.version == "v1.7.0" and release.sha256 == hashlib.sha256(NEW_EXE).hexdigest()
    github.publish("v1.7.0", digest=False, sha_file=True)
    assert updater.fetch_latest("x/y").sha256 == hashlib.sha256(NEW_EXE).hexdigest()


def test_github_unreachable(monkeypatch):
    monkeypatch.setattr(updater, "API", "http://127.0.0.1:9")
    with pytest.raises(updater.UpdateError):
        updater.fetch_latest("x/y")


def test_download_and_install(github, tmp_path):
    exe = tmp_path / "TikTokLiveMonitor.exe"
    exe.write_bytes(b"versao velha")
    github.publish("v1.7.0")
    release = updater.fetch_latest("x/y")
    new = updater.download(release, exe.with_name("TikTokLiveMonitor.exe.new"))
    assert updater.install(new, exe) == exe
    assert exe.read_bytes() == NEW_EXE and (tmp_path / "TikTokLiveMonitor.old.exe").read_bytes() == b"versao velha"
    updater.cleanup_previous(exe)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["TikTokLiveMonitor.exe"]


def test_old_copy_in_use(tmp_path, monkeypatch):
    """O erro "Acesso negado": a cópia da atualização passada ainda estava aberta."""
    exe, new = tmp_path / "TikTokLiveMonitor.exe", tmp_path / "TikTokLiveMonitor.exe.new"
    stuck = tmp_path / "TikTokLiveMonitor.old.exe"
    exe.write_bytes(b"atual")
    new.write_bytes(b"nova")
    stuck.write_bytes(b"presa")
    unlink, replace, busy = Path.unlink, os.replace, [2]

    def locked(self, missing_ok=False):
        if self == stuck:
            raise PermissionError(13, "Acesso negado")
        return unlink(self, missing_ok=missing_ok)

    def slow(source, target):                         # o antivírus segura o arquivo novo por um instante
        if source == new and busy[0]:
            busy[0] -= 1
            raise PermissionError(13, "Acesso negado")
        return replace(source, target)
    monkeypatch.setattr(Path, "unlink", locked)
    monkeypatch.setattr(updater.os, "replace", slow)
    monkeypatch.setattr(updater.time, "sleep", lambda seconds: None)
    assert updater.install(new, exe) == exe
    assert exe.read_bytes() == b"nova" and (tmp_path / "TikTokLiveMonitor.old2.exe").read_bytes() == b"atual"
    monkeypatch.setattr(Path, "unlink", unlink)
    (tmp_path / "Outro.old.exe").write_bytes(b"de outro programa")
    updater.cleanup_previous(exe)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Outro.old.exe", "TikTokLiveMonitor.exe"]

    new.write_bytes(b"outra")                         # não solta nunca: o programa atual continua no lugar
    busy[0] = 1000
    with pytest.raises(PermissionError):
        updater.install(new, exe)
    assert exe.read_bytes() == b"nova"


@pytest.mark.skipif(sys.platform != "win32", reason="só o Windows trava um .exe aberto")
def test_update_with_programs_really_running(tmp_path):
    exe, new = tmp_path / "TikTokLiveMonitor.exe", tmp_path / "TikTokLiveMonitor.exe.new"
    stuck = tmp_path / "TikTokLiveMonitor.old.exe"
    ping = Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE"
    for path in (exe, stuck):
        path.write_bytes(ping.read_bytes())
    new.write_bytes(b"nova")
    running = [subprocess.Popen([str(p), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL) for p in (exe, stuck)]
    try:
        with pytest.raises(PermissionError):
            stuck.unlink()
        assert updater.install(new, exe) == exe and exe.read_bytes() == b"nova"
        updater.cleanup_previous(exe)                 # ainda abertas: ficam para a próxima vez
        assert stuck.exists()
    finally:
        for process in running:
            process.kill()
            process.wait()
    updater.cleanup_previous(exe)
    assert [p.name for p in tmp_path.iterdir()] == ["TikTokLiveMonitor.exe"]


def test_folder_without_permission(github, wait, tmp_path, monkeypatch):
    github.publish("v99.0.0")
    failures = []
    worker = updater.DownloadWorker(updater.fetch_latest("x/y"), tmp_path / "nao_existe" / "TikTokLiveMonitor.exe")
    worker.failed.connect(failures.append)
    worker.start()
    assert wait(lambda: failures) and "Mova o programa" in failures[0]
    worker.wait()


def test_corrupted_download_is_refused(github, tmp_path):
    github.publish("v1.7.0")
    github.payload = NEW_EXE[:-10] + b"adulterado"
    release = updater.fetch_latest("x/y")
    with pytest.raises(updater.UpdateError, match="SHA-256"):
        updater.download(release, tmp_path / "novo.exe")
    assert list(tmp_path.iterdir()) == []
    github.publish("v1.7.0", digest=False)
    with pytest.raises(updater.UpdateError, match="SHA-256"):
        updater.download(updater.fetch_latest("x/y"), tmp_path / "novo.exe")


@pytest.fixture
def window(app, tmp_path):
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.show()
    yield w
    w.close()


def test_window_offers_and_installs_update(window, github, wait, tmp_path, monkeypatch):
    exe = tmp_path / "app" / "TikTokLiveMonitor.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"velho")
    monkeypatch.setattr("ui.main_window.current_executable", lambda: exe)
    github.publish("v99.0.0")
    window.check_updates()
    assert wait(lambda: window.update_banner.isVisible())
    assert window.update_banner.text.text() == "Versão 99.0.0 disponível"
    window.update_banner.update_button.click()
    assert wait(lambda: window.restart_path == str(exe))
    assert exe.read_bytes() == NEW_EXE and not window.isVisible()


def test_later_hides_until_next_version(window, github, wait):
    github.publish("v99.0.0")
    window.check_updates()
    assert wait(lambda: window.update_banner.isVisible())
    window.update_banner.later.click()
    assert not window.update_banner.isVisible() and window.config.skipped_update == "v99.0.0"
    window.check_updates()
    assert wait(lambda: window._update_worker is None)
    assert not window.update_banner.isVisible()
    github.publish("v99.1.0")
    window.check_updates()
    assert wait(lambda: window.update_banner.isVisible())


def test_no_update_and_source_mode(window, github, wait, monkeypatch):
    from version import VERSION
    github.publish("v" + VERSION)
    window.check_updates()
    assert wait(lambda: window._update_worker is None) and not window.update_banner.isVisible()
    opened = []
    monkeypatch.setattr("ui.main_window.QDesktopServices.openUrl", lambda url: opened.append(url.toString()))
    monkeypatch.setattr("ui.main_window.current_executable", lambda: None)
    github.publish("v99.0.0")
    window.check_updates()
    assert wait(lambda: window.update_banner.isVisible())
    window.update_banner.update_button.click()
    assert opened == [github.url + "/release"] and window.restart_path is None


def test_version_in_title(window):
    from version import VERSION
    assert window.windowTitle() == f"TikTok LIVE Monitor {VERSION}"
