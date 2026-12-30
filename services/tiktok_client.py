"""Conexão com a live em uma QThread com seu próprio loop asyncio.

A interface só conversa com esta classe por sinais e por request_stop();
nenhum objeto interno da TikTokLive sai daqui.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from PySide6.QtCore import QThread, Signal

from services.app_log import logger
from services.event_processor import EventProcessor
from services.friendly_errors import Failure, describe

RECONNECT_DELAYS = (5, 10, 20, 40, 60)
CONNECT_TIMEOUT = 60

CONNECTING, CONNECTED, DISCONNECTED = "connecting", "connected", "disconnected"
# A biblioteca pede tudo em inglês; a lista de presentes vem com os nomes no idioma pedido aqui.
GIFT_LANGUAGE = {"app_language": "pt-BR", "webcast_language": "pt-BR", "browser_language": "pt-BR"}
BATTLE_METHODS = {"WebcastLinkMicBattle", "WebcastLinkMicArmies"}


class _Stopped(Exception):
    pass


class _LibraryLogHandler(logging.Handler):
    """Leva os erros da TikTokLive para o arquivo e um resumo curto para a interface."""

    def __init__(self, emit_log):
        super().__init__(logging.WARNING)
        self._emit_log = emit_log
        self._last: dict[str, float] = {}

    def emit(self, record: logging.LogRecord) -> None:
        try:
            parse_failure = str(record.msg).startswith("Failed to parse") and record.args
            kind = str(record.args[0]) if parse_failure else "geral"
            if time.monotonic() - self._last.get(kind, -1e9) < 60:
                return                       # evita inundar o log com a mesma falha
            self._last[kind] = time.monotonic()
            logger.log(record.levelno, "TikTokLive: %s", record.getMessage(), exc_info=record.exc_info)
            if parse_failure:
                self._emit_log("warning", f"Um evento do tipo {kind} não pôde ser interpretado e foi ignorado.")
        except Exception:
            pass


class LiveWorker(QThread):
    state_changed = Signal(str, str)      # estado, ID da sala (ou vazio)
    retry_scheduled = Signal(int)         # segundos até a próxima tentativa
    log = Signal(str, str)                # nível, texto
    gift_catalog = Signal(object)         # lista de presentes da sala (dicts simples)

    def __init__(self, username: str, processor: EventProcessor, auto_reconnect: bool,
                 sign_api_key: str = "", room_id: str | None = None, parent=None):
        super().__init__(parent)
        self.username = username
        self.auto_reconnect = auto_reconnect
        self._processor = processor
        self._sign_api_key = sign_api_key
        self._room_id = int(room_id) if room_id and str(room_id).isdigit() else None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._stop_requested = False
        self._ended_by_host = False
        self._was_connected = False
        self.fetch_catalog = False            # buscar a lista de presentes da sala ao conectar
        self._client = None
        self._catalog_done = False

    # ------------------------------------------------- thread da interface
    def request_stop(self) -> None:
        self._stop_requested = True
        loop, stop = self._loop, self._stop
        if loop is not None and stop is not None:
            try:
                loop.call_soon_threadsafe(stop.set)
            except RuntimeError:
                pass                          # o loop já terminou

    # ------------------------------------------------- thread de conexão
    def run(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as ex:
            logger.exception("Falha inesperada na thread de conexão")
            self.log.emit("error", f"Falha interna na conexão ({type(ex).__name__}). Detalhes no arquivo de log.")
        finally:
            self._loop = None
            self._processor.flush_all()
            self.state_changed.emit(DISCONNECTED, "")

    async def _main(self) -> None:
        self._stop = asyncio.Event()
        self._loop = asyncio.get_running_loop()
        self._loop.set_exception_handler(
            lambda _loop, ctx: logger.warning("asyncio: %s %r", ctx.get("message"), ctx.get("exception")))
        if self._stop_requested:
            return
        ticker = asyncio.create_task(self._tick())
        try:
            await self._connection_loop()
        except _Stopped:
            self.log.emit("info", "Monitoramento encerrado pelo usuário.")
        finally:
            ticker.cancel()

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(5)
            self._processor.flush_stale_streaks()

    async def _connection_loop(self) -> None:
        attempt = 0
        while True:
            self.state_changed.emit(CONNECTING, "")
            self.log.emit("info", f"Conectando à live de @{self.username}…" if attempt == 0
                          else f"Tentativa de reconexão {attempt}…")
            self._was_connected = False
            failure = await self._attempt()
            if self._was_connected:
                attempt = 0
            if self._ended_by_host:
                self.log.emit("warning", f"A live de @{self.username} foi encerrada.")
                return
            self.log.emit("error" if failure.retry else "warning", failure.text)
            if not failure.retry:
                return
            if not self.auto_reconnect:
                self.log.emit("info", "Reconexão automática desligada. Clique em Conectar para tentar de novo.")
                return
            delay = max(RECONNECT_DELAYS[min(attempt, len(RECONNECT_DELAYS) - 1)], failure.min_wait)
            attempt += 1
            self.state_changed.emit(CONNECTING, "")
            self.retry_scheduled.emit(delay)
            self.log.emit("info", f"Nova tentativa em {delay} s. Use Cancelar para interromper.")
            await self._or_stop(asyncio.sleep(delay))

    async def _or_stop(self, awaitable) -> Any:
        """Espera algo, mas abandona na hora se o usuário pedir para parar."""
        task = asyncio.ensure_future(awaitable)
        stop = asyncio.ensure_future(self._stop.wait())
        try:
            await asyncio.wait({task, stop}, return_when=asyncio.FIRST_COMPLETED)
            if self._stop.is_set():
                raise _Stopped
            return task.result()
        finally:
            for item in (task, stop):
                if not item.done():
                    item.cancel()
            await asyncio.gather(task, stop, return_exceptions=True)

    async def _attempt(self) -> Failure:
        """Uma conexão completa: do início até cair, terminar ou ser interrompida."""
        client = None
        try:
            client = self._create_client()
            self._client = client
            loop_task = await self._start_client(client)
            if self.fetch_catalog and not self._catalog_done:
                self._catalog_done = True
                asyncio.ensure_future(self._fetch_catalog(client))
            # shield: ao parar, quem encerra a tarefa é o disconnect(), de forma limpa.
            await self._or_stop(asyncio.shield(loop_task))
            return Failure("A conexão com a live foi interrompida.", True)
        except _Stopped:
            raise
        except Exception as ex:
            logger.warning("Conexão com @%s falhou", self.username, exc_info=ex)
            return describe(ex, self.username)
        finally:
            self._client = None
            if client is not None:
                await self._dispose(client)

    async def _start_client(self, client):
        from TikTokLive.client.web.routes.fetch_is_live import MissingRoomIdInResponse

        # Ao entrar, o TikTok manda um lote de mensagens recentes. Na reconexão ele entra
        # inteiro (cobre a queda; repetidas são descartadas pelo ID). Na primeira conexão
        # o chat e os presentes desse lote são anteriores à sessão e ficam de fora, mas os
        # avisos de batalha entram: assim uma batalha já em andamento é detectada.
        if self._processor.room_id is None:
            self._keep_only_battles_on_join(client)
        self._count_methods(client)
        options = {"process_connect_events": True}
        if self._room_id:
            options["room_id"] = self._room_id     # sala já conhecida: entra direto
        try:
            return await self._or_stop(asyncio.wait_for(client.start(**options), CONNECT_TIMEOUT))
        except MissingRoomIdInResponse:
            # A sala foi encontrada, só a checagem "está ao vivo?" falhou: tenta entrar direto.
            self.log.emit("info", "O TikTok não confirmou se a live está no ar; tentando entrar mesmo assim.")
            return await self._or_stop(asyncio.wait_for(
                client.start(fetch_live_check=False, **options), CONNECT_TIMEOUT))

    @staticmethod
    def _keep_only_battles_on_join(client) -> None:
        original = getattr(client, "_parse_webcast_response", None)
        if original is None:            # a biblioteca mudou: melhor não trazer o lote inicial
            return

        async def parse(response):
            if getattr(response, "is_first", False):
                response.messages = [m for m in response.messages if m.method in BATTLE_METHODS]
            async for event in original(response):
                yield event
        client._parse_webcast_response = parse

    def _count_methods(self, client) -> None:
        """Anota que tipos de aviso chegam durante a batalha, até os que a biblioteca não conhece."""
        original = getattr(client, "_parse_webcast_response", None)
        if original is None:
            return

        async def parse(response):
            for message in getattr(response, "messages", None) or []:
                try:
                    self._processor.saw(str(message.method), bytes(message.payload or b""))
                except Exception:              # é só para conferência: nunca atrapalha a live
                    logger.exception("Falha ao anotar um aviso da batalha")
            async for event in original(response):
                yield event
        client._parse_webcast_response = parse

    def _create_client(self):
        from TikTokLive import TikTokLiveClient
        from TikTokLive.client.web.web_settings import WebDefaults
        from TikTokLive.events import (CommentEvent, ConnectEvent, EmoteChatEvent, FollowEvent, GiftEvent, JoinEvent,
                                       LinkMicArmiesEvent, LinkMicBattleEvent, LinkmicBattleTaskEvent,
                                       LinkMicBattleItemCardEvent, LikeEvent, LiveEndEvent,
                                       LivePauseEvent, LiveUnpauseEvent, RoomUserSeqEvent, ShareEvent)

        test_server = os.environ.get("TTLM_TEST_SERVER")     # usado só pelos testes
        if test_server:
            WebDefaults.tiktok_app_url = test_server
            WebDefaults.tiktok_webcast_url = test_server + "/webcast"
            WebDefaults.tiktok_sign_url = test_server
        WebDefaults.tiktok_sign_api_key = self._sign_api_key or None

        client = TikTokLiveClient(unique_id=self.username)
        # A biblioteca desliga a verificação de certificado do servidor de assinatura; religa.
        sdk_client = getattr(client.web.signer, "_sdk_client", None)
        if hasattr(sdk_client, "_verify_ssl"):
            sdk_client._verify_ssl = True
        client.logger.handlers = [_LibraryLogHandler(self.log.emit)]

        def safe(handler):
            def wrapper(event):
                try:
                    handler(event)
                except Exception:
                    logger.exception("Falha ao processar %s", type(event).__name__)
                    self.log.emit("warning", f"Falha ao interpretar um evento ({type(event).__name__}).")
            return wrapper

        client.add_listener(ConnectEvent, safe(lambda event: self._on_connect(str(event.room_id))))
        client.add_listener(CommentEvent, safe(self._processor.handle_comment))
        client.add_listener(GiftEvent, safe(self._processor.handle_gift))
        client.add_listener(LinkMicBattleEvent, safe(self._processor.handle_battle))
        client.add_listener(LinkmicBattleTaskEvent, safe(self._processor.handle_bonus))
        client.add_listener(LinkMicBattleItemCardEvent, safe(self._processor.handle_card))
        client.add_listener(LikeEvent, safe(self._processor.handle_like))
        client.add_listener(LinkMicArmiesEvent, safe(self._processor.handle_armies))
        client.add_listener(FollowEvent, safe(self._processor.handle_follow))
        client.add_listener(ShareEvent, safe(self._processor.handle_share))
        client.add_listener(JoinEvent, safe(self._processor.handle_join))
        client.add_listener(RoomUserSeqEvent, safe(self._processor.handle_viewers))
        client.add_listener(EmoteChatEvent, safe(self._processor.handle_stickers))
        client.add_listener(LiveEndEvent, safe(lambda _event: self._on_live_end()))
        client.add_listener(LivePauseEvent, safe(lambda _e: self.log.emit("info", "A live foi pausada pelo criador.")))
        client.add_listener(LiveUnpauseEvent, safe(lambda _e: self.log.emit("info", "A live foi retomada.")))
        return client

    def _on_connect(self, room_id: str) -> None:
        self._was_connected = True
        self._processor.room_id = room_id
        self.state_changed.emit(CONNECTED, room_id)
        self.log.emit("success", f"Conectado a @{self.username} (sala {room_id}).")

    def request_catalog(self) -> bool:
        """Pede a lista de presentes de novo (botão na aba Interações). False se não estiver conectado."""
        loop, client = self._loop, self._client
        if loop is None or client is None or not self._was_connected:
            return False
        try:
            asyncio.run_coroutine_threadsafe(self._fetch_catalog(client, manual=True), loop)
        except RuntimeError:
            return False
        return True

    async def _fetch_catalog(self, client, manual: bool = False) -> None:
        from TikTokLive.client.web.web_settings import WebDefaults

        from services.interactions import parse_gift_list
        room_id = self._processor.room_id
        try:
            # A rota pronta da biblioteca não informa a sala; o TikTok precisa dela.
            response = await asyncio.wait_for(client.web.get(
                url=WebDefaults.tiktok_webcast_url + "/gift/list/",
                extra_params=GIFT_LANGUAGE | ({"room_id": room_id} if room_id else {})), 20)
            try:
                data = response.json()
            except ValueError:
                data = None
            gifts = parse_gift_list(data)
            if gifts:
                self.gift_catalog.emit(gifts)
                return
            keys = list(data)[:8] if isinstance(data, dict) else type(data).__name__
            logger.warning("Catálogo de presentes sem itens: HTTP %s, campos %s, início %r",
                           response.status_code, keys, response.text[:300])
            reason = f"o TikTok respondeu sem presentes (código {response.status_code})"
        except Exception as ex:                # sem catálogo, a lista cresce com os presentes recebidos
            logger.warning("Catálogo de presentes indisponível: %r", ex)
            reason = f"não foi possível pedir a lista ao TikTok ({type(ex).__name__})"
        self.log.emit("warning" if manual else "info",
                      f"Lista de presentes: {reason}. A aba Interações vai se completando com os presentes "
                      "que chegarem.")

    def _on_live_end(self) -> None:
        self._ended_by_host = True

    @staticmethod
    async def _dispose(client) -> None:
        for closing in (client.disconnect, client.web.close):
            try:
                await asyncio.wait_for(closing(), 4)
            except Exception as ex:
                logger.info("Encerramento da conexão: %r", ex)
