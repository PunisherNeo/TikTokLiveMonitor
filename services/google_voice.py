"""A voz feminina do Google Tradutor em português do Brasil.

Ela não é um arquivo: o texto vai para o Google e volta um MP3, pelo mesmo endereço que o botão de ouvir
do site usa (o caminho do projeto gTTS, https://github.com/pndurette/gTTS, licença MIT). Não é um serviço
oficial para programas: o Google pode limitar ou mudar sem aviso, e aí a leitura mostra o erro."""
from __future__ import annotations

import array
import base64
import json
import operator
import re
import time
import wave
from pathlib import Path

MAX_CHARS = 100              # o Google aceita pedaços até esse tamanho
URL = "https://translate.google.com.br/_/TranslateWebserverUi/data/batchexecute"
RPC = "jQ1olc"
PAUSE = 300                  # segundos sem insistir depois que o Google recusa por excesso de pedidos


class GoogleVoiceError(Exception):
    """Mensagem pronta para o usuário."""


def split_text(text: str, limit: int = MAX_CHARS) -> list[str]:
    """Corta em pedaços, de preferência depois de pontuação, senão num espaço."""
    parts, text = [], " ".join(text.split())
    while len(text) > limit:
        head = text[:limit + 1]
        cut = max((m.end() for m in re.finditer(r"[.!?;:,](?=\s)", head)), default=0)
        if cut < limit // 3:
            cut = head.rfind(" ")
        cut = cut if cut > 0 else limit
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    return [p for p in parts + [text] if any(c.isalnum() for c in p)]


def read_answer(body: str) -> bytes:
    """O MP3 dentro da resposta (linhas de JSON), ou b"" se não veio áudio."""
    for line in body.splitlines():
        if RPC not in line:
            continue
        try:
            for item in json.loads(line):
                if item[0] == "wrb.fr" and item[1] == RPC and item[2]:
                    return base64.b64decode(json.loads(item[2])[0])
        except (ValueError, TypeError, IndexError, KeyError):
            continue
    return b""


class GoogleVoice:
    def __init__(self):
        self._client = None              # a mesma conexão entre as falas: responde mais rápido
        self._blocked_until = 0.0

    def mp3(self, text: str) -> bytes:
        parts = split_text(text)
        if not parts:
            raise GoogleVoiceError("não há nada para ler nesse texto")
        if time.monotonic() < self._blocked_until:
            raise GoogleVoiceError("o Google limitou os pedidos por alguns minutos; use outra voz enquanto isso")
        return b"".join(self._ask(part) for part in parts)

    def _ask(self, text: str) -> bytes:
        import httpx
        if self._client is None:
            self._client = httpx.Client(timeout=10, headers={"User-Agent": "TikTokLiveMonitor"})
        inner = json.dumps([text, "pt", None, "null"], ensure_ascii=False)
        try:
            answer = self._client.post(URL, data={"f.req": json.dumps([[[RPC, inner, None, "generic"]]])})
        except httpx.HTTPError as ex:
            raise GoogleVoiceError("a voz do Google precisa de internet, e o Google não respondeu") from ex
        if answer.status_code in (403, 429) or answer.is_redirect:       # manda para a página "não sou um robô"
            self._blocked_until = time.monotonic() + PAUSE
            raise GoogleVoiceError("o Google limitou os pedidos por alguns minutos; use outra voz enquanto isso")
        audio = read_answer(answer.text) if answer.status_code == 200 else b""
        if not audio:
            raise GoogleVoiceError(f"o Google não mandou o áudio (código {answer.status_code})")
        return audio

    def close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            client.close()


# ------------------------------------------------------------------ velocidade
def stretch(samples: array.array, rate: int, speed: float) -> array.array:
    """Fala mais rápida ou mais lenta sem mudar o tom (WSOLA): soma janelas de 40 ms, escolhendo a cada
    passo o ponto em que a onda melhor continua a anterior."""
    hop = rate // 50                                       # meia janela
    seek, step = rate // 100, 8
    if len(samples) < 4 * hop + seek:
        return samples
    fade = [i / hop for i in range(hop)]
    out = array.array("h", samples[:hop])
    tail = samples[hop:2 * hop]                            # o que viria a seguir no áudio original
    position = hop * speed
    while position + 2 * hop + seek < len(samples):
        around = int(position)
        reference = tail[::step]

        def match(start: int) -> int:
            return sum(map(operator.mul, reference, samples[start:start + hop:step]))
        best = max(range(max(0, around - seek), around + seek, step), key=match)
        best = max(range(max(0, best - step + 1), best + step), key=match)
        out.extend(int(a + (b - a) * f) for a, b, f in zip(tail, samples[best:best + hop], fade))
        tail = samples[best + hop:best + 2 * hop]
        position += hop * speed
    out.extend(tail)
    return out


def change_speed(source: Path, target: Path, speed: float) -> bool:
    """Regrava o MP3 em WAV na velocidade pedida. False se o áudio do computador não está pronto para isso."""
    import pygame.mixer as mixer
    ready = mixer.get_init()
    if not ready or ready[1] != -16:
        return False
    rate, _bits, channels = ready
    samples = array.array("h", mixer.Sound(str(source)).get_raw())[::channels]      # a voz é mono
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(stretch(samples, rate, speed).tobytes())
    return True
