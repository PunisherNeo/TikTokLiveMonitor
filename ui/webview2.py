"""Uma página da web dentro de uma janela do programa, pelo WebView2 (o motor do Edge, que já vem no
Windows 10/11). Só o necessário para a prévia do overlay: abrir, mudar de tamanho, esconder e fechar.

A API é COM. As posições dos métodos nas tabelas seguem o WebView2.h da Microsoft, que não muda as que
já existem. Tudo roda na linha principal; as respostas chegam pela fila de mensagens que o Qt já lê."""
from __future__ import annotations

import ctypes
import sys
import uuid
from pathlib import Path
from typing import Callable

E_NOINTERFACE = -2147467262
_IUNKNOWN = uuid.UUID("00000000-0000-0000-C000-000000000046").bytes_le
_ENVIRONMENT_DONE = uuid.UUID("4E8A3389-C9D8-4BD2-B6B5-124FEE6CC14D").bytes_le
_CONTROLLER_DONE = uuid.UUID("6C4819F3-C9B7-4260-8127-C9F5BDE7F68C").bytes_le

# posição de cada método na sua tabela
_RELEASE, _ADD_REF = 2, 1
_ENV_CREATE_CONTROLLER = 3
_CTRL_PUT_VISIBLE, _CTRL_PUT_BOUNDS, _CTRL_CLOSE, _CTRL_GET_WEBVIEW = 4, 6, 24, 25
_VIEW_GET_SETTINGS, _VIEW_NAVIGATE = 3, 5
_SET_STATUS_BAR, _SET_DEV_TOOLS, _SET_CONTEXT_MENUS = 10, 12, 14


