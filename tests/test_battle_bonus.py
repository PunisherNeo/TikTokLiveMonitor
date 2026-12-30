"""Bônus da batalha: a missão, o dobro/triplo e a contagem no chat."""
import base64
import json
from datetime import datetime, timedelta

from TikTokLive.events import LinkMicBattleEvent
from TikTokLiveProto.v3.webcast.model.data import MatchInfoMultiplierType
from TikTokLiveProto.v3.webcast.model.gift.model import MatchInfo

import fake_tiktok as fake
from services.battle_bonus import BonusClock, BonusUpdate, read_task, times_worth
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
    assert update == BonusUpdate("start", "7345432206564821761", 2, 1710241773.0, 30, 100, 1710241809.0, 30, unit=2)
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
    for unit, goal, says in ((2, 10, "10 moedas"), (1, 2, "2 pessoas"), (1, 1, "1 pessoa"), (9, 5, "5")):     # o tipo da meta
        clock.reset()
        assert f"Meta: {says} em 30 s." in lines(clock.feed(start(unit=unit, goal=goal), 100.0))[0]
    clock.reset()
    # Sobras de antes de uma reconexão não viram bônus.
    assert clock.feed(start(), 500.0) == [] and clock.feed(BonusUpdate("won", "9"), 500.0) == []
    assert clock.feed(BonusUpdate("won", "9", reward_at=156.0), 500.0) == [] and clock.state(500.0) is None


def test_both_sides_bring_the_bonus_forward():
    """Batalha de 30/12/2026: missão às 29:05 por 40 s, bônus previsto para 29:51. Um lado cumpriu às 29:18 e o outro às
    29:22: o triplo começou às 29:28 para os dois, e o lado que cumpriu primeiro seguia contando até 29:51."""
    base = 1000.0                                                                # = 18:29:00
    notice = start(multiple=3, mission_at=base + 5, mission_for=40, goal=10, reward_at=base + 51, reward_for=50)
    for second in (BonusUpdate("both", "9", reward_at=base + 28), BonusUpdate("both", "9")):
        clock = BonusClock()
        clock.feed(notice, base - 28)
        clock.tick(base + 5)
        assert lines(clock.feed(BonusUpdate("won", "9"), base + 18)) == [
            "Missão cumprida! O triplo (3x) começa em 33 s, ou antes, se o outro lado também cumprir."]
        assert clock.feed(notice, base + 19) == [] and clock.stage == "ready"    # aviso repetido não recomeça
        assert lines(clock.feed(second, base + 22)) == ["Missão cumprida pelos dois lados! O triplo (3x) começa em 6 s."]
        assert clock.feed(BonusUpdate("both", "9", reward_at=base + 28.4), base + 22.5) == []      # o mesmo, pela outra live
        assert lines(clock.tick(base + 28)) == ["TRIPLO (3x) VALENDO por 50 s!"]
        assert clock.state(base + 45)[:2] == ("TRIPLO (3x) VALENDO", "0:33")
        assert clock.feed(second, base + 45) == [] and clock.state(base + 45)[1] == "0:33"
        assert lines(clock.tick(base + 78)) == ["O triplo (3x) acabou."]
    # Só um lado cumpriu: vale o horário previsto.
    clock = BonusClock()
    clock.feed(notice, base)
    clock.feed(BonusUpdate("won", "9"), base + 18)
    assert clock.tick(base + 50) == [] and lines(clock.tick(base + 51)) == ["TRIPLO (3x) VALENDO por 50 s!"]
    # O aviso dos dois lados chegou atrasado, com o bônus já contando: só acerta a contagem.
    clock.feed(BonusUpdate("both", "9", reward_at=base + 40), base + 52)
    assert clock.stage == "reward" and clock.state(base + 52)[1] == "0:38"


