"""Atualização pelo GitHub Releases.

Procura a release mais recente, baixa o .exe, confere o SHA-256 e troca o
executável em uso: o Windows permite renomear um .exe aberto, então o atual
vira TikTokLiveMonitor.old.exe e o novo assume o nome original.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from services.app_log import logger
from version import UPDATE_REPO, VERSION

API = os.environ.get("TTLM_UPDATE_API", "https://api.github.com")
ASSET_NAME = "TikTokLiveMonitor.exe"
TIMEOUT = 20


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page_url: str
    download_url: str
    sha256: str | None
    size: int


def parse_version(text: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in numbers[:4]) or (0,)


def is_newer(candidate: str, current: str = VERSION) -> bool:
    return parse_version(candidate) > parse_version(current)


def current_executable() -> Path | None:
    """Caminho do .exe em uso, ou None quando roda pelo código-fonte."""
    return Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None


def _client():
    import httpx
    return httpx.Client(timeout=TIMEOUT, follow_redirects=True,
                        headers={"Accept": "application/vnd.github+json",
                                 "User-Agent": f"TikTokLiveMonitor/{VERSION}"})


def fetch_latest(repo: str = UPDATE_REPO) -> Release | None:
    """A release mais recente com o .exe anexado; None se ainda não houver nenhuma."""
    import httpx
    try:
        with _client() as client:
            response = client.get(f"{API}/repos/{repo}/releases/latest")
            if response.status_code == 404:
                return None
            if response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0":
                raise UpdateError("o GitHub limitou as consultas por enquanto; tente mais tarde")
            response.raise_for_status()
            data = response.json()
            assets = {a.get("name"): a for a in data.get("assets", [])}
            exe = assets.get(ASSET_NAME)
            if exe is None:
                return None
            digest = str(exe.get("digest") or "")
            sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else None
            sha_asset = assets.get(ASSET_NAME + ".sha256")
            if sha is None and sha_asset is not None:
                text = client.get(sha_asset["browser_download_url"]).text
                sha = (text.split() or [""])[0].lower() or None
    except httpx.HTTPError as ex:
        raise UpdateError(f"sem resposta do GitHub ({type(ex).__name__})") from ex
    except (ValueError, KeyError, TypeError) as ex:
        raise UpdateError("resposta inesperada do GitHub") from ex
    return Release(str(data.get("tag_name") or data.get("name") or ""), str(data.get("body") or "").strip(),
                   str(data.get("html_url") or f"https://github.com/{repo}/releases"),
                   exe["browser_download_url"], sha, int(exe.get("size") or 0))


def download(release: Release, target: Path, progress=lambda done, total: None) -> Path:
    """Baixa o .exe para `target` e confere o SHA-256. Apaga o arquivo se algo der errado."""
    import httpx
    if not release.sha256:
        raise UpdateError("a versão publicada não informa o SHA-256; por segurança, não foi instalada")
    partial = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    try:
        with _client() as client, client.stream("GET", release.download_url) as response:
            response.raise_for_status()
            total = int(response.headers.get("content-length") or release.size or 0)
            done = 0
            with open(partial, "wb") as file:
                for chunk in response.iter_bytes(256 * 1024):
                    file.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(done, total)
        if digest.hexdigest().lower() != release.sha256.lower():
            raise UpdateError("o arquivo baixado não confere com o publicado (SHA-256 diferente)")
        os.replace(partial, target)
        return target
    except httpx.HTTPError as ex:
        raise UpdateError(f"o download falhou ({type(ex).__name__})") from ex
    finally:
        partial.unlink(missing_ok=True)


def _retry(action, attempts: int = 6, wait: float = .5):
    """O antivírus costuma segurar um .exe novo por alguns instantes: insiste antes de desistir."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(wait)


