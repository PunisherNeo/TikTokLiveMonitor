"""Juntar resumos da mesma live e recuperar, pelo histórico gravado, lives que ficaram sem resumo."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta
from pathlib import Path

from models.events import SessionStats
from services.likes import RankBoard
from services.summary import (TOP, LiveSummary, Ranked, build_summary, delete_summaries, load_summaries, save_summary)

FILES = ("chat", "presentes", "atividade", "batalhas")
MARGIN = timedelta(minutes=1)


@dataclass
class Session:
    """O que o histórico gravado diz sobre uma conexão."""
    username: str
    first: datetime
    last: datetime
    session_id: str = ""
    rooms: list[str] = field(default_factory=list)
    stats: SessionStats = field(default_factory=SessionStats)
    gifters: RankBoard = field(default_factory=RankBoard)
    comments: RankBoard = field(default_factory=RankBoard)
    followers: set[str] = field(default_factory=set)
    units: dict[str, int] = field(default_factory=dict)
    battles: list[str | None] = field(default_factory=list)

    def add(self, kind: str, record: dict, when: datetime) -> None:
        self.first, self.last = min(self.first, when), max(self.last, when)
        room = record.get("room_id")
        if room and str(room) not in self.rooms:
            self.rooms.append(str(room))
        username, nickname = str(record.get("username") or ""), str(record.get("nickname") or "")
        if kind == "chat":
            self.stats.messages += 1
            self.comments.add_count(username, nickname, 1, when)
        elif kind == "presentes":
            quantity, coins = int(record["quantity"]), int(record.get("diamond_total") or 0)
            self.stats.gift_events += 1
            self.stats.gift_units += quantity
            self.stats.diamonds += coins
            self.gifters.add_count(username, nickname, coins, when)
            name = str(record.get("gift_name") or "") or "Presente sem nome"
            self.units[name] = self.units.get(name, 0) + quantity
        elif kind == "batalhas":
            self.battles.append(record.get("result"))
        elif record.get("tipo") == "follow":
            self.followers.add((username or nickname).casefold())
            self.stats.follows = len(self.followers)
        elif record.get("tipo") == "share":
            self.stats.shares += 1
        elif record.get("tipo") == "join":
            self.stats.joins += 1

    def summary(self) -> LiveSummary:
        most = max(self.units.items(), key=lambda item: (item[1], item[0])) if self.units else None
        return build_summary(self.username, self.first, self.last, False, self.stats, self.gifters, self.comments,
                             RankBoard(), self.battles, most, self.rooms)


def read_sessions(root: Path, start: date, end: date) -> list[Session]:
    found: dict[str, Session] = {}
    day = start
    while day <= end:
        for kind in FILES:
            path = root / day.isoformat() / f"{kind}.jsonl"
            if not path.exists():
                continue
            with open(path, encoding="utf-8", errors="replace") as file:
                for line in file:
                    try:
                        record = json.loads(line)
                        when = datetime.fromisoformat(record["timestamp"])
                        when = when if when.tzinfo else when.astimezone()
                        session_id, username = str(record["session_id"]), str(record["live_username"])
                        session = found.get(session_id)
                        if session is None:
                            session = found[session_id] = Session(username, when, when, session_id)
                        session.add(kind, record, when)
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue                  # linha cortada pela queda de luz, por exemplo
        day += timedelta(days=1)
    return sorted(found.values(), key=lambda s: s.first)


def _inside(session: Session, summary: LiveSummary) -> bool:
    return (session.username.casefold() == summary.username.casefold()
            and session.first >= summary.started - MARGIN and session.last <= summary.ended + MARGIN)


def recover_summaries(root: Path, today: date, ignore: str = "") -> list[LiveSummary]:
    """Grava o resumo de toda live que tem histórico, mas ficaram sem resumo.

    `ignore`: sessão sendo monitorada agora (ainda não terminou)."""
    known = load_summaries(root)
    recovered = []
    days = []
    for path in root.glob("????-??-??"):
        try:
            days.append(date.fromisoformat(path.name))
        except ValueError:
            continue
    for session in read_sessions(root, min(days, default=today), today):
        overlaps = any(s.username.casefold() == session.username.casefold() and session.first <= s.ended + MARGIN
                       and session.last >= s.started - MARGIN for s in known)
        if overlaps or (ignore and session.session_id == ignore):
            continue
        summary = session.summary()
        save_summary(root, summary)
        recovered.append(summary)
    return recovered


# ------------------------------------------------------------------------- juntar
def can_merge(parts: list[LiveSummary]) -> bool:
    return len(parts) > 1 and len({s.username.casefold() for s in parts}) == 1


def _top(parts: list[LiveSummary], attribute: str) -> list[Ranked]:
    board = RankBoard()
    for part in parts:
        for person in getattr(part, attribute):
            board.add_count(person.username, person.nickname, person.amount, part.ended)
    return [Ranked(p.nickname, p.username, p.likes) for p in board.ranking()[:TOP]]


def _likes(parts: list[LiveSummary], rooms: list[list[str]]) -> int:
    """O TikTok informa o total da sala: na mesma sala, o último total já inclui os anteriores."""
    total = highest = 0
    current: list[str] = []
    for part, names in zip(parts, rooms):
        likes = part.stats.likes
        known = bool(current and names)
        same_room = current[-1] == names[0] if known else likes >= highest
        if same_room:
            highest = max(highest, likes)
        else:
            total, highest = total + highest, likes
        current = names or current
    return total + highest


def merge_summaries(parts: list[LiveSummary], root: Path) -> LiveSummary:
    """Um resumo só, do começo do primeiro ao fim do último. Não grava nada."""
    parts = sorted(parts, key=lambda s: s.started)
    start, end = parts[0].started, max(s.ended for s in parts)
    try:
        sessions = [[s for s in read_sessions(root, p.started.date(), p.ended.date()) if _inside(s, p)] for p in parts]
    except OSError:
        sessions = [[] for _ in parts]
    rooms = [p.rooms or [room for s in found for room in s.rooms] for p, found in zip(parts, sessions)]
    stats = SessionStats()
    for item in fields(SessionStats):
        setattr(stats, item.name, sum(getattr(p.stats, item.name) for p in parts))
    stats.peak_viewers = max(p.stats.peak_viewers for p in parts)
    stats.viewers, stats.likes_base = 0, 0
    stats.likes = _likes(parts, rooms)
    merged = LiveSummary(parts[-1].username, start, end, False, stats, _top(parts, "top_gifts"),
                         _top(parts, "top_comments"), _top(parts, "top_likes"), sum(p.wins for p in parts),
                         sum(p.losses for p in parts), sum(p.draws for p in parts),
                         rooms=list(dict.fromkeys(room for names in rooms for room in names)))
    units: dict[str, int] = {}
    for part in parts:
        if part.most_sent:
            units[part.most_sent[0]] = units.get(part.most_sent[0], 0) + part.most_sent[1]

    # Cada resumo só guarda o top 3. Se o histórico daquelas lives está completo, soma todo mundo.
    everything = [s for found in sessions for s in found]
    gifters, comments = RankBoard(), RankBoard()
    for session in everything:
        for source, target in ((session.gifters, gifters), (session.comments, comments)):
            for person in source.ranking():
                target.add_count(person.username, person.nickname, person.likes, session.last)
    ranked = lambda board: [Ranked(p.nickname, p.username, p.likes) for p in board.ranking()[:TOP] if p.likes > 0]
    if stats.gift_events and sum(s.stats.gift_events for s in everything) >= stats.gift_events:
        merged.top_gifts = ranked(gifters)
        units = {}
        for session in everything:
            for name, count in session.units.items():
                units[name] = units.get(name, 0) + count
    if stats.messages and sum(s.stats.messages for s in everything) >= stats.messages:
        merged.top_comments = ranked(comments)
    followers = set().union(*(s.followers for s in everything)) if everything else set()
    if sum(s.stats.follows for s in everything) >= stats.follows:
        stats.follows = len(followers) or stats.follows       # quem seguiu nas duas partes conta uma vez
    merged.most_sent = max(units.items(), key=lambda item: (item[1], item[0])) if units else None
    return merged


def replace_with_merged(root: Path, parts: list[LiveSummary], merged: LiveSummary) -> None:
    delete_summaries(root, parts)
    try:
        save_summary(root, merged)
    except OSError:
        for part in parts:                        # não perde os resumos separados
            save_summary(root, part)
        raise
