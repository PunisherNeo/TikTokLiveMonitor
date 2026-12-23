"""Resumo de uma live: totais, tops e batalhas, em texto pronto para copiar."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from models.events import SessionStats, format_int, person_label
from services.likes import RankBoard

SEPARATOR = "─" * 40
TEXT_FILE = "resumos.txt"
DATA_FILE = "resumos.jsonl"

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
    rooms: list[str] = field(default_factory=list)   # salas do TikTok (a mesma live pode ter mais de uma)

    @property
    def battles(self) -> int:
        return self.wins + self.losses + self.draws

    def key(self) -> tuple[str, str]:
        """Identifica a live (para não listar duas vezes o mesmo resumo)."""
        return self.username.casefold(), f"{self.started:%Y-%m-%d %H:%M}"

    def to_record(self) -> dict[str, Any]:
        return {"username": self.username, "started": self.started.isoformat(timespec="seconds"),
                "ended": self.ended.isoformat(timespec="seconds"), "stats": asdict(self.stats),
                "top_gifts": [asdict(p) for p in self.top_gifts],
                "top_comments": [asdict(p) for p in self.top_comments],
                "top_likes": [asdict(p) for p in self.top_likes],
                "wins": self.wins, "losses": self.losses, "draws": self.draws,
                "most_sent": list(self.most_sent) if self.most_sent else None, "rooms": self.rooms}

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> "LiveSummary":
        known = {f.name for f in fields(SessionStats)}
        stats = SessionStats(**{k: int(v) for k, v in (record.get("stats") or {}).items()
                                if k in known and isinstance(v, int)})
        people = lambda key: [Ranked(str(p.get("nickname") or ""), str(p.get("username") or ""),
                                     int(p.get("amount") or 0)) for p in record.get(key) or []]
        most = record.get("most_sent")
        return cls(str(record["username"]), _moment(record["started"]), _moment(record["ended"]), False, stats,
                   people("top_gifts"), people("top_comments"), people("top_likes"),
                   int(record.get("wins") or 0), int(record.get("losses") or 0), int(record.get("draws") or 0),
                   (str(most[0]), int(most[1])) if most else None,
                   [str(room) for room in record.get("rooms") or []])


def build_summary(username: str, started: datetime, ended: datetime, live_now: bool, stats: SessionStats,
                  gifters: RankBoard, comments: RankBoard, likes: RankBoard, results: list[str | None],
                  most_sent: tuple[str, int] | None, rooms: list[str]) -> LiveSummary:
    def top(board: RankBoard) -> list[Ranked]:
        return [Ranked(p.nickname, p.username, p.likes) for p in board.ranking()[:TOP] if p.likes > 0]

    return LiveSummary(username, started, ended, live_now, replace(stats), top(gifters), top(comments), top(likes),
                       results.count("vitoria"), results.count("derrota"), results.count("empate"), most_sent,
                       list(rooms))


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


# ------------------------------------------------------------ gravar e ler de volta
def _moment(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.astimezone()


def save_summary(root: Path, summary: LiveSummary) -> Path:
    """Acrescenta o resumo na pasta do dia: texto (para ler) e .jsonl (para o programa listar)."""
    folder = root / summary.started.date().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / TEXT_FILE, "a", encoding="utf-8", newline="\n") as file:
        file.write(summary_text(summary) + "\n\n" + SEPARATOR + "\n\n")
    with open(folder / DATA_FILE, "a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(summary.to_record(), ensure_ascii=False) + "\n")
    return folder


def replace_summary(root: Path, summary: LiveSummary) -> Path:
    """Grava no lugar do resumo anterior da mesma live, se houver."""
    delete_summaries(root, [summary])
    return save_summary(root, summary)


def _number(text: str) -> int:
    return int(text.replace(".", ""))


def _first(pattern: str, line: str) -> int:
    match = re.search(pattern, line)
    return _number(match.group(1)) if match else 0


_PERSON = re.compile(r"^(.*) \(@([^()]*)\)$")
_RANK = re.compile(r"^\d+\. (.+) — ([\d.]+) \S+")


def _person(label: str) -> tuple[str, str]:
    match = _PERSON.match(label)
    if match:
        return match.group(1), match.group(2)
    return ("", label[1:]) if label.startswith("@") else (label, "")


def _period(line: str) -> tuple[datetime, datetime] | None:
    match = re.match(r"(\d{2}/\d{2}/\d{4}), das (\d{2}:\d{2}) às (\d{2}:\d{2})", line)
    if match:
        day, start, end = match.groups()
        parse = lambda clock: datetime.strptime(f"{day} {clock}", "%d/%m/%Y %H:%M").astimezone()
        return parse(start), parse(end)
    match = re.match(r"(\d{2}/\d{2}/\d{4} \d{2}:\d{2}) até (\d{2}/\d{2}/\d{4} \d{2}:\d{2})", line)
    if match:
        parse = lambda text: datetime.strptime(text, "%d/%m/%Y %H:%M").astimezone()
        return parse(match.group(1)), parse(match.group(2))
    return None


def parse_summary_text(block: str) -> LiveSummary | None:
    """Lê de volta um resumo de resumos.txt (a versão 1.10.0 só gravava o texto)."""
    lines = [line.strip() for line in block.strip().splitlines()]
    if len(lines) < 2 or not lines[0].startswith("Resumo da live de @"):
        return None
    period = _period(lines[1])
    if period is None:
        return None
    username = lines[0][len("Resumo da live de @"):].split(" ")[0]
    stats = SessionStats()
    summary = LiveSummary(username, period[0], period[1], False, stats)
    tops = {"Top presenteadores:": summary.top_gifts, "Top comentários:": summary.top_comments,
            "Top curtidas:": summary.top_likes}
    current = None
    for line in lines[2:]:
        if line.startswith("💎"):
            stats.diamonds = _first(r"([\d.]+) diamante", line)
            stats.gift_events = _first(r"([\d.]+) envios? de presente", line)
            stats.gift_units = _first(r"([\d.]+) unidade", line)
        elif line.startswith("💬"):
            stats.messages = _first(r"([\d.]+) comentário", line)
            stats.likes = _first(r"([\d.]+) curtida", line)
        elif line.startswith("➕"):
            stats.follows = _first(r"([\d.]+) novos? seguidor", line)
            stats.shares = _first(r"([\d.]+) compartilhamento", line)
            stats.joins = _first(r"([\d.]+) entrada", line)
            stats.peak_viewers = _first(r"pico de ([\d.]+)", line)
        elif line.startswith("⚔️"):
            summary.wins = _first(r"([\d.]+) vitória", line)
            summary.losses = _first(r"([\d.]+) derrota", line)
            summary.draws = _first(r"([\d.]+) empate", line)
        elif line.startswith("🎁"):
            match = re.search(r"Presente mais enviado: (.+) × ([\d.]+)$", line)
            if match:
                summary.most_sent = (match.group(1), _number(match.group(2)))
        elif line in tops:
            current = tops[line]
        elif current is not None and (match := _RANK.match(line)):
            nickname, username_ = _person(match.group(1))
            current.append(Ranked(nickname, username_, _number(match.group(2))))
    return summary


def load_summaries(root: Path) -> list[LiveSummary]:
    """Todos os resumos gravados, do mais novo para o mais antigo."""
    found: dict[tuple[str, str], LiveSummary] = {}
    for path in sorted(root.glob(f"????-??-??/{DATA_FILE}")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                summary = LiveSummary.from_record(json.loads(line))
            except (ValueError, KeyError, TypeError, IndexError):
                continue                          # linha danificada
            found[summary.key()] = summary
    for path in sorted(root.glob(f"????-??-??/{TEXT_FILE}")):
        for block in path.read_text(encoding="utf-8", errors="replace").split(SEPARATOR):
            summary = parse_summary_text(block)
            if summary is not None and summary.key() not in found:
                found[summary.key()] = summary
    return sorted(found.values(), key=lambda s: s.started, reverse=True)


def _rewrite(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(path)


def delete_summaries(root: Path, summaries: list[LiveSummary]) -> int:
    """Apaga esses resumos de resumos.jsonl e resumos.txt. Devolve quantos foram encontrados."""
    keys = {summary.key() for summary in summaries}
    removed: set[tuple[str, str]] = set()
    for path in root.glob(f"????-??-??/{DATA_FILE}"):
        kept, changed = [], False
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                key = LiveSummary.from_record(json.loads(line)).key()
            except (ValueError, KeyError, TypeError, IndexError):
                key = None
            if key in keys:
                removed.add(key)
                changed = True
            else:
                kept.append(line)
        if changed:
            _rewrite(path, "".join(line + "\n" for line in kept))
    for path in root.glob(f"????-??-??/{TEXT_FILE}"):
        blocks = path.read_text(encoding="utf-8", errors="replace").split(SEPARATOR)
        kept_blocks = []
        for block in blocks:
            summary = parse_summary_text(block)
            if summary is not None and summary.key() in keys:
                removed.add(summary.key())
            elif block.strip():
                kept_blocks.append(block.strip())
        if len(kept_blocks) != len([b for b in blocks if b.strip()]):
            _rewrite(path, "".join(block + "\n\n" + SEPARATOR + "\n\n" for block in kept_blocks))
    return len(removed)
