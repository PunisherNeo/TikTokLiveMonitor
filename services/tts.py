"""Leitura em voz alta: vozes do Windows, do Google Tradutor, Piper e Kokoro (estas baixadas sob demanda).

Vozes do Windows: as que já vêm instaladas (Maria, Daniel…), pelas duas listas do
sistema (a clássica e a "OneCore" do Windows 10/11).

Vozes Piper (https://github.com/rhasspy/piper, licença MIT): o programa baixa o
leitor (piper.exe, ~22 MB) do GitHub e cada voz (~60 MB) do Hugging Face, só quando
o usuário pede. Além das oficiais, há vozes da comunidade no mesmo formato.

Vozes Kokoro (Kokoro-82M, licença Apache 2.0) pelo leitor sherpa-onnx (Apache 2.0):
as três vozes em português vêm juntas (~350 MB), do GitHub do sherpa-onnx.

Só entram na lista vozes em português do Brasil.

Tudo aqui é sem interface: a geração do áudio roda numa thread (TtsWorker) e
devolve um WAV pronto para o tocador de sons.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unicodedata
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from services.app_log import logger
from services.google_voice import GoogleVoice, GoogleVoiceError, change_speed

PIPER_ZIP_URL = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
PIPER_ZIP_SIZE = 22_477_236
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"
HF = "https://huggingface.co"
SAMPLE_TEXT = "Olá! Eu sou a voz {name}. É assim que eu vou ler as mensagens do chat da sua live."
KEEP_AUDIO_FILES = 40
WINDOWS = sys.platform == "win32"
BRAZIL = "Português (Brasil)"
NON_COMMERCIAL = "CC BY-NC-ND 4.0: só uso não comercial"


@dataclass(frozen=True)
class PiperVoice:
    name: str            # identificador: "faber", "helena", "dii"…
    language: str        # "pt_BR"
    quality: str         # "medium"
    label: str           # nome mostrado
    size_mb: int
    md5: str = ""        # conferência do download (vozes oficiais: md5 do voices.json)
    gender: str = "masculina"
    sha256: str = ""     # conferência do download (vozes da comunidade: sha256 do Hugging Face)
    base_url: str = ""   # vozes da comunidade: pasta no Hugging Face (com a versão fixada)
    model_file: str = "" # vozes da comunidade: nome do modelo lá, sem o ".onnx"
    sample_file: str = ""
    license: str = "MIT"
    source: str = "Piper (oficial)"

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
        if self.base_url:
            return f"{self.base_url}/{self.model_file}{suffix}"
        family = self.language.split("_")[0]
        return f"{VOICES_URL}/{family}/{self.language}/{self.name}/{self.quality}/{self.file_stem}{suffix}"

    def sample_url(self) -> str:
        if self.base_url:
            return f"{self.base_url}/{self.sample_file}"
        family = self.language.split("_")[0]
        return f"{VOICES_URL}/{family}/{self.language}/{self.name}/{self.quality}/samples/speaker_0.mp3"

    @property
    def commercial(self) -> bool:
        return "não comercial" not in self.license


def _community(name, language, label, gender, repo, revision, model_file, sha256, license="MIT", source=""):
    return PiperVoice(name, language, "medium", label, 64, gender=gender, sha256=sha256,
                      base_url=f"{HF}/{repo}/resolve/{revision}", model_file=model_file.removesuffix(".onnx"),
                      sample_file="sample.wav",
                      license=license, source=source or repo.split("/")[0])


_OVOS = "OpenVoiceOS"
PIPER_VOICES = (
    # Oficiais (lista VOICES.md do Piper, versão 1.0.0 das vozes)
    PiperVoice("faber", "pt_BR", "medium", "Faber", 63, "e0724a2f07965f6523d2a1e96b488a4c"),
    PiperVoice("cadu", "pt_BR", "medium", "Cadu", 63, "6f3a6e23694c9088e3696a15191af2cc"),
    PiperVoice("jeff", "pt_BR", "medium", "Jeff", 63, "dfb93e9da48638f9efa6b63fdb0b7030"),
    PiperVoice("edresson", "pt_BR", "low", "Edresson", 63, "53e365c040dd07890fe1855b64c7cc58"),
    # Comunidade, no formato do Piper
    _community("helena", "pt_BR", "Helena", "feminina", "brunodbarros/piper-tts-pt_BR-helena-medium",
               "6788f423a3b8af669f19b7155b5070df3d35c00e", "pt_BR-helena-medium.onnx",
               "4b0c1da4abe96fdecbf3c581d4f14d6411fdc0600838b824453680387b36a5e4", source="brunodbarros"),
    _community("dii", "pt_BR", "Dii", "feminina", "OpenVoiceOS/pipertts_pt-BR_dii",
               "f44c9fc612d6e27a847b57bb042c1ef67f07cd2e", "dii_pt-BR.onnx",
               "fb15a447ba7482b922e1d2fefea71c1031f760e72be24cce7794e26fe11d086b", NON_COMMERCIAL, _OVOS),
    _community("miro", "pt_BR", "Miro", "masculina", "OpenVoiceOS/pipertts_pt-BR_miro",
               "bb3c79a323d3538b528df60508343cfdf37f3def", "miro_pt-BR.onnx",
               "93855939fec66c91342f6461b398a0975969824cdefb28378df6bfd92652c5a1", NON_COMMERCIAL, _OVOS),
)


@dataclass(frozen=True)
class KokoroVoice:
    speaker: str         # "pf_dora"
    sid: int             # número da voz no voices.bin do sherpa-onnx (Kokoro v1.0)
    label: str
    gender: str

    @property
    def key(self) -> str:
        return f"kokoro-hq:{self.speaker}"        # "kokoro:" era o modelo compactado (até a 1.14)


KOKORO_VOICES = (KokoroVoice("pf_dora", 42, "Dora", "feminina"),
                 KokoroVoice("pm_alex", 43, "Alex", "masculina"),
                 KokoroVoice("pm_santa", 44, "Santa", "masculina"))
SHERPA_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/v1.12.23/"
              "sherpa-onnx-v1.12.23-win-x64-shared.tar.bz2")
SHERPA_SHA256 = "cff9ce91e5dde019d0dd37f7a2fa5b07ded7c920d9c7a78985ca3fa0ede69676"
SHERPA_MB = 21
KOKORO_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2"
KOKORO_SHA256 = "60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4"
KOKORO_MB = 350                       # modelo completo, com as três vozes


@dataclass(frozen=True)
class Voice:
    key: str                 # "win:<id do sistema>", "piper:<voz>", "kokoro-hq:<voz>" ou GOOGLE.key
    name: str
    kind: str                # "windows", "google", "piper" ou "kokoro"
    language: str            # "Português (Brasil)", "Inglês"…
    installed: bool
    detail: str = ""         # ex.: "63 MB para baixar"
    gender: str = ""
    license: str = ""
    source: str = ""
    has_sample: bool = False # dá para ouvir uma amostra antes de baixar

    @property
    def portuguese(self) -> bool:
        return self.language.startswith("Português")

    @property
    def commercial(self) -> bool:
        return "não comercial" not in self.license


GOOGLE = Voice("google:pt-BR", "Google Tradutor", "google", BRAZIL, True, "precisa de internet", "feminina",
               source="Google")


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


def may_be_read(config, follows: bool | None, super_fan: bool, fan_level: int) -> bool:
    """Se a pessoa está em algum dos grupos escolhidos para a leitura."""
    return (config.tts_everyone or (config.tts_followers and bool(follows)) or (config.tts_superfans and super_fan)
            or (config.tts_fans and fan_level >= config.tts_fan_level))


def audience_text(config) -> str:
    """Ex.: "seguidores, super fãs ou fã-clube nível 5+"."""
    groups = [text for on, text in ((config.tts_followers, "seguidores"), (config.tts_superfans, "super fãs"),
                                    (config.tts_fans, f"fã-clube nível {config.tts_fan_level}+")) if on]
    if config.tts_everyone:
        return "todo mundo"
    return " ou ".join([", ".join(groups[:-1]), groups[-1]] if len(groups) > 1 else groups)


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
            if _language(lcid) == BRAZIL:
                result.append(Voice(f"win:{token.GetDescription()}", token.GetDescription(), "windows", BRAZIL, True))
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
            result.append(Voice(voice.key, voice.label, "piper", BRAZIL, ready,
                                "" if ready else f"{voice.size_mb} MB para baixar", voice.gender, voice.license,
                                voice.source, has_sample=True))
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
        if (voice.md5 and hashlib.md5(model).hexdigest() != voice.md5) or \
                (voice.sha256 and hashlib.sha256(model).hexdigest() != voice.sha256):
            raise TtsError(f"a voz {voice.label} veio diferente da publicada (download corrompido); tente de novo")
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
            line = json.dumps({"text": text, "output_file": _from(self.runtime, target)},
                              ensure_ascii=False)
            try:
                process.stdin.write((line + "\n").encode("utf-8"))
                process.stdin.flush()
                answer = process.stdout.readline()          # o Piper responde com o caminho do arquivo
            except OSError as ex:
                self._drop(voice, length)
                raise TtsError(f"o leitor de vozes parou ({ex})") from ex
            if not answer:
                self._drop(voice, length)
                raise TtsError(f"o leitor de vozes parou de responder ({self._why(process)})")
        if not target.exists():
            raise TtsError("o leitor de vozes não gerou o áudio")

    def _why(self, process: subprocess.Popen) -> str:
        """Código de saída e a última mensagem do leitor, para o usuário poder mandar."""
        code = process.poll()
        text = "sem código" if code is None else f"código {code & 0xFFFFFFFF:#x}"
        try:
            lines = (self.folder / "piper.log").read_text("utf-8", "replace").strip().splitlines()
        except OSError:
            lines = []
        logger.warning("Piper parou (%s): %s", text, lines[-5:])
        errors = [line.split("] ")[-1] for line in lines if "[error]" in line or "what()" in line]
        return f"{text}: {errors[-1][:120]}" if errors else text

    def _process(self, voice: PiperVoice, length: float) -> subprocess.Popen:
        key = (voice.key, length)
        process = self._processes.get(key)
        if process is not None and process.poll() is None:
            return process
        for other in list(self._processes):            # uma voz por vez: libera memória
            self._drop_key(other)
        flags = subprocess.CREATE_NO_WINDOW if WINDOWS else 0
        _add_runtime_dlls(self.runtime)
        try:
            _fix_piper_config(Path(f"{self.model(voice)}.json"))
        except (OSError, ValueError) as ex:
            raise TtsError(f"a configuração da voz {voice.label} está danificada; remova e baixe de novo") from ex
        with open(self.folder / "piper.log", "wb") as log:
            process = subprocess.Popen(
                [*self.command(), "--model", _from(self.runtime, self.model(voice)), "--json-input",
                 "--espeak_data", "espeak-ng-data", "--length_scale", str(length)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, cwd=str(self.runtime),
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


class KokoroStore:
    """Leitor sherpa-onnx e o pacote Kokoro, em <dados>/voz/kokoro/."""

    def __init__(self, folder: Path):
        self.folder = folder / "kokoro"
        self.runtime = self.folder / "sherpa"
        self.model = self.folder / "modelo-completo"

    def executable(self) -> Path:
        return self.runtime / ("sherpa-onnx-offline-tts.exe" if WINDOWS else "sherpa-onnx-offline-tts")

    def command(self) -> list[str]:
        return [_short(self.executable())]

    def installed(self) -> bool:
        return self.executable().exists() and (self.model / "model.onnx").exists() and \
            (self.model / "voices.bin").exists() and (self.model / "espeak-ng-data").is_dir()

    def list(self) -> list[Voice]:
        ready = self.installed()
        size = KOKORO_MB + (0 if self.executable().exists() else SHERPA_MB)
        detail = "" if ready else f"{size} MB para baixar (3 vozes)"
        return [Voice(v.key, v.label, "kokoro", BRAZIL, ready, detail, v.gender, "Apache 2.0", "Kokoro-82M")
                for v in KOKORO_VOICES]

    def install(self, progress: Callable[[int], None]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.folder) as temporary:
            work = Path(temporary)
            ready, start = [], 0
            if not self.executable().exists():             # quem usava o modelo compactado já o tem
                start = 15
                runtime = _download_file(SHERPA_URL, work / "sherpa.tar.bz2", SHERPA_SHA256,
                                         lambda pct: progress(pct * 15 // 100))
                # Leitor: o .exe e as DLLs (de bin/ e lib/) juntos numa pasta só.
                new_runtime = work / "sherpa"
                wanted = self.executable().name
                _extract(runtime, new_runtime, keep=lambda rel: rel.name == wanted or rel.suffix.lower() == ".dll",
                         flatten=True)
                ready.append((self.runtime, new_runtime, wanted))
            model = _download_file(KOKORO_URL, work / "kokoro.tar.bz2", KOKORO_SHA256,
                                   lambda pct: progress(start + pct * (95 - start) // 100))
            # Vozes: o modelo, as vozes e os dados do espeak (o que é do chinês fica de fora).
            new_model = work / "modelo"
            _extract(model, new_model, keep=lambda rel: not (rel.parts[0] == "dict" or rel.name.endswith(".fst")
                                                             or rel.name == "lexicon-zh.txt"))
            ready.append((self.model, new_model, "model.onnx"))
            progress(98)
            if not all((source / needed).exists() for _target, source, needed in ready):
                raise TtsError("o pacote Kokoro veio incompleto; tente de novo")
            for target, source, _needed in ready:
                shutil.rmtree(target, ignore_errors=True)
                source.rename(target)
        progress(100)

    def remove(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)

    def synth(self, voice: KokoroVoice, text: str, speed: float, target: Path) -> None:
        if not self.installed():
            raise TtsError("as vozes Kokoro não estão baixadas")
        length = round(1.0 / max(0.5, min(2.0, speed)), 2)
        text = text.lstrip("-") or text                 # "-" no começo viraria uma opção do leitor
        m = self.model
        command = [*self.command(), f"--kokoro-model={_from(self.runtime, m / 'model.onnx')}",
                   f"--kokoro-voices={_from(self.runtime, m / 'voices.bin')}",
                   f"--kokoro-tokens={_from(self.runtime, m / 'tokens.txt')}",
                   f"--kokoro-data-dir={_from(self.runtime, m / 'espeak-ng-data')}", "--kokoro-lang=pt-br",
                   f"--kokoro-length-scale={length}", f"--num-threads={max(1, min(4, (os.cpu_count() or 2) - 1))}",
                   f"--sid={voice.sid}", f"--output-filename={_from(self.runtime, target)}", _utf8_argument(text)]
        _add_runtime_dlls(self.runtime)
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE, timeout=90, cwd=str(self.runtime),
                                    creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        except subprocess.TimeoutExpired as ex:
            raise TtsError("a voz Kokoro demorou demais para falar") from ex
        except OSError as ex:
            raise TtsError(f"não foi possível abrir o leitor Kokoro ({ex})") from ex
        if result.returncode != 0 or not target.exists():
            detail = result.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] if result.stderr else []
            logger.warning("Kokoro falhou (%s): %s", result.returncode, detail)
            code = f"código {result.returncode & 0xFFFFFFFF:#x}"
            raise TtsError(f"a voz Kokoro não conseguiu falar ({code}{': ' + detail[0][:120] if detail else ''})")


def _extract(archive: Path, target: Path, keep: Callable[[Path], bool], flatten: bool = False) -> None:
    """Extrai um .tar.bz2 sem a pasta de cima, com segurança (nada fora de `target`)."""
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:bz2") as tar:
        for member in tar:
            parts = Path(member.name).parts
            if len(parts) < 2 or ".." in parts or member.name.startswith(("/", "\\")):
                continue
            relative = Path(*parts[1:])
            if not member.isfile() or not keep(relative):
                continue
            destination = target / (relative.name if flatten else relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as source, open(destination, "wb") as out:
                shutil.copyfileobj(source, out)


def kokoro_voice(key: str) -> KokoroVoice | None:
    return next((voice for voice in KOKORO_VOICES if voice.key == key), None)


REMOVED_PIPER = ("pt_PT-tugao-medium", "pt_PT-dii-medium", "pt_PT-miro-medium")


def clean_removed_voices(folder: Path) -> None:
    """Apaga do disco as vozes baixadas que saíram do programa (Kokoro compactado e as de Portugal)."""
    shutil.rmtree(folder / "kokoro" / "modelo", ignore_errors=True)
    for stem in REMOVED_PIPER:
        for suffix in (".onnx", ".onnx.json"):
            try:
                (folder / "vozes" / (stem + suffix)).unlink(missing_ok=True)
            except OSError as ex:
                logger.info("Não foi possível apagar a voz %s: %r", stem, ex)


def _utf8_argument(text: str) -> str:
    """Texto com acento para um programa que lê os argumentos como UTF-8 (o leitor Kokoro).

    O Windows entrega os argumentos na página de código do sistema (1252 no Brasil): "Olá" chegaria
    com bytes que não são UTF-8 e o leitor fecha. Aqui o texto vai "disfarçado", de modo que, depois
    dessa conversão do Windows, os bytes que chegam lá são exatamente o UTF-8 do texto."""
    if not WINDOWS:
        return text
    import ctypes
    kernel32 = ctypes.windll.kernel32
    if kernel32.GetACP() == 65001:                    # Windows já em UTF-8
        return text
    raw = text.encode("utf-8")
    wide = ctypes.create_unicode_buffer(len(raw) + 1)
    size = kernel32.MultiByteToWideChar(0, 0, raw, len(raw), wide, len(raw))
    disguised = wide[:size]
    back = ctypes.create_string_buffer(len(raw) * 2 + 2)
    size = kernel32.WideCharToMultiByte(0, 0, disguised, size, back, len(back), None, None)
    if back.raw[:size] == raw:
        return disguised
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()    # sem acentos, mas fala


RUNTIME_DLLS = ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def _add_runtime_dlls(folder: Path) -> None:
    """Põe as bibliotecas do Visual C++ ao lado do leitor de vozes.

    Valem as do Windows, quando instaladas (são as mais novas); senão, as que vêm com o nosso programa.
    Ao lado do leitor elas têm prioridade sobre as da pasta temporária do nosso .exe."""
    if not WINDOWS:
        return
    import PySide6
    sources = (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32", Path(PySide6.__file__).parent)
    for name in RUNTIME_DLLS:
        source = next((s / name for s in sources if (s / name).exists()), None)
        target = folder / name
        try:
            if source is None or (target.exists() and target.stat().st_size == source.stat().st_size
                                  and int(target.stat().st_mtime) == int(source.stat().st_mtime)):
                continue
            shutil.copyfile(source, target)
            stat = source.stat()
            os.utime(target, (stat.st_atime, stat.st_mtime))
        except OSError as ex:                         # em uso por um leitor aberto: fica a que está
            logger.info("Não foi possível copiar %s: %r", name, ex)


def _fix_piper_config(path: Path) -> None:
    """Tira da configuração os símbolos de mais de uma letra ("aɪ"): o piper.exe fecha ao encontrá-los.
    Ele converte letra por letra, então nunca os usaria (a voz Helena vem assim)."""
    config = json.loads(path.read_text(encoding="utf-8"))
    symbols = config.get("phoneme_id_map") or {}
    kept = {key: ids for key, ids in symbols.items() if len(key) == 1}
    if len(kept) != len(symbols):
        config["phoneme_id_map"] = kept
        temporary = path.with_name(path.name + ".part")
        temporary.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)


def _from(folder: Path, path: Path) -> str:
    """Caminho relativo à pasta do leitor: não passa pelo nome do usuário, que pode ter acento."""
    try:
        return os.path.relpath(path, folder)
    except ValueError:                                # outro disco
        return _short(path)


def _short(path: Path) -> str:
    """Caminho com as pastas no formato curto do Windows (sem acentos): o piper.exe e o leitor
    Kokoro não abrem "C:\\Users\\José\\…". O nome do arquivo fica como está (os nossos não têm acento)."""
    if not WINDOWS:
        return str(path)
    import ctypes
    buffer = ctypes.create_unicode_buffer(1024)
    size = ctypes.windll.kernel32.GetShortPathNameW(str(path.parent), buffer, 1024)
    folder = buffer.value if 0 < size < 1024 else str(path.parent)
    return str(Path(folder) / path.name)


def piper_voice(key: str) -> PiperVoice | None:
    return next((voice for voice in PIPER_VOICES if voice.key == key), None)


def _download_file(url: str, target: Path, sha256: str, progress: Callable[[int], None]) -> Path:
    """Baixa direto para o disco (pacotes grandes) e confere o sha256."""
    import httpx
    digest = hashlib.sha256()
    try:
        with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30.0, read=60.0),
                          headers={"User-Agent": "TikTokLiveMonitor"}) as client:
            with client.stream("GET", url) as response:
                if response.status_code == 404:
                    raise TtsError("o arquivo não foi encontrado no servidor das vozes")
                response.raise_for_status()
                total = int(response.headers.get("content-length") or 0)
                received, last = 0, -1
                with open(target, "wb") as out:
                    for chunk in response.iter_bytes(512 * 1024):
                        out.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        if total:
                            pct = min(100, received * 100 // total)
                            if pct != last:
                                progress(pct)
                                last = pct
    except httpx.HTTPError as ex:
        raise TtsError(f"não foi possível baixar ({type(ex).__name__}); confira a internet") from ex
    if sha256 and digest.hexdigest() != sha256:
        raise TtsError("o download veio diferente do publicado (corrompido); tente de novo")
    return target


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
        self.kokoro = KokoroStore(folder)
        self.google = GoogleVoice()
        self._jobs: queue.Queue[Job | None] = queue.Queue()
        self._pending_speech = 0
        self._count = 0
        self._windows_cache: list[Voice] | None = None
        clean_removed_voices(folder)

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
        return self._windows_cache + [GOOGLE] + self.piper.list() + self.kokoro.list()

    def current_key(self, key: str) -> str:
        """A voz escolhida, trocada pela de alta qualidade ou "" se ela saiu do programa."""
        if key.startswith("kokoro:"):
            key = key.replace("kokoro:", "kokoro-hq:", 1)
            return key if self.kokoro.installed() else ""
        # Se as vozes do Windows não puderam ser listadas agora, a escolha fica como está.
        if key.startswith("win:") and not self.windows_listed():
            return key
        return key if any(voice.key == key for voice in self.voices()) else ""

    def windows_listed(self) -> bool:
        self.voices()
        return bool(self._windows_cache)

    def shutdown(self) -> None:
        self._jobs.put(None)
        self.wait(5000)
        self.piper.stop()
        self.google.close()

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
        kokoro = kokoro_voice(job.voice)
        if kokoro is not None and job.kind in ("install", "remove"):
            if job.kind == "install":
                if not self.kokoro.installed():
                    self.kokoro.install(lambda pct: self.progress.emit(job.voice, pct))
            else:
                self.kokoro.remove()
            for each in KOKORO_VOICES:                  # um pacote só para as três vozes
                self.installed.emit(each.key)
            return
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
        if job.kind == "preview" and kokoro is not None and not self.kokoro.installed():
            raise TtsError("as vozes Kokoro não têm amostra online: baixe o pacote para ouvir a prévia")
        if job.voice == GOOGLE.key:
            self.ready.emit(str(self._google(job)), job.volume, job.tag)
            return
        target = self._new_file(".wav")
        if voice is not None:
            self.piper.synth(voice, job.text, job.speed, target)
        elif kokoro is not None:
            self.kokoro.synth(kokoro, job.text, job.speed, target)
        elif job.voice.startswith("win:"):
            if not WINDOWS:
                raise TtsError("vozes do Windows só funcionam no Windows")
            synth_windows(job.voice[4:], job.text, job.speed, target)
        else:
            raise TtsError("escolha uma voz para a leitura")
        self.ready.emit(str(target), job.volume, job.tag)

    def _google(self, job: Job) -> Path:
        try:
            audio = self.google.mp3(job.text)
        except GoogleVoiceError as ex:
            raise TtsError(str(ex)) from ex
        target = self._new_file(".mp3")
        target.write_bytes(audio)
        if abs(job.speed - 1) < .05:
            return target
        changed = target.with_suffix(".wav")           # o Google só manda na velocidade normal
        try:
            return changed if change_speed(target, changed, job.speed) else target
        except Exception:
            logger.warning("Não deu para mudar a velocidade da voz do Google", exc_info=True)
            return target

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
