"""Modelos normalizados. A interface e o armazenamento só conhecem estas classes,
nunca os objetos Protobuf da biblioteca TikTokLive."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any


# Quebras de linha e controles de direção (RTL) poderiam desmontar o formato da linha.
_UNSAFE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029\u202a-\u202e\u2066-\u2069]+")


def single_line(text: str) -> str:
    return _UNSAFE.sub(" ", text).encode("utf-8", "replace").decode("utf-8")


def format_moment(moment: datetime) -> str:
    """Data e hora no padrão brasileiro: 24/10/2026 20:15:22."""
    return f"{moment:%d/%m/%Y %H:%M:%S}"


def format_int(value: int) -> str:
    """1234567 -> '1.234.567' (padrão brasileiro)."""
    return f"{value:,}".replace(",", ".")


def person_label(nickname: str, username: str) -> str:
    if nickname and username:
        return f"{nickname} (@{username})"
    if username:
        return f"@{username}"
    return nickname or "Usuário não identificado"


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat(timespec="seconds") if moment else None


@dataclass(frozen=True, slots=True)
class Identity:
    """Relação de quem comentou com o dono da live, como o TikTok informa no próprio comentário."""
    follower: bool = False
    mutual: bool = False             # vocês se seguem
    moderator: bool = False
    subscriber: bool = False         # assinante / super fã
    gift_giver: bool = False         # já enviou presente para o criador alguma vez
    fan_level: int | None = None     # nível no fã-clube (Heart Me); 0 = fora ou inativo; None = não informado
    follow_known: bool = True        # False: o TikTok não disse se a pessoa segue

    @property
    def follows(self) -> bool:
        return self.follower or self.mutual

    def describe(self, host: str = "você") -> str:
        """Ex.: "Segue você · Moderador"."""
        if self.mutual:
            parts = ["Vocês se seguem" if host == "você" else f"Segue {host} (mútuo)"]
        elif self.follower:
            parts = [f"Segue {host}"]
        else:
            parts = [f"Não segue {host}"] if self.follow_known else []
        if self.moderator:
            parts.append("Moderador")
        if self.subscriber:
            parts.append("Super fã")
        if self.fan_level:
            parts.append(f"Fã-clube nível {self.fan_level}")
        return " · ".join(parts)

    def to_record(self) -> dict[str, bool]:
        return {"segue": self.follows, "mutuo": self.mutual, "moderador": self.moderator,
                "assinante": self.subscriber, "nivel_fa": self.fan_level}


@dataclass(frozen=True, slots=True)
class ChatMessage:
    FILE = "chat"
    timestamp: datetime          # horário local, com fuso
    session_id: str
    live_username: str
    nickname: str
    username: str
    message: str
    room_id: str | None = None
    event_id: str | None = None
    tiktok_timestamp: datetime | None = None
    identity: Identity | None = None     # None: o TikTok não informou

    def display_text(self) -> str:
        who = person_label(self.nickname, self.username)
        return single_line(f"[{format_moment(self.timestamp)}] {who}: {self.message}")

    def to_record(self) -> dict[str, Any]:
        return {
            "timestamp": _iso(self.timestamp),
            "session_id": self.session_id,
            "live_username": self.live_username,
            "nickname": self.nickname,
            "username": self.username,
            "message": self.message,
            "room_id": self.room_id,
            "event_id": self.event_id,
            "tiktok_timestamp": _iso(self.tiktok_timestamp),
            "identidade": self.identity.to_record() if self.identity else None,
        }


@dataclass(frozen=True, slots=True)
class GiftReceived:
    FILE = "presentes"
    timestamp: datetime
    session_id: str
    live_username: str
    nickname: str
    username: str
    gift_id: int | None
    gift_name: str
    quantity: int
    diamond_unit_price: int | None   # None = o TikTok não informou o preço
    room_id: str | None = None
    event_id: str | None = None
    tiktok_timestamp: datetime | None = None
    image_url: str | None = None     # imagem do presente nos servidores do TikTok
    gift_type: int | None = None     # 1 = presente que forma sequência
    to_username: str = ""            # para quem foi, quando o TikTok informa (batalhas: pode ser o adversário)
    to_user_id: int | None = None
    identity: Identity | None = None
    avatar_url: str | None = None    # foto de perfil de quem enviou (endereço que vence em alguns dias)

    @property
    def diamond_total(self) -> int | None:
        if self.diamond_unit_price is None:
            return None
        return self.quantity * self.diamond_unit_price

    def gift_label(self) -> str:
        if self.gift_name:
            return self.gift_name
        return f"Presente #{self.gift_id}" if self.gift_id else "Presente sem nome"

    def coins_text(self) -> str:
        total = self.diamond_total
        if total is None:
            return "valor não informado"
        return f"{format_int(total)} {'moeda' if total == 1 else 'moedas'}"

    def display_text(self) -> str:
        who = person_label(self.nickname, self.username)
        return single_line(f"[{format_moment(self.timestamp)}] {who}: enviou {self.gift_label()} "
                           f"× {format_int(self.quantity)} — {self.coins_text()}")

    def to_record(self) -> dict[str, Any]:
        return {
            "timestamp": _iso(self.timestamp),
            "session_id": self.session_id,
            "live_username": self.live_username,
            "nickname": self.nickname,
            "username": self.username,
            "gift_id": self.gift_id,
            "gift_name": self.gift_name,
            "quantity": self.quantity,
            "diamond_unit_price": self.diamond_unit_price,
            "diamond_total": self.diamond_total,
            "gift_image_url": self.image_url,
            "identidade": self.identity.to_record() if self.identity else None,
            "room_id": self.room_id,
            "event_id": self.event_id,
            "tiktok_timestamp": _iso(self.tiktok_timestamp),
        }


RESULT_LABELS = {"vitoria": "vitória", "derrota": "derrota", "empate": "empate"}


@dataclass(frozen=True, slots=True)
class Participant:
    """Um criador dentro da batalha."""
    user_id: int | None
    nickname: str
    username: str
    room_id: str | None
    avatar_url: str | None = None      # foto de perfil (endereço que vence em alguns dias)

    def label(self) -> str:
        if self.nickname or self.username:
            return person_label(self.nickname, self.username)
        return f"sala {self.room_id}" if self.room_id else "adversário não identificado"


@dataclass(frozen=True, slots=True)
class BattleUpdate:
    """Mudança numa batalha: início, placar novo ou fim."""
    phase: str                         # "start", "score" ou "end"
    battle_id: str
    opponents: tuple[Participant, ...]
    my_score: int | None = None
    opponent_score: int | None = None
    started_at: datetime | None = None
    me: Participant | None = None      # o dono da live monitorada, se o TikTok o descreveu

    @property
    def opponent(self) -> Participant | None:
        return self.opponents[0] if self.opponents else None

    @property
    def result(self) -> str | None:
        if self.my_score is None or self.opponent_score is None:
            return None
        if self.my_score == self.opponent_score:
            return "empate"
        return "vitoria" if self.my_score > self.opponent_score else "derrota"


@dataclass(frozen=True, slots=True)
class BattleRecord:
    FILE = "batalhas"
    timestamp: datetime                # fim da batalha (ou do monitoramento)
    started_at: datetime | None
    session_id: str
    live_username: str
    battle_id: str
    opponent_nickname: str
    opponent_username: str
    opponent_user_id: int | None
    opponent_room_id: str | None
    my_score: int | None
    opponent_score: int | None
    result: str | None                 # "vitoria", "derrota", "empate" ou None
    other_opponents: tuple[str, ...] = ()

    def score_text(self) -> str:
        if self.my_score is None or self.opponent_score is None:
            return "placar não informado"
        return f"{format_int(self.my_score)} × {format_int(self.opponent_score)}"

    def result_text(self) -> str:
        return RESULT_LABELS.get(self.result or "", "sem resultado")

    def opponent_label(self) -> str:
        return Participant(self.opponent_user_id, self.opponent_nickname, self.opponent_username,
                           self.opponent_room_id).label()

    def display_text(self) -> str:
        extra = f" e {', '.join('@' + name for name in self.other_opponents)}" if self.other_opponents else ""
        return single_line(f"[{format_moment(self.timestamp)}] Batalha contra {self.opponent_label()}{extra}: "
                           f"{self.result_text()}, {self.score_text()}")

    def to_record(self) -> dict[str, Any]:
        return {
            "timestamp": _iso(self.timestamp), "started_at": _iso(self.started_at),
            "session_id": self.session_id, "live_username": self.live_username, "battle_id": self.battle_id,
            "opponent_nickname": self.opponent_nickname, "opponent_username": self.opponent_username,
            "opponent_user_id": self.opponent_user_id, "opponent_room_id": self.opponent_room_id,
            "my_score": self.my_score, "opponent_score": self.opponent_score, "result": self.result,
            "other_opponents": list(self.other_opponents),
        }

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> "BattleRecord":
        started = record.get("started_at")
        return cls(
            timestamp=datetime.fromisoformat(record["timestamp"]),
            started_at=datetime.fromisoformat(started) if started else None,
            session_id=record.get("session_id") or "", live_username=record.get("live_username") or "",
            battle_id=str(record.get("battle_id") or ""),
            opponent_nickname=record.get("opponent_nickname") or "",
            opponent_username=record.get("opponent_username") or "",
            opponent_user_id=record.get("opponent_user_id"), opponent_room_id=record.get("opponent_room_id"),
            my_score=record.get("my_score"), opponent_score=record.get("opponent_score"),
            result=record.get("result"), other_opponents=tuple(record.get("other_opponents") or ()),
        )


def event_from_record(record: dict[str, Any]) -> ChatMessage | GiftReceived:
    """Reconstrói um evento a partir de uma linha dos arquivos .jsonl."""
    common = {
        "timestamp": datetime.fromisoformat(record["timestamp"]),
        "session_id": record.get("session_id") or "", "live_username": record.get("live_username") or "",
        "nickname": record.get("nickname") or "", "username": record.get("username") or "",
    }
    if "message" in record:
        return ChatMessage(**common, message=record["message"])
    return GiftReceived(**common, gift_id=record.get("gift_id"), gift_name=record.get("gift_name") or "",
                        quantity=record["quantity"], diamond_unit_price=record.get("diamond_unit_price"))


@dataclass(frozen=True, slots=True)
class LikeBatch:
    """Uma leva de curtidas: o TikTok junta vários toques num aviso só."""
    timestamp: datetime
    nickname: str
    username: str
    count: int
    room_total: int | None       # total de curtidas da live, segundo o TikTok
    avatar_url: str | None = None


ACTIVITY_TEXT = {"follow": "começou a seguir você", "share": "compartilhou a live", "join": "entrou na live"}


@dataclass(frozen=True, slots=True)
class Activity:
    """Alguém seguiu, compartilhou a live ou entrou nela."""
    FILE = "atividade"
    timestamp: datetime
    session_id: str
    live_username: str
    kind: str                    # "follow", "share" ou "join"
    nickname: str
    username: str
    event_id: str | None = None

    def action_text(self) -> str:
        return ACTIVITY_TEXT.get(self.kind, self.kind)

    def display_text(self) -> str:
        who = person_label(self.nickname, self.username)
        return single_line(f"[{format_moment(self.timestamp)}] {who} {self.action_text()}")

    def to_record(self) -> dict[str, Any]:
        return {"timestamp": _iso(self.timestamp), "session_id": self.session_id,
                "live_username": self.live_username, "tipo": self.kind, "nickname": self.nickname,
                "username": self.username, "event_id": self.event_id}


@dataclass(frozen=True, slots=True)
class StickersSent:
    """Figurinhas (emotes da live) enviadas numa mensagem: sozinhas ou dentro de um comentário."""
    timestamp: datetime
    nickname: str
    username: str
    stickers: tuple[tuple[str, str | None], ...]      # (código no TikTok, imagem), na ordem


@dataclass(slots=True)
class SessionStats:
    """Contadores da sessão atual."""
    diamonds: int = 0
    gift_events: int = 0
    gift_units: int = 0
    messages: int = 0
    likes: int = 0               # total da live informado pelo TikTok (ou a soma, se ele não informar)
    follows: int = 0             # pessoas diferentes que começaram a seguir
    shares: int = 0
    joins: int = 0               # avisos de entrada (o TikTok não avisa todas em lives cheias)
    viewers: int = 0             # espectadores agora, segundo o TikTok
    peak_viewers: int = 0
    likes_base: int = 0          # curtidas de uma sala anterior da mesma live (o total do TikTok recomeça)

    def set_viewers(self, count: int) -> None:
        self.viewers = count
        self.peak_viewers = max(self.peak_viewers, count)

    def add_like(self, batch: LikeBatch) -> None:
        if batch.room_total:
            self.likes = max(self.likes, self.likes_base + batch.room_total)
        else:
            self.likes += batch.count

    def add_gift(self, gift: GiftReceived) -> None:
        self.gift_events += 1
        self.gift_units += gift.quantity
        self.diamonds += gift.diamond_total or 0

    def add_message(self) -> None:
        self.messages += 1
