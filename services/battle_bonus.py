"""Bônus da batalha (dobro, triplo): a missão que o TikTok lança e o tempo em que os pontos valem mais.

O TikTok avisa quatro coisas (WebcastLinkmicBattleTaskMessage), com os horários em segundos:
  início     -> quando a missão começa e quanto dura, a meta, e quando e por quanto tempo vale o bônus
  andamento  -> quanto da meta já foi feito
  resultado  -> cumpriu, não cumpriu, ou os dois lados cumpriram
  fim        -> o bônus acabou
A virada de uma etapa para a outra não é avisada: quem acompanha o relógio é o BonusClock.
Exemplo real: aviso, 5 s; apresentação, 15 s; missão, 30 s; 6 s depois, o bônus, por 30 s.
O resultado pode vir em duas vezes: quem cumpre a missão antes da hora espera o horário previsto, mas, se o outro
lado também cumprir, vem um segundo resultado ("os dois") que adianta o bônus para dali a poucos segundos.

Bônus de primeiro presente: o TikTok não avisa. Medido em 6 batalhas de 30/12/2026: o primeiro presente de cada lado
valeu 2x ou 3x (o mesmo para os dois) quando caiu entre 28 e 49 segundos do começo; aos 50,2 já valeu normal, e no
celular a contagem é de 30 segundos. Antes dos 20 segundos ninguém mandou, então não se sabe se valeria. O
horário sai do começo da batalha, e o multiplicador, dos pontos que o primeiro presente de qualquer lado somou.
"""
from __future__ import annotations

import base64
import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from services.app_log import logger

START, PROGRESS, SETTLE, OVER = range(4)          # BattleTaskMessageType da TikTokLive
RESULTS = {0: "won", 1: "lost", 2: "both"}        # BattleTaskSettleResult
UNITS = {1: ("pessoa", "pessoas"), 2: ("moeda", "moedas")}      # a meta conta quem mandou presente ou quantas moedas
CARDS = {10: 2, 11: 3}    # USE_TOP_2_CARD e USE_TOP_3_CARD: o booster do 2º e do 3º lugar (o número é o lugar, não os pontos)
BOOSTS = {3: 2}           # quanto cada booster multiplica: visto numa batalha de verdade, só o do 3º lugar
NAMES = {2: "dobro (2x)", 3: "triplo (3x)"}
RESULT_WAIT = 10          # segundos esperando o resultado da missão antes de desistir
GET_READY = 6             # segundos entre o fim da missão e o bônus, quando o aviso não diz
SAME_TIME = 2             # diferença de horário que não conta como mudança
FIRST_AFTER, FIRST_FOR = 20, 30     # bônus de primeiro presente: começa e dura, em segundos
UNKNOWN_LENGTH = 60       # sem o TikTok dizer a duração, o bônus sai da tela depois disto
RAW_LIMIT = 8_000_000     # tamanho máximo do arquivo com o que chegou


@dataclass(frozen=True, slots=True)
class BonusUpdate:
    # Missão: "start", "progress", "won", "lost", "both", "over". Carta: "card". Primeiro presente: "battle" (a batalha
    # começou em reward_at), "first" (um lado mandou o primeiro) e "rate" (o outro lado mostrou quanto está valendo).
    kind: str
    battle_id: str = ""
    multiple: int = 0                  # 2, 3… (0: o TikTok não disse)
    mission_at: float | None = None    # horários no relógio deste computador (segundos desde 1970)
    mission_for: int = 0
    goal: int = 0
    reward_at: float | None = None
    reward_for: int = 0
    progress: int = 0
    unit: int = 0                      # 1 = pessoas, 2 = moedas
    who: str = ""                      # quem usou a carta
    place: int = 0                     # booster do 2º ou do 3º lugar
    coins: int = 0                     # primeiro presente: as moedas e os pontos que somou
    points: int = 0
    other: bool = False                # foi para o outro lado, e não para o dono desta live


