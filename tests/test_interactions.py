"""Interações: aviso no começo do presente, catálogo, áudios, fila de sons e tocar na live."""
import json
import math
import struct
import time
import wave
from datetime import datetime

import fake_tiktok as fake
import pytest
from PySide6.QtCore import Qt
from models.events import GiftReceived
from services.blacklist import Blacklist
from services.config_store import ConfigStore
from services.event_processor import EventProcessor
from services.goals import GoalBoard
from services.interactions import InteractionStore, parse_gift_list
from services.monitor import Monitor
from services.secret_store import SecretStore
from services.sound_player import QUEUE_LIMIT, REPEAT_LIMIT, SoundPlayer


def beep(path, seconds=0.3):
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(22050)
        file.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 8))) for i in range(int(22050 * seconds))))
    return path


def test_gift_sent_once_at_start():
    sent, done = [], []
    p = EventProcessor("s", "l", lambda m: None, done.append, on_gift_sent=sent.append)
    p.handle_gift(fake.gift("ana", "Ana", 99, "Perfume", gift_type=2))                 # comum: na hora
    for n in range(1, 6):
        p.handle_gift(fake.gift("bia", "Bia", count=n, end=0, group=7))               # sequência
    assert [g.username for g in sent] == ["ana", "bia"] and len(done) == 1
    p.handle_gift(fake.gift("bia", "Bia", count=5, end=1, group=7))
    p.handle_gift(fake.gift("bia", "Bia", count=5, end=1, group=7))                   # final repetido
    p.handle_gift(fake.gift("caio", "Caio", count=1, end=1, group=8))                 # sequência de 1 toque
    assert [g.username for g in sent] == ["ana", "bia", "caio"] and len(done) == 3


def test_catalog_learn_and_merge(tmp_path):
    store = InteractionStore(tmp_path)
    gift = GiftReceived(datetime.now().astimezone(), "s", "l", "Ana", "ana", 5655, "Rose", 1, 1, image_url="https://x/r")
    assert store.learn(gift) and not store.learn(gift)
    items = parse_gift_list({"data": {"gifts": [{"id": 5655, "name": "Rose", "diamond_count": 1},
                                                 {"id": "7", "name": "GG", "diamondCount": "1",
                                                  "image": {"urlList": ["http://x", "https://y/gg.png"]}},
                                                 {"id": 0}, "lixo"]}})
    assert items[1] == {"gift_id": 7, "name": "GG", "coins": 1, "image_url": "https://y/gg.png"}
    assert store.merge_catalog(items) == (1, 0)
    assert parse_gift_list(None) == [] and parse_gift_list({"gifts": "x"}) == []
    store.save_catalog()
    again = InteractionStore(tmp_path)
    assert sorted(again.catalog) == [-3, -2, -1, 7, 5655] and again.catalog[5655].seen_at


def test_portuguese_names_replace_english_ones(tmp_path):
    """O arquivo de antes tinha os nomes em inglês; a lista nova troca, e a live não traz o inglês de volta."""
    folder = tmp_path / "interacoes"
    folder.mkdir()
    (folder / "presentes_catalogo.json").write_text(json.dumps(
        [{"gift_id": 5655, "name": "Rose", "coins": 1, "image_url": None, "seen_at": "2026-12-01T10:00:00-03:00"},
         {"gift_id": 12, "name": "Old Gift", "coins": 5, "image_url": None, "seen_at": ""}]), "utf-8")
    store = InteractionStore(folder)
    assert store.official_name(5655) == "" and store.official_name(None) == ""       # ainda não se sabe
    items = [{"gift_id": 5655, "name": "Rosa", "coins": 1, "image_url": None},
             {"gift_id": 12843, "name": "Torta de abóbora", "coins": 5, "image_url": None},
             {"gift_id": 77, "name": "", "coins": 5, "image_url": None}]
    assert store.merge_catalog(items) == (2, 1) and store.merge_catalog(items) == (0, 0)
    now = datetime.now().astimezone()
    store.learn(GiftReceived(now, "s", "l", "Ana", "ana", 5655, "Rose", 1, 1))
    store.learn(GiftReceived(now, "s", "l", "Ana", "ana", 77, "Cat", 1, 5))
    store.save_catalog()
    again = InteractionStore(folder)
    assert [again.official_name(i) for i in (5655, 12843, 12, 77)] == ["Rosa", "Torta de abóbora", "", ""]
    assert (again.catalog[12].name, again.catalog[77].name) == ("Old Gift", "Cat")