def test_other_live_tells_that_both_finished(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.battle(4))
    assert wait(lambda: window.rival.state == "connected" and server.connections == 2)
    server.send(fake.bonus_start(3, goal=10, mission_in=0, mission=40, reward_in=46, reward=50), room=None)
    assert wait(lambda: all("valendo" in text(p.view) for p in (window.chat_panel, window.rival_chat)))
    server.send(fake.bonus_result(0), room=fake.ROOM)
    assert wait(lambda: "ou antes" in text(window.chat_panel.view))
    server.send(fake.bonus_result(2, reward_in=2), room=fake.ROOM2)              # só a live do adversário recebeu
    assert wait(lambda: all("TRIPLO (3x) VALENDO" in text(p.view) for p in (window.chat_panel, window.rival_chat)))
    assert window.my_bonus.clock.text() == window.rival_bonus.clock.text() or abs(
        window._bonuses[0][0].reward_at - window._bonuses[1][0].reward_at) < 2


def test_first_gift_countdown():
    """O bônus de primeiro presente vale de 20 a 50 segundos do começo, 2x ou 3x para os dois lados."""
    assert [times_worth(*pair) for pair in ((90, 30), (18, 9), (3, 1), (9, 9), (33, 10), (96, 30), (5, 1), (16, 9), (7, 2), (0, 5),
                                            (5, 0))] == [3, 2, 3, 1, 3, 3, 0, 0, 0, 0, 0]
    clock = BonusClock()
    begin = BonusUpdate("battle", "9", reward_at=100.0)
    assert clock.feed(begin, 101.0) == [] and clock.state(101.0) == ("Bônus de primeiro presente em", "0:19", "warn")
    assert lines(clock.tick(120.0)) == ["Bônus de primeiro presente valendo por 30 s: dobro ou triplo!"]
    assert clock.state(127.0) == ("PRIMEIRO PRESENTE VALE DOBRO OU TRIPLO", "0:23", "ok")
    rate = BonusUpdate("rate", "9", 3)                                            # o adversário mandou primeiro: agora se sabe
    assert lines(clock.feed(rate, 130.0)) == ["O outro lado já mandou: o primeiro presente está valendo triplo (3x). Faltam 20 s."]
    assert clock.feed(rate, 131.0) == [] and clock.state(131.0)[0] == "PRIMEIRO PRESENTE VALE TRIPLO (3x)"
    assert lines(clock.feed(BonusUpdate("first", "9", 3, coins=30, points=90), 136.0)) == [
        "Primeiro presente valeu triplo (3x): 30 moedas viraram 90 pontos."]
    assert clock.state(136.0) is None and clock.feed(BonusUpdate("first", "9", 3, coins=30, points=90), 136.5) == []
    # Ninguém mandou: acaba aos 50 s. Quem conecta depois disso não vê nada.
    clock.feed(begin, 121.0)
    assert lines(clock.tick(150.0)) == ["O bônus de primeiro presente acabou."] and clock.state(150.0) is None
    assert clock.feed(begin, 151.0) == [] and clock.stage == ""
    assert lines(clock.feed(begin, 125.0)) == ["Bônus de primeiro presente valendo por 25 s: dobro ou triplo!"]
    assert clock.feed(BonusUpdate("lost", "9"), 126.0) == []                      # resultado perdido de outra missão
    assert lines(clock.feed(BonusUpdate("first", "9", 2, coins=1, points=2), 127.0)) == [
        "Primeiro presente valeu dobro (2x): 1 moeda virou 2 pontos."]
    # Antes da hora e valendo o normal, a contagem segue; dentro da hora e sem dar para calcular, só avisa que foi.
    clock.feed(begin, 105.0)
    assert clock.feed(BonusUpdate("first", "9", 1, coins=5, points=5), 106.0) == [] and clock.stage == "before"
    clock.tick(121.0)
    assert lines(clock.feed(BonusUpdate("first", "9", 0, coins=1, points=7), 125.0)) == ["O primeiro presente já foi mandado."]
    # A missão começa normalmente depois.
    assert "Vem aí" in lines(clock.feed(start(mission_at=190.0, reward_at=226.0), 160.0))[0]


