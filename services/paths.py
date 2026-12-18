"""Onde o aplicativo guarda seus dados (sem caminhos fixos de um computador)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_FOLDER = "TikTokLiveMonitor"


def data_dir() -> Path:
    """Executável: %LOCALAPPDATA%\\TikTokLiveMonitor. Código-fonte: pasta do projeto.

    A variável TTLM_DATA_DIR permite escolher outra pasta.
    """
    custom = os.environ.get("TTLM_DATA_DIR")
    if custom:
        path = Path(custom)
    elif getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        path = Path(base) / APP_FOLDER
    else:
        path = Path(__file__).resolve().parent.parent
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource_path(relative: str) -> Path:
    base = getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent.parent
    return Path(base) / relative
