"""Relatórios das lives anteriores: totais por período, comparação com o período anterior e gráficos.

Tudo sai dos resumos gravados ao fim de cada live; os presenteadores saem do histórico de presentes."""
from __future__ import annotations

import csv
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from models.events import format_int
from services.summary import LiveSummary

PERIODS = {"week": "Semana", "month": "Mês", "quarter": "Trimestre", "year": "Ano", "all": "Tudo"}
PREVIOUS = {"week": "a semana anterior", "month": "o mês anterior", "quarter": "o trimestre anterior",
            "year": "o ano anterior"}
MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro")
PAIRED_DAYS = 120
WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
WEEKDAY_NAMES = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


# --------------------------------------------------------------------- períodos
@dataclass(frozen=True)
class Span:
    """De `start` (incluído) até `end` (não incluído)."""
    start: date
    end: date

    def has(self, day: date) -> bool:
        return self.start <= day < self.end


def _add_months(day: date, count: int) -> date:
    index = day.year * 12 + day.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def period(kind: str, day: date) -> Span:
    """O período do calendário que contém esse dia (a semana começa na segunda)."""
    if kind == "week":
        start = day - timedelta(days=day.weekday())
        return Span(start, start + timedelta(days=7))
    if kind == "month":
        start = day.replace(day=1)
        return Span(start, _add_months(start, 1))
    if kind == "quarter":
        start = date(day.year, (day.month - 1) // 3 * 3 + 1, 1)
        return Span(start, _add_months(start, 3))
    if kind == "year":
        return Span(date(day.year, 1, 1), date(day.year + 1, 1, 1))
    raise ValueError(kind)


def shift(kind: str, day: date, step: int) -> date:
    """Um dia dentro do período seguinte (1) ou anterior (-1)."""
    span = period(kind, day)
    return span.end if step > 0 else span.start - timedelta(days=1)


def previous(kind: str, span: Span, today: date) -> Span:
    """O período anterior. Se o atual ainda não terminou, só o mesmo trecho: comparar meia semana com uma
    semana inteira mostraria uma queda que não existe."""
    before = period(kind, span.start - timedelta(days=1))
    if span.has(today):
        elapsed = (today - span.start).days + 1
        return Span(before.start, min(before.end, before.start + timedelta(days=elapsed)))
    return before


def custom_span(first: date, last: date) -> Span:
    """Do primeiro ao último dia escolhidos, os dois incluídos, em qualquer ordem."""
    return Span(min(first, last), max(first, last) + timedelta(days=1))


def days_before(span: Span) -> Span:
    """A mesma quantidade de dias, logo antes."""
    return Span(span.start - (span.end - span.start), span.start)


def _day(day: date) -> str:
    return f"{day:%d/%m}"


def span_text(kind: str, span: Span) -> str:
    if kind == "week":
        return f"{_day(span.start)} a {_day(span.end - timedelta(days=1))} de {(span.end - timedelta(days=1)).year}"
    if kind == "month":
        return f"{MONTHS[span.start.month - 1]} de {span.start.year}"
    if kind == "quarter":
        last = (span.end - timedelta(days=1)).month
        return f"{MONTHS[span.start.month - 1][:3]} a {MONTHS[last - 1][:3]} de {span.start.year}"
    if kind == "year":
        return str(span.start.year)
    last = span.end - timedelta(days=1)
    return f"{span.start:%d/%m/%Y}" if last == span.start else f"{span.start:%d/%m/%Y} a {last:%d/%m/%Y}"


# --------------------------------------------------------------------- medidas
def hours(live: LiveSummary) -> float:
    return max(0.0, (live.ended - live.started).total_seconds()) / 3600


def hours_text(value: float) -> str:
    minutes = round(value * 60)
    return f"{minutes // 60} h {minutes % 60:02d} min" if minutes >= 60 else f"{minutes} min"


@dataclass(frozen=True)
class Metric:
    label: str
    value: Callable[[LiveSummary], float]
    icon: str
    help: str = ""
    highest: bool = False                    # o período vale pelo maior, e não pela soma
    text: Callable[[float], str] = lambda value: format_int(round(value))

    def total(self, lives: Iterable[LiveSummary]) -> float:
        values = [self.value(live) for live in lives]
        return (max(values, default=0) if self.highest else sum(values)) or 0


METRICS = {
    "diamonds": Metric("Diamantes", lambda s: s.stats.diamonds, "mdi6.diamond-stone",
                       "Diamantes dos presentes recebidos. Não é o valor sacado."),
    "follows": Metric("Novos seguidores", lambda s: s.stats.follows, "mdi6.account-plus-outline",
                      "Pessoas que começaram a seguir durante as lives monitoradas."),
    "messages": Metric("Comentários", lambda s: s.stats.messages, "mdi6.message-text-outline"),
    "likes": Metric("Curtidas", lambda s: s.stats.likes, "mdi6.heart-outline"),
    "peak": Metric("Pico de espectadores", lambda s: s.stats.peak_viewers, "mdi6.eye-outline",
                   "O maior número de pessoas assistindo ao mesmo tempo.", highest=True),
    "shares": Metric("Compartilhamentos", lambda s: s.stats.shares, "mdi6.share-variant-outline"),
    "hours": Metric("Tempo ao vivo", hours, "mdi6.clock-outline",
                    "Tempo em que o programa esteve monitorando as lives.", text=hours_text),
    "lives": Metric("Lives", lambda s: 1, "mdi6.broadcast"),
}


@dataclass(frozen=True)
class Bar:
    label: str                       # no eixo
    title: str                       # na dica do mouse
    value: float
    before: float | None = None      # o mesmo trecho do período anterior
    lives: int = 0


def _buckets(kind: str, span: Span) -> list[tuple[Span, str, str]]:
    days = (span.end - span.start).days
    if kind == "custom":                     # intervalo escolhido: por dia, por semana ou por mês
        if days <= 31:
            return [(part, _day(part.start), title) for part, _label, title in _buckets("month", span)]
        kind = "quarter" if days <= PAIRED_DAYS else "all"
    if kind in ("week", "month"):
        return [(Span(day, day + timedelta(days=1)), WEEKDAYS[day.weekday()] if kind == "week" else str(day.day),
                 f"{WEEKDAY_NAMES[day.weekday()]}, {_day(day)}")
                for day in (span.start + timedelta(days=n) for n in range(days))]
    result = []
    if kind == "quarter":
        for start in (span.start + timedelta(days=n) for n in range(0, days, 7)):
            end = min(span.end, start + timedelta(days=7))
            result.append((Span(start, end), _day(start), f"{_day(start)} a {_day(end - timedelta(days=1))}"))
        return result
    if kind == "all" and days > 365 * 3:
        return [(Span(date(year, 1, 1), date(year + 1, 1, 1)), str(year), str(year))
                for year in range(span.start.year, (span.end - timedelta(days=1)).year + 1)]
    start = span.start.replace(day=1)
    while start < span.end:
        name = MONTHS[start.month - 1]
        result.append((Span(start, _add_months(start, 1)), name[:3] + (f"/{start:%y}" if kind == "all" else ""),
                       f"{name} de {start.year}"))
        start = _add_months(start, 1)
    return result


@dataclass
class Report:
    kind: str
    span: Span
    before: Span | None
    lives: list[LiveSummary]                 # da mais nova para a mais antiga
    old_lives: list[LiveSummary] = field(default_factory=list)
    first: date | None = None                # dia da live mais antiga guardada

    @property
    def paired(self) -> bool:
        """Dá para pôr o período anterior ao lado no gráfico? (meses quebrados não se alinham)"""
        return self.before is not None and (self.kind != "custom"
                                            or (self.span.end - self.span.start).days <= PAIRED_DAYS)

    def total(self, key: str) -> float:
        return METRICS[key].total(self.lives)

    def total_before(self, key: str) -> float | None:
        return None if self.before is None else METRICS[key].total(self.old_lives)

    def per_hour(self, key: str) -> float:
        spent = self.total("hours")
        return self.total(key) / spent if spent >= 1 / 60 else 0

    def bars(self, key: str) -> list[Bar]:
        metric = METRICS[key]

        def pick(lives, part):
            return [s for s in lives if part.has(s.started.date())]
        custom = self.kind == "custom"
        old = [] if not self.paired else _buckets(self.kind, self.before if custom else
                                                  period(self.kind, self.before.start))
        result = []
        for index, (part, label, title) in enumerate(_buckets(self.kind, self.span)):
            now = pick(self.lives, part)
            before = None
            if self.paired:
                before = metric.total(pick(self.old_lives, old[index][0])) if index < len(old) else 0
            result.append(Bar(label, title, metric.total(now), before, len(now)))
        return result

    def weekdays(self, key: str) -> list[Bar]:
        """Média por live em cada dia da semana (de todo o período)."""
        metric, result = METRICS[key], []
        for index, name in enumerate(WEEKDAYS):
            lives = [s for s in self.lives if s.started.weekday() == index]
            mean = sum(metric.value(s) for s in lives) / len(lives) if lives else 0
            result.append(Bar(name, WEEKDAY_NAMES[index], mean, None, len(lives)))
        return result

    def best(self, key: str) -> LiveSummary | None:
        live = max(self.lives, key=METRICS[key].value, default=None)
        return live if live is not None and METRICS[key].value(live) > 0 else None

    def battles(self) -> tuple[int, int, int]:
        return sum(s.wins for s in self.lives), sum(s.losses for s in self.lives), sum(s.draws for s in self.lives)


def change_text(now: float, before: float | None) -> tuple[str, int]:
    """(texto, direção): 1 subiu, -1 caiu, 0 igual ou sem comparação."""
    if before is None:
        return "", 0
    if before == 0:
        return ("sem dados antes" if now else ""), 0
    percent = round(100 * (now - before) / before)
    if percent == 0:
        return "igual ao anterior", 0
    return f"{format_int(abs(percent))}%", 1 if percent > 0 else -1


def build_report(summaries: list[LiveSummary], kind: str, day: date, today: date, username: str = "",
                 chosen: Span | None = None) -> Report:
    lives = [s for s in summaries if not username or s.username.casefold() == username.casefold()]
    lives.sort(key=lambda s: s.started, reverse=True)
    if kind == "all":
        first = min((s.started.date() for s in lives), default=today)
        return Report(kind, Span(first, max(today, *(s.started.date() for s in lives), today) + timedelta(days=1)),
                      None, lives)
    span = chosen if kind == "custom" else period(kind, day)
    before = days_before(span) if kind == "custom" else previous(kind, span, today)
    return Report(kind, span, before, [s for s in lives if span.has(s.started.date())],
                  [s for s in lives if before.has(s.started.date())], lives[-1].started.date() if lives else None)


# ---------------------------------------------------------------- presenteadores
@dataclass
class Giver:
    username: str
    nickname: str
    coins: int = 0
    days: int = 0                            # em quantos dias enviou presente
    new: bool = False                        # nunca tinha enviado antes do período


class GiftHistory:
    """Quem enviou presente em cada dia. Cada arquivo é lido uma vez e relido só se mudar."""

    def __init__(self, root: Path):
        self.root = root
        self._days: dict[date, tuple[tuple[int, int], dict]] = {}

    def refresh(self) -> None:
        found = set()
        for path in self.root.glob("????-??-??/presentes.jsonl"):
            try:
                day, info = date.fromisoformat(path.parent.name), path.stat()
                found.add(day)
                stamp = (info.st_size, info.st_mtime_ns)
                if day not in self._days or self._days[day][0] != stamp:
                    self._days[day] = (stamp, self._read(path))
            except (OSError, ValueError):
                continue
        for day in set(self._days) - found:
            del self._days[day]

    @staticmethod
    def _read(path: Path) -> dict[tuple[str, str], list]:
        people: dict[tuple[str, str], list] = {}
        with open(path, encoding="utf-8", errors="replace") as file:
            for line in file:
                try:
                    record = json.loads(line)
                    username, nickname = str(record.get("username") or ""), str(record.get("nickname") or "")
                    key = (str(record["live_username"]).casefold(), (username or nickname).casefold())
                    coins = int(record.get("diamond_total") or 0)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue                 # linha cortada
                person = people.setdefault(key, [username or nickname, nickname, 0])
                person[1] = nickname or person[1]
                person[2] += coins
        return people

    def givers(self, span: Span, username: str = "") -> list[Giver]:
        """Do que mais enviou para o que menos enviou no período."""
        live, found, earlier = username.casefold(), {}, set()
        for day in sorted(self._days):
            if day >= span.end:
                break
            for (live_name, key), (name, nickname, coins) in self._days[day][1].items():
                if (live and live_name != live) or not key:
                    continue
                if day < span.start:
                    earlier.add(key)
                    continue
                person = found.setdefault(key, Giver(name, nickname))
                person.nickname = nickname or person.nickname
                person.coins += coins
                person.days += 1
        for key, person in found.items():
            person.new = key not in earlier
        return sorted(found.values(), key=lambda p: (-p.coins, p.username.casefold()))


def save_csv(path: Path, lives: list[LiveSummary]) -> None:
    """Uma linha por live, no formato que o Excel em português abre direto."""
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        out = csv.writer(file, delimiter=";")
        out.writerow(["Live", "Início", "Fim", "Duração (min)", "Diamantes", "Envios de presentes",
                      "Unidades de presentes", "Novos seguidores", "Comentários", "Curtidas", "Compartilhamentos",
                      "Entradas", "Pico de espectadores", "Vitórias", "Derrotas", "Empates"])
        for live in sorted(lives, key=lambda s: s.started):
            s = live.stats
            out.writerow(["@" + live.username, f"{live.started:%d/%m/%Y %H:%M}", f"{live.ended:%d/%m/%Y %H:%M}",
                          round(hours(live) * 60), s.diamonds, s.gift_events, s.gift_units, s.follows, s.messages,
                          s.likes, s.shares, s.joins, s.peak_viewers, live.wins, live.losses, live.draws])


