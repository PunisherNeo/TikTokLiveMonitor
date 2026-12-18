"""Lista local de pessoas para tratar depois da live. Não executa nada no TikTok."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

PENDING, BANNED, RESOLVED = "pendente", "banido", "resolvido"
STATUS_LABELS = {PENDING: "Pendente", BANNED: "Banido", RESOLVED: "Resolvido"}


@dataclass
class BlacklistEntry:
    username: str
    nickname: str = ""
    message: str = ""            # o que a pessoa escreveu quando foi adicionada
    live_username: str = ""
    added_at: str = ""           # ISO 8601, com fuso
    status: str = PENDING
    status_changed_at: str = ""

    def added_text(self) -> str:
        try:
            return f"{datetime.fromisoformat(self.added_at):%d/%m/%Y %H:%M:%S}"
        except ValueError:
            return ""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Blacklist:
    """Guardada em blacklist.json; cada mudança é gravada na hora."""

    def __init__(self, path: Path):
        self.path = path
        self.warning: str | None = None
        self._entries: dict[str, BlacklistEntry] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, list):
                raise ValueError("formato inesperado")
        except (OSError, ValueError) as ex:
            backup = self.path.with_suffix(f".{datetime.now():%Y%m%d-%H%M%S}.bak")
            self.warning = f"blacklist.json ilegível ({ex}). O arquivo foi guardado como {backup.name}."
            try:
                os.replace(self.path, backup)
            except OSError:
                pass
            return
        names = {item.name for item in fields(BlacklistEntry)}
        for item in raw:
            if not isinstance(item, dict) or not isinstance(item.get("username"), str) or not item["username"]:
                continue
            entry = BlacklistEntry(**{k: v for k, v in item.items() if k in names and isinstance(v, str)})
            if entry.status not in STATUS_LABELS:
                entry.status = PENDING
            self._entries[entry.username.casefold()] = entry

    def _save(self) -> None:
        temp = self.path.with_suffix(".json.tmp")
        temp.write_text(json.dumps([asdict(e) for e in self._entries.values()], ensure_ascii=False, indent=2),
                        encoding="utf-8")
        os.replace(temp, self.path)

    def get(self, username: str) -> BlacklistEntry | None:
        return self._entries.get(username.casefold())

    def entries(self) -> list[BlacklistEntry]:
        """Pendentes primeiro; em cada grupo, os mais recentes primeiro."""
        recent = sorted(self._entries.values(), key=lambda e: e.added_at, reverse=True)
        return sorted(recent, key=lambda e: e.status != PENDING)

    def pending_count(self) -> int:
        return sum(e.status == PENDING for e in self._entries.values())

    def add(self, username: str, nickname: str, message: str, live_username: str) -> bool:
        if not username or self.get(username):
            return False
        self._entries[username.casefold()] = BlacklistEntry(username, nickname, message, live_username, _now())
        self._save()
        return True

    def set_status(self, usernames: list[str], status: str) -> None:
        for username in usernames:
            entry = self.get(username)
            if entry and entry.status != status:
                entry.status, entry.status_changed_at = status, _now()
        self._save()

    def remove(self, usernames: list[str]) -> None:
        for username in usernames:
            self._entries.pop(username.casefold(), None)
        self._save()
