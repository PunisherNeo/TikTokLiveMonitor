"""Leitura em voz alta: vozes do Windows (SAPI) e vozes neurais Piper (baixadas sob demanda).

Vozes do Windows: as que já vêm instaladas (Maria, Daniel…), pelas duas listas do
sistema (a clássica e a "OneCore" do Windows 10/11).

Vozes Piper (https://github.com/rhasspy/piper, licença MIT): o programa baixa o
leitor (piper.exe, ~22 MB) do GitHub e cada voz (~60 MB) do Hugging Face, só
quando o usuário pede. Cada voz tem uma amostra para ouvir antes de baixar.

Tudo aqui é sem interface: a geração do áudio roda numa thread (TtsWorker) e
devolve um WAV pronto para o tocador de sons.
"""
from __future__ import annotations

import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from services.app_log import logger

PIPER_ZIP_URL = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
PIPER_ZIP_SIZE = 22_477_236
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"
SAMPLE_TEXT = "Olá! Eu sou a voz {name}. É assim que eu vou ler as mensagens do chat da sua live."
KEEP_AUDIO_FILES = 40
WINDOWS = sys.platform == "win32"


@dataclass(frozen=True)
class PiperVoice:
    name: str            # "faber"
    language: str        # "pt_BR"
    quality: str         # "medium"
    label: str           # "Faber (masculina)"
    size_mb: int

    @property
    def key(self) -> str:
        return f"piper:{self.language}-{self.name}-{self.quality}"

    @property
    def file_stem(self) -> str:
        return f"{self.language}-{self.name}-{self.quality}"

    @property
    def local_stem(self) -> str:
        """Nome do arquivo no computador, sem acentos (o piper.exe não abre caminhos com "ã")."""
        plain = unicodedata.normalize("NFKD", self.file_stem).encode("ascii", "ignore").decode()
        return plain

    def url(self, suffix: str) -> str:
        family = self.language.split("_")[0]
        return f"{VOICES_URL}/{family}/{self.language}/{self.name}/{self.quality}/{self.file_stem}{suffix}"

    def sample_url(self) -> str:
        family = self.language.split("_")[0]
        return f"{VOICES_URL}/{family}/{self.language}/{self.name}/{self.quality}/samples/speaker_0.mp3"


# As vozes em português da lista oficial do Piper (VOICES.md).
PIPER_VOICES = (
    PiperVoice("faber", "pt_BR", "medium", "Faber", 63),
    PiperVoice("cadu", "pt_BR", "medium", "Cadu", 63),
    PiperVoice("jeff", "pt_BR", "medium", "Jeff", 63),
    PiperVoice("edresson", "pt_BR", "low", "Edresson", 63),
    PiperVoice("tugão", "pt_PT", "medium", "Tugão (Portugal)", 63),
)


@dataclass(frozen=True)
class Voice:
    key: str                 # "win:<id do sistema>" ou "piper:<voz>"
    name: str
    kind: str                # "windows" ou "piper"
    language: str            # "Português (Brasil)", "Inglês"…
    installed: bool
    detail: str = ""         # ex.: "63 MB para baixar"

    @property
    def portuguese(self) -> bool:
        return self.language.startswith("Português")


class TtsError(Exception):
    """Erro com mensagem pronta para o usuário."""


# ------------------------------------------------------------------ textos
_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_REPEAT = re.compile(r"(.)\1{3,}")


def clean_for_speech(text: str, limit: int) -> str:
    """Tira links, emojis e letras repetidas demais (kkkkkkkk) e corta no tamanho máximo."""
    text = _URL.sub(" link ", text)
    text = "".join(ch if unicodedata.category(ch)[0] not in ("S", "C") or ch in "\n\t" else " " for ch in text)
    text = _REPEAT.sub(lambda m: m.group(1) * 3, text)
    text = " ".join(text.split())
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return text


