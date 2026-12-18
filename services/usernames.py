from __future__ import annotations

import re


def clean_username(raw: str) -> str:
    """Aceita 'usuario', '@usuario', espaços extras ou o link completo da live."""
    text = re.sub(r"\s+", "", raw or "")
    link = re.search(r"tiktok\.com/@?([^/?#]+)", text, re.IGNORECASE)
    if link:
        text = link.group(1)
    text = text.lstrip("@").split("/")[0].split("?")[0]
    return text