def test_live_shows_portuguese_names(window, server, wait):
    server.gift_list = [{"id": 5655, "name": "Rosa", "diamond_count": 1}]
    window.interactions.learn(GiftReceived(datetime.now().astimezone(), "s", "l", "A", "a", 5655, "Rose", 1, 1))
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.interactions.official_name(5655) == "Rosa")
    assert server.gift_list_languages == [("pt-BR", "pt-BR")]
    server.send(fake.gift("ana", "Ana", count=1, end=1, group=3))                    # a live manda "Rose"
    assert wait(lambda: (window.refresh(), "Rosa" in window.gift_panel.view.toPlainText())[1])
    assert "Rose" not in window.gift_panel.view.toPlainText()
    assert wait(lambda: "1 com o nome atualizado para o português" in window.log_view.toPlainText())
    window.interactions_button.click()
    window.interactions_page.search.setText("rosa")
    window.interactions_page.reload()
    assert window.interactions_page.list.count() == 1


def test_audio_import_and_rules(tmp_path):
    store = InteractionStore(tmp_path / "interacoes")
    mine = beep(tmp_path / "meu som!.wav")
    first, second = store.import_audio(mine), store.import_audio(mine)
    assert first == "biblioteca/Meus áudios/meu_som_.wav" and second == "biblioteca/Meus áudios/meu_som__2.wav"
    assert (store.folder / first).read_bytes() == mine.read_bytes()
    library_sound = beep(store.library_folder / "aplausos.wav")
    assert store.library()[0] == library_sound and len(store.library()) == 3      # enviados também aparecem
    assert store.import_audio(library_sound) == "biblioteca/aplausos.wav"        # da biblioteca: não copia
    (tmp_path / "texto.txt").write_text("x")
    with pytest.raises(ValueError):
        store.import_audio(tmp_path / "texto.txt")
    store.set_sound(5655, first, 70)
    store.settings.volume = 55
    store.save()
    again = InteractionStore(store.folder)
    assert again.rule(5655).file == first and again.rule(5655).volume == 70 and again.settings.volume == 55
    again.remove_sound(5655)
    assert again.rule(5655) is None


def test_player_queue_and_stop(app, tmp_path, wait):
    player = SoundPlayer()
    assert player.available, player.problem
    sound = beep(tmp_path / "a.wav", 0.25)
    assert player.play(sound, 0.5)
    for _ in range(QUEUE_LIMIT + 3):
        player.play(sound, 0.5)
    assert player.queued() == QUEUE_LIMIT                    # o excesso não toca
    assert wait(lambda: player.queued() < QUEUE_LIMIT, 3)  # a fila anda sozinha
    player.stop_all()
    assert player.queued() == 0
    problems = []
    player.failed.connect(problems.append)
    assert not player.play(tmp_path / "nao-existe.wav", 1, now=True) and problems
    player.overlap = True
    assert player.play(sound, 0.5) and player.play(sound, 0.5) and player.queued() == 0
    player.shutdown()


def test_player_repeats_in_line(app, tmp_path):
    player = SoundPlayer()
    assert player.available, player.problem
    sound = beep(tmp_path / "a.wav", 0.25)
    assert player.play(sound, 0.5, times=5)
    assert player.queued() == 4                              # a primeira toca, as outras esperam
    player.stop_all()
    player.overlap = True                                     # mesmo "ao mesmo tempo", repetições fazem fila
    assert player.play(sound, 0.5, times=3) and player.queued() == 2
    player.stop_all()
    player.play(sound, 0.5, times=500)
    assert player.queued() == REPEAT_LIMIT - 1               # limite por envio
    player.shutdown()


@pytest.fixture
def window(app, tmp_path, server, monkeypatch):
    from ui.main_window import MainWindow
    history = tmp_path / "historico_live"
    w = MainWindow(Monitor(history), ConfigStore(tmp_path / "config.json"), SecretStore(tmp_path / "k"), history,
                   Blacklist(tmp_path / "blacklist.json"), GoalBoard(tmp_path / "metas.json"))
    w.config.ask_history = False
    w.config.show_summary = False
    w.played = []
    monkeypatch.setattr(w.sound_player, "play", lambda path, volume, now=False, times=1: w.played.append((path.name, volume)) or setattr(w, "times", getattr(w, "times", []) + [times]))
    w.resize(1400, 850)
    w.show()
    yield w
    w.close()


