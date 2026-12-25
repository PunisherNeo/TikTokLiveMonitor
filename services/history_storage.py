"""Gravação dos históricos em disco, em uma thread própria.

historico_live/AAAA-MM-DD/ guarda cada histórico em dois formatos:
  chat.txt e presentes.txt      -> para ler, no mesmo formato mostrado na tela
  chat.jsonl e presentes.jsonl  -> dados completos, para outros programas
A pasta é escolhida pela
data local do evento, portanto a virada da meia-noite troca de pasta sozinha.
"""
from __future__ import annotations

import json
import os
import queue
import threading
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

from models.events import event_from_record

CHAT_FILE = "chat.jsonl"
GIFTS_FILE = "presentes.jsonl"
RETRY_SECONDS = 3.0
MAX_PENDING = 200_000


class HistoryStorage:
    def __init__(self, root: Path, subfolder: str = "", on_message: Callable[[str, str], None] | None = None,
                 retry_seconds: float = RETRY_SECONDS):
        self.root = root
        self.subfolder = subfolder        # ex.: "adversarios/fulano" para a live do adversário
        self._on_message = on_message or (lambda level, text: None)
        self._retry_seconds = retry_seconds
        self._queue: queue.Queue = queue.Queue()
        self._pending: dict[Path, list[str]] = defaultdict(list)
        self._failing = False
        self._closed = False
        self._thread = threading.Thread(target=self._run, name="historico", daemon=True)
        self._thread.start()

    # --- chamado de qualquer thread, nunca bloqueia ---
    def save(self, event) -> None:
        self._queue.put(event)

    def path_for(self, event) -> Path:
        folder = self.root / event.timestamp.date().isoformat()
        if self.subfolder:
            folder = folder / self.subfolder
        return folder / f"{event.FILE}.jsonl"

    def flush(self, timeout: float = 5.0) -> bool:
        """Espera tudo que já foi enfileirado ser gravado (ou falhar)."""
        done = threading.Event()
        self._queue.put(done)
        return done.wait(timeout)

    def run(self, task: Callable, timeout: float = 300.0):
        """Executa `task` entre uma gravação e outra: ninguém escreve no histórico enquanto ela mexe nos arquivos."""
        if self._closed or not self._thread.is_alive():
            return task()
        future: Future = Future()
        self._queue.put((task, future))
        return future.result(timeout)

    def close(self, timeout: float = 5.0) -> None:
        if not self._closed:
            self._closed = True
            self._queue.put(None)
            self._thread.join(timeout)

    # --- thread de gravação ---
    def _create_missing_texts(self) -> None:
        """Gera o .txt dos dias gravados por versões que só salvavam .jsonl."""
        for source in self.root.glob("????-??-??/*.jsonl"):
            target = source.with_suffix(".txt")
            if source.name not in (CHAT_FILE, GIFTS_FILE) or target.exists():
                continue
            lines = []
            for line in source.read_text(encoding="utf-8", errors="replace").split("\n"):
                try:
                    lines.append(event_from_record(json.loads(line)).display_text())
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue                 # linha vazia ou danificada
            if lines:
                temp = target.with_suffix(".tmp")
                temp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
                os.replace(temp, target)

    def _run(self) -> None:
        try:
            self._create_missing_texts()
        except OSError as ex:
            self._on_message("warning", f"Não foi possível gerar os .txt de dias anteriores ({ex.strerror or ex}).")
        running = True
        while running:
            waiters: list[threading.Event] = []
            tasks: list[tuple[Callable, Future]] = []
            try:
                items = [self._queue.get(timeout=self._retry_seconds if self._pending else None)]
            except queue.Empty:
                items = []
            while True:
                try:
                    items.append(self._queue.get_nowait())
                except queue.Empty:
                    break
            for item in items:
                if item is None:
                    running = False
                elif isinstance(item, threading.Event):
                    waiters.append(item)
                elif isinstance(item, tuple):
                    tasks.append(item)
                else:
                    line = json.dumps(item.to_record(), ensure_ascii=False, separators=(",", ":"))
                    # Emojis quebrados (surrogates soltos) não podem derrubar a gravação.
                    line = line.encode("utf-8", "replace").decode("utf-8")
                    path = self.path_for(item)
                    self._pending[path].append(line)
                    self._pending[path.with_suffix(".txt")].append(item.display_text())
            self._write_pending()
            for waiter in waiters:
                waiter.set()
            for task, future in tasks:
                try:
                    future.set_result(task())
                except Exception as ex:                    # quem pediu é que decide o que mostrar
                    future.set_exception(ex)

    def _write_pending(self) -> None:
        error: OSError | None = None
        for path in list(self._pending):
            try:
                self._append(path, self._pending[path])
                del self._pending[path]
            except OSError as ex:
                error = ex
        if error is not None:
            if not self._failing:
                self._failing = True
                self._on_message("error", "Não foi possível gravar o histórico em disco "
                                          f"({error.strerror or error}). Os registros estão na memória e "
                                          "o programa continuará tentando.")
            self._drop_excess()
        elif self._failing and not self._pending:
            self._failing = False
            self._on_message("info", "Gravação do histórico normalizada; registros pendentes salvos.")

    def _drop_excess(self) -> None:
        total = sum(len(lines) for lines in self._pending.values())
        if total > MAX_PENDING:
            oldest = min(self._pending, key=str)
            removed = min(total - MAX_PENDING, len(self._pending[oldest]))
            del self._pending[oldest][:removed]
            self._on_message("error", f"{removed} registros antigos foram descartados: disco indisponível há muito tempo.")

    @staticmethod
    def _append(path: Path, lines: list[str]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = ("\n".join(lines) + "\n").encode("utf-8")
        with open(path, "ab") as file:
            size = file.seek(0, os.SEEK_END)
            if size and not _ends_with_newline(path):
                data = b"\n" + data      # última linha cortada por queda de energia, por exemplo
            try:
                file.write(data)
                file.flush()
            except OSError:
                try:
                    os.truncate(path, size)   # não deixa meia linha nem duplica na nova tentativa
                except OSError:
                    pass
                raise


def _ends_with_newline(path: Path) -> bool:
    with open(path, "rb") as file:
        file.seek(-1, os.SEEK_END)
        return file.read(1) == b"\n"
