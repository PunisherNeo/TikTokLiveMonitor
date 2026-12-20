"""Sons padrão: a pasta `biblioteca` do repositório do GitHub vira a subpasta "Padrão".

Uma consulta à API do GitHub lista os arquivos; o programa baixa os que faltam ou
mudaram e confere cada um pelo SHA do Git. Nada fora da subpasta "Padrão" é tocado.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from PySide6.QtCore import QThread, Signal

from services import updater
from services.app_log import logger
from services.interactions import AUDIO_TYPES, DEFAULT_AUDIOS, MAX_AUDIO_BYTES
from version import UPDATE_REPO

REPO_FOLDER = "biblioteca"
BRANCH = "main"
MAX_FILES = 300
RAW = os.environ.get("TTLM_RAW_BASE", "https://raw.githubusercontent.com")


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def remote_files(repo: str = UPDATE_REPO) -> list[dict]:
    """Áudios da pasta `biblioteca` do repositório: caminho relativo, sha e tamanho."""
    import httpx
    try:
        with updater._client() as client:
            response = client.get(f"{updater.API}/repos/{repo}/git/trees/{BRANCH}", params={"recursive": "1"})
            if response.status_code in (404, 409):         # repositório vazio ou sem a pasta
                return []
            response.raise_for_status()
            tree = response.json().get("tree", [])
    except httpx.HTTPError as ex:
        raise updater.UpdateError(f"sem resposta do GitHub ({type(ex).__name__})") from ex
    except ValueError as ex:
        raise updater.UpdateError("resposta inesperada do GitHub") from ex
    files = []
    for item in tree:
        path = str(item.get("path") or "")
        if item.get("type") != "blob" or not path.startswith(REPO_FOLDER + "/"):
            continue
        relative = PurePosixPath(path).relative_to(REPO_FOLDER)
        if relative.suffix.lower() not in AUDIO_TYPES or ".." in relative.parts:
            continue
        if int(item.get("size") or 0) > MAX_AUDIO_BYTES:
            continue
        files.append({"path": path, "relative": relative.as_posix(), "sha": item.get("sha"),
                      "size": int(item.get("size") or 0)})
    return files[:MAX_FILES]


def sync(library_folder: Path, repo: str = UPDATE_REPO) -> list[str]:
    """Baixa sons novos ou alterados. Devolve os nomes baixados."""
    import httpx
    target_root = library_folder / DEFAULT_AUDIOS
    state_path = library_folder.parent / "biblioteca_padrao.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    downloaded = []
    files = remote_files(repo)
    with updater._client() as client:
        for item in files:
            target = target_root.joinpath(*PurePosixPath(item["relative"]).parts)
            if target.exists() and state.get(item["relative"]) == item["sha"]:
                continue
            if target.exists() and git_blob_sha(target.read_bytes()) == item["sha"]:
                state[item["relative"]] = item["sha"]
                continue
            url = f"{RAW}/{repo}/{BRANCH}/{quote(item['path'])}"
            try:
                response = client.get(url)
                response.raise_for_status()
                data = response.content
                if git_blob_sha(data) != item["sha"]:
                    raise ValueError("arquivo não confere com o do repositório")
                target.parent.mkdir(parents=True, exist_ok=True)
                temp = target.with_name(target.name + ".part")
                temp.write_bytes(data)
                os.replace(temp, target)
                state[item["relative"]] = item["sha"]
                downloaded.append(item["relative"])
            except (httpx.HTTPError, ValueError, OSError) as ex:
                logger.info("Som padrão %s não baixou: %r", item["relative"], ex)
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return downloaded


class LibrarySyncWorker(QThread):
    done = Signal(object)       # lista de nomes baixados
    failed = Signal(str)

    def __init__(self, library_folder: Path, parent=None):
        super().__init__(parent)
        self.library_folder = library_folder

    def run(self) -> None:
        try:
            self.done.emit(sync(self.library_folder))
        except updater.UpdateError as ex:
            self.failed.emit(str(ex))
        except Exception as ex:
            logger.exception("Falha ao buscar sons padrão")
            self.failed.emit(f"erro inesperado ({type(ex).__name__})")
