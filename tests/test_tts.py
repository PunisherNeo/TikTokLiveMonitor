"""Leitura do chat em voz alta: textos, vozes Piper (com um piper de mentira), página e integração."""
import io
import json
import os
import sys
import wave
import zipfile
from datetime import datetime

import fake_tiktok as fake
import pytest

from models.events import ChatMessage
from services import tts
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.goals import GoalBoard
from services.monitor import Monitor
from services.secret_store import SecretStore

FAKE_PIPER = """import io, json, sys, wave
args = sys.argv
assert "--json-input" in args and "--model" in args
model = args[args.index("--model") + 1]
with open(model + ".json", encoding="utf-8") as config:      # como o piper.exe: um símbolo, uma letra
    for key in json.load(config).get("phoneme_id_map", {}):
        if len(key) != 1:
            sys.exit(f'[piper] [error] "{key}" is not a single codepoint')
open(model, "rb").close()
for line in io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8"):     # o Piper lê UTF-8
    job = json.loads(line)
    with wave.open(job["output_file"], "wb") as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(22050)
        out.writeframes(b"\\0\\0" * 2205)
    with open(job["output_file"] + ".txt", "w", encoding="utf-8") as note:
        note.write(job["text"] + "|" + args[args.index("--length_scale") + 1])
    print(job["output_file"], flush=True)
"""

FAKE_MODEL = b"m" * 1_500_000


def fake_runtime_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("piper/piper.exe", "exe")              # como no pacote de verdade
        archive.writestr("piper/piper", "binário")
        archive.writestr("piper/fake_piper.py", FAKE_PIPER)
        archive.writestr("piper/espeak-ng-data/pt", "dados")
    return buffer.getvalue()


@pytest.fixture
def fake_downloads(monkeypatch):
    # As vozes de mentira passam na conferência (no programa vale o md5 oficial).
    import hashlib
    fake_md5 = hashlib.md5(FAKE_MODEL).hexdigest()
    monkeypatch.setattr(tts, "PIPER_VOICES", tuple(tts.replace(v, md5=fake_md5, sha256="") for v in tts.PIPER_VOICES))
    # O "piper" daqui é um script Python que se comporta como o piper.exe no modo --json-input.
    monkeypatch.setattr(tts.PiperStore, "command",
                        lambda self: [sys.executable, str(self.runtime / "fake_piper.py")])
    calls = []

    def download(url, progress):
        calls.append(url)
        progress(50)
        progress(100)
        if url == tts.PIPER_ZIP_URL:
            return fake_runtime_zip()
        if url.endswith(".onnx.json"):
            return json.dumps({"audio": {"sample_rate": 22050}}).encode()
        if url.endswith(".onnx"):
            return FAKE_MODEL
        if url.endswith(".mp3"):
            return b"ID3amostra"
        raise tts.TtsError("não encontrado")
    monkeypatch.setattr(tts, "_download", download)
    return calls


def install_fake(store: tts.PiperStore, voice: tts.PiperVoice):
    store.install_runtime(lambda pct: None)
    store.install(voice, lambda pct: None)


def test_speech_text():
    assert tts.speech_for("!oi gente", "Ana", "!", True, 150) == "Ana disse: oi gente"
    assert tts.speech_for("oi gente", "Ana", "!", True, 150) is None                 # sem o prefixo
    assert tts.speech_for("!", "Ana", "!", True, 150) is None                        # só o prefixo
    assert tts.speech_for("!LER bom dia", "Ana", "!ler", False, 150) == "bom dia"   # maiúsculas tanto faz
    assert tts.speech_for("bom dia", "Ana", "", False, 150) == "bom dia"            # sem prefixo: todas
    text = tts.speech_for("! kkkkkkkkkk 😂😂 olha https://site.com/x", "Bia 🌸", "!", True, 150)
    assert text == "Bia disse: kkk olha link"
    long = tts.speech_for("!" + "palavra " * 100, "Ana", "!", False, 50)
    assert len(long) <= 50 and not long.endswith(" ")