def _free_old_name(executable: Path) -> Path:
    """Um nome livre para o .exe atual. A cópia da atualização passada pode ainda estar aberta (uma janela
    esquecida, um processo que não terminou): o Windows não deixa apagá-la, então usa outro nome."""
    for number in range(1, 100):
        old = executable.with_name(f"{executable.stem}.old{number if number > 1 else ''}.exe")
        try:
            old.unlink(missing_ok=True)
            return old
        except OSError:
            logger.info("%s está em uso; tentando outro nome", old.name)
    raise UpdateError("há cópias antigas demais do programa em uso; reinicie o computador e tente de novo")


def install(new_file: Path, executable: Path) -> Path:
    """Coloca o novo .exe no lugar do atual. Devolve o caminho a abrir."""
    old = _free_old_name(executable)
    _retry(lambda: os.replace(executable, old))      # o .exe em uso pode ser renomeado, não apagado
    try:
        _retry(lambda: os.replace(new_file, executable))
    except OSError:
        _retry(lambda: os.replace(old, executable))  # desfaz para não deixar o usuário sem programa
        raise
    return executable


def check_folder(executable: Path) -> None:
    """Antes de baixar 50 MB: dá para gravar na pasta do programa?"""
    probe = executable.with_name(executable.name + ".teste")
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as ex:
        raise UpdateError(f"o Windows não deixa gravar na pasta do programa ({executable.parent}). Mova o programa "
                          "para outra pasta, como Documentos, e tente de novo") from ex


def cleanup_previous(executable: Path | None = None) -> None:
    """Apaga os .exe antigos deixados pelas atualizações (os que já não estão em uso)."""
    executable = executable or current_executable()
    if executable is None:
        return
    leftovers = [path for path in executable.parent.glob("*.exe")
                 if re.fullmatch(re.escape(executable.stem) + r"\.old\d*\.exe", path.name, re.IGNORECASE)]
    for leftover in (*leftovers, executable.with_name(executable.name + ".new")):
        try:
            leftover.unlink(missing_ok=True)
        except OSError:
            pass


def end_process_after(seconds: float) -> None:
    """Se algo travar ao fechar, não deixa o programa preso escondido (e o .exe dele em uso)."""
    if not getattr(sys, "frozen", False):        # pelo código-fonte (e nos testes) não encerra nada
        return
    timer = threading.Timer(seconds, os._exit, (0,))
    timer.daemon = True
    timer.start()


class CheckWorker(QThread):
    found = Signal(object)          # Release ou None
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

    def run(self) -> None:
        try:
            self.found.emit(fetch_latest())
        except UpdateError as ex:
            self.failed.emit(str(ex))
        except Exception as ex:
            logger.exception("Falha ao procurar atualização")
            self.failed.emit(f"erro inesperado ({type(ex).__name__})")


def _discard(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


class DownloadWorker(QThread):
    progress = Signal(int)          # porcentagem
    ready = Signal(str)             # caminho do .exe instalado
    failed = Signal(str)

    def __init__(self, release: Release, executable: Path, parent=None):
        super().__init__(parent)
        self.release = release
        self.executable = executable

    def run(self) -> None:
        new_file = self.executable.with_name(self.executable.name + ".new")
        try:
            check_folder(self.executable)
            download(self.release, new_file,
                     lambda done, total: self.progress.emit(int(done * 100 / total) if total else 0))
            self.ready.emit(str(install(new_file, self.executable)))
        except UpdateError as ex:
            _discard(new_file)
            self.failed.emit(str(ex))
        except OSError as ex:
            logger.exception("Falha ao trocar o arquivo do programa")
            _discard(new_file)
            self.failed.emit(f"o Windows não deixou trocar o arquivo do programa ({ex.strerror or ex}). Feche outras "
                             "janelas do programa e tente de novo, ou clique em Baixar pelo site")
        except Exception as ex:
            logger.exception("Falha ao atualizar")
            _discard(new_file)
            self.failed.emit(f"erro inesperado ({type(ex).__name__})")
