"""Levar lives de um computador para outro: um arquivo .ttlm com o resumo e todo o histórico de cada uma.

O arquivo é um zip: lives.json (os resumos) e N/chat.jsonl, N/presentes.jsonl… (as linhas do histórico de cada live).
Ao importar, `analyse` diz o que já existe aqui e `apply` faz o que a pessoa escolheu. Quando dois computadores
monitoraram a mesma live, o que os dois gravaram é reconhecido pelo código que o TikTok dá a cada evento e conta uma vez."""
from __future__ import annotations

import io
import json
import re
import shutil
import time
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import reduce
from pathlib import Path
from typing import Any

from models.events import Activity, BattleRecord, SessionStats, event_from_record, single_line
from services.likes import RankBoard
from services.summary import (DATA_FILE, TEXT_FILE, TOP, LiveSummary, Ranked, delete_summaries, load_summaries,
                              save_summary)
from version import VERSION

KINDS = ("chat", "presentes", "atividade", "batalhas")
EXTENSION = ".ttlm"
FORMAT = 1
MARGIN = timedelta(minutes=1)
NEAR = timedelta(seconds=10)                 # o mesmo evento, visto por dois computadores com o relógio um pouco diferente
MAX_BYTES = 1_500_000_000                    # descompactado
MAX_LIVES = 2_000
BACKUPS = "copias-antes-de-importar"
KEEP_BACKUPS = 5

# Escolhas para cada live do arquivo
ADD, MERGE, REPLACE, SKIP = "somar", "juntar", "trocar", "ignorar"

TEXT, NUMBER, FLAGS, NAMES = str, int, dict, list
FIELDS: dict[str, dict[str, type]] = {
    "chat": {"timestamp": TEXT, "session_id": TEXT, "live_username": TEXT, "nickname": TEXT, "username": TEXT,
             "message": TEXT, "room_id": TEXT, "event_id": TEXT, "tiktok_timestamp": TEXT, "identidade": FLAGS},
    "presentes": {"timestamp": TEXT, "session_id": TEXT, "live_username": TEXT, "nickname": TEXT, "username": TEXT,
                  "gift_id": NUMBER, "gift_name": TEXT, "quantity": NUMBER, "diamond_unit_price": NUMBER,
                  "diamond_total": NUMBER, "gift_image_url": TEXT, "identidade": FLAGS, "room_id": TEXT,
                  "event_id": TEXT, "tiktok_timestamp": TEXT},
    "atividade": {"timestamp": TEXT, "session_id": TEXT, "live_username": TEXT, "tipo": TEXT, "nickname": TEXT,
                  "username": TEXT, "event_id": TEXT},
    "batalhas": {"timestamp": TEXT, "started_at": TEXT, "session_id": TEXT, "live_username": TEXT, "battle_id": TEXT,
                 "opponent_nickname": TEXT, "opponent_username": TEXT, "opponent_user_id": NUMBER,
                 "opponent_room_id": TEXT, "my_score": NUMBER, "opponent_score": NUMBER, "result": TEXT,
                 "other_opponents": NAMES}}
REQUIRED = {"chat": ("message",), "presentes": ("quantity",), "atividade": ("tipo",), "batalhas": ("battle_id",)}

Record = dict[str, Any]


class TransferError(Exception):
    """O texto é o que aparece para a pessoa."""


@dataclass
class LiveData:
    """Uma live inteira: o resumo e as linhas do histórico, em ordem de horário."""
    summary: LiveSummary
    records: dict[str, list[Record]] = field(default_factory=dict)

    def of(self, kind: str) -> list[Record]:
        return self.records.get(kind, [])


@dataclass
class Arrival:
    """Uma live do arquivo e o que já existe dela neste computador."""
    data: LiveData
    here: list[LiveSummary] = field(default_factory=list)      # mesma pessoa, no mesmo horário ou no mesmo dia
    same_live: bool = False                                    # os horários se cruzam ou a sala é a mesma
    known: bool = False                                        # já está aqui, sem nada a acrescentar
    busy: bool = False                                         # está sendo monitorada agora
    merged: LiveSummary | None = None                          # como fica se juntar
    choice: str = ADD


# ----------------------------------------------------------------------- leitura
def _when(record: Record) -> datetime:
    moment = datetime.fromisoformat(record["timestamp"])
    return moment if moment.tzinfo else moment.astimezone()


