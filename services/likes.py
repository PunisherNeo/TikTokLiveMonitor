"""Ranking de curtidas da sessão atual (zera a cada nova conexão)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from models.events import LikeBatch


@dataclass
class Liker:
    username: str
    nickname: str = ""
    likes: int = 0
    last_at: datetime | None = None


class LikeBoard:
    def __init__(self):
        self._people: dict[str, Liker] = {}
        self.since = datetime.now().astimezone()

    def add(self, batch: LikeBatch) -> None:
        key = (batch.username or batch.nickname).casefold()
        if not key:
            return
        person = self._people.get(key)
        if person is None:
            person = self._people[key] = Liker(batch.username or batch.nickname)
        person.likes += batch.count
        person.nickname = batch.nickname or person.nickname
        person.last_at = batch.timestamp

    def ranking(self) -> list[Liker]:
        return sorted(self._people.values(), key=lambda p: (-p.likes, p.username.casefold()))

    def counted(self) -> int:
        """Soma das curtidas que o TikTok informou pessoa a pessoa."""
        return sum(p.likes for p in self._people.values())

    def reset(self) -> None:
        self._people.clear()
        self.since = datetime.now().astimezone()
