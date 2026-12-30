"""Bônus da batalha: a missão, o dobro/triplo e a contagem no chat."""
from datetime import datetime, timedelta

import fake_tiktok as fake
from services.battle_bonus import BonusClock, BonusUpdate, read_task
from services.event_processor import EventProcessor
from test_battle_goals import text, window  # noqa: F401  (a janela pronta do modo batalha)


def lines(result):
    return [text for text, _ in result]


def start(**changes):
    return BonusUpdate(**({"kind": "start", "battle_id": "9", "multiple": 2, "mission_at": 120.0, "mission_for": 30,
                           "goal": 100, "reward_at": 156.0, "reward_for": 30} | changes))


def test_reads_a_real_message():
    # Números de uma batalha de verdade (12/03/2024): o aviso chega 5 s antes; 15 s de apresentação, 30 s de missão.
    from TikTokLive.events import LinkmicBattleTaskEvent
    says = lambda key, field, value: {"promptKey": key, "elems": [{"promptField": field, "value": value}]}  # noqa: E731
    event = LinkmicBattleTaskEvent.from_dict({"battleId": "7345432206564821761", "start": {"config": {
        "previewStartTime": "265", "previewStartTimestamp": "1710241758",
        "previewConfig": [{"duration": "3", "prompt": says("pm_mt_match_speedchallenge", "dur", "30")},
                          {"duration": "7", "prompt": says("pm_mt_live_match_instructions_1", "multi", "2")},
                          {"duration": "5", "prompt": says("pm_mt_live_match_instructions_2", "multi", "100")}],
        "targetConfig": {"targetStartTime": "250", "duration": "30", "promptType": 1, "targetType": 2, "progressTarget": "100",
                         "targetStartTimestamp": "1710241773"},
        "rewardConfig": {"rewardStartTime": "214", "duration": "30", "rewardMultiple": 2,
                         "rewardStartTimestamp": "1710241809"}}}})
    update = read_task(LinkmicBattleTaskEvent().parse(bytes(event)), 1710241753.0)
    assert update == BonusUpdate("start", "7345432206564821761", 2, 1710241773.0, 30, 100, 1710241809.0, 30)
    assert read_task(event, 0.0, lag=100.0).reward_at == 1710241909.0          # relógio daqui 100 s adiantado
    # Sem os horários exatos, vale a posição no relógio da batalha (segundos que faltam).
    event.start.config.target_config.target_start_timestamp = event.start.config.reward_config.reward_start_timestamp = 0
    update = read_task(event, 1000.0)
    assert (update.mission_at, update.reward_at) == (1015.0, 1051.0)


def test_whole_story_with_countdown():
    clock = BonusClock()
    assert lines(clock.feed(start(), 100.0)) == [
        "Vem aí um dobro (2x): a missão começa em 20 s. Meta: 100 em 30 s."]
    assert clock.feed(start(), 101.0) == []                                      # aviso repetido
    assert clock.state(105.0)[:2] == ("Vem aí um dobro (2x): a missão começa em", "0:15")
    assert lines(clock.tick(120.1)) == ["Missão do dobro (2x) valendo: 30 s para chegar em 100."]
    clock.feed(BonusUpdate("progress", "9", progress=40), 130.0)
    assert clock.state(130.0)[:2] == ("Missão do dobro (2x) · 40 de 100", "0:20")
    assert clock.tick(150.5) == [] and "esperando o resultado" in clock.state(150.5)[0]
    assert lines(clock.feed(BonusUpdate("won", "9", reward_at=156.0), 151.0)) == ["Missão cumprida! O dobro (2x) começa em 5 s."]
    assert clock.state(151.0)[:2] == ("Missão cumprida! Dobro (2x) em", "0:05")
    assert lines(clock.tick(156.0)) == ["DOBRO (2x) VALENDO por 30 s!"]
    assert clock.state(163.0) == ("DOBRO (2x) VALENDO", "0:23", "ok")
    assert lines(clock.tick(186.0)) == ["O dobro (2x) acabou."]
    assert clock.state(186.0) is None and clock.feed(BonusUpdate("over", "9"), 187.0) == []


def test_not_released_and_missing_answers():
    clock = BonusClock()
    clock.feed(start(multiple=3), 121.0)
    assert lines(clock.feed(BonusUpdate("lost", "9"), 151.0)) == ["Missão não cumprida: o triplo (3x) não foi liberado."]
    assert clock.state(151.0) is None
    clock.feed(start(), 121.0)                                                   # o resultado nunca chegou: não inventa bônus
    clock.tick(151.0)
    assert clock.tick(160.0) == []
    assert lines(clock.tick(167.0)) == ["O TikTok não avisou se a missão do dobro (2x) foi cumprida."]
    assert clock.state(167.0) is None
    clock.feed(start(multiple=0), 121.0)
    assert lines(clock.feed(BonusUpdate("both", "9"), 156.5)) == ["Missão cumprida pelos dois lados!", "BÔNUS VALENDO por 30 s!"]
    assert lines(clock.feed(BonusUpdate("over", "9"), 160.0)) == ["O bônus acabou."]
    # Sobras de antes de uma reconexão não viram bônus.
    assert clock.feed(start(), 500.0) == [] and clock.feed(BonusUpdate("won", "9"), 500.0) == []
    assert clock.feed(BonusUpdate("won", "9", reward_at=156.0), 500.0) == [] and clock.state(500.0) is None