def read_task(event: Any, now: float, lag: float = 0.0) -> BonusUpdate | None:
    """lag: quanto o relógio daqui está à frente do relógio do TikTok."""
    battle_id = str(_number(getattr(event, "battle_id", 0)) or "")
    kind = _number(getattr(event, "task_message_type", 0))
    if kind == START:
        config = getattr(getattr(event, "start", None), "config", None)
        if config is None:
            return None
        mission, reward = getattr(config, "target_config", None), getattr(config, "reward_config", None)
        left = _number(getattr(config, "preview_start_time", 0))      # segundos que faltam para a batalha acabar

        def moment(period: Any, name: str) -> float | None:
            exact = _moment(getattr(period, f"{name}_timestamp", 0), lag)
            if exact is not None:
                return exact
            then = _number(getattr(period, f"{name}_time", 0))
            return now + left - then if left and then and left >= then else None

        return BonusUpdate(
            "start", battle_id, _multiple(config, reward), moment(mission, "target_start"),
            _number(getattr(mission, "duration", 0)), _number(getattr(mission, "progress_target", 0)),
            moment(reward, "reward_start"), _number(getattr(reward, "duration", 0)),
            unit=_number(getattr(mission, "target_type", 0)))
    if kind == PROGRESS:
        update = getattr(event, "task_update", None)
        return BonusUpdate("progress", battle_id, progress=_number(getattr(update, "progress", 0))) if update else None
    if kind == SETTLE:
        settle = getattr(event, "task_settle", None)
        result = RESULTS.get(_number(getattr(settle, "result", 0)))
        if settle is None or result is None:
            return None
        return BonusUpdate(result, battle_id, reward_at=_moment(getattr(settle, "reward_start_timestamp", 0), lag))
    return BonusUpdate("over", battle_id) if kind == OVER else None


def read_card(event: Any, now: float) -> tuple[BonusUpdate, int] | None:
    """Booster do 2º ou do 3º lugar, e o ID de quem ele ajuda (0: não veio)."""
    place = CARDS.get(_number(getattr(event, "msg_type", 0)), 0)
    card = getattr(event, f"use_top{place}_card", None) if place else None
    if card is None:
        return None
    info = getattr(getattr(card, "card_info", None), "common", None)
    user = getattr(getattr(info, "send_user", None), "user", None)
    update = BonusUpdate("card", str(_number(getattr(event, "battle_id", 0)) or ""), BOOSTS.get(place, 0), reward_at=now,
                         reward_for=_number(getattr(info, "effect_last_duration", 0)), place=place,
                         who=str(getattr(user, "nick_name", "") or getattr(user, "display_id", "")))
    return update, _number(getattr(info, "to_anchor_id", 0)) or _number(getattr(card, "anchor_id", 0))


def times_worth(points: int, coins: int) -> int:
    """Quantas vezes o presente valeu (0: não dá para saber). Cada curtida que caia junto soma 3 pontos."""
    if coins <= 0 or points <= 0:
        return 0
    times = round(points / coins)
    exact = points == times * coins or coins >= 10 and points - times * coins in (3, 6)
    return times if exact and 1 <= times <= (5 if coins >= 10 else 3) else 0


def _multiple(config: Any, reward: Any) -> int:
    """O multiplicador mostrado na tela vem no texto da apresentação; o campo próprio fica de reserva.

    O mesmo texto usa o nome "multi" também para a meta (ex.: 100), por isso só valem números pequenos."""
    shown = []
    for period in getattr(config, "preview_config", None) or []:
        prompt = getattr(period, "prompt", None)
        key = str(getattr(prompt, "prompt_key", ""))
        for item in getattr(prompt, "elems", None) or []:
            value = _number(getattr(item, "value", 0))
            if getattr(item, "prompt_field", "") == "multi" and 2 <= value <= 9 and key.endswith("_1"):
                shown.append(value)
    return shown[0] if shown else max(0, _number(getattr(reward, "reward_multiple", 0)))


def _number(value: Any) -> int:
    try:
        return int(getattr(value, "value", value) or 0)
    except (TypeError, ValueError):
        return 0


def _moment(stamp: Any, lag: float) -> float | None:
    value = _number(stamp)
    seconds = value / 1000 if value > 10_000_000_000 else value
    return seconds + lag if seconds > 1_400_000_000 else None