def test_sounds_in_live(window, server, wait, tmp_path):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    assert wait(lambda: 5658 in window.interactions.catalog), window.log_view.toPlainText()  # catálogo da sala
    window.interactions_button.click()
    page = window.interactions_page
    assert window.pages.currentWidget() is page and page.list.count() == 5     # 2 presentes + 3 eventos
    assert page.list.item(0).data(Qt.UserRole) < 0 and page.list.item(1).data(Qt.UserRole) < 0
    page.select(5655)
    assert page.gift_name.text() == "Rose" and not page.listen.isEnabled()
    assert page.use_audio(5655, beep(tmp_path / "rosa.wav"))
    assert "♪" in page.list.item(3).text() and page.sound_label.text() == "Som: rosa.wav"
    page.rule_volume.setValue(50)
    page.volume.setValue(80)

    for n in range(1, 4):
        server.send(fake.gift("ana", "Ana", count=n, end=0, group=3))
    server.send(fake.gift("ana", "Ana", count=3, end=1, group=3),
                fake.gift("bia", "Bia", 5658, "Perfume", gift_type=2, price=20))
    assert wait(lambda: window.monitor.stats.gift_events == 2)
    assert window.played == [("rosa.wav", pytest.approx(0.4))]                 # uma vez, no começo
    server.send(fake.gift("caio", "Caio", count=1, end=1, group=4), room=fake.ROOM2)   # outra sala: nada
    page.rule_enabled.setChecked(False)
    server.send(fake.gift("ana", "Ana", count=1, end=1, group=5))
    assert wait(lambda: window.monitor.stats.gift_events == 3)
    assert len(window.played) == 1
    page.rule_enabled.setChecked(True)
    window._recording.sounds = False                                          # "Tocar os sons" desmarcado
    server.send(fake.gift("ana", "Ana", count=1, end=1, group=6))
    assert wait(lambda: window.monitor.stats.gift_events == 4)
    assert len(window.played) == 1
    window.close()
    saved = InteractionStore(window.interactions.folder)
    assert saved.rule(5655).volume == 50 and saved.settings.volume == 80 and 5658 in saved.catalog


def test_repeat_sound_by_quantity(window, server, wait, tmp_path):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    window.interactions_button.click()
    page = window.interactions_page
    assert not page.repeat.isChecked()                                         # desligado por padrão
    page.select(5655)
    assert page.use_audio(5655, beep(tmp_path / "rosa.wav"))
    page.repeat.setChecked(True)
    window.times = []
    for n in (1, 2, 3):                                                        # combo: um som a cada toque
        server.send(fake.gift("ana", "Ana", count=n, end=0, group=7))
    assert wait(lambda: len(window.times) == 3)
    server.send(fake.gift("ana", "Ana", count=7, end=0, group=7),             # pulou de 3 para 7
                fake.gift("ana", "Ana", count=8, end=1, group=7),
                fake.gift("ana", "Ana", count=8, end=1, group=7, msg_id=987654))   # repetida: nada
    assert wait(lambda: window.monitor.stats.gift_events == 1)
    assert window.times == [1, 1, 1, 4, 1]                                    # 8 rosas = 8 sons
    server.send(fake.gift("bia", "Bia", count=5, gift_type=2))                # presente sem combo, × 5
    assert wait(lambda: window.monitor.stats.gift_events == 2)
    assert window.times[-1] == 5
    page.repeat.setChecked(False)                                              # desligado: uma vez por envio
    for n in (1, 2, 3):
        server.send(fake.gift("caio", "Caio", count=n, end=int(n == 3), group=8))
    assert wait(lambda: window.monitor.stats.gift_events == 3)
    assert window.times[-1] == 1 and len(window.times) == 7
    page.repeat.setChecked(True)
    window.close()
    assert InteractionStore(window.interactions.folder).settings.repeat is True


def test_new_gift_appears_in_list(window, wait):
    window.interactions_button.click()
    page = window.interactions_page
    # No começo: os dois eventos especiais e a dica de conectar numa live
    assert page.list.count() == 4 and "Conecte numa live" in page.list.item(3).text()
    assert "Novo seguidor" in page.list.item(0).text() and "Compartilhamento" in page.list.item(1).text()
    window.monitor.gift_sent.emit(GiftReceived(datetime.now().astimezone(), "s", "l", "Ana", "ana", 42, "Leão", 1,
                                               29999))
    assert page.list.count() == 4 and "Leão" in page.list.item(3).text() and "29.999 moedas" in page.list.item(3).text()
    page.search.setText("leao")
    assert page.list.count() == 1
    page.only_sound.setChecked(True)
    assert page.list.count() == 0


