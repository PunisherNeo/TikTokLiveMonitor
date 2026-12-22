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
            return b"m" * 1_500_000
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
                          "piper:pt_BR-jeff-medium", "piper:pt_PT-tugão-medium"]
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