class BonusClock:
    """Acompanha um bônus: devolve as linhas do chat na hora certa e a contagem que fica em cima dele.

    Cada linha é (texto, papel da cor). Recebe o horário de fora, para os testes não dependerem do relógio."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.stage = ""                # "before", "first", "waiting", "mission", "result", "ready", "reward" ou "" (nada)
        self.multiple = self.goal = self.progress = self.mission_for = self.reward_for = self.unit = 0
        self.mission_at: float | None = None
        self._told: tuple = ()
        self.reward_at: float | None = None
        self._planned: float | None = None       # o horário do bônus previsto no aviso da missão

    @property
    def name(self) -> str:
        return NAMES.get(self.multiple) or (f"bônus de {self.multiple}x" if self.multiple > 1 else "bônus")

    @property
    def _target(self) -> str:
        """A meta com a unidade: "10 moedas", "2 pessoas" ou só o número, se o TikTok mandar outro tipo."""
        one, many = UNITS.get(self.unit, ("", ""))
        return f"{_thousands(self.goal)} {one if self.goal == 1 else many}".strip()

    # -------------------------------------------------- o que o TikTok avisou
    def feed(self, update: BonusUpdate, now: float) -> list[tuple[str, str]]:
        if update.kind == "start":
            return self._start(update, now)
        if update.kind == "battle":
            return self._battle(update, now)
        if update.kind in ("first", "rate"):
            return self._first(update, now)
        if update.kind == "card":                          # só avisa: não mexe na missão que estiver correndo
            return [(f"{update.who or 'Alguém'} usou o booster do {update.place}º lugar"
                     + (f": {update.multiple}x" if update.multiple else "")
                     + (f" por {update.reward_for} s." if update.reward_for else "."), "text")]
        if update.kind == "progress":
            if self.stage in ("waiting", "mission", "result"):
                self.progress = update.progress
            return []
        if update.kind == "over":
            running, name = self.stage in ("ready", "reward"), self.name
            self.reset()
            return [(f"O {name} acabou.", "muted")] if running else []
        if update.kind == "lost":
            if self.stage not in ("waiting", "mission", "result"):
                return []
            name = self.name
            self.reset()
            return [(f"Missão não cumprida: o {name} não foi liberado.", "error")]
        return self._won(update, now)

    def _battle(self, update: BonusUpdate, now: float) -> list[tuple[str, str]]:
        if self.stage or update.reward_at is None or now >= update.reward_at + FIRST_AFTER + FIRST_FOR:
            return []
        self.reset()
        self.stage, self.mission_at, self.mission_for = "before", update.reward_at + FIRST_AFTER, FIRST_FOR
        return self.tick(now)

    def _first(self, update: BonusUpdate, now: float) -> list[tuple[str, str]]:
        if self.stage not in ("before", "first"):
            return []
        if update.kind == "rate":
            if update.multiple < 2 or self.multiple:
                return []
            self.multiple = update.multiple
            left = self.mission_at + self.mission_for - now
            return [(f"O outro lado já mandou: o primeiro presente está valendo {self.name}. "
                     f"{'Faltam' if round(left) > 1 else 'Falta'} {_seconds(left)}.",
                     "success")] if self.stage == "first" else []
        if self.stage == "before" and update.multiple < 2:
            return []                                      # antes da hora e sem valer mais: a contagem segue
        self.reset()
        self.multiple = update.multiple if update.multiple > 1 else 0
        name = self.name
        self.reset()
        if update.multiple < 2:
            return [("O primeiro presente já foi mandado.", "muted")]
        paid = f"{_thousands(update.coins)} {'moeda virou' if update.coins == 1 else 'moedas viraram'}"
        return [(f"Primeiro presente valeu {name}: {paid} {_thousands(update.points)} pontos.", "success")]

    def _start(self, update: BonusUpdate, now: float) -> list[tuple[str, str]]:
        last = max((moment + (length or UNKNOWN_LENGTH) for moment, length in
                    ((update.mission_at, update.mission_for), (update.reward_at, update.reward_for)) if moment is not None),
                   default=now + UNKNOWN_LENGTH)
        if last <= now:
            return []                                      # aviso antigo, que veio junto com a reconexão
        if self.stage and self._told == (update.mission_at, update.reward_at):
            return []                                      # o mesmo aviso de novo
        self.reset()
        self.stage = "waiting"
        self.multiple, self.goal, self.unit = update.multiple, update.goal, update.unit
        self.mission_at = update.mission_at if update.mission_at is not None else now
        self.mission_for, self.reward_at, self.reward_for = update.mission_for, update.reward_at, update.reward_for
        self._planned, self._told = update.reward_at, (update.mission_at, update.reward_at)
        lines = []
        if self.mission_at > now:
            lines.append((f"Vem aí um {self.name}: a missão começa em {_seconds(self.mission_at - now)}."
                          + (f" Meta: {self._target}" if self.goal else "")
                          + (f" em {self.mission_for} s." if self.goal and self.mission_for else "." if self.goal else ""),
                          "warning"))
        return lines + self.tick(now)

    def _won(self, update: BonusUpdate, now: float) -> list[tuple[str, str]]:
        begin = update.reward_at
        if begin is None and update.kind == "both" and self.stage in ("waiting", "mission", "ready"):
            begin = min(now + self._pause(), self.reward_at or now + UNKNOWN_LENGTH)      # os dois cumpriram: adianta
        if begin is None:
            begin = self.reward_at
        if begin is None and not self.stage or begin is not None and begin + (self.reward_for or UNKNOWN_LENGTH) <= now:
            return []                                      # resultado antigo, ou de uma missão que não vimos
        begin = begin if begin is not None else now
        if self.stage in ("ready", "reward"):
            if abs(begin - self.reward_at) <= SAME_TIME:
                return []                                  # o mesmo resultado de novo
            if self.stage == "reward" and begin <= now:
                self.reward_at = begin                     # já valendo: só acerta a contagem
                return self.tick(now)
        early = update.kind == "won" and self.mission_at is not None and now < self.mission_at + self.mission_for - SAME_TIME
        self.reward_at, self.stage = begin, "ready"
        who = "Missão cumprida pelos dois lados!" if update.kind == "both" else "Missão cumprida!"
        wait = self.reward_at - now
        lines = [(f"{who} O {self.name} começa em {_seconds(wait)}"
                  + (", ou antes, se o outro lado também cumprir." if early and wait > self._pause() else ".")
                  if wait >= 1 else who, "success")]
        return lines + self.tick(now)

    def _pause(self) -> float:
        """Quanto o TikTok espera entre o fim da missão e o começo do bônus."""
        if self._planned is None or self.mission_at is None or not self.mission_for:
            return GET_READY
        gap = self._planned - self.mission_at - self.mission_for
        return gap if 0 <= gap <= 15 else GET_READY

    # ------------------------------------------------ o que o relógio decide
    def tick(self, now: float) -> list[tuple[str, str]]:
        lines = []
        if self.stage == "before" and now >= self.mission_at:
            self.stage = "first"
            lines.append((f"Bônus de primeiro presente valendo por {_seconds(self.mission_at + self.mission_for - now)}: "
                          f"{self.name if self.multiple else 'dobro ou triplo'}!", "success"))
        if self.stage == "first" and now >= self.mission_at + self.mission_for:
            lines.append(("O bônus de primeiro presente acabou.", "muted"))
            self.reset()
        if self.stage == "waiting" and now >= self.mission_at:
            self.stage = "mission"
            left = self.mission_at + self.mission_for - now
            if left > 0 or not self.mission_for:
                lines.append((f"Missão do {self.name} valendo"
                              + (f": {_seconds(left)} para chegar em {self._target}." if self.goal and self.mission_for
                                 else f" por {_seconds(left)}." if self.mission_for else "."), "warning"))
        if self.stage == "mission" and now >= self.mission_at + (self.mission_for or UNKNOWN_LENGTH):
            self.stage = "result"
        if self.stage == "result" and now >= max(self.mission_at + (self.mission_for or UNKNOWN_LENGTH),
                                                 self.reward_at or 0) + RESULT_WAIT:
            lines.append((f"O TikTok não avisou se a missão do {self.name} foi cumprida.", "muted"))
            self.reset()
        if self.stage == "ready" and now >= self.reward_at:
            self.stage = "reward"
            left = self.reward_at + self.reward_for - now
            lines.append((f"{self.name.upper().replace('X', 'x')} VALENDO"
                          + (f" por {_seconds(left)}!" if self.reward_for else "!"), "success"))
        if self.stage == "reward" and now >= self.reward_at + (self.reward_for or UNKNOWN_LENGTH):
            lines.append((f"O {self.name} acabou.", "muted"))
            self.reset()
        return lines

    def state(self, now: float) -> tuple[str, str, str] | None:
        """(texto, contagem, papel da cor) para a faixa em cima do chat; None quando não há nada."""
        if self.stage == "before":
            return "Bônus de primeiro presente em", _clock(self.mission_at - now), "warn"
        if self.stage == "first":
            worth = self.name.upper().replace("X", "x") if self.multiple else "DOBRO OU TRIPLO"
            return f"PRIMEIRO PRESENTE VALE {worth}", _clock(self.mission_at + self.mission_for - now), "ok"
        if self.stage == "waiting":
            return f"Vem aí um {self.name}: a missão começa em", _clock(self.mission_at - now), "warn"
        if self.stage == "mission":
            done = (f" · {_thousands(self.progress)} de {self._target}" if self.goal
                    else f" · {_thousands(self.progress)}" if self.progress else "")
            return f"Missão do {self.name}{done}", (_clock(self.mission_at + self.mission_for - now)
                                                    if self.mission_for else ""), "warn"
        if self.stage == "result":
            return f"Missão do {self.name}: esperando o resultado", "", "warn"
        if self.stage == "ready":
            return f"Missão cumprida! {self.name[0].upper()}{self.name[1:]} em", _clock(self.reward_at - now), "ok"
        if self.stage == "reward":
            return (f"{self.name.upper().replace('X', 'x')} VALENDO",
                    _clock(self.reward_at + self.reward_for - now) if self.reward_for else "", "ok")
        return None


def _seconds(value: float) -> str:
    return f"{max(1, round(value))} s"


def _clock(value: float) -> str:
    left = max(0, -int(-value // 1))                       # arredonda para cima: o zero só aparece no fim
    return f"{left // 60}:{left % 60:02d}"


def _thousands(value: int) -> str:
    return f"{value:,}".replace(",", ".")


# ------------------------------------------------------------ o que chegou
class RawKeeper:
    """Guarda como vieram as mensagens da batalha, para descobrir avisos que ainda não sabemos ler (ex.: o bônus de primeiro
    presente). Ficam poucas de cada tipo; conversa, presentes, curtidas e entradas não são guardadas."""
    PRIVATE = {f"Webcast{name}Message" for name in ("Chat", "EmoteChat", "ScreenChat", "Gift", "Like", "Member", "Social",
                                                    "RoomUserSeq", "QuestionNew", "Caption", "SubNotify")}
    BATTLE = ("LinkMic", "Linkmic", "LinkLayer", "Match", "Battle", "Bonus", "Boost")
    MANY, FEW, BIG = 14, 3, 60_000               # quantas de cada tipo (da batalha e do resto) e o tamanho máximo
    SCORES = "WebcastLinkMicArmies"              # o placar chega toda hora e é grande: poucas bastam

    def __init__(self):
        self.start()

    def start(self) -> None:
        self._kept: Counter[str] = Counter()

    def keep(self, method: str, payload: bytes) -> dict | None:
        battle = any(word in method for word in self.BATTLE)
        if method in self.PRIVATE or len(payload) > self.BIG:
            return None
        self._kept[method] += 1
        if self._kept[method] > (self.MANY if battle and method != self.SCORES else self.FEW):
            return None
        return {"tipo": method, "base64": base64.b64encode(payload).decode("ascii")}


class BonusLog:
    """Guarda, sem interpretar, os avisos de bônus que o TikTok mandou: serve para conferir se foi lido certo."""
    FILE = "bonus_batalha.txt"

    def __init__(self, root: Path):
        self._root = root

    def write(self, live: str, kind: str, data: Any) -> None:
        now = datetime.now().astimezone()
        path = self._root / now.date().isoformat() / self.FILE
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > RAW_LIMIT:
                return
            with open(path, "a", encoding="utf-8") as file:
                file.write(f"[{now:%H:%M:%S}.{now.microsecond // 1000:03d}] @{live} {kind}: "
                           f"{json.dumps(_light(data), ensure_ascii=False)}\n")
        except (OSError, TypeError, ValueError) as ex:
            logger.warning("Não foi possível anotar o aviso de bônus: %r", ex)


def _light(data: Any) -> Any:
    """Sem os endereços das imagens, que só fazem volume."""
    if isinstance(data, dict):
        return {str(key): _light(value) for key, value in data.items() if "url" not in str(key).lower()}
    if isinstance(data, (list, tuple)):
        return [_light(item) for item in data]
    return data if isinstance(data, (str, int, float, bool, type(None))) else str(data)
