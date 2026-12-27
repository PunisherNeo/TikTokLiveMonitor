"""Só um programa aberto por vez.

O primeiro a abrir fica com uma trava do Windows (mutex). Quem abre depois toca uma campainha, espera o primeiro
responder que já apareceu na tela e termina. O Windows solta a trava sozinho se o programa fechar, travar e for
encerrado ou cair, então ela nunca fica presa num programa que não existe mais.
"""
from __future__ import annotations

import hashlib
import sys
import threading
from pathlib import Path

from services.app_log import logger

FIRST, SHOWN, NO_ANSWER = "primeiro", "ja aberto", "sem resposta"
ANSWER_WAIT = 15.0          # segundos: o primeiro pode ainda estar abrindo, ou terminando de fechar

_ACQUIRED, _ABANDONED, _INFINITE = 0x0, 0x80, 0xFFFFFFFF


def _windows():
    import ctypes
    from ctypes import wintypes as w
    kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
    for library, name, result, arguments in (
            (kernel, "CreateMutexW", w.HANDLE, [w.LPVOID, w.BOOL, w.LPCWSTR]),
            (kernel, "CreateEventW", w.HANDLE, [w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR]),
            (kernel, "WaitForSingleObject", w.DWORD, [w.HANDLE, w.DWORD]),
            (kernel, "WaitForMultipleObjects", w.DWORD, [w.DWORD, ctypes.POINTER(w.HANDLE), w.BOOL, w.DWORD]),
            (kernel, "ReleaseMutex", w.BOOL, [w.HANDLE]), (kernel, "SetEvent", w.BOOL, [w.HANDLE]),
            (kernel, "ResetEvent", w.BOOL, [w.HANDLE]), (kernel, "CloseHandle", w.BOOL, [w.HANDLE]),
            (user, "AllowSetForegroundWindow", w.BOOL, [w.DWORD])):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
    return kernel, user, lambda *handles: (len(handles), (w.HANDLE * len(handles))(*handles))


class SingleInstance:
    """Uma trava por pasta de dados: dois programas nunca mexem nos mesmos arquivos.

    A trava pertence à thread que chamou acquire(); release() tem de ser chamado nela também.
    """

    def __init__(self, folder: Path) -> None:
        self.name = "Local\\TikTokLiveMonitor-" + hashlib.sha256(str(folder).lower().encode()).hexdigest()[:16]
        self._api = _windows() if sys.platform == "win32" else None
        self._mutex = self._bell = self._answer = None
        self._owner = False
        self._listener: threading.Thread | None = None

    def acquire(self, wait: float = ANSWER_WAIT) -> str:
        """FIRST: pode abrir. SHOWN: já havia um aberto, e ele veio para a frente. NO_ANSWER: há um, mas não respondeu."""
        if self._api is None:
            return FIRST
        kernel, user, several = self._api
        self._mutex = kernel.CreateMutexW(None, False, self.name)
        self._bell = kernel.CreateEventW(None, False, False, self.name + "-mostrar")
        self._answer = kernel.CreateEventW(None, True, False, self.name + "-mostrado")
        if not (self._mutex and self._bell and self._answer):       # o outro foi aberto como administrador
            return NO_ANSWER
        self._owner = kernel.WaitForSingleObject(self._mutex, 0) in (_ACQUIRED, _ABANDONED)
        if self._owner:
            return FIRST
        user.AllowSetForegroundWindow(0xFFFFFFFF)       # sem isto o Windows só pisca o ícone na barra de tarefas
        kernel.ResetEvent(self._answer)
        kernel.SetEvent(self._bell)
        result = kernel.WaitForMultipleObjects(*several(self._mutex, self._answer), False, int(wait * 1000))
        self._owner = result in (_ACQUIRED, _ABANDONED)              # o outro acabou de fechar: a vez é deste
        return FIRST if self._owner else SHOWN if result == 1 else NO_ANSWER

    def listen(self, ring) -> None:
        """Chama ring() (em outra thread) sempre que alguém tentar abrir o programa de novo."""
        if not self._owner:
            return
        kernel, bell = self._api[0], self._bell

        def wait_bell() -> None:
            while kernel.WaitForSingleObject(bell, _INFINITE) == _ACQUIRED and self._owner:
                ring()
        self._listener = threading.Thread(target=wait_bell, daemon=True, name="abrir-uma-vez")
        self._listener.start()

    def answer(self) -> None:
        if self._owner:
            self._api[0].SetEvent(self._answer)

    def release(self) -> None:
        """Passa a vez: daqui em diante outro programa pode abrir, mesmo que este ainda esteja terminando."""
        if self._owner:
            self._owner = False
            if self._listener is not None:          # para de ouvir antes, senão pegaria a campainha do próximo
                self._api[0].SetEvent(self._bell)
                self._listener.join(2)
            if not self._api[0].ReleaseMutex(self._mutex):
                logger.warning("A trava de programa aberto não foi solta")
