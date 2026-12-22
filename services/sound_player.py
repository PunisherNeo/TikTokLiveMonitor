"""Tocador dos sons de interação (pygame-ce: MP3, WAV, OGG, FLAC).

Por padrão os sons vão para uma fila e tocam um depois do outro; com `overlap`
eles podem tocar ao mesmo tempo. A fila tem limite para não acumular minutos de
som numa chuva de presentes.
"""
from __future__ import annotations

import os
import time
from collections import OrderedDict, deque
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from services.app_log import logger

QUEUE_LIMIT = 10
REPEAT_LIMIT = 30        # "repetir pela quantidade": no máximo isso de vezes por envio
REPEAT_QUEUE_LIMIT = 60  # e a fila pode crescer até aqui com as repetições
RETRY_SECONDS = 10       # sem áudio (fone desconectado, por exemplo): tenta de novo depois disso
CACHE_LIMIT = 40


class SoundPlayer(QObject):
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.overlap = False
        self.available = False
        self.problem = ""
        self._mixer = None
        self._sounds: OrderedDict[str, object] = OrderedDict()
        self._queue: deque[tuple[Path, float]] = deque()
        self._timer = QTimer(self, interval=80)
        self._timer.timeout.connect(self._next)
        self._tried_at = 0.0
        self._init()

    def _init(self) -> None:
        self._tried_at = time.monotonic()
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        try:
            import pygame.mixer as mixer
            mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
            mixer.set_num_channels(16)
            self._mixer = mixer
            self.available = True
        except Exception as ex:                     # sem placa de som, driver ocupado etc.
            self.problem = f"não foi possível usar o áudio do computador ({ex})"
            logger.warning("Áudio indisponível: %r", ex)

    def _sound(self, path: Path):
        key = str(path)
        sound = self._sounds.get(key)
        if sound is None:
            sound = self._mixer.Sound(key)
            self._sounds[key] = sound
            while len(self._sounds) > CACHE_LIMIT:
                self._sounds.popitem(last=False)
        else:
            self._sounds.move_to_end(key)
        return sound

    def forget(self, path: Path) -> None:
        self._sounds.pop(str(path), None)

    def play(self, path: Path, volume: float, now: bool = False, times: int = 1) -> bool:
        """Toca (ou põe na fila). `now` ignora a fila, para o botão de ouvir.

        `times` > 1 repete o som (um depois do outro, mesmo com "tocar ao mesmo tempo")."""
        if not self.available and time.monotonic() - self._tried_at >= RETRY_SECONDS:
            self._init()
        if not self.available:
            self.failed.emit(self.problem)
            return False
        times = max(1, min(times, REPEAT_LIMIT))
        if now or self.overlap or (not self._busy() and not self._queue):
            played = self._start(path, volume)
        elif len(self._queue) >= QUEUE_LIMIT:
            return False                             # chuva de presentes: os excedentes não tocam
        else:
            self._queue.append((path, volume))
            played = True
        for _ in range(times - 1):                   # repetições sempre esperam a vez
            if len(self._queue) >= REPEAT_QUEUE_LIMIT:
                break
            self._queue.append((path, volume))
        if self._queue:
            self._timer.start()
        return played

    def _start(self, path: Path, volume: float) -> bool:
        try:
            sound = self._sound(path)
            sound.set_volume(max(0.0, min(1.0, volume)))
            channel = sound.play()
            return channel is not None
        except Exception as ex:
            self.forget(path)
            self.failed.emit(f"não foi possível tocar {path.name} ({ex})")
            return False

    def _busy(self) -> bool:
        return bool(self._mixer and self._mixer.get_busy())

    def _next(self) -> None:
        if not self._queue:
            self._timer.stop()
        elif not self._busy():
            self._start(*self._queue.popleft())

    def stop_all(self) -> None:
        self._queue.clear()
        self._timer.stop()
        if self._mixer:
            self._mixer.stop()

    def queued(self) -> int:
        return len(self._queue)

    def shutdown(self) -> None:
        self.stop_all()
        if self._mixer:
            try:
                self._mixer.quit()
            except Exception:
                pass