def test_processor_finds_first_gifts():
    bonus = []
    price = {5879: 30}
    p = EventProcessor("s", "live_exemplo", lambda m: None, lambda g: None, on_bonus=bonus.append,
                       gift_coins=lambda gift_id: price.get(gift_id, 0))
    p.handle_battle(fake.battle(4, began=2))
    assert bonus[0].kind == "battle" and abs(bonus[0].reward_at - datetime.now().timestamp() + 2) < 1
    for event in (fake.armies(0, 0), fake.armies(3, 0), fake.armies(93, 0, gift_id=5879),       # para mim: vale o preço da lista
                  fake.armies(93, 6), fake.armies(93, 306, gift_id=5660, coins=100),              # para o outro: as moedas vêm
                  fake.armies(123, 306, gift_id=5879)):                                          # o segundo não conta
        p.handle_armies(event)
    assert [(u.multiple, u.coins, u.points, u.other) for u in bonus[1:]] == [(3, 30, 90, False), (3, 100, 300, True)]
    # Entrou no meio da batalha: o relógio do aviso antigo não atrasa a contagem.
    p.handle_battle(fake.battle(4, battle_id=901, began=30))
    assert abs(bonus[3].reward_at - datetime.now().timestamp() + 30) < 1
    p.handle_armies(fake.armies(50, 60, battle_id=901, gift_id=5879))                             # sem placar anterior não dá para saber
    assert len(bonus) == 4
    # Computador com o relógio 90 s adiantado: as curtidas mostram a diferença, e a conta sai certa.
    late = lambda: datetime.now().astimezone() + timedelta(seconds=90)  # noqa: E731
    p = EventProcessor("s", "live_exemplo", lambda m: None, lambda g: None, on_bonus=bonus.append, on_like=lambda b: None, now=late)
    p.handle_like(fake.like("ana", "Ana", 3))
    p.handle_battle(fake.battle(4, battle_id=902, began=5))
    assert abs(bonus[4].reward_at - late().timestamp() + 5) < 1


def test_first_gift_on_both_sides(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.battle(4, began=18))
    assert wait(lambda: window.rival.state == "connected" and server.connections == 2)
    assert window.my_bonus.isVisible() and window.rival_bonus.isVisible()
    assert wait(lambda: all("valendo por 30 s: dobro ou triplo!" in text(p.view) for p in (window.chat_panel, window.rival_chat)))
    server.send(fake.armies(0, 0), room=None)
    server.send(fake.armies(0, 30, gift_id=5327, coins=10), room=fake.ROOM)       # a sua live conta o presente do adversário
    assert wait(lambda: "10 moedas viraram 30 pontos" in text(window.rival_chat.view))
    assert wait(lambda: "está valendo triplo (3x)" in text(window.chat_panel.view)) and not window.rival_bonus.isVisible()
    assert window.my_bonus.text.text() == "PRIMEIRO PRESENTE VALE TRIPLO (3x)"
    server.send(fake.armies(15, 30, gift_id=5655), room=fake.ROOM)
    assert wait(lambda: "O primeiro presente já foi mandado." in text(window.chat_panel.view)
                or "Primeiro presente valeu" in text(window.chat_panel.view))
    assert wait(lambda: not window.my_bonus.isVisible())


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
    assert (bonus[1].kind, bonus[1].place, bonus[1].multiple, bonus[1].reward_for) == ("card", 3, 2, 25)
    # O booster do 3º lugar vale 2x para quem está nele: não é o triplo da missão, nem interrompe a missão.
    clock = BonusClock()
    clock.feed(start(), 100.0)
    assert lines(clock.feed(bonus[1], 101.0)) == ["Paulo usou o booster do 3º lugar: 2x por 25 s."] and clock.stage == "waiting"
    assert lines(clock.feed(BonusUpdate("card", place=2, reward_for=30), 101.0)) == ["Alguém usou o booster do 2º lugar por 30 s."]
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
    assert wait(lambda: "180 de 500 moedas" in window.my_bonus.text.text())
    server.send(fake.bonus_result(0, reward_in=1), room=fake.ROOM)
    server.send(fake.bonus_start(2, mission_in=-5, mission=4, reward_in=30), fake.bonus_result(1), room=fake.ROOM2)
    assert wait(lambda: "DOBRO (2x) VALENDO por 3 s!" in text(window.chat_panel.view))
    assert window.my_bonus.text.text() == "DOBRO (2x) VALENDO" and window.my_bonus.clock.text().startswith("0:0")
    assert wait(lambda: "não foi liberado" in text(window.rival_chat.view)) and "não foi liberado" not in text(window.chat_panel.view)
    assert wait(lambda: "O dobro (2x) acabou." in text(window.chat_panel.view))
    assert not window.my_bonus.isVisible() and not window._bonus_timer.isActive()

    server.send(fake.comment("ana", "Ana", "segredo"), fake.like("ana", "Ana", 3), fake.gift("ana", "Ana"))
    server.send(fake.card(11, seconds=30), fake.bonus_start(3, mission_in=-1, mission=20, reward_in=25))
    assert wait(lambda: "Paulo usou o booster do 3º lugar: 2x por 30 s." in text(window.chat_panel.view))
    assert wait(lambda: "Missão do triplo (3x)" in text(window.chat_panel.view) and window.my_bonus.isVisible())
    server.send(fake.battle(5, scores=(300, 200)))
    assert wait(lambda: not window.my_bonus.isVisible())
    note = next(window.history_root.glob("*/bonus_batalha.txt")).read_text("utf-8")
    raw = [json.loads(line.split(" mensagem: ")[1]) for line in note.splitlines() if "@live_exemplo mensagem:" in line]
    assert {r["tipo"] for r in raw} == {"WebcastLinkMicBattle", "WebcastLinkmicBattleTaskMessage", "WebcastLinkMicBattleItemCard"}
    first = LinkMicBattleEvent().parse(base64.b64decode(raw[0]["base64"]))        # até o aviso que começou a batalha
    assert first.battle_id == 900 and "segredo" not in note
    assert "@live_exemplo missão:" in note and "@outra_live missão:" in note and "@live_exemplo carta:" in note
    assert '"WebcastLinkmicBattleTaskMessage": 4' in note.splitlines()[-1]


