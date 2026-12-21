"""Resumo de uma live: totais, tops e batalhas, em texto pronto para copiar."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from models.events import SessionStats, format_int, person_label

TOP = 3


@dataclass(frozen=True)
class Ranked:
    nickname: str
    username: str
    amount: int

    def label(self) -> str:
        return person_label(self.nickname, self.username)


@dataclass
class LiveSummary:
    username: str
    started: datetime
    ended: datetime
    live_now: bool                                   # ainda conectado (resumo parcial)
    stats: SessionStats
    top_gifts: list[Ranked] = field(default_factory=list)
    top_comments: list[Ranked] = field(default_factory=list)
    top_likes: list[Ranked] = field(default_factory=list)
    wins: int = 0
    losses: int = 0
    draws: int = 0
    most_sent: tuple[str, int] | None = None         # (presente, unidades)

    @property
    def battles(self) -> int:
        return self.wins + self.losses + self.draws


def duration_text(start: datetime, end: datetime) -> str:
    minutes = max(0, int((end - start).total_seconds() // 60))
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    return f"{minutes} min"


def period_text(summary: LiveSummary) -> str:
    start, end = summary.started, summary.ended
    span = duration_text(start, end)
    if summary.live_now:
        return f"{start:%d/%m/%Y}, desde {start:%H:%M} ({span} até agora)"
    if start.date() == end.date():
        return f"{start:%d/%m/%Y}, das {start:%H:%M} às {end:%H:%M} ({span})"
    return f"{start:%d/%m/%Y %H:%M} até {end:%d/%m/%Y %H:%M} ({span})"


def plural(count: int, one: str, many: str) -> str:
    return f"{format_int(count)} {one if count == 1 else many}"


def battle_text(summary: LiveSummary) -> str:
    if not summary.battles:
        return "nenhuma"
    return ", ".join((plural(summary.wins, "vitória", "vitórias"), plural(summary.losses, "derrota", "derrotas"),
                      plural(summary.draws, "empate", "empates")))


def summary_text(summary: LiveSummary) -> str:
    s = summary.stats
    lines = [f"Resumo da live de @{summary.username}" + (" (parcial)" if summary.live_now else ""),
             period_text(summary), "",
             f"💎 {plural(s.diamonds, 'diamante', 'diamantes')} · "
             f"{plural(s.gift_events, 'envio de presente', 'envios de presentes')} "
             f"({plural(s.gift_units, 'unidade', 'unidades')})",
             f"💬 {plural(s.messages, 'comentário', 'comentários')} · ❤️ {plural(s.likes, 'curtida', 'curtidas')}",
             f"➕ {plural(s.follows, 'novo seguidor', 'novos seguidores')} · "
             f"🔗 {plural(s.shares, 'compartilhamento', 'compartilhamentos')} · "
             f"🚪 {plural(s.joins, 'entrada', 'entradas')}"
             + (f" · 👀 pico de {plural(s.peak_viewers, 'espectador', 'espectadores')}" if s.peak_viewers else ""),
             f"⚔️ Batalhas: {battle_text(summary)}"]
    if summary.most_sent:
        name, units = summary.most_sent
        lines.append(f"🎁 Presente mais enviado: {name} × {format_int(units)}")
    for title, people, one, many in (("Top presenteadores", summary.top_gifts, "moeda", "moedas"),
                                     ("Top comentários", summary.top_comments, "comentário", "comentários"),
                                     ("Top curtidas", summary.top_likes, "curtida", "curtidas")):
        if people:
            lines += ["", f"{title}:"]
            lines += [f"{rank}. {person.label()} — {plural(person.amount, one, many)}"
                      for rank, person in enumerate(people, 1)]
    return "\n".join(lines)