def _days(start: datetime, end: datetime) -> list[date]:
    first, last = (start - MARGIN).date(), (end + MARGIN).date()
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def _inside(record: Record, summary: LiveSummary) -> bool:
    return (str(record.get("live_username") or "").casefold() == summary.username.casefold()
            and summary.started - MARGIN <= _when(record) <= summary.ended + MARGIN)


def collect(root: Path, summary: LiveSummary) -> LiveData:
    """O resumo e tudo que o histórico deste computador guarda daquela live."""
    data = LiveData(replace(summary, live_now=False), {kind: [] for kind in KINDS})
    for day in _days(summary.started, summary.ended):
        for kind in KINDS:
            path = root / day.isoformat() / f"{kind}.jsonl"
            if not path.exists():
                continue
            with open(path, encoding="utf-8", errors="replace") as file:
                for line in file:
                    try:
                        record = json.loads(line)
                        if _inside(record, summary):
                            data.records[kind].append(record)
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue                  # linha cortada
    for records in data.records.values():
        records.sort(key=_when)
    return data


# --------------------------------------------------------------------- arquivo .ttlm
def file_name(summaries: list[LiveSummary]) -> str:
    if len(summaries) == 1:
        return f"live-{summaries[0].username}-{summaries[0].started:%Y-%m-%d-%Hh%M}{EXTENSION}"
    names = {s.username.casefold() for s in summaries}
    who = summaries[0].username if len(names) == 1 else "varias"
    return f"lives-{who}-{min(s.started for s in summaries):%Y-%m-%d}-a-{max(s.started for s in summaries):%Y-%m-%d}{EXTENSION}"