def speech_for(message: str, nickname: str, prefix: str, read_name: bool, limit: int) -> str | None:
    """O que falar para esta mensagem do chat, ou None se não é para ler."""
    text = message.strip()
    prefix = prefix.strip()
    if prefix:
        if not text.casefold().startswith(prefix.casefold()):
            return None
        text = text[len(prefix):].strip()
    text = clean_for_speech(text, limit)
    if not text:
        return None
    name = clean_for_speech(nickname, 40)
    return f"{name} disse: {text}" if read_name and name else text


# ------------------------------------------------------------ vozes do Windows
_LANGS = {"416": "Português (Brasil)", "816": "Português (Portugal)", "409": "Inglês (EUA)",
          "809": "Inglês (Reino Unido)", "c0a": "Espanhol", "40a": "Espanhol", "80a": "Espanhol (México)",
          "40c": "Francês", "407": "Alemão", "410": "Italiano", "411": "Japonês"}
ONECORE = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"


def _language(lcid: str) -> str:
    first = (lcid or "").split(";")[0].strip().lower().lstrip("0") or "?"
    return _LANGS.get(first, "Outro idioma")


def _com_init() -> None:
    import comtypes
    try:
        comtypes.CoInitialize()          # a janela (Qt) já iniciou o COM nesta thread: tudo bem
    except OSError:
        pass


def _sapi():
    import comtypes.client
    return comtypes.client.CreateObject("SAPI.SpVoice")


def _sapi_tokens(voice) -> list:
    """Vozes das duas listas do Windows (a clássica e a OneCore, que tem as vozes mais novas)."""
    import comtypes.client
    tokens, seen = [], set()
    groups = [voice.GetVoices()]
    try:
        category = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
        category.SetId(ONECORE, False)
        groups.append(category.EnumerateTokens())
    except Exception as ex:                       # Windows antigo: só a lista clássica
        logger.info("Vozes OneCore indisponíveis: %r", ex)
    for group in groups:
        for index in range(group.Count):
            token = group.Item(index)
            name = token.GetDescription()
            if name in seen:
                continue
            seen.add(name)
            tokens.append(token)
    return tokens


def windows_voices() -> list[Voice]:
    if not WINDOWS:
        return []
    try:
        _com_init()
        voice = _sapi()
        result = []
        for token in _sapi_tokens(voice):
            try:
                lcid = token.GetAttribute("Language")
            except Exception:
                lcid = ""
            result.append(Voice(f"win:{token.GetDescription()}", token.GetDescription(), "windows",
                                _language(lcid), True))
        return result
    except Exception as ex:
        logger.warning("Não foi possível listar as vozes do Windows: %r", ex)
        return []


def synth_windows(name: str, text: str, speed: float, target: Path) -> None:
    try:
        _synth_windows(name, text, speed, target)
    except TtsError:
        raise
    except Exception as ex:
        logger.warning("Voz do Windows %s falhou: %r", name, ex)
        raise TtsError(f"a voz {name} do Windows não conseguiu falar") from ex
    if not target.exists() or target.stat().st_size < 100:
        raise TtsError(f"a voz {name} do Windows não gerou o áudio")


def _synth_windows(name: str, text: str, speed: float, target: Path) -> None:
    import comtypes.client
    _com_init()
    voice = _sapi()
    token = next((t for t in _sapi_tokens(voice) if t.GetDescription() == name), None)
    if token is None:
        raise TtsError(f"a voz {name} não está mais instalada no Windows")
    voice.Voice = token
    voice.Rate = max(-10, min(10, round((speed - 1.0) * 10)))      # 0,5× = -5; 2× = +10
    stream = comtypes.client.CreateObject("SAPI.SpFileStream")
    stream.Open(str(target), 3, False)                              # SSFMCreateForWrite
    try:
        voice.AudioOutputStream = stream
        voice.Speak(text, 0)
    finally:
        stream.Close()