def test_player_retries_when_audio_comes_back(app, tmp_path, monkeypatch):
    import pygame.mixer
    from services import sound_player
    real_init = pygame.mixer.init
    monkeypatch.setattr(pygame.mixer, "init", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem saída de áudio")))
    pygame.mixer.quit()
    player = SoundPlayer()
    problems = []
    player.failed.connect(problems.append)
    assert not player.available and not player.play(beep(tmp_path / "a.wav"), 1) and "sem saída" in problems[0]
    monkeypatch.setattr(pygame.mixer, "init", real_init)
    assert not player.play(tmp_path / "a.wav", 1)           # ainda não passou o tempo de tentar de novo
    monkeypatch.setattr(sound_player, "RETRY_SECONDS", 0)
    assert player.play(tmp_path / "a.wav", 1) and player.available
    player.shutdown()


def test_catalog_asks_with_room_and_explains_failure(window, server, wait):
    server.gift_list = None                                         # TikTok sem lista
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: (window.refresh(), "respondeu sem presentes" in window.log_view.toPlainText())[1])
    assert server.gift_list_rooms == [str(fake.ROOM)]               # agora informa a sala
    server.gift_list = [{"id": 1, "name": "Rose", "diamond_count": 1}]
    window.interactions_button.click()
    window.interactions_page.fetch_catalog.click()                  # pedir de novo durante a live
    assert wait(lambda: 1 in window.interactions.catalog)
    assert wait(lambda: window.interactions_page.list.count() == 4)


def test_catalog_button_when_disconnected(window, monkeypatch):
    shown = []
    monkeypatch.setattr(window, "_info", lambda title, text: shown.append(text))
    window.interactions_page.fetch_catalog.click()
    assert shown and "Conecte numa live" in shown[0]


def test_gift_list_found_anywhere():
    deep = {"data": {"pages": [{"x": 1}], "gifts_info": {"gifts": [{"id": 9, "name": "A"}, {"id": 8, "name": "B"}]}}}
    assert [g["gift_id"] for g in parse_gift_list(deep)] == [9, 8]


def test_sticker_sounds(window, server, wait, tmp_path):
    from services.interactions import STICKER_ID, sticker_key
    window.interactions_button.click()
    page = window.interactions_page
    page.select(STICKER_ID)
    assert page.gift_name.text() == "Qualquer figurinha"
    assert page.use_audio(STICKER_ID, beep(tmp_path / "geral.wav"))
    page.sticker_wait.setValue(0)
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected")
    names = lambda: [name for name, _volume in window.played]
    server.send(fake.stickers("ana", "Ana", "7001"))                 # nova: toca o som geral e entra na lista
    assert wait(lambda: names() == ["geral.wav"])
    key = sticker_key("7001")
    assert window.interactions.catalog[key].image_url.endswith("7001.webp")
    page.select(key)
    assert page.gift_name.text() == "Figurinha 1" and "apareceu na sua live" in page.gift_info.text()
    assert page.use_audio(key, beep(tmp_path / "dela.wav"))
    server.send(fake.comment_with_stickers("bia", "Bia", "olha", "7001", "7002"))     # dentro de um comentário
    assert wait(lambda: names() == ["geral.wav", "dela.wav", "geral.wav"])
    assert wait(lambda: window.monitor.stats.messages == 1)
    server.send(fake.stickers("rival", "Rival", "7001"), room=fake.ROOM2)             # outra live: nada

    window.interactions.rule(key).enabled = False                     # desligada: não cai no som geral
    server.send(fake.stickers("caio", "Caio", "7001"), fake.stickers("caio", "Caio", "7003"))
    assert wait(lambda: len(names()) == 4)
    assert names()[-1] == "geral.wav"

    page.sticker_wait.setValue(30)                                    # rajada da mesma pessoa: um som só
    server.send(*[fake.stickers("dani", "Dani", "7002") for _ in range(5)], fake.stickers("edu", "Edu", "7002"))
    assert wait(lambda: len(names()) == 6)
    wait(lambda: False, timeout=0.4)
    assert len(names()) == 6

    page.repeat.setChecked(True)
    window.times = []
    server.send(fake.stickers("fabi", "Fabi", "7002", "7002", "7003"))
    assert wait(lambda: window.times == [3])
    window.close()
    again = InteractionStore(window.interactions.folder)
    assert again.settings.sticker_wait == 30
    stickers = [g.name for g in again.gifts() if g.gift_id <= -1000]
    assert stickers == ["Figurinha 1", "Figurinha 2", "Figurinha 3"] and again.rule(key).file.endswith("dela.wav")