def test_processor_corrects_clock_and_keeps_what_arrived():
    bonus, raw = [], []
    late = [datetime.now().astimezone() + timedelta(seconds=90)]                 # relógio do computador adiantado 90 s
    p = EventProcessor("s", "live_exemplo", lambda m: None, lambda g: None, on_bonus=bonus.append,
                       on_bonus_raw=lambda kind, data: raw.append((kind, data)), now=lambda: late[0])
    p.handle_battle(fake.battle(4))
    p.saw("WebcastLinkMicArmies")
    p.handle_bonus(fake.bonus_start(3, mission_in=20, msg_id=77))
    p.handle_bonus(fake.bonus_start(3, mission_in=20, msg_id=77))                # repetido
    assert len(bonus) == 1 and bonus[0].multiple == 3
    assert abs(bonus[0].mission_at - late[0].timestamp() - 20) < 2
    p.handle_card(fake.card(2))                                                  # luva: só anota
    p.handle_card(fake.card(10, to=22))                                          # carta para o adversário
    assert len(bonus) == 1
    p.handle_card(fake.card(11, to=11, seconds=25))
    assert (bonus[1].kind, bonus[1].multiple, bonus[1].reward_for) == ("card", 3, 25)
    p.handle_battle(fake.battle(5, scores=(1, 2)))
    assert [kind for kind, _ in raw] == ["missão", "carta", "carta", "carta", "avisos recebidos na batalha"]
    assert raw[0][1]["start"]["config"]["rewardConfig"]["duration"] == "30" and raw[-1][1] == {"WebcastLinkMicArmies": 1}
    p.handle_bonus(fake.bonus_result(0))                                         # chegou depois do fim da batalha
    assert len(bonus) == 2


def test_bonus_in_the_battle_screen(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.battle(4))
    assert wait(lambda: window.rival.state == "connected" and server.connections == 2)
    assert not window.my_bonus.isVisible()
    server.send(fake.bonus_start(2, goal=500, mission_in=2, mission=2, reward_in=6, reward=3), room=fake.ROOM)
    assert wait(lambda: "Vem aí um dobro (2x)" in text(window.chat_panel.view) and window.my_bonus.isVisible())
    assert wait(lambda: "Missão do dobro (2x) valendo" in text(window.chat_panel.view))
    server.send(fake.bonus_progress(180), room=fake.ROOM)
    assert wait(lambda: "180 de 500" in window.my_bonus.text.text())
    server.send(fake.bonus_result(0, reward_in=1), room=fake.ROOM)
    server.send(fake.bonus_start(2, mission_in=-5, mission=4, reward_in=30), fake.bonus_result(1), room=fake.ROOM2)
    assert wait(lambda: "DOBRO (2x) VALENDO por 3 s!" in text(window.chat_panel.view))
    assert window.my_bonus.text.text() == "DOBRO (2x) VALENDO" and window.my_bonus.clock.text().startswith("0:0")
    assert wait(lambda: "não foi liberado" in text(window.rival_chat.view)) and "não foi liberado" not in text(window.chat_panel.view)
    assert wait(lambda: "O dobro (2x) acabou." in text(window.chat_panel.view))
    assert not window.my_bonus.isVisible() and not window._bonus_timer.isActive()

    server.send(fake.card(11, seconds=30))                                       # e a batalha acaba no meio do bônus
    assert wait(lambda: "TRIPLO (3x) VALENDO" in text(window.chat_panel.view) and window.my_bonus.isVisible())
    server.send(fake.battle(5, scores=(300, 200)))
    assert wait(lambda: not window.my_bonus.isVisible())
    note = next(window.history_root.glob("*/bonus_batalha.txt")).read_text("utf-8")
    assert "@live_exemplo missão:" in note and "@outra_live missão:" in note and "@live_exemplo carta:" in note
    assert '"WebcastLinkmicBattleTaskMessage": 3' in note.splitlines()[-1]


def test_strange_message_does_not_break(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.battle(4), ("WebcastLinkmicBattleTaskMessage", b"\xff\xff\x01"), ("WebcastLinkmicBattleTaskMessage", b""),
                fake.bonus_result(0), fake.bonus_over(), fake.comment("ana", "Ana", "continua vivo"))
    assert wait(lambda: "continua vivo" in text(window.chat_panel.view))
    assert "BÔNUS" not in text(window.chat_panel.view) and not window.my_bonus.isVisible()
