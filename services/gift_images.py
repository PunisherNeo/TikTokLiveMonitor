"""Imagens dos presentes: baixadas dos servidores do TikTok uma vez e guardadas no computador.

As imagens não vêm no repositório (são do TikTok). O endereço chega em cada evento de
presente; a primeira vez que um presente aparece, a imagem é baixada em segundo plano
e salva em <dados>/cache/presentes. Das próximas vezes ela é lida do disco.
"""
from __future__ import annotations

import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage

from services.app_log import logger

ICON_PIXELS = 40            # guardado em 40 px: fica nítido a 20 px em telas com zoom
MAX_BYTES = 3_000_000
RETRY_AFTER = 600           # segundos até tentar de novo uma imagem que falhou


def image_key(gift_id: int | None, url: str | None) -> str | None:
    if gift_id:
        return f"gift-{gift_id}"
    if url:
        return "gift-" + hashlib.sha1(url.encode()).hexdigest()[:16]
    return None


def _safe_url(url: str | None) -> bool:
    try:
        parts = urlparse(url or "")
    except ValueError:
        return False
    return parts.scheme == "https" and bool(parts.hostname)


class GiftImages(QObject):
    """Fornece a imagem de cada presente; avisa por `ready` quando uma imagem chega."""
    ready = Signal(str, QImage)

    def __init__(self, folder: Path, parent=None):
        super().__init__(parent)
        self.folder = folder
        self._memory: dict[str, QImage] = {}
        self._pending: set[str] = set()
        self._failed: dict[str, float] = {}
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="imagens")

    def image(self, key: str, url: str | None) -> QImage | None:
        """A imagem, se já estiver à mão; senão começa a buscar e devolve None."""
        if key in self._memory:
            return self._memory[key]
        path = self._path(key)
        if path.exists():
            image = QImage(str(path))
            if not image.isNull():
                self._memory[key] = image
                return image
        if (_safe_url(url) and key not in self._pending
                and time.monotonic() - self._failed.get(key, -RETRY_AFTER) >= RETRY_AFTER):
            self._pending.add(key)
            self._pool.submit(self._download, key, url)
        return None

    def _path(self, key: str) -> Path:
        return self.folder / f"{re.sub(r'[^A-Za-z0-9_-]', '_', key)}.png"

    def _download(self, key: str, url: str) -> None:
        import httpx
        try:
            with httpx.Client(timeout=10, follow_redirects=True) as client, client.stream("GET", url) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes(65536):
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise ValueError("imagem grande demais")
            image = QImage.fromData(bytes(data))
            if image.isNull():
                raise ValueError("formato de imagem não reconhecido")
            image = image.scaled(ICON_PIXELS, ICON_PIXELS, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                image.save(str(self._path(key)), "PNG")
            except OSError as ex:
                logger.info("Imagem de presente não pôde ser guardada: %s", ex)
            self._memory[key] = image
            self._failed.pop(key, None)
            self.ready.emit(key, image)
        except Exception as ex:                       # sem imagem, a linha continua só com o nome
            self._failed[key] = time.monotonic()
            logger.info("Imagem de presente %s não carregou: %r", key, ex)
        finally:
            self._pending.discard(key)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