class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _call(pointer: int, index: int, *args) -> None:
    """Chama um método COM; `args` são pares (tipo, valor). OSError se ele falhar."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *(kind for kind, _ in args))(table[index])
    result = method(pointer, *(value for _, value in args))
    if index > _RELEASE and result < 0:
        raise OSError(f"WebView2: erro 0x{result & 0xFFFFFFFF:08X}")


class _Handler:
    """Objeto COM com um único método, Invoke(resultado, objeto)."""
    _alive: set["_Handler"] = set()          # o WebView2 guarda o ponteiro: não pode ser recolhido antes

    def __init__(self, iid: bytes, done: Callable[[int, int | None], None]):
        self._refs = 0
        self._ids = (iid, _IUNKNOWN)
        self._done = done
        self._methods = (
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(self._query),
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(self._add),
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(self._drop),
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p)(self._invoke))
        self._table = (ctypes.c_void_p * 4)(*(ctypes.cast(m, ctypes.c_void_p).value for m in self._methods))
        self._object = ctypes.c_void_p(ctypes.addressof(self._table))
        self.pointer = ctypes.addressof(self._object)
        _Handler._alive.add(self)

    def _query(self, _this, iid, out) -> int:
        target = ctypes.cast(out, ctypes.POINTER(ctypes.c_void_p))
        if ctypes.string_at(iid, 16) not in self._ids:
            target[0] = None
            return E_NOINTERFACE
        target[0] = self.pointer
        self._refs += 1
        return 0

    def _add(self, _this) -> int:
        self._refs += 1
        return self._refs

    def _drop(self, _this) -> int:
        self._refs = max(0, self._refs - 1)
        return self._refs

    def _invoke(self, _this, result, pointer) -> int:
        try:
            self._done(result, pointer)
        except Exception:                    # uma exceção não pode atravessar para o código do Windows
            from services.app_log import logger
            logger.exception("Prévia do overlay")
        return 0


class WebView2:
    def __init__(self, loader: Path, data_folder: Path, on_ready: Callable[[], None],
                 on_error: Callable[[str], None]):
        self._loader, self._data = loader, data_folder
        self._on_ready, self._on_error = on_ready, on_error
        self._environment = self._controller = self._view = None
        self._closed = False
        self._hwnd = 0
        self._url = ""
        self._size = (1, 1)
        self._handlers: list[_Handler] = []

    @staticmethod
    def supported() -> bool:
        return sys.platform == "win32"

    def start(self, hwnd: int, url: str, width: int, height: int) -> None:
        """Começa a abrir; `on_ready` ou `on_error` avisam o resultado."""
        self._hwnd, self._url, self._size = hwnd, url, (width, height)
        try:
            self._data.mkdir(parents=True, exist_ok=True)
            create = ctypes.WinDLL(str(self._loader)).CreateCoreWebView2EnvironmentWithOptions
            create.restype = ctypes.c_long
            create.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p]
            handler = self._handler(_ENVIRONMENT_DONE, self._environment_ready)
            result = create(None, str(self._data), None, handler.pointer)
        except OSError as ex:
            self._fail(str(ex))
            return
        if result < 0:
            self._fail(f"0x{result & 0xFFFFFFFF:08X}")

    def _handler(self, iid: bytes, done) -> _Handler:
        handler = _Handler(iid, done)
        self._handlers.append(handler)
        return handler

    def _fail(self, reason: str) -> None:
        if not self._closed:
            self.close()
            self._on_error(reason)

    def _environment_ready(self, result: int, pointer: int | None) -> None:
        if self._closed:
            return
        if result < 0 or not pointer:
            self._fail(f"0x{result & 0xFFFFFFFF:08X}")
            return
        _call(pointer, _ADD_REF)
        self._environment = pointer
        handler = self._handler(_CONTROLLER_DONE, self._controller_ready)
        try:
            _call(pointer, _ENV_CREATE_CONTROLLER, (ctypes.c_void_p, self._hwnd), (ctypes.c_void_p, handler.pointer))
        except OSError as ex:
            self._fail(str(ex))

    def _controller_ready(self, result: int, pointer: int | None) -> None:
        if result < 0 or not pointer:
            self._fail(f"0x{result & 0xFFFFFFFF:08X}")
            return
        if self._closed:                     # a tela foi fechada enquanto abria
            _call(pointer, _CTRL_CLOSE)
            return
        _call(pointer, _ADD_REF)
        self._controller = pointer
        try:
            view = ctypes.c_void_p()
            _call(pointer, _CTRL_GET_WEBVIEW, (ctypes.c_void_p, ctypes.addressof(view)))
            self._view = view.value
            settings = ctypes.c_void_p()
            _call(self._view, _VIEW_GET_SETTINGS, (ctypes.c_void_p, ctypes.addressof(settings)))
            for option in (_SET_STATUS_BAR, _SET_DEV_TOOLS, _SET_CONTEXT_MENUS):
                _call(settings.value, option, (ctypes.c_int, 0))
            _call(settings.value, _RELEASE)
            self.resize(*self._size)
            self.navigate(self._url)
        except OSError as ex:
            self._fail(str(ex))
            return
        self._on_ready()

    def navigate(self, url: str) -> None:
        self._url = url
        if self._view:
            _call(self._view, _VIEW_NAVIGATE, (ctypes.c_wchar_p, url))

    def resize(self, width: int, height: int) -> None:
        """Tamanho em pixels da tela (não os do Qt, que mudam com a escala do Windows)."""
        self._size = (width, height)
        if self._controller:
            _call(self._controller, _CTRL_PUT_BOUNDS, (_Rect, _Rect(0, 0, width, height)))

    def show(self, visible: bool) -> None:
        if self._controller:
            _call(self._controller, _CTRL_PUT_VISIBLE, (ctypes.c_int, int(visible)))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        controller, view, environment = self._controller, self._view, self._environment
        self._controller = self._view = self._environment = None
        if controller:
            try:
                _call(controller, _CTRL_CLOSE)
            except OSError:
                pass
        for pointer in (view, controller, environment):
            if pointer:
                _call(pointer, _RELEASE)