def test_piper_store(tmp_path, fake_downloads):
    store = tts.PiperStore(tmp_path / "voz")
    faber = tts.piper_voice("piper:pt_BR-faber-medium")
    assert not store.runtime_ready() and not store.installed(faber)
    assert [v.installed for v in store.list()] == [False] * len(tts.PIPER_VOICES)
    install_fake(store, faber)
    assert store.runtime_ready() and store.installed(faber)
    assert (store.runtime / "espeak-ng-data" / "pt").exists()                        # sem a pasta piper/ do zip
    assert fake_downloads[0] == tts.PIPER_ZIP_URL
    assert fake_downloads[1].endswith("/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx.json")
    target = tmp_path / "fala.wav"
    store.synth(faber, "Olá, tudo bem?", 1.25, target)
    assert target.exists() and (tmp_path / "fala.wav.txt").read_text("utf-8") == "Olá, tudo bem?|0.8"
    second = tmp_path / "fala2.wav"
    store.synth(faber, "de novo", 1.25, second)                                       # o mesmo processo
    assert second.exists() and len(store._processes) == 1
    tugao = tts.piper_voice("piper:pt_PT-tugão-medium")
    assert tugao.local_stem == "pt_PT-tugao-medium" and "tug%C3%A3o" not in tugao.url(".onnx")
    with pytest.raises(tts.TtsError, match="não está baixada"):
        store.synth(tugao, "oi", 1, tmp_path / "x.wav")
    store.remove(faber)
    assert not store.installed(faber) and not store._processes


def test_worker_speaks_previews_and_installs(app, tmp_path, fake_downloads, wait):
    worker = tts.TtsWorker(tmp_path / "voz")
    ready, failed, progress, installed = [], [], [], []
    worker.ready.connect(lambda path, volume, tag: ready.append((path, volume, tag)))
    worker.failed.connect(lambda message, tag: failed.append((message, tag)))
    worker.progress.connect(lambda key, pct: progress.append(pct))
    worker.installed.connect(installed.append)
    key = "piper:pt_BR-faber-medium"
    worker.preview(key, 1.0, 0.7, "Faber")                       # ainda não baixada: a amostra oficial
    assert wait(lambda: ready)
    assert ready[0][0].endswith(".mp3") and ready[0][1:] == (0.7, "preview")
    assert fake_downloads[-1].endswith("/faber/medium/samples/speaker_0.mp3")
    worker.install(key)
    assert wait(lambda: installed == [key])
    assert progress[-1] == 100 and progress == sorted(progress)  # leitor (até 25%) e depois a voz
    assert worker.speak(key, "Ana disse: oi", 1.0, 0.5)
    assert wait(lambda: len(ready) == 2)
    assert ready[1][0].endswith(".wav") and ready[1][2] == "chat"
    worker.speak("win:Microsoft Maria", "oi", 1, 1)               # vozes do Windows: só no Windows
    worker.speak("", "oi", 1, 1)
    assert wait(lambda: len(failed) == 2)
    assert "Windows" in failed[0][0] and "escolha uma voz" in failed[1][0]
    assert {v.key: v.installed for v in worker.voices()}[key] is True
    worker.shutdown()


def test_speech_queue_limit(app, tmp_path):
    worker = tts.TtsWorker(tmp_path / "voz")
    worker.start = lambda: None                                  # não processa: só enche a fila
    results = [worker.speak("x", "oi", 1, 1) for _ in range(worker.MAX_PENDING_SPEECH + 3)]
    assert results.count(True) == worker.MAX_PENDING_SPEECH
    worker.clear_speech()
    assert worker.speak("x", "oi", 1, 1)