def test_keeps_few_raw_messages():
    raw = []
    p = EventProcessor("s", "live_exemplo", lambda m: None, lambda g: None, on_bonus_raw=lambda kind, data: raw.append((kind, data)))
    p.saw("WebcastLinkMicMethod", b"antes")
    p.saw("WebcastRoomMessage", b"nada")
    assert raw == []                                                             # fora de batalha só fica na memória
    p.handle_battle(fake.battle(4))
    for _ in range(30):
        p.saw("WebcastLinkMicArmies", b"placar")
        p.saw("WebcastNovidadeMessage", b"?")
        p.saw("WebcastChatMessage", b"conversa")
        p.saw("WebcastMatchEnormeMessage", b"x" * 70_000)
    kinds = [data["tipo"] for _, data in raw]
    assert kinds[0] == "WebcastLinkMicMethod" and base64.b64decode(raw[0][1]["base64"]) == b"antes"
    assert kinds.count("WebcastLinkMicArmies") == 3 and kinds.count("WebcastNovidadeMessage") == 3 and len(kinds) == 7
    event = fake.gift("ana", "Ana")
    event.match_info = MatchInfo(multiplier_value=3, multiplier_type=MatchInfoMultiplierType.TOP_3)
    p.handle_gift(event)
    assert raw[-1] == ("presente com multiplicador", {"presente": 5655, "tipo": 3, "valor": 3, "critico": None})
    # Os primeiros presentes vão com os pontos: 5 moedas que somaram 10 mostram o bônus de primeiro presente.
    for score in range(10, 100, 10):
        event = fake.armies(0, score)
        event.gift_id, event.total_diamond_count = 5487, 5
        p.handle_armies(event)
    first = [data for kind, data in raw if kind == "primeiros presentes"]
    assert len(first) == 6 and (first[0]["presente"], first[0]["moedas"], first[0]["placar"]) == (5487, 5, {"11": 0, "22": 10})


def test_strange_message_does_not_break(window, server, wait):
    window.user_input.setText("live_exemplo")
    window.connect_button.click()
    assert wait(lambda: window.monitor.state == "connected" and server.connections == 1)
    server.send(fake.battle(4), ("WebcastLinkmicBattleTaskMessage", b"\xff\xff\x01"), ("WebcastLinkmicBattleTaskMessage", b""),
                fake.bonus_result(0), fake.bonus_over(), fake.comment("ana", "Ana", "continua vivo"))
    assert wait(lambda: "continua vivo" in text(window.chat_panel.view))
    assert "BÔNUS" not in text(window.chat_panel.view) and not window.my_bonus.isVisible()
