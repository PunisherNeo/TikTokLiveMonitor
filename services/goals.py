"""Metas de moedas: quanto cada pessoa já enviou e quais recompensas conquistou."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from pathlib import Path

from models.events import GiftReceived, format_int
from services.app_log import logger

DEFAULT_TIERS = [(300, "Nome no mural", True), (1000, "Recompensa especial", False)]


@dataclass
class Tier:
    coins: int
    reward: str
    repeat: bool = False      # True: vale de novo a cada `coins` moedas (300, 600, 900…)

    def times(self, total: int) -> int:
        """Quantas vezes quem somou `total` moedas ganhou esta recompensa."""
        if total < self.coins:
            return 0
        return total // self.coins if self.repeat else 1

    def describe(self) -> str:
        return f"a cada {format_int(self.coins)}" if self.repeat else format_int(self.coins)


@dataclass
class Supporter:
    username: str
    nickname: str = ""
    coins: int = 0
    delivered: dict[str, int] = field(default_factory=dict)   # valor da faixa -> quantas já entregues
    last_gift_at: str = ""


@dataclass(frozen=True)
class Reached:
    supporter: Supporter
    tier: Tier
    times: int          # total de vezes que a pessoa já ganhou esta recompensa
    new: int = 1        # quantas vezes ganhou com este presente


@dataclass(frozen=True)
class Reward:
    tier: Tier
    earned: int
    delivered: int

    @property
    def pending(self) -> int:
        return max(0, self.earned - self.delivered)


def parse_time(text: str) -> time:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text or "")
    hour, minute = (int(match[1]), int(match[2])) if match else (6, 0)
    return time(hour, minute) if hour < 24 and minute < 60 else time(6, 0)


def last_turn(now: datetime, at: time) -> datetime:
    """A última vez que o relógio passou por esse horário."""
    turn = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return turn if turn <= now else turn - timedelta(days=1)


def _moment(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text).astimezone()
    except (TypeError, ValueError):
        return None


class GoalBoard:
    """Soma as moedas por pessoa desde o último "zerar". Gravado em metas.json.

    Ao zerar, o placar inteiro (com as entregas) vai para a pasta metas_anteriores, num arquivo igual a este."""

    def __init__(self, path: Path):
        self.path = path
        self.warning: str | None = None
        self.tiers: list[Tier] = [Tier(c, r, repeat) for c, r, repeat in DEFAULT_TIERS]
        self.since = _now()
        self.until = ""                      # só nos placares guardados: quando terminou
        self._people: dict[str, Supporter] = {}
        self._load()

    # ------------------------------------------------------------- arquivo
    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
            tiers = [Tier(int(t["coins"]), str(t["reward"]), bool(t.get("repeat", False)))
                     for t in raw.get("tiers", []) if int(t["coins"]) > 0]
            people = {}
            for item in raw.get("supporters", []):
                delivered = item.get("delivered", {})
                if isinstance(delivered, list):           # formato da versão 1.3: lista de faixas entregues
                    delivered = {str(v): 1 for v in delivered}
                person = Supporter(str(item["username"]), str(item.get("nickname", "")), int(item.get("coins", 0)),
                                   {str(k): int(v) for k, v in delivered.items()}, str(item.get("last_gift_at", "")))
                people[person.username.casefold()] = person
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex:
            backup = self.path.with_suffix(f".{datetime.now():%Y%m%d-%H%M%S}.bak")
            self.warning = f"metas.json ilegível ({ex}). O arquivo foi guardado como {backup.name}."
            try:
                os.replace(self.path, backup)
            except OSError:
                pass
            return
        self.tiers = sorted(tiers, key=lambda t: t.coins)
        self.since = str(raw.get("since") or self.since)
        self.until = str(raw.get("until") or "")
        self._people = people

    def save(self) -> None:
        self._write(self.path, {})

    def _write(self, path: Path, extra: dict) -> None:
        data = {
            "since": self.since,
            **({"until": self.until} if self.until else {}),
            **extra,
            "tiers": [{"coins": t.coins, "reward": t.reward, "repeat": t.repeat} for t in self.tiers],
            "supporters": [vars(p) for p in self._people.values()],
        }
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, path)

    # -------------------------------------------------------------- metas
    def set_tier(self, coins: int, reward: str, repeat: bool = False) -> None:
        self.tiers = sorted([t for t in self.tiers if t.coins != coins] + [Tier(coins, reward.strip(), repeat)],
                            key=lambda t: t.coins)

    def remove_tier(self, coins: int) -> None:
        self.tiers = [t for t in self.tiers if t.coins != coins]

    # ------------------------------------------------------------- placar
    def add_gift(self, gift: GiftReceived) -> list[Reached]:
        """Soma o presente e devolve as metas que a pessoa acabou de atingir."""
        total = gift.diamond_total
        key = (gift.username or gift.nickname).casefold()
        if not total or not key:
            return []                       # sem preço conhecido não há o que somar
        person = self._people.get(key)
        if person is None:
            person = self._people[key] = Supporter(gift.username or gift.nickname)
        before = person.coins
        person.coins += total
        person.nickname = gift.nickname or person.nickname
        person.last_gift_at = gift.timestamp.isoformat(timespec="seconds")
        return [Reached(person, t, t.times(person.coins), t.times(person.coins) - t.times(before))
                for t in self.tiers if t.times(person.coins) > t.times(before)]

    def supporters(self) -> list[Supporter]:
        return sorted(self._people.values(), key=lambda p: (-p.coins, p.username.casefold()))

    def get(self, username: str) -> Supporter | None:
        return self._people.get(username.casefold())

    def rewards(self, person: Supporter) -> list[Reward]:
        """Recompensas que a pessoa já ganhou, com quantas vezes e quantas foram entregues."""
        result = []
        for tier in self.tiers:
            earned = tier.times(person.coins)
            if earned:
                result.append(Reward(tier, earned, min(earned, person.delivered.get(str(tier.coins), 0))))
        return result

    def pending(self, person: Supporter) -> int:
        return sum(r.pending for r in self.rewards(person))

    def next_goal(self, person: Supporter) -> tuple[int, Tier] | None:
        """A próxima marca de moedas que dá recompensa: (total a atingir, faixa)."""
        options = []
        for tier in self.tiers:
            if tier.repeat:
                options.append(((person.coins // tier.coins + 1) * tier.coins, tier))
            elif person.coins < tier.coins:
                options.append((tier.coins, tier))
        return min(options, key=lambda option: option[0], default=None)

    def pending_count(self) -> int:
        return sum(self.pending(p) for p in self._people.values())

    def mark_delivered(self, usernames: list[str], delivered: bool = True) -> None:
        """Entregue: tudo que a pessoa ganhou até agora. Desfazer: nada entregue."""
        for name in usernames:
            person = self.get(name)
            if person is not None:
                person.delivered = {str(r.tier.coins): r.earned for r in self.rewards(person)} if delivered else {}

    def deliver_one(self, usernames: list[str]) -> None:
        """Entrega uma unidade de cada recompensa pendente (ex.: um nome no mural por vez)."""
        for name in usernames:
            person = self.get(name)
            if person is None:
                continue
            for reward in self.rewards(person):
                if reward.pending:
                    person.delivered[str(reward.tier.coins)] = reward.delivered + 1

    def reset(self) -> None:
        self._people.clear()
        self.since = _now()

    # --------------------------------------------------- zerar guardando
    @property
    def archive(self) -> Path:
        return self.path.parent / "metas_anteriores"

    def is_due(self, at: time, now: datetime, not_before: str = "") -> bool:
        """Já passou do horário de zerar desde que esta contagem começou?"""
        starts = [m for m in (_moment(self.since), _moment(not_before)) if m is not None]
        return bool(starts) and max(starts) < last_turn(now, at)

    def store_and_reset(self) -> Path | None:
        """Guarda o placar em metas_anteriores e começa outro. Se não der para guardar, não zera (OSError)."""
        saved = None
        if self._people:
            self.archive.mkdir(parents=True, exist_ok=True)
            now = datetime.now()
            saved = self.archive / f"{now:%Y-%m-%d_%H%M%S}.json"
            self._write(saved, {"until": _now()})
        self.reset()
        return saved

    def previous(self, limit: int = 120) -> list["GoalBoard"]:
        """Placares guardados, do mais novo para o mais antigo."""
        result = []
        for path in sorted(self.archive.glob("????-??-??_??????.json"), reverse=True)[:limit]:
            board = GoalBoard(path)
            if board.warning:
                logger.warning(board.warning)
            elif board.supporters():
                result.append(board)
        return result

    def since_text(self) -> str:
        moment = _moment(self.since)
        return f"{moment:%d/%m/%Y %H:%M}" if moment else ""

    def until_text(self) -> str:
        moment = _moment(self.until)
        return f"{moment:%d/%m/%Y %H:%M}" if moment else ""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