def test_tts_settings_saved(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    c = store.config
    assert (c.tts_enabled, c.tts_prefix, c.tts_speed, c.tts_volume) == (False, "!", 100, 80)
    c.tts_enabled, c.tts_prefix, c.tts_speed, c.tts_voice = True, "#ler", 150, "piper:pt_BR-jeff-medium"
    store.save()
    again = ConfigStore(tmp_path / "config.json").config
    assert (again.tts_enabled, again.tts_prefix, again.tts_speed, again.tts_voice) == \
        (True, "#ler", 150, "piper:pt_BR-jeff-medium")
    raw = json.loads((tmp_path / "config.json").read_text("utf-8"))
    raw["tts_speed"] = 900                                      # fora do intervalo: volta ao padrão
    (tmp_path / "config.json").write_text(json.dumps(raw), "utf-8")
    assert ConfigStore(tmp_path / "config.json").config.tts_speed == 100


@pytest.fixture
def window(app, tmp_path, server, fake_downloads, monkeypatch):
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.config.ask_history = False
    w.config.show_summary = False
    w.played = []
    monkeypatch.setattr(w.sound_player, "play",
                        lambda path, volume, now=False, times=1: w.played.append((path.suffix, round(volume, 2), now)))
    w.resize(1300, 800)
    w.show()
    yield w
    w.close()


def test_page_choose_preview_download_and_read_chat(window, server, wait):
    window.interactions_button.click()
    window.interactions_page.tts_button.click()
    page = window.tts_page
    assert window.pages.currentWidget() is page and window.interactions_button.property("current")
    keys = [page.voice_list.item(r).data(0x0100) for r in range(page.voice_list.count())]
    piper_keys = [key for key in keys if key.startswith("piper:")]          # no Windows há também as dele
    assert piper_keys == ["piper:pt_BR-cadu-medium", "piper:pt_BR-edresson-low", "piper:pt_BR-faber-medium",
                          "piper:pt_BR-helena-medium", "piper:pt_BR-jeff-medium",
                          "piper:pt_BR-dii-medium", "piper:pt_BR-miro-medium",     # uso não comercial: por último
                          "piper:pt_PT-tugão-medium", "piper:pt_PT-dii-medium", "piper:pt_PT-miro-medium"]
    assert [k for k in keys if k.startswith("kokoro:")] == ["kokoro:pm_alex", "kokoro:pf_dora", "kokoro:pm_santa"]
    assert keys.index("kokoro:pm_alex") < keys.index("piper:pt_BR-dii-medium")
    assert keys[0] == "piper:pt_BR-cadu-medium" and "63 MB para baixar" in page.voice_list.item(0).text()
    assert keys.index("piper:pt_PT-tugão-medium") > keys.index("piper:pt_BR-jeff-medium")
    assert "Escolha uma voz" in page.status.text() or "desligada" in page.status.text()

    page.select("piper:pt_BR-faber-medium")
    assert page.download.isVisible() and not page.remove.isVisible()
    assert page.use.text() == "Baixar e usar esta voz"
    page.preview.click()                                          # amostra antes de baixar
    assert wait(lambda: window.played == [(".mp3", 0.8, True)])
    page.use.click()                                              # baixa e já passa a usar
    assert wait(lambda: window.config.tts_voice == "piper:pt_BR-faber-medium")
    assert "✓" in page.voice_list.currentItem().text() and page.remove.isVisible()
    page.test_text.setText("testando um dois três")
    page.test_button.click()
    assert wait(lambda: len(window.played) == 2 and window.played[1][0] == ".wav" and window.played[1][2])

    page.enabled.setChecked(True)
    page.speed.setValue(150)
    page.volume.setValue(60)
    assert "Lendo o chat com a voz Faber" in page.status.text() and page.speed_label.text() == "1,5×"
    window.blacklist.add("chato", "Chato", "spam", "live_exemplo")
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    server.send(fake.comment("ana", "Ana", "!boa noite pessoal"), fake.comment("bia", "Bia", "sem prefixo"),
                fake.comment("chato", "Chato", "!me lê"))
    server.send(fake.comment("rival", "Rival", "!lá da outra live"), room=fake.ROOM2)
    assert wait(lambda: window.monitor.stats.messages == 3)
    assert wait(lambda: len(window.played) == 3)
    assert window.played[2] == (".wav", 0.6, False)               # na fila, com o volume da leitura
    spoken = sorted(window.tts.audio.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    assert spoken[-1].read_text("utf-8") == "Ana disse: boa noite pessoal|0.67"
    wait(lambda: False, timeout=0.5)
    assert len(window.played) == 3                                # nem sem prefixo, nem da lista de alerta

    page.enabled.setChecked(False)
    server.send(fake.comment("ana", "Ana", "!desligado"))
    assert wait(lambda: window.monitor.stats.messages == 4)
    wait(lambda: False, timeout=0.5)
    assert len(window.played) == 3
    page.sounds.click()
    assert window.pages.currentWidget() is window.interactions_page
    window.interactions_page.tts_button.click()
    page.back.click()
    assert window.pages.currentWidget() is window.body and not window.interactions_button.isChecked()


def test_reading_respects_no_sounds_choice(window, server, wait, tmp_path):
    install_fake(window.tts.piper, tts.piper_voice("piper:pt_BR-jeff-medium"))
    window.config.tts_enabled = True
    window.config.tts_voice = "piper:pt_BR-jeff-medium"
    window.config.tts_prefix = ""
    window._recording.sounds = False                             # "não tocar sons" nesta live
    window._my_chat(ChatMessage(datetime.now().astimezone(), "s", "l", "Ana", "ana", "oi"))
    wait(lambda: False, timeout=0.4)
    assert window.played == []
    window._recording.sounds = True
    window._my_chat(ChatMessage(datetime.now().astimezone(), "s", "l", "Ana", "ana", "oi"))
    assert wait(lambda: window.played)


def test_corrupted_voice_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "_download", lambda url, progress: b"{}" if url.endswith(".json") else b"x" * 2_000_000)
    store = tts.PiperStore(tmp_path / "voz")
    with pytest.raises(tts.TtsError, match="corrompido"):
        store.install(tts.PIPER_VOICES[0], lambda pct: None)
    assert not store.installed(tts.PIPER_VOICES[0])


FAKE_SHERPA = """import sys, wave
opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--"))
text = [a for a in sys.argv[1:] if not a.startswith("--")][-1]
if sys.platform == "win32":          # o leitor de verdade recebe os bytes ANSI e os lê como UTF-8
    import ctypes
    ctypes.windll.kernel32.GetCommandLineA.restype = ctypes.c_char_p
    raw = text.encode("mbcs", "replace")
    assert raw in ctypes.windll.kernel32.GetCommandLineA()
    text = raw.decode("utf-8")
assert opts["kokoro-lang"] == "pt-br" and opts["kokoro-model"].endswith(("model.int8.onnx", "model.onnx"))
for name in ("kokoro-model", "kokoro-voices", "kokoro-tokens"):
    open(opts[name], "rb").close()
with wave.open(opts["output-filename"], "wb") as out:
    out.setnchannels(1); out.setsampwidth(2); out.setframerate(24000); out.writeframes(b"\\0\\0" * 2400)
with open(opts["output-filename"] + ".txt", "w", encoding="utf-8") as note:
    note.write(f"{text}|{opts['sid']}|{opts['kokoro-length-scale']}")
"""


def _tar(entries: dict) -> bytes:
    import tarfile
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tar:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@pytest.fixture
def fake_kokoro(monkeypatch):
    calls = []

    def download_file(url, target, sha256, progress):
        calls.append((url, sha256))
        progress(100)
        if url == tts.SHERPA_URL:
            top = "sherpa-onnx-v1.12.23-win-x64-shared/"
            data = {top + "bin/sherpa-onnx-offline-tts.exe": b"exe", top + "bin/sherpa-onnx-offline-tts": b"bin",
                    top + "bin/sherpa-onnx-offline-zeroshot-tts.exe": b"x", top + "bin/onnxruntime.dll": b"dll",
                    top + "lib/sherpa-onnx-c-api.dll": b"dll", top + "lib/fake_sherpa.py": FAKE_SHERPA.encode(),
                    top + "include/x.h": b"h"}
        else:
            full = url == tts.KOKORO_PACKS[1].url
            top = "kokoro-multi-lang-v1_0/" if full else "kokoro-int8-multi-lang-v1_0/"
            data = {top + ("model.onnx" if full else "model.int8.onnx"): b"m", top + "voices.bin": b"v", top + "tokens.txt": b"t",
                    top + "espeak-ng-data/pt_dict": b"pt", top + "dict/jieba.utf8": b"zh",
                    top + "lexicon-zh.txt": b"zh", top + "date-zh.fst": b"zh", top + "LICENSE": b"Apache"}
        target.write_bytes(_tar(data))
        return target
    monkeypatch.setattr(tts, "_download_file", download_file)
    # .py não é extraído (só .exe e .dll): o teste põe o leitor de mentira depois
    monkeypatch.setattr(tts.KokoroStore, "command",
                        lambda self: [sys.executable, str(self.folder / "fake_sherpa.py")])
    return calls


def test_kokoro_store(tmp_path, fake_kokoro):
    store = tts.KokoroStore(tmp_path / "voz")
    assert not store.installed() and [v.installed for v in store.list()] == [False] * 3
    assert "153 MB" in store.list()[0].detail and "3 vozes" in store.list()[0].detail and store.list()[0].license == "Apache 2.0"
    store.install(lambda pct: None)
    assert [url for url, _ in fake_kokoro] == [tts.SHERPA_URL, tts.KOKORO_URL]
    assert all(sha for _, sha in fake_kokoro)                                  # sempre conferidos
    assert store.installed()
    names = sorted(p.name for p in store.runtime.iterdir())
    assert names == sorted(["onnxruntime.dll", "sherpa-onnx-c-api.dll", store.executable().name])  # só o leitor
    assert (store.model / "espeak-ng-data" / "pt_dict").exists() and not (store.model / "dict").exists()
    assert not (store.model / "lexicon-zh.txt").exists() and not (store.model / "date-zh.fst").exists()
    (store.folder / "fake_sherpa.py").write_text(FAKE_SHERPA, "utf-8")
    target = tmp_path / "dora.wav"
    store.synth(tts.kokoro_voice("kokoro:pf_dora"), "--Olá, tudo bem? Às vezes não é ÁÍÇ", 0.8, target)
    assert target.exists() and (tmp_path / "dora.wav.txt").read_text("utf-8") == "Olá, tudo bem? Às vezes não é ÁÍÇ|42|1.25"
    store.synth(tts.kokoro_voice("kokoro:pm_santa"), "oi", 1.0, tmp_path / "santa.wav")
    assert (tmp_path / "santa.wav.txt").read_text("utf-8").split("|")[1] == "44"
    store.remove()
    assert not store.installed()


def test_community_voices_checked_and_listed(tmp_path, monkeypatch):
    helena = tts.piper_voice("piper:pt_BR-helena-medium")
    assert helena.url(".onnx") == ("https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium/resolve/"
                                   "6788f423a3b8af669f19b7155b5070df3d35c00e/pt_BR-helena-medium.onnx")
    assert helena.url(".onnx.json").endswith("/pt_BR-helena-medium.onnx.json")
    assert helena.sample_url().endswith("/sample.wav") and helena.commercial and helena.gender == "feminina"
    dii = tts.piper_voice("piper:pt_PT-dii-medium")
    assert not dii.commercial and "/OpenVoiceOS/pipertts_pt-PT_dii/" in dii.url(".onnx")
    monkeypatch.setattr(tts, "_download", lambda url, progress: b"{}" if url.endswith(".json") else b"y" * 2_000_000)
    with pytest.raises(tts.TtsError, match="corrompido"):                     # sha256 do Hugging Face
        tts.PiperStore(tmp_path / "voz").install(helena, lambda pct: None)
    voices = {v.key: v for v in tts.PiperStore(tmp_path / "voz").list()}
    assert voices["piper:pt_BR-miro-medium"].license.startswith("CC BY-NC-ND")
    assert voices["piper:pt_BR-faber-medium"].source == "Piper (oficial)"


def test_page_kokoro_and_non_commercial(window, fake_kokoro, wait, monkeypatch):
    window.interactions_button.click()
    window.interactions_page.tts_button.click()
    page = window.tts_page
    page.select("kokoro:pf_dora")
    assert not page.preview.isEnabled() and "amostra" in page.preview.toolTip()  # sem amostra antes de baixar
    assert "Apache 2.0" in page.voice_info.text() and "feminina" in page.voice_list.currentItem().text()
    page.use.click()                                            # baixa o pacote e passa a usar a Dora
    assert wait(lambda: window.config.tts_voice == "kokoro:pf_dora")
    (window.tts.kokoro.folder / "fake_sherpa.py").write_text(FAKE_SHERPA, "utf-8")
    items = {page.voice_list.item(r).data(0x0100): page.voice_list.item(r).text()
             for r in range(page.voice_list.count())}
    assert all("para baixar" not in items[k] for k in ("kokoro:pf_dora", "kokoro:pm_alex", "kokoro:pm_santa"))
    assert page.preview.isEnabled()
    page.preview.click()
    assert wait(lambda: window.played and window.played[-1][0] == ".wav")

    asked = []
    monkeypatch.setattr(page, "confirm_non_commercial", lambda voice: asked.append(voice.name) or False)
    page.select("piper:pt_BR-dii-medium")
    assert "uso não comercial" in page.voice_list.currentItem().text()
    assert "não permite uso comercial" in page.voice_info.text()
    page.download.click()
    assert asked == ["Dii"] and "piper:pt_BR-dii-medium" not in page._busy   # cancelou: não baixa
    page.select("piper:pt_BR-helena-medium")
    page.download.click()
    assert asked == ["Dii"]                                      # Helena é MIT: não pergunta


def test_piper_config_with_double_symbols(tmp_path, fake_downloads):
    """A voz Helena vem com "aɪ", "oʊ"… na configuração, e o piper.exe fecha com isso."""
    store = tts.PiperStore(tmp_path / "José" / "voz")
    helena = tts.piper_voice("piper:pt_BR-helena-medium")
    install_fake(store, helena)
    config = store.voices / "pt_BR-helena-medium.onnx.json"
    config.write_text(json.dumps({"phoneme_id_map": {"a": [1], "\u0303": [2], "aɪ": [161], "oʊ": [165]}}), "utf-8")
    target = store.folder / "fala.wav"
    store.synth(helena, "Olá", 1.0, target)                      # voz já baixada: conserta sozinha
    assert target.exists()
    assert list(json.loads(config.read_text("utf-8"))["phoneme_id_map"]) == ["a", "\u0303"]
    store.stop()
    (store.runtime / "fake_piper.py").write_text("import sys; print('[x] [error] deu ruim', file=sys.stderr); sys.exit(3)")
    with pytest.raises(tts.TtsError, match="código 0x3: deu ruim"):
        store.synth(helena, "oi", 1.0, store.folder / "b.wav")


def test_kokoro_high_quality_pack(tmp_path, fake_kokoro):
    small = tts.KokoroStore(tmp_path / "voz")
    full = tts.KokoroStore(tmp_path / "voz", tts.KOKORO_PACKS[1])
    assert "371 MB" in full.list()[0].detail and full.list()[0].name == "Dora (alta qualidade)"
    small.install(lambda pct: None)
    assert "350 MB" in full.list()[0].detail and not full.installed()       # o leitor já veio com o outro
    seen = []
    full.install(seen.append)
    assert [url for url, _ in fake_kokoro].count(tts.SHERPA_URL) == 1       # não baixa o leitor de novo
    assert full.installed() and small.installed() and seen[-1] == 100 and seen == sorted(seen)
    (full.folder / "fake_sherpa.py").write_text(FAKE_SHERPA, "utf-8")
    full.synth(tts.kokoro_voice("kokoro-hq:pf_dora"), "Olá", 1.0, tmp_path / "hq.wav")
    assert (tmp_path / "hq.wav").exists()
    small.remove()                                                           # tirar um não estraga o outro
    assert full.installed() and not small.installed()
    full.remove()
    assert not full.folder.exists()
    assert tts.kokoro_voice("piper:pt_BR-faber-medium") is None


def test_worker_uses_chosen_kokoro_pack(app, tmp_path, fake_kokoro, wait):
    worker = tts.TtsWorker(tmp_path / "voz")
    installed, ready = [], []
    worker.installed.connect(installed.append)
    worker.ready.connect(lambda path, volume, tag: ready.append(path))
    worker.install("kokoro-hq:pm_alex")
    assert wait(lambda: len(installed) == 3)
    assert installed == ["kokoro-hq:pf_dora", "kokoro-hq:pm_alex", "kokoro-hq:pm_santa"]
    assert worker.kokoro_hq.installed() and not worker.kokoro.installed()
    (worker.kokoro.folder / "fake_sherpa.py").write_text(FAKE_SHERPA, "utf-8")
    worker.speak("kokoro-hq:pm_alex", "oi", 1.0, 1.0)
    assert wait(lambda: ready)
    worker.shutdown()
