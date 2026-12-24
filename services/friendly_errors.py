"""Traduz falhas técnicas para mensagens legíveis e diz se vale tentar de novo."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass


KEY_HINT = "chave no menu de configurações"      # a janela mostra a opção da chave ao ver este trecho


@dataclass(frozen=True)
class Failure:
    text: str
    retry: bool
    min_wait: int = 0      # segundos mínimos antes da próxima tentativa


def _chain(ex: BaseException | None):
    seen = set()
    while ex is not None and id(ex) not in seen:
        seen.add(id(ex))
        yield ex
        ex = ex.__cause__ or ex.__context__


def describe(ex: BaseException, username: str) -> Failure:
    import httpx
    from TikTokLive.client import errors as tte
    from TikTokLive.client.web.routes.fetch_is_live import MissingRoomIdInResponse
    from TikTokLive.client.web.routes.fetch_room_id_live_html import FailedParseRoomIdError
    from websockets.exceptions import WebSocketException

    chain = list(_chain(ex))

    def has(*types) -> bool:
        return any(isinstance(item, types) for item in chain)

    if isinstance(ex, tte.UserOfflineError) or has(tte.UserOfflineError):
        return Failure(f"@{username} não está ao vivo agora (live encerrada ou ainda não iniciada).", False)
    if has(tte.UserNotFoundError):
        return Failure(f"@{username} não foi encontrado ou nunca fez uma live. Confira o nome de usuário.", False)
    if has(tte.AgeRestrictedError):
        return Failure("Esta live tem restrição de idade e não pode ser acessada sem login.", False)
    for item in chain:
        if isinstance(item, tte.SignAPIError):
            reason = item.reason
            if reason == tte.SignAPIError.ErrorReason.RATE_LIMIT:
                return Failure("Limite de conexões do servidor de assinatura (Euler Stream) atingido. "
                               f"Aguarde alguns minutos ou informe uma {KEY_HINT} (é gratuita).",
                               True, 60)
            if reason == tte.SignAPIError.ErrorReason.CONNECT_ERROR:
                return Failure("Sem conexão com o servidor de assinatura (Euler Stream). "
                               "Verifique a internet, o firewall ou o antivírus.", True)
            status = getattr(item.response, "status_code", None)
            if status in (401, 403):
                return Failure("O servidor de assinatura (Euler Stream) recusou o acesso. "
                               f"Confira a {KEY_HINT}.", False)
            return Failure("O servidor de assinatura (Euler Stream) não conseguiu preparar a conexão"
                           f"{f' (código {status})' if status else ''}. Tente de novo em instantes.", True, 15)
    # A biblioteca falha ao montar o erro 429 quando o servidor omite um cabeçalho.
    if isinstance(ex, TypeError) and "int()" in str(ex):
        return Failure("O servidor de assinatura (Euler Stream) recusou a conexão, provavelmente por limite de uso. "
                       "Aguarde alguns minutos.", True, 60)
    if has(tte.WebcastBlockedError, tte.InitialCursorMissingError, tte.WebsocketURLMissingError):
        return Failure("O TikTok recusou a conexão com a live. Aguarde um pouco e tente novamente.", True, 30)
    if has(httpx.TimeoutException, asyncio.TimeoutError, TimeoutError):
        return Failure("O servidor demorou demais para responder.", True)
    if has(httpx.TransportError, WebSocketException, OSError):
        return Failure("Falha de rede: não foi possível manter a comunicação com o TikTok. Verifique a internet.", True)
    if has(FailedParseRoomIdError, MissingRoomIdInResponse, ValueError, KeyError):
        return Failure(f"O TikTok não informou a sala de @{username}. O usuário pode não existir, não estar ao vivo, "
                       "ou o TikTok bloqueou temporariamente este acesso.", True, 30)
    return Failure(f"Erro inesperado ao conectar ({type(ex).__name__}). Detalhes no arquivo de log.", True, 15)