# ----------------------------------------------------------------- Piper
class PiperStore:
    """Leitor Piper e vozes baixadas, em <dados>/voz/."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.runtime = folder / "piper"
        self.voices = folder / "vozes"
        self._processes: dict[tuple[str, float], subprocess.Popen] = {}
        self._lock = threading.Lock()

    # ---- o que já está aqui
    def executable(self) -> Path:
        return self.runtime / ("piper.exe" if WINDOWS else "piper")

    def command(self) -> list[str]:
        return [_short(self.executable())]

    def runtime_ready(self) -> bool:
        return self.executable().exists()

    def model(self, voice: PiperVoice) -> Path:
        return self.voices / f"{voice.local_stem}.onnx"

    def installed(self, voice: PiperVoice) -> bool:
        model = self.model(voice)
        return model.exists() and Path(f"{model}.json").exists()

    def list(self) -> list[Voice]:
        result = []
        for voice in PIPER_VOICES:
            ready = self.installed(voice)
            language = "Português (Brasil)" if voice.language == "pt_BR" else "Português (Portugal)"
            result.append(Voice(voice.key, voice.label, "piper", language, ready,
                                "" if ready else f"{voice.size_mb} MB para baixar"))
        return result

    # ---- downloads
    def install_runtime(self, progress: Callable[[int], None]) -> None:
        data = _download(PIPER_ZIP_URL, progress)
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as ex:
            raise TtsError("o leitor de vozes baixado veio danificado; tente de novo") from ex
        temporary = self.folder / "piper.part"
        shutil.rmtree(temporary, ignore_errors=True)
        for member in archive.infolist():
            parts = Path(member.filename).parts
            if not parts or ".." in parts or Path(member.filename).is_absolute():
                continue
            relative = Path(*parts[1:]) if parts[0] == "piper" else Path(*parts)   # o zip tem a pasta piper/
            if not relative.parts:
                continue
            target = temporary / relative
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
        if not (temporary / "piper.exe").exists() and WINDOWS:
            shutil.rmtree(temporary, ignore_errors=True)
            raise TtsError("o pacote do leitor de vozes não tem o piper.exe")
        self.stop()
        shutil.rmtree(self.runtime, ignore_errors=True)
        temporary.rename(self.runtime)

    def install(self, voice: PiperVoice, progress: Callable[[int], None]) -> None:
        config = _download(voice.url(".onnx.json"), lambda pct: None)
        try:
            json.loads(config.decode("utf-8"))
        except ValueError as ex:
            raise TtsError(f"a configuração da voz {voice.label} veio danificada") from ex
        model = _download(voice.url(".onnx"), progress)
        if len(model) < 1_000_000:
            raise TtsError(f"a voz {voice.label} veio incompleta; tente de novo")
        self.voices.mkdir(parents=True, exist_ok=True)
        target = self.model(voice)
        for path, data in ((Path(f"{target}.json"), config), (target, model)):
            temporary = path.with_name(path.name + ".part")
            temporary.write_bytes(data)
            os.replace(temporary, path)

    def remove(self, voice: PiperVoice) -> None:
        self.stop()
        for path in (self.model(voice), Path(f"{self.model(voice)}.json")):
            path.unlink(missing_ok=True)

    # ---- falar
    def synth(self, voice: PiperVoice, text: str, speed: float, target: Path) -> None:
        if not self.runtime_ready():
            raise TtsError("o leitor de vozes neurais ainda não foi baixado")
        if not self.installed(voice):
            raise TtsError(f"a voz {voice.label} não está baixada")
        length = round(1.0 / max(0.5, min(2.0, speed)), 2)
        with self._lock:
            process = self._process(voice, length)
            line = json.dumps({"text": text, "output_file": _short(target)}, ensure_ascii=False)
            try:
                process.stdin.write((line + "\n").encode("utf-8"))
                process.stdin.flush()
                answer = process.stdout.readline()          # o Piper responde com o caminho do arquivo
            except OSError as ex:
                self._drop(voice, length)
                raise TtsError(f"o leitor de vozes parou ({ex})") from ex
            if not answer:
                self._drop(voice, length)
                raise TtsError("o leitor de vozes parou de responder")
        if not target.exists():
            raise TtsError("o leitor de vozes não gerou o áudio")

    def _process(self, voice: PiperVoice, length: float) -> subprocess.Popen:
        key = (voice.key, length)
        process = self._processes.get(key)
        if process is not None and process.poll() is None:
            return process
        for other in list(self._processes):            # uma voz por vez: libera memória
            self._drop_key(other)
        flags = subprocess.CREATE_NO_WINDOW if WINDOWS else 0
        process = subprocess.Popen(
            [*self.command(), "--model", _short(self.model(voice)), "--json-input", "--quiet",
             "--length_scale", str(length)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=str(self.runtime),
            creationflags=flags)
        self._processes[key] = process
        return process

    def _drop(self, voice: PiperVoice, length: float) -> None:
        self._drop_key((voice.key, length))

    def _drop_key(self, key) -> None:
        process = self._processes.pop(key, None)
        if process is None:
            return
        try:
            process.stdin.close()
            process.wait(timeout=2)
        except Exception:
            process.kill()

    def stop(self) -> None:
        with self._lock:
            for key in list(self._processes):
                self._drop_key(key)


def _short(path: Path) -> str:
    """Caminho curto do Windows (sem acentos): o piper.exe não abre "C:\\Users\\José\\…".

    O arquivo de saída ainda não existe, então encurta a pasta e junta o nome."""
    if not WINDOWS:
        return str(path)
    import ctypes
    folder, name = (path, "") if path.exists() else (path.parent, path.name)
    buffer = ctypes.create_unicode_buffer(1024)
    size = ctypes.windll.kernel32.GetShortPathNameW(str(folder), buffer, 1024)
    short = buffer.value if 0 < size < 1024 else str(folder)
    return str(Path(short) / name) if name else short


def piper_voice(key: str) -> PiperVoice | None:
    return next((voice for voice in PIPER_VOICES if voice.key == key), None)


def _download(url: str, progress: Callable[[int], None]) -> bytes:
    import httpx
    try:
        with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30.0, read=60.0),
                          headers={"User-Agent": "TikTokLiveMonitor"}) as client:
            with client.stream("GET", url) as response:
                if response.status_code == 404:
                    raise TtsError("o arquivo não foi encontrado no servidor das vozes")
                response.raise_for_status()
                total = int(response.headers.get("content-length") or 0)
                buffer, received, last = bytearray(), 0, -1
                for chunk in response.iter_bytes(256 * 1024):
                    buffer.extend(chunk)
                    received += len(chunk)
                    if total:
                        pct = min(100, received * 100 // total)
                        if pct != last:
                            progress(pct)
                            last = pct
                return bytes(buffer)
    except httpx.HTTPError as ex:
        raise TtsError(f"não foi possível baixar ({type(ex).__name__}); confira a internet") from ex


# ---------------------------------------------------------------- trabalhador
@dataclass
class Job:
    kind: str                       # "speak", "preview", "install", "remove"
    voice: str = ""
    text: str = ""
    speed: float = 1.0
    volume: float = 1.0
    tag: str = ""                   # quem pediu (para a interface)


class TtsWorker(QThread):
    """Uma fila: gera falas e faz downloads sem travar a janela."""
    ready = Signal(str, float, str)        # caminho do áudio, volume, tag ("chat" ou "preview")
    failed = Signal(str, str)              # mensagem, tag
    progress = Signal(str, int)            # chave da voz, porcentagem
    installed = Signal(str)                # chave da voz instalada (ou removida)

    MAX_PENDING_SPEECH = 6                 # chat muito rápido: as mensagens a mais não são lidas

    def __init__(self, folder: Path, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.audio = folder / "falas"
        self.piper = PiperStore(folder)
        self._jobs: queue.Queue[Job | None] = queue.Queue()
        self._pending_speech = 0
        self._count = 0
        self._windows_cache: list[Voice] | None = None

    # ---- pedidos (da janela)
    def speak(self, voice: str, text: str, speed: float, volume: float) -> bool:
        if self._pending_speech >= self.MAX_PENDING_SPEECH:
            return False
        self._pending_speech += 1
        self._put(Job("speak", voice, text, speed, volume, "chat"))
        return True

    def preview(self, voice: str, speed: float, volume: float, name: str) -> None:
        self._put(Job("preview", voice, SAMPLE_TEXT.format(name=name), speed, volume, "preview"))

    def preview_text(self, voice: str, text: str, speed: float, volume: float) -> None:
        self._put(Job("preview", voice, text, speed, volume, "preview"))

    def install(self, voice: str) -> None:
        self._put(Job("install", voice, tag=voice))

    def remove(self, voice: str) -> None:
        self._put(Job("remove", voice, tag=voice))

    def clear_speech(self) -> None:
        kept = []
        while True:
            try:
                job = self._jobs.get_nowait()
            except queue.Empty:
                break
            if job is not None and job.kind != "speak":
                kept.append(job)
        self._pending_speech = 0
        for job in kept:
            self._jobs.put(job)

    def voices(self) -> list[Voice]:
        if self._windows_cache is None:
            self._windows_cache = windows_voices()
        return self._windows_cache + self.piper.list()

    def shutdown(self) -> None:
        self._jobs.put(None)
        self.wait(5000)
        self.piper.stop()

    def _put(self, job: Job) -> None:
        self._jobs.put(job)
        if not self.isRunning():
            self.start()

    # ---- thread
    def run(self) -> None:
        if WINDOWS:
            try:
                _com_init()
            except Exception:
                pass
        while True:
            job = self._jobs.get()
            if job is None:
                return
            try:
                self._run(job)
            except TtsError as ex:
                self.failed.emit(str(ex), job.tag)
            except Exception as ex:
                logger.exception("Falha na leitura em voz alta")
                self.failed.emit(f"erro inesperado ({type(ex).__name__})", job.tag)
            finally:
                if job.kind == "speak":
                    self._pending_speech = max(0, self._pending_speech - 1)

    def _run(self, job: Job) -> None:
        if job.kind == "install":
            voice = piper_voice(job.voice)
            if voice is None:
                raise TtsError("voz desconhecida")
            if not self.piper.runtime_ready():
                self.piper.install_runtime(lambda pct: self.progress.emit(job.voice, pct // 4))
            self.piper.install(voice, lambda pct: self.progress.emit(job.voice, 25 + pct * 3 // 4))
            self.installed.emit(job.voice)
            return
        if job.kind == "remove":
            voice = piper_voice(job.voice)
            if voice is not None:
                self.piper.remove(voice)
            self.installed.emit(job.voice)
            return
        voice = piper_voice(job.voice)
        if job.kind == "preview" and voice is not None and not self.piper.installed(voice):
            # Ainda não baixada: toca a amostra oficial da voz.
            target = self._new_file(".mp3")
            target.write_bytes(_download(voice.sample_url(), lambda pct: None))
            self.ready.emit(str(target), job.volume, job.tag)
            return
        target = self._new_file(".wav")
        if voice is not None:
            self.piper.synth(voice, job.text, job.speed, target)
        elif job.voice.startswith("win:"):
            if not WINDOWS:
                raise TtsError("vozes do Windows só funcionam no Windows")
            synth_windows(job.voice[4:], job.text, job.speed, target)
        else:
            raise TtsError("escolha uma voz para a leitura")
        self.ready.emit(str(target), job.volume, job.tag)

    def _new_file(self, suffix: str) -> Path:
        self.audio.mkdir(parents=True, exist_ok=True)
        self._count += 1
        files = sorted(self.audio.glob("fala-*"), key=lambda p: p.stat().st_mtime)
        for old in files[:-KEEP_AUDIO_FILES]:
            try:
                old.unlink()
            except OSError:
                pass                                   # ainda tocando: fica para a próxima
        return self.audio / f"fala-{int(time.time() * 1000)}-{self._count}{suffix}"
