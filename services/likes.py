"""Rankings da sessão atual (presentes, comentários e curtidas); zeram a cada nova conexão."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from models.events import GiftReceived, Identity, LikeBatch


@dataclass
class Liker:
    username: str
    nickname: str = ""
    likes: int = 0
    last_at: datetime | None = None
    avatar_url: str | None = None      # foto de perfil, quando o TikTok informou


class RankBoard:
    """Soma uma quantidade por pessoa (curtidas, comentários…)."""

    def __init__(self):
        self._people: dict[str, Liker] = {}
        self.since = datetime.now().astimezone()

    def add_count(self, username: str, nickname: str, amount: int, when: datetime,
                  avatar_url: str | None = None) -> None:
        key = (username or nickname).casefold()
        if not key:
            return
        person = self._people.get(key)
        if person is None:
            person = self._people[key] = Liker(username or nickname)
        person.likes += amount
        person.nickname = nickname or person.nickname
        person.last_at = when
        person.avatar_url = avatar_url or person.avatar_url

    def ranking(self) -> list[Liker]:
        return sorted(self._people.values(), key=lambda p: (-p.likes, p.username.casefold()))

    def counted(self) -> int:
        """Soma das curtidas que o TikTok informou pessoa a pessoa."""
        return sum(p.likes for p in self._people.values())

    def restore(self, people: Iterable[Liker]) -> None:
        self._people = {(p.username or p.nickname).casefold(): p for p in people}

    def reset(self) -> None:
        self._people.clear()
        self.since = datetime.now().astimezone()


class LikeBoard(RankBoard):
    def add(self, batch: LikeBatch) -> None:
        self.add_count(batch.username, batch.nickname, batch.count, batch.timestamp)


class CommentBoard(RankBoard):
    """Quantos comentários cada pessoa fez na sua live."""


class GiftBoard(RankBoard):
    """Quantas moedas cada pessoa enviou para você nesta live."""

    def __init__(self):
        super().__init__()
        self.units: dict[str, int] = {}          # presente -> unidades (para o "mais enviado")

    def add(self, gift: GiftReceived) -> None:
        self.add_count(gift.username, gift.nickname, gift.diamond_total or 0, gift.timestamp, gift.avatar_url)
        label = gift.gift_label()
        self.units[label] = self.units.get(label, 0) + gift.quantity

    def most_sent(self) -> tuple[str, int] | None:
        if not self.units:
            return None
        return max(self.units.items(), key=lambda item: (item[1], item[0]))

    def reset(self) -> None:
        super().reset()
        self.units.clear()


class FollowBook:
    """O que se sabe, nesta sessão, sobre quem segue você (pelo selo dos comentários e por novos seguidores)."""

    def __init__(self):
        self._known: dict[str, bool] = {}

    def learn(self, username: str, identity: Identity | None) -> None:
        if username and identity is not None:
            self._known[username.casefold()] = identity.follows

    def followed(self, username: str) -> None:
        if username:
            self._known[username.casefold()] = True

    def follows(self, username: str) -> bool | None:
        return self._known.get(username.casefold()) if username else None

    def dump(self) -> dict[str, bool]:
        return dict(self._known)

    def restore(self, known: dict[str, bool]) -> None:
        self._known.update({str(k): bool(v) for k, v in known.items()})

    def reset(self) -> None:
        self._known.clear()
