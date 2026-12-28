"""A live em andamento guardada em disco a cada poucos segundos (sessao.json).

Se o computador desligar ou o programa fechar, dá para continuar a mesma live depois, com os números,
os rankings e as batalhas de antes, e tudo termina num resumo só."""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from models.events import SessionStats
from services.app_log import logger
from services.likes import Liker, RankBoard
from services.summary import LiveSummary, build_summary

SAVE_EVERY = 10                      # segundos entre uma gravação e outra


@dataclass
class SavedLive:
    username: str
    session_id: str
    started: datetime
    last_alive: datetime             # última vez que se sabe que a live estava sendo monitorada
    finished: bool = False           # terminou normalmente (o resumo já foi gravado)
    rooms: list[str] = field(default_factory=list)
    stats: SessionStats = field(default_factory=SessionStats)
    boards: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    units: dict[str, int] = field(default_factory=dict)
    battles: list[str | None] = field(default_factory=list)
    followers: list[str] = field(default_factory=list)     # já contados como novos seguidores
    follows: dict[str, bool] = field(default_factory=dict)  # quem segue ou não (selos do chat)
    seen: list[list[str]] = field(default_factory=list)     # mensagens já contadas (o TikTok repete as últimas)
    counted: list[str] = field(default_factory=list)        # presentes já contados
    recording: dict[str, bool] = field(default_factory=dict)
    jar: dict[str, Any] = field(default_factory=dict)       # pote de presentes do overlay

    def can_resume(self, username: str, minutes: int, now: datetime) -> bool:
        gap = now - self.last_alive
        return (self.username.casefold() == username.casefold()
                and timedelta(minutes=-5) <= gap <= timedelta(minutes=minutes))

    def summary(self) -> LiveSummary:
        boards = {name: RankBoard() for name in ("gifters", "comments", "likes")}
        for name, board in boards.items():
            restore_board(board, self.boards.get(name))
        most = max(self.units.items(), key=lambda item: (item[1], item[0])) if self.units else None
        return build_summary(self.username, self.started, self.last_alive, False, self.stats, boards["gifters"],
                             boards["comments"], boards["likes"], self.battles, most, self.rooms)

    def to_json(self) -> str:
        data = {f.name: getattr(self, f.name) for f in fields(self)}     # asdict copiaria tudo de novo
        data["stats"] = asdict(self.stats)
        data["started"], data["last_alive"] = self.started.isoformat(), self.last_alive.isoformat()
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> "SavedLive":
        raw = json.loads(text)
        known = {f.name for f in fields(cls)}
        data = {key: value for key, value in raw.items() if key in known}
        numbers = {f.name for f in fields(SessionStats)}
        data["stats"] = SessionStats(**{k: int(v) for k, v in (raw.get("stats") or {}).items() if k in numbers})
        for name in ("started", "last_alive"):
            moment = datetime.fromisoformat(raw[name])
            data[name] = moment if moment.tzinfo else moment.astimezone()
        saved = cls(**data)
        saved.summary()                          # conteúdo estranho falha aqui, e não no meio da live
        return saved


def dump_board(board: RankBoard) -> list[dict[str, Any]]:
    return [{"username": p.username, "nickname": p.nickname, "likes": p.likes,
             "last_at": p.last_at.isoformat() if p.last_at else None,
             **({"avatar": p.avatar_url} if p.avatar_url else {})} for p in board.ranking()]


def restore_board(board: RankBoard, people: list[dict[str, Any]] | None) -> None:
    board.restore(Liker(str(p["username"]), str(p.get("nickname") or ""), int(p["likes"]),
                        datetime.fromisoformat(p["last_at"]) if p.get("last_at") else None,
                        str(p["avatar"]) if p.get("avatar") else None) for p in people or [])


NOTE_MINUTES = 30                    # depois disso, a live de antes da atualização provavelmente já acabou


@dataclass
class UpdateNote:
    """Recado que o programa deixa ao se atualizar no meio de uma live, para a versão nova voltar para ela."""
    username: str
    at: datetime
    resume: bool                     # já estava conectado: continua com os números de antes
    recording: dict[str, bool] = field(default_factory=dict)

    def leave(self, path: Path) -> None:
        try:
            path.write_text(json.dumps({**asdict(self), "at": self.at.isoformat()}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            logger.warning("Não deu para guardar a live a retomar depois da atualização", exc_info=True)

    @classmethod
    def take(cls, path: Path, now: datetime) -> "UpdateNote | None":
        """Lê e apaga: o recado vale uma vez só. None = não há, ou é velho demais."""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            path.unlink()
            note = cls(str(raw["username"]), datetime.fromisoformat(raw["at"]), bool(raw["resume"]), dict(raw["recording"]))
            return note if abs(now - note.at) <= timedelta(minutes=NOTE_MINUTES) else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            logger.warning("Recado da atualização ilegível", exc_info=True)
            return None


class LiveFile:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def load(self) -> SavedLive | None:
        for path in (self.path, self.path.with_suffix(".bak")):    # a cópia anterior, se a última se perdeu
            try:
                return SavedLive.from_json(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                logger.warning("Não deu para ler %s", path.name, exc_info=True)
        return None

    def forget(self) -> None:
        for path in (self.path, self.path.with_suffix(".bak")):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Não deu para apagar %s", path.name, exc_info=True)

    def save(self, live: SavedLive, wait: bool = False) -> None:
        """Grava em segundo plano; se o disco ainda está ocupado com a anterior, deixa para a próxima."""
        if self._thread is not None and self._thread.is_alive():
            if not wait:
                return
            self._thread.join(5)
        if wait:
            self._write(live.to_json())
        else:
            self._thread = threading.Thread(target=lambda: self._write(live.to_json()), name="sessao", daemon=True)
            self._thread.start()

    def _write(self, text: str) -> None:
        temporary = self.path.with_suffix(".tmp")
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(temporary, "w", encoding="utf-8", errors="replace", newline="\n") as file:
                    file.write(text)
                    file.flush()
                    os.fsync(file.fileno())      # sem isto, uma queda de luz pode deixar o arquivo vazio
                if self.path.exists():
                    os.replace(self.path, self.path.with_suffix(".bak"))
                os.replace(temporary, self.path)
            except OSError:
                logger.warning("Não deu para guardar a live em andamento", exc_info=True)
