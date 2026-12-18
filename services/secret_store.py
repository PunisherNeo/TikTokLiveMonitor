"""Chave opcional da Euler Stream, cifrada pelo próprio Windows (DPAPI).

O arquivo só pode ser aberto pela mesma conta do Windows que o gravou. Fora do
Windows a chave vale apenas enquanto o programa estiver aberto.
"""
from __future__ import annotations

import sys
from pathlib import Path


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = Blob()
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # 0x1 = CRYPTPROTECT_UI_FORBIDDEN
    if not function(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel32.LocalFree(target.data)


class SecretStore:
    def __init__(self, path: Path):
        self.path = path
        self._value = ""
        if sys.platform == "win32" and path.exists():
            try:
                self._value = _dpapi(path.read_bytes(), protect=False).decode("utf-8")
            except (OSError, UnicodeDecodeError):
                self._value = ""

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = value.strip()
        if sys.platform != "win32":
            return
        if self._value:
            self.path.write_bytes(_dpapi(self._value.encode("utf-8"), protect=True))
        else:
            self.path.unlink(missing_ok=True)
