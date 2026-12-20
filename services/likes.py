"""Rankings da sessão atual (curtidas e comentários); zeram a cada nova conexão."""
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


class RankBoard:
    """Soma uma quantidade por pessoa (curtidas, comentários…)."""

    def __init__(self):
        self._people: dict[str, Liker] = {}
        self.since = datetime.now().astimezone()

    def add_count(self, username: str, nickname: str, amount: int, when: datetime) -> None:
        key = (username or nickname).casefold()
        if not key:
            return
        person = self._people.get(key)
        if person is None:
            person = self._people[key] = Liker(username or nickname)
        person.likes += amount
        person.nickname = nickname or person.nickname
        person.last_at = when

    def ranking(self) -> list[Liker]:
        return sorted(self._people.values(), key=lambda p: (-p.likes, p.username.casefold()))

    def counted(self) -> int:
        """Soma das curtidas que o TikTok informou pessoa a pessoa."""
        return sum(p.likes for p in self._people.values())

    def reset(self) -> None:
        self._people.clear()
        self.since = datetime.now().astimezone()


class LikeBoard(RankBoard):
    def add(self, batch: LikeBatch) -> None:
        self.add_count(batch.username, batch.nickname, batch.count, batch.timestamp)


class CommentBoard(RankBoard):
    """Quantos comentários cada pessoa fez na sua live."""