def export_lives(root: Path, summaries: list[LiveSummary], path: Path) -> list[LiveData]:
    """Grava o arquivo para levar a outro computador. Devolve o que foi dentro dele."""
    lives = [collect(root, summary) for summary in sorted(summaries, key=lambda s: s.started)]
    temporary = path.with_name(path.name + ".tmp")
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as pack:
            pack.writestr("lives.json", json.dumps(
                {"app": "TikTokLiveMonitor", "format": FORMAT, "version": VERSION,
                 "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "lives": [live.summary.to_record() for live in lives]}, ensure_ascii=False))
            for number, live in enumerate(lives):
                for kind, records in live.records.items():
                    if records:
                        with pack.open(f"{number}/{kind}.jsonl", "w", force_zip64=True) as raw:
                            for record in records:
                                raw.write((_line(record) + "\n").encode("utf-8", "replace"))
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return lives


def _line(record: Record) -> str:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def _clean(kind: str, raw: Any, summary: LiveSummary) -> Record | None:
    """Só os campos conhecidos, cada um do tipo certo: o arquivo vem de fora."""
    if not isinstance(raw, dict):
        return None
    record: Record = {}
    for name, wanted in FIELDS[kind].items():
        value = raw.get(name)
        if isinstance(value, bool) or not isinstance(value, wanted):
            value = None
        elif wanted is TEXT:
            value = value[:4000]
        elif wanted is NUMBER:
            value = value if 0 <= value < 2 ** 63 else None
        elif wanted is FLAGS:
            value = {str(k)[:40]: v for k, v in list(value.items())[:20] if v is None or isinstance(v, (bool, int))}
        elif wanted is NAMES:
            value = [str(name)[:100] for name in value[:20]]
        record[name] = value
    record["live_username"] = summary.username
    try:
        if any(record[name] is None for name in REQUIRED[kind]) or not _inside(record, summary):
            return None
        _text(kind, record)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None
    return record


def _clean_summary(raw: Any) -> LiveSummary:
    summary = LiveSummary.from_record(raw)
    if not re.fullmatch(r"[\w.\-]{1,60}", summary.username):
        raise ValueError("nome da live")
    if not timedelta(0) <= summary.ended - summary.started <= timedelta(days=62):
        raise ValueError("horário da live")
    numbers = {name: max(0, min(value, 10 ** 12)) for name, value in asdict(summary.stats).items()}
    people = lambda ranked: [Ranked(single_line(p.nickname)[:200], single_line(p.username)[:100], max(0, p.amount))
                             for p in ranked[:TOP]]
    return replace(summary, stats=SessionStats(**numbers), top_gifts=people(summary.top_gifts),
                   top_comments=people(summary.top_comments), top_likes=people(summary.top_likes),
                   wins=max(0, summary.wins), losses=max(0, summary.losses), draws=max(0, summary.draws),
                   most_sent=(single_line(summary.most_sent[0])[:200], max(0, summary.most_sent[1]))
                   if summary.most_sent else None, rooms=[room[:40] for room in summary.rooms[:50]])


def read_file(path: Path) -> list[LiveData]:
    wrong = TransferError("Este arquivo não é de lives exportadas pelo TikTok LIVE Monitor, ou está incompleto.\n\n"
                          f"Procure um arquivo que termina em {EXTENSION}. Se veio pelo WhatsApp, baixe de novo.")
    try:
        with zipfile.ZipFile(path) as pack:
            if sum(info.file_size for info in pack.infolist()) > MAX_BYTES:
                raise TransferError("Este arquivo é grande demais para importar.")
            head = json.loads(pack.read("lives.json"))
            if head.get("app") != "TikTokLiveMonitor" or not isinstance(head.get("lives"), list):
                raise wrong
            if int(head.get("format") or 0) > FORMAT:
                raise TransferError("Este arquivo foi feito por uma versão mais nova do programa.\n\n"
                                    "Atualize o programa neste computador e importe de novo.")
            lives, names = [], set(pack.namelist())
            for number, raw in enumerate(head["lives"][:MAX_LIVES]):
                live = LiveData(_clean_summary(raw))
                for kind in KINDS:
                    live.records[kind] = []
                    if f"{number}/{kind}.jsonl" not in names:
                        continue
                    with pack.open(f"{number}/{kind}.jsonl") as packed:
                        for line in io.TextIOWrapper(packed, encoding="utf-8", errors="replace"):
                            try:
                                record = _clean(kind, json.loads(line), live.summary)
                            except (ValueError, RecursionError):
                                continue
                            if record is not None:
                                live.records[kind].append(record)
                    live.records[kind].sort(key=_when)
                lives.append(live)
    except TransferError:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError, AttributeError, IndexError, EOFError, RecursionError,
            NotImplementedError, RuntimeError, OverflowError) as ex:
        raise wrong from ex
    if not lives:
        raise wrong
    return lives


# ------------------------------------------------------------- juntar duas gravações
def _identity(kind: str, record: Record) -> str:
    """O código do evento no TikTok. Uma batalha sem resultado não vale pela que tem."""
    if kind == "batalhas":
        return f"{record.get('battle_id')}|{bool(record.get('result'))}" if record.get("battle_id") else ""
    return str(record.get("event_id") or "")


def _person(record: Record) -> str:
    return str(record.get("username") or record.get("nickname") or "").casefold()


def _signature(kind: str, record: Record) -> tuple:
    """Para eventos sem código: a mesma pessoa fez a mesma coisa."""
    if kind == "chat":
        return _person(record), record.get("message")
    if kind == "presentes":
        return _person(record), record.get("gift_id") or record.get("gift_name"), record.get("quantity")
    if kind == "atividade":
        return _person(record), record.get("tipo")
    return (record.get("battle_id"), bool(record.get("result")))


def split_new(kind: str, here: list[Record], coming: list[Record]) -> tuple[list[Record], list[Record]]:
    """(o que ainda não existe aqui, o que é repetido)."""
    codes = {_identity(kind, record) for record in here} - {""}
    new, repeated, doubt = [], [], []
    matched = set()
    for record in coming:
        code = _identity(kind, record)
        if code and code in codes:
            repeated.append(record)
            matched.add(code)
        else:
            doubt.append(record)
    # Sem código dos dois lados, ou presente em sequência (cada computador pode ter fechado com um código): um por um
    left: dict[tuple, list[tuple[datetime, bool]]] = defaultdict(list)
    for record in here:
        code = _identity(kind, record)
        if code not in matched or not code:
            left[_signature(kind, record)].append((_when(record), bool(code)))
    for record in doubt:
        code, moment = bool(_identity(kind, record)), _when(record)
        options = [entry for entry in left.get(_signature(kind, record), ())
                   if abs(entry[0] - moment) <= NEAR and (kind == "presentes" or not (code and entry[1]))]
        if options:
            left[_signature(kind, record)].remove(min(options, key=lambda entry: abs(entry[0] - moment)))
            repeated.append(record)
        else:
            new.append(record)
    return new, repeated


def _overlap(a: LiveSummary, b: LiveSummary) -> bool:
    return a.started < b.ended and b.started < a.ended


def _rooms(data: LiveData) -> list[str]:
    found = [str(r["room_id"]) for kind in ("chat", "presentes") for r in data.of(kind) if r.get("room_id")]
    return data.summary.rooms or list(dict.fromkeys(found))


def _top(a: list[Ranked], b: list[Ranked], together: bool) -> list[Ranked]:
    """Só há o top 3 de cada lado. `together`: os dois viram a mesma coisa, então vale o maior, e não a soma."""
    board: dict[str, Ranked] = {}
    for person in [*a, *b]:
        key = (person.username or person.nickname).casefold()
        old = board.get(key)
        amount = person.amount if old is None else max(old.amount, person.amount) if together else old.amount + person.amount
        board[key] = Ranked(person.nickname or (old.nickname if old else ""), person.username, amount)
    return sorted(board.values(), key=lambda p: (-p.amount, p.username.casefold()))[:TOP]


def combine(a: LiveData, b: LiveData) -> LiveData:
    """Uma live só com as duas partes. O que aparece nas duas conta uma vez."""
    if b.summary.started < a.summary.started:
        a, b = b, a
    x, y = a.summary, b.summary
    crossed, rooms_a, rooms_b = _overlap(x, y), _rooms(a), _rooms(b)
    same_room = crossed or bool(set(rooms_a) & set(rooms_b))
    records, repeated = {}, {}
    for kind in KINDS:
        new, repeated[kind] = split_new(kind, a.of(kind), b.of(kind))
        records[kind] = sorted([*a.of(kind), *new], key=_when)

    def total(attribute: str, kind: str, weigh: Callable[[Record], int]) -> tuple[int, bool]:
        """A soma sem repetir, e se o histórico dos dois lados está completo para esse número."""
        left, right = getattr(x.stats, attribute), getattr(y.stats, attribute)
        full_a = sum(map(weigh, a.of(kind))) >= left
        full_b = sum(map(weigh, b.of(kind))) >= right
        if full_a and full_b:
            return left + right - sum(map(weigh, repeated[kind])), True
        if not crossed:
            return left + right, False
        if full_b:                                     # falta histórico de um lado: soma só o que ficou fora do horário dele
            return left + sum(weigh(r) for r in b.of(kind) if not x.started <= _when(r) <= x.ended), False
        if full_a:
            return right + sum(weigh(r) for r in a.of(kind) if not y.started <= _when(r) <= y.ended), False
        return max(left, right), False

    stats = SessionStats()
    stats.messages, all_chat = total("messages", "chat", lambda r: 1)
    stats.gift_events, all_gifts = total("gift_events", "presentes", lambda r: 1)
    stats.gift_units, _ = total("gift_units", "presentes", lambda r: int(r.get("quantity") or 0))
    stats.diamonds, _ = total("diamonds", "presentes", lambda r: int(r.get("diamond_total") or 0))
    stats.shares, _ = total("shares", "atividade", lambda r: int(r.get("tipo") == "share"))
    stats.joins, _ = total("joins", "atividade", lambda r: int(r.get("tipo") == "join"))
    followers = [{_person(r) for r in side.of("atividade") if r.get("tipo") == "follow"} for side in (a, b)]
    if len(followers[0]) >= x.stats.follows and len(followers[1]) >= y.stats.follows:
        stats.follows = len(followers[0] | followers[1])
    else:
        stats.follows = max(x.stats.follows, y.stats.follows) if crossed else x.stats.follows + y.stats.follows
    stats.peak_viewers = max(x.stats.peak_viewers, y.stats.peak_viewers)
    # O TikTok informa o total de curtidas da sala: na mesma sala, o maior já inclui o outro
    stats.likes = (max if same_room or not (rooms_a and rooms_b) and y.stats.likes >= x.stats.likes
                   else lambda p, q: p + q)(x.stats.likes, y.stats.likes)

    merged = LiveSummary(y.username, x.started, max(x.ended, y.ended), False, stats,
                         _top(x.top_gifts, y.top_gifts, crossed), _top(x.top_comments, y.top_comments, crossed),
                         _top(x.top_likes, y.top_likes, crossed), rooms=list(dict.fromkeys([*rooms_a, *rooms_b])))
    ranked = lambda board: [Ranked(p.nickname, p.username, p.likes) for p in board.ranking()[:TOP] if p.likes > 0]
    if all_chat and records["chat"]:
        board = RankBoard()
        for r in records["chat"]:
            board.add_count(str(r.get("username") or ""), str(r.get("nickname") or ""), 1, x.ended)
        merged.top_comments = ranked(board)
    if all_gifts and records["presentes"]:
        board, units = RankBoard(), defaultdict(int)
        for r in records["presentes"]:
            board.add_count(str(r.get("username") or ""), str(r.get("nickname") or ""), int(r.get("diamond_total") or 0), x.ended)
            units[str(r.get("gift_name") or "") or "Presente sem nome"] += int(r.get("quantity") or 0)
        merged.top_gifts = ranked(board)
        merged.most_sent = max(units.items(), key=lambda item: (item[1], item[0]))
    else:
        merged.most_sent = max((s.most_sent for s in (x, y) if s.most_sent), key=lambda item: item[1], default=None)
    decided = [{str(r["battle_id"]): r["result"] for r in side.of("batalhas") if r.get("result")} for side in (a, b)]
    if len(decided[0]) >= x.battles and len(decided[1]) >= y.battles:
        results = list((decided[0] | decided[1]).values())
        merged.wins, merged.losses, merged.draws = (results.count(r) for r in ("vitoria", "derrota", "empate"))
    else:
        pick = max if crossed else lambda p, q: p + q
        merged.wins, merged.losses, merged.draws = pick(x.wins, y.wins), pick(x.losses, y.losses), pick(x.draws, y.draws)
    return LiveData(merged, records)


# --------------------------------------------------------------------- importar
def analyse(root: Path, lives: list[LiveData], current: LiveSummary | None = None) -> list[Arrival]:
    """Compara cada live do arquivo com as deste computador. Não grava nada."""
    known = load_summaries(root)
    arrivals = []
    for data in lives:
        coming = data.summary
        arrival = Arrival(data)
        arrivals.append(arrival)
        if (current is not None and current.username.casefold() == coming.username.casefold()
                and (_overlap(current, coming) or set(current.rooms) & set(_rooms(data)))):
            arrival.busy, arrival.choice = True, SKIP
            continue
        mine = [s for s in known if s.username.casefold() == coming.username.casefold()]
        rooms = set(_rooms(data))
        crossed = [s for s in mine if _overlap(s, coming) or s.key() == coming.key() or rooms & set(s.rooms)]
        arrival.same_live = bool(crossed)
        arrival.here = sorted(crossed or [s for s in mine if s.started.date() <= coming.ended.date()
                                          and s.ended.date() >= coming.started.date()], key=lambda s: s.started)
        if not arrival.here:
            continue
        parts = [collect(root, s) for s in arrival.here]
        whole = reduce(combine, parts)
        arrival.merged = combine(whole, data).summary
        nothing_new = not any(split_new(kind, whole.of(kind), data.of(kind))[0] for kind in KINDS)
        if len(parts) == 1 and nothing_new and _numbers(arrival.merged) == _numbers(arrival.here[0]):
            arrival.known, arrival.choice = True, SKIP
        else:
            arrival.choice = MERGE if arrival.same_live else ADD
    return arrivals


def _numbers(summary: LiveSummary) -> tuple:
    s = summary.stats
    return (f"{summary.started:%Y-%m-%d %H:%M}", f"{summary.ended:%Y-%m-%d %H:%M}", s.messages, s.gift_events, s.gift_units,
            s.diamonds, s.likes, s.follows, s.shares, s.joins, s.peak_viewers, summary.battles)


def apply(root: Path, arrivals: Iterable[Arrival]) -> list[LiveSummary]:
    """Grava o que foi escolhido. Se algo falhar no meio, volta tudo como estava. Devolve os resumos que ficaram."""
    chosen = [a for a in arrivals if a.choice != SKIP]
    if not chosen:
        return []
    days = {day for a in chosen for s in (a.data.summary, *a.here) for day in _days(s.started, s.ended)}
    backup = _backup(root, days)
    try:
        fate: dict[tuple[str, str], LiveSummary | None] = {}      # o que virou cada live daqui (duas do arquivo podem cair nela)
        saved: dict[tuple[str, str], LiveSummary] = {}
        for arrival in chosen:
            data, targets = arrival.data, []
            for summary in arrival.here if arrival.choice in (MERGE, REPLACE) else ():
                now = fate.get(summary.key(), summary)
                if now is not None and now not in targets:
                    targets.append(now)
            result = data.summary
            if arrival.choice == MERGE and targets:
                result = combine(reduce(combine, [collect(root, s) for s in targets]), data).summary
            delete_summaries(root, [*targets, result])
            _write_records(root, data, targets if arrival.choice == REPLACE else [])
            save_summary(root, result)
            left = result if arrival.choice == MERGE else None
            for key in [key for key, now in fate.items() if now in targets] + [s.key() for s in arrival.here]:
                if arrival.choice in (MERGE, REPLACE):
                    fate[key] = left
            for old in targets:
                saved.pop(old.key(), None)
            saved[result.key()] = result
    except BaseException:
        _restore(root, days, backup)
        raise
    _forget_old_backups(root)
    return sorted(saved.values(), key=lambda s: s.started)


def _text(kind: str, record: Record) -> str:
    """A linha do .txt, igual à que o programa grava ao vivo."""
    if kind == "batalhas":
        return BattleRecord.from_record(record).display_text()
    if kind == "atividade":
        return Activity(datetime.fromisoformat(record["timestamp"]), "", "", record["tipo"], record.get("nickname") or "",
                        record.get("username") or "").display_text()
    return event_from_record(record).display_text()


def _write_records(root: Path, data: LiveData, replaced: list[LiveSummary]) -> None:
    """Põe as linhas da live nos arquivos de cada dia, no horário certo, e tira as das lives que ela substitui."""
    touched = {day for s in replaced for day in _days(s.started, s.ended)}
    for kind in KINDS:
        by_day: dict[date, list[Record]] = defaultdict(list)
        for record in data.of(kind):
            by_day[datetime.fromisoformat(record["timestamp"]).date()].append(record)
        for day in sorted(touched | set(by_day)):
            path = root / day.isoformat() / f"{kind}.jsonl"
            lines: list[tuple[datetime, str]] = []
            here: list[Record] = []
            removed, last = False, datetime.min.replace(tzinfo=data.summary.started.tzinfo)
            for line in path.read_text(encoding="utf-8", errors="replace").split("\n") if path.exists() else ():
                try:
                    record = json.loads(line)
                    last = _when(record)
                    if any(_inside(record, summary) for summary in replaced):
                        removed = True
                        continue
                    if str(record.get("live_username") or "").casefold() == data.summary.username.casefold():
                        here.append(record)
                except (ValueError, KeyError, TypeError, AttributeError):
                    if not line.strip():
                        continue
                lines.append((last, line))           # linha danificada fica onde estava
            new = split_new(kind, here, by_day.get(day, []))[0]
            if not new and not removed:
                continue
            lines += [(_when(record), _line(record)) for record in new]
            lines.sort(key=lambda entry: entry[0])
            texts = []
            for _moment, line in lines:
                try:
                    texts.append(_text(kind, json.loads(line)))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
            path.parent.mkdir(parents=True, exist_ok=True)
            _rewrite(path, "".join(line + "\n" for _moment, line in lines))
            _rewrite(path.with_suffix(".txt"), "".join(text + "\n" for text in texts))


def _rewrite(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(text.encode("utf-8", "replace"))
    for attempt in range(20):
        try:
            temporary.replace(path)
            return
        except PermissionError:                      # no Windows, alguém está lendo o arquivo neste instante
            if attempt == 19:
                temporary.unlink(missing_ok=True)
                raise
            time.sleep(.1)


# ---------------------------------------------------------------- cópia de segurança
def _files() -> list[str]:
    return [f"{kind}{suffix}" for kind in KINDS for suffix in (".jsonl", ".txt")] + [TEXT_FILE, DATA_FILE]


def _backup(root: Path, days: Iterable[date]) -> Path:
    folder = root / BACKUPS / f"{datetime.now():%Y-%m-%d-%Hh%Mm%S-%f}"
    folder.mkdir(parents=True)
    for day in days:
        for name in _files():
            source = root / day.isoformat() / name
            if source.exists():
                target = folder / day.isoformat() / name
                target.parent.mkdir(exist_ok=True)
                shutil.copy2(source, target)
    return folder


def _restore(root: Path, days: Iterable[date], backup: Path) -> None:
    for day in days:
        for name in _files():
            saved, now = backup / day.isoformat() / name, root / day.isoformat() / name
            if saved.exists():
                shutil.copy2(saved, now)
            else:
                now.unlink(missing_ok=True)


def _forget_old_backups(root: Path) -> None:
    for old in sorted((root / BACKUPS).iterdir())[:-KEEP_BACKUPS]:
        shutil.rmtree(old, ignore_errors=True)
