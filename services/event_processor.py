"""Converte eventos da TikTokLive em modelos próprios, sem duplicar presentes.

Semântica da TikTokLive 7.x para presentes:
  * gift.type == 1  -> presente com sequência (streak). Cada atualização traz
    repeat_count ACUMULADO e repeat_end == 0; a última traz repeat_end == 1.
    Só a quantidade final é contabilizada.
  * outros tipos    -> cada evento é um presente completo.
"""
from __future__ import annotations

import time
from collections import Counter, OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any

from models.events import Activity, BattleUpdate, ChatMessage, GiftReceived, Identity, LikeBatch, Participant, StickersSent
from services.battle_bonus import BonusUpdate, RawKeeper, read_card, read_task, times_worth
from services.battle_powers import PowerUse, read_power

# Ações do evento de batalha (LinkMicBattleBattleAction da TikTokLive)
BATTLE_STARTED = {4, 7}       # OPEN, ACCEPT
BATTLE_ENDED = {5, 6}         # FINISH, CUT_SHORT
BATTLE_CANCELLED = {2, 3}     # REJECT, CANCEL

# Selos ao lado do nome (BadgeSceneType da TikTokLive) e situação no fã-clube
BADGE_SUBSCRIBER = (4, 7)     # SUBSCRIBER, NEW_SUBSCRIBER
BADGE_FANS = 10
FAN_INACTIVE = 2

FIRST_GIFTS, FIRST_SECONDS = 20, 70     # presentes do começo da batalha anotados com os pontos (bônus de primeiro presente)
STREAK_TIMEOUT = 60.0    # segundos sem atualização até dar a sequência por encerrada


def local_now() -> datetime:
    return datetime.now().astimezone()


class LimitedMemory(OrderedDict):
    """Dicionário que esquece os itens mais antigos."""

    def __init__(self, limit: int):
        super().__init__()
        self.limit = limit

    def remember(self, key, value=True) -> None:
        self[key] = value
        self.move_to_end(key)
        while len(self) > self.limit:
            self.popitem(last=False)


@dataclass
class _Streak:
    gift: GiftReceived
    last_update: float


class EventProcessor:
    def __init__(self, session_id: str, live_username: str,
                 on_chat: Callable[[ChatMessage], None],
                 on_gift: Callable[[GiftReceived], None],
                 seen_ids: LimitedMemory | None = None,
                 on_battle: Callable[[BattleUpdate], None] | None = None,
                 on_like: Callable[[LikeBatch], None] | None = None,
                 on_gift_sent: Callable[[GiftReceived], None] | None = None,
                 on_gift_units: Callable[[GiftReceived, int], None] | None = None,
                 on_activity: Callable[[Activity], None] | None = None,
                 on_viewers: Callable[[int], None] | None = None,
                 on_stickers: Callable[[StickersSent], None] | None = None,
                 on_bonus: Callable[[BonusUpdate], None] | None = None,
                 on_bonus_raw: Callable[[str, Any], None] | None = None,
                 on_power: Callable[[PowerUse], None] | None = None,
                 gift_name: Callable[[int | None], str] | None = None,
                 gift_coins: Callable[[int | None], int] | None = None,
                 now: Callable[[], datetime] = local_now,
                 monotonic: Callable[[], float] = time.monotonic):
        self.session_id = session_id
        self.live_username = live_username
        self.room_id: str | None = None
        self._on_chat = on_chat
        self._on_gift = on_gift
        self._seen = seen_ids if seen_ids is not None else LimitedMemory(50_000)
        self._now = now
        self._monotonic = monotonic
        self._streaks: dict[tuple, _Streak] = {}
        self._finished: LimitedMemory = LimitedMemory(5_000)   # sequência -> quantidade já contada
        self._on_battle = on_battle or (lambda update: None)
        self._on_like = on_like
        self._on_activity = on_activity
        self._on_viewers = on_viewers
        self._on_stickers = on_stickers
        self._gift_name = gift_name or (lambda gift_id: "")     # nome em português, quando se conhece
        self._gift_coins = gift_coins or (lambda gift_id: 0)     # preço, quando se conhece
        # Avisado assim que um presente é enviado (no começo da sequência), para os sons de interação.
        self._on_gift_sent = on_gift_sent or (lambda gift: None)
        # Unidades novas assim que chegam (num combo, a cada toque): para repetir o som pela quantidade.
        self._on_gift_units = on_gift_units or (lambda gift, added: None)
        self._battle: BattleUpdate | None = None
        self._my_ids: set[int] = set()
        self._ended_battles: LimitedMemory = LimitedMemory(200)
        self._on_bonus = on_bonus or (lambda update: None)
        self._on_bonus_raw = on_bonus_raw or (lambda kind, data: None)     # o aviso como veio, para conferência
        self._on_power = on_power or (lambda power: None)
        self._lag: float | None = None            # relógio daqui menos o do TikTok, em segundos
        # Ao conectar, os avisos de batalha podem ser de um tempo atrás e enganar a conta; curtidas e espectadores, não.
        self._clock_sure = False
        self._methods: Counter[str] = Counter()   # tipos de aviso que chegaram durante a batalha
        self._raw = RawKeeper()
        self._first_gifts = 0                     # quantos presentes do começo da batalha já foram anotados
        self._scores: dict[int, int] = {}         # o último placar de cada criador nesta batalha
        self._givers: dict[int, int] = {}         # quem mandou presente nela -> número de ordem (sem nome, na anotação)
        self._before: deque[tuple[str, bytes]] = deque(maxlen=10)     # os últimos avisos de batalha antes de ela começar

    # ------------------------------------------------------------- batalhas
    def handle_battle(self, event: Any) -> None:
        self._learn_clock(event)
        battle_id = str(_positive(getattr(event, "battle_id", 0)) or "")
        action = _enum_value(getattr(event, "action", 0))
        if not battle_id or battle_id in self._ended_battles:
            return
        participants = [p for p in (_participant(w) for w in getattr(event, "anchors_info", None) or []) if p]
        for person in participants:
            if self._is_me(person):
                self._my_ids.add(person.user_id or 0)
        opponents = tuple(p for p in participants if not self._is_me(p))
        me = next((p for p in participants if self._is_me(p)), None)
        current = self._battle if self._battle and self._battle.battle_id == battle_id else None
        if current is not None:                        # um aviso seguinte pode vir sem a foto ou o nome
            before = {p.user_id: p for p in (*current.opponents, *((current.me,) if current.me else ()))}
            opponents = tuple(_filled(p, before.get(p.user_id)) for p in opponents)
            me = _filled(me, before.get(me.user_id)) if me else None

        if action in BATTLE_CANCELLED and current is None:
            return
        if current is None and self._battle is not None:
            self._finish_battle(self._battle)          # começou outra sem aviso de fim
        if current is None:
            if not opponents:
                return                                  # sem saber contra quem, não há o que mostrar
            current = BattleUpdate("start", battle_id, opponents, None, None, self._now(), me)
            self._battle = current
            self._raw.start()
            self._first_gifts = 0
            self._scores, self._givers = {}, {}
            begin = _positive(getattr(getattr(event, "battle_settings", None), "start_time_ms", 0))
            for method, payload in self._before:
                self._keep_raw(method, payload)
            self._before.clear()
            self._on_battle(current)
            if begin and action in BATTLE_STARTED and len(participants) == 2:
                self._on_bonus(BonusUpdate("battle", battle_id, reward_at=begin / 1000
                                           + (self._lag if self._lag is not None and self._clock_sure else 0.0)))
        elif opponents and opponents != current.opponents or me and me != current.me:
            current = replace(current, opponents=opponents or current.opponents, me=me or current.me)
            self._battle = current

        my_score, their_score = self._scores_from_result(event, current)
        if my_score is not None:
            current = replace(current, phase="score", my_score=my_score, opponent_score=their_score)
            self._battle = current
        if action in BATTLE_ENDED or action in BATTLE_CANCELLED:
            self._finish_battle(current)
        elif my_score is not None:
            self._on_battle(current)

    def handle_armies(self, event: Any) -> None:
        """Placar ao vivo da batalha."""
        self._learn_clock(event)
        battle = self._battle
        battle_id = str(_positive(getattr(event, "battle_id", 0)) or "")
        armies = getattr(event, "armies", None) or {}
        if battle is None or battle_id != battle.battle_id or not armies:
            return
        self._first_gift(event, armies)
        mine, theirs = self._split_scores({key: getattr(value, "hostscore", 0) for key, value in armies.items()},
                                          battle)
        if mine is None or (mine, theirs) == (battle.my_score, battle.opponent_score):
            return
        self._battle = replace(battle, phase="score", my_score=mine, opponent_score=theirs)
        self._on_battle(self._battle)

    def _scores_from_result(self, event: Any, battle: BattleUpdate) -> tuple[int | None, int | None]:
        results = getattr(event, "battle_result", None) or {}
        return self._split_scores({key: getattr(value, "score", 0) for key, value in results.items()}, battle)

    def _split_scores(self, scores: dict, battle: BattleUpdate) -> tuple[int | None, int | None]:
        opponent_ids = {p.user_id for p in battle.opponents}
        mine = [int(v or 0) for k, v in scores.items() if k in self._my_ids]
        theirs = [int(v or 0) for k, v in scores.items() if k in opponent_ids]
        others = [int(v or 0) for k, v in scores.items() if k not in opponent_ids]
        if not mine and theirs and len(others) == 1:
            mine = others                    # meu ID não veio no evento, mas só sobrou um lado
        if not mine or not theirs:
            return None, None
        return sum(mine), sum(theirs)

    def _finish_battle(self, battle: BattleUpdate) -> None:
        self._battle = None
        self._ended_battles.remember(battle.battle_id)
        if self._methods:
            self._on_bonus_raw("avisos recebidos na batalha", dict(self._methods.most_common()))
            self._methods.clear()
        self._on_battle(replace(battle, phase="end"))

    # ------------------------------------------- bônus da batalha (2x, 3x)
    def saw(self, method: str, payload: bytes = b"") -> None:
        """Conta os tipos de aviso durante a batalha: se um bônus não chegar por onde se espera, dá para ver o que veio."""
        if self._battle is not None:
            self._methods[method] += 1
            self._keep_raw(method, payload)
        elif any(word in method for word in RawKeeper.BATTLE):
            self._before.append((method, payload))

    def _keep_raw(self, method: str, payload: bytes) -> None:
        kept = self._raw.keep(method, payload) if payload else None
        if kept:
            self._on_bonus_raw("mensagem", kept)

    def handle_bonus(self, event: Any) -> None:
        """Missão que libera o dobro ou o triplo de pontos."""
        if self._is_duplicate("bonus", _event_id(event)):
            return
        self._learn_clock(event)
        self._on_bonus_raw("missão", _raw(event))
        update = read_task(event, self._now().timestamp(), self._lag or 0.0)
        if update is not None and update.battle_id not in self._ended_battles:
            self._on_bonus(update)

    def handle_card(self, event: Any) -> None:
        """Cartas da batalha (luva, névoa, tempo extra, boosters): todas são anotadas; os boosters aparecem no chat."""
        if self._is_duplicate("card", _event_id(event)):
            return
        self._learn_clock(event)
        self._on_bonus_raw("carta", _raw(event))
        power = read_power(event)
        if power is not None and self._helps_me(power.helped):              # vale também depois do fim: é quando mais usam o martelo
            self._on_power(power)
        found = read_card(event, self._now().timestamp())
        if found is None or found[0].battle_id in self._ended_battles:
            return
        update, helped = found
        if not helped or not self._my_ids or helped in self._my_ids:       # a do adversário aparece no painel dele
            self._on_bonus(update)

    def _helps_me(self, anchor: int) -> bool:
        """Se o poder foi usado a favor desta live. Sem ter certeza, não."""
        if anchor in self._my_ids:
            return anchor > 0
        rivals = self._battle.opponents if self._battle else ()              # 1 contra 1, sem o meu ID: não é dele, é meu
        return anchor > 0 and not any(self._my_ids) and len(rivals) == 1 and rivals[0].user_id not in (None, 0, anchor)

    def _first_gift(self, event: Any, armies: dict) -> None:
        """Presente do começo da batalha: quantas vezes valeu, para mostrar o bônus de primeiro presente de cada pessoa.

        O TikTok só manda as moedas para a live do outro lado; para a própria, vale o preço da lista de presentes."""
        scores = {int(key): int(getattr(value, "hostscore", 0) or 0) for key, value in armies.items()}
        before, self._scores = self._scores, {**self._scores, **scores}
        gift_id = _positive(getattr(event, "gift_id", 0))
        started = self._battle.started_at if self._battle else None
        seconds = (self._now() - started).total_seconds() if started else None
        if gift_id is None or seconds is None or seconds > FIRST_SECONDS:
            return
        giver = _positive(getattr(event, "from_user_id", 0)) or 0
        again = giver in self._givers
        number = self._givers.setdefault(giver, len(self._givers) + 1)
        risen = {key: score - before.get(key, 0) for key, score in scores.items() if score > before.get(key, 0)}
        coins = _positive(getattr(event, "total_diamond_count", 0)) or self._gift_coins(gift_id) or 0
        if self._first_gifts < FIRST_GIFTS:              # para conferência, sem dizer quem mandou
            self._first_gifts += 1
            self._on_bonus_raw("primeiros presentes", {
                "segundos": round(seconds, 1), "pessoa": number, "presente": gift_id, "moedas": coins,
                "quantidade": _positive(getattr(event, "gift_count", 0)), "somou": {str(k): v for k, v in risen.items()},
                "placar": {str(key): score for key, score in scores.items()}})
        if again or not before or len(scores) != 2 or len(risen) != 1:
            return
        points = next(iter(risen.values()))
        times = times_worth(points, coins)
        if times > 1:
            self._on_bonus(BonusUpdate("first", self._battle.battle_id, times, coins=coins, points=points))

    def _note_multiplier(self, event: Any) -> None:
        """Presente que valeu mais pontos na batalha: anota só o multiplicador, sem dizer quem mandou."""
        match = getattr(event, "match_info", None)
        value, kind = _positive(getattr(match, "multiplier_value", 0)), _enum_value(getattr(match, "multiplier_type", 0))
        if self._battle is not None and (value or kind or _positive(getattr(match, "critical", 0))):
            self._on_bonus_raw("presente com multiplicador", {"presente": _positive(getattr(event, "gift_id", 0)), "tipo": kind,
                                                              "valor": value, "critico": _positive(getattr(match, "critical", 0))})

    def _learn_clock(self, event: Any, live: bool = False) -> None:
        """Diferença entre os relógios: a menor vista, porque a demora da internet só aumenta a conta."""
        sent = _source_time(event)
        if sent is not None:
            lag = self._now().timestamp() - sent.timestamp()
            self._lag = lag if self._lag is None else min(self._lag, lag)
            self._clock_sure = self._clock_sure or live

    def _is_me(self, person: Participant) -> bool:
        if self.room_id and person.room_id == self.room_id:
            return True
        return bool(person.username) and person.username.casefold() == self.live_username.casefold()

    # ------------------------------------------------------------- curtidas
    def handle_like(self, event: Any) -> None:
        if self._on_like is None or self._is_duplicate("like", _event_id(event)):
            return
        self._learn_clock(event, live=True)
        nickname, username, _ = _person(event)
        self._on_like(LikeBatch(self._now(), nickname, username, _positive(getattr(event, "count", 0)) or 1,
                                _positive(getattr(event, "total", 0)), _avatar_url(getattr(event, "user", None))))

    # ------------------------------------- seguidores, compartilhamentos, entradas
    def handle_follow(self, event: Any) -> None:
        self._activity(event, "follow")

    def handle_share(self, event: Any) -> None:
        self._activity(event, "share")

    def handle_join(self, event: Any) -> None:
        self._activity(event, "join")

    def _activity(self, event: Any, kind: str) -> None:
        event_id = _event_id(event)
        if self._on_activity is None or self._is_duplicate(kind, event_id):
            return
        nickname, username, _ = _person(event)
        if not (nickname or username):
            return
        self._on_activity(Activity(self._now(), self.session_id, self.live_username, kind, nickname, username,
                                   event_id))

    def handle_viewers(self, event: Any) -> None:
        if self._on_viewers is None:
            return
        self._learn_clock(event, live=True)
        self._on_viewers(_positive(getattr(event, "total", 0)) or 0)       # total_user é outra conta: todos que já passaram

    # ---------------------------------------------------------------- chat
    def handle_comment(self, event: Any) -> None:
        event_id = _event_id(event)
        if self._is_duplicate("chat", event_id):
            return
        nickname, username, _ = _person(event)
        self._stickers(event, [getattr(item, "emote", None) for item in getattr(event, "emotes", None) or []])
        text = _text(getattr(event, "content", ""))
        if not text:
            if not getattr(event, "emotes", None):
                return                      # evento vazio: nada a mostrar
            text = "[emote]"
        self._on_chat(ChatMessage(
            timestamp=self._now(), session_id=self.session_id, live_username=self.live_username,
            nickname=nickname, username=username, message=text,
            room_id=self.room_id, event_id=event_id, tiktok_timestamp=_source_time(event),
            identity=_identity(event),
        ))

    def handle_stickers(self, event: Any) -> None:
        """Mensagem só de figurinhas."""
        if not self._is_duplicate("sticker", _event_id(event)):
            self._stickers(event, getattr(event, "emote_list", None) or [])

    def _stickers(self, event: Any, emotes: list) -> None:
        if self._on_stickers is None:
            return
        found = tuple((_text(getattr(emote, "emote_id", "")), _image_url(getattr(emote, "image", None)))
                      for emote in emotes if _text(getattr(emote, "emote_id", "")))
        if found:
            nickname, username, _ = _person(event)
            self._on_stickers(StickersSent(self._now(), nickname, username, found))

    # ------------------------------------------------------------ presentes
    def handle_gift(self, event: Any) -> None:
        event_id = _event_id(event)
        if self._is_duplicate("gift", event_id):
            return
        nickname, username, user_key = _person(event)
        self._note_multiplier(event)
        info = getattr(event, "gift", None)
        gift_id = _positive(getattr(event, "gift_id", 0)) or _positive(getattr(info, "id", 0))
        gift = GiftReceived(
            timestamp=self._now(), session_id=self.session_id, live_username=self.live_username,
            nickname=nickname, username=username, gift_id=gift_id,
            gift_name=self._gift_name(gift_id) or _text(getattr(info, "name", "")),
            quantity=_positive(getattr(event, "repeat_count", 0)) or 1,
            # No Protobuf, "ausente" e "zero" são iguais: zero é tratado como não informado.
            diamond_unit_price=_positive(getattr(info, "diamond_count", 0)),
            room_id=self.room_id, event_id=event_id, tiktok_timestamp=_source_time(event),
            image_url=_image_url(getattr(info, "image", None)) or _image_url(getattr(info, "icon", None)),
            gift_type=_positive(getattr(info, "type", 0)),
            to_username=_text(getattr(getattr(event, "to_user", None), "display_id", "")).lstrip("@"),
            to_user_id=_positive(getattr(getattr(event, "to_user", None), "id", 0)),
            identity=_identity(event), avatar_url=_avatar_url(getattr(event, "user", None)),
        )
        ended = bool(getattr(event, "repeat_end", 0))
        gift_type = _positive(getattr(info, "type", 0))
        # Sem os dados do presente não há como saber o tipo; na dúvida, espera o
        # fim da sequência em vez de arriscar contar duas vezes.
        streakable = gift_type == 1 or gift_type is None
        if not streakable:
            self._on_gift_sent(gift)
            self._units(gift, gift.quantity)
            self._on_gift(gift)
            return

        group_id = _positive(getattr(event, "group_id", 0))
        key = (user_key, gift_id, group_id)
        if ended:
            pending = self._streaks.pop(key, None)
            if pending:
                gift = _merge(pending.gift, gift)
                self._units(gift, gift.quantity - pending.gift.quantity)
            elif group_id is None or gift.quantity > self._finished.get(key, 0):
                self._on_gift_sent(gift)    # sequência de um toque só: começo e fim juntos
                self._units(gift, gift.quantity - self._finished.get(key, 0))
            self._finish_streak(key, gift)
            return
        if gift.quantity <= self._finished.get(key, 0):
            return                          # atualização atrasada de algo já contado
        pending = self._streaks.get(key)
        if pending:
            gift = _merge(pending.gift, gift)
            self._units(gift, gift.quantity - pending.gift.quantity)
        else:
            self._on_gift_sent(gift)        # começou uma sequência
            self._units(gift, gift.quantity - self._finished.get(key, 0))
        self._streaks[key] = _Streak(gift, self._monotonic())

    def _units(self, gift: GiftReceived, added: int) -> None:
        if added > 0:
            self._on_gift_units(gift, added)

    def flush_stale_streaks(self) -> None:
        """Encerra sequências cuja confirmação final nunca chegou."""
        limit = self._monotonic() - STREAK_TIMEOUT
        for key in [k for k, s in self._streaks.items() if s.last_update <= limit]:
            self._finish_streak(key, self._streaks.pop(key).gift)

    def flush_all(self) -> None:
        """Fim da sessão: registra o que já havia sido recebido."""
        if self._battle is not None:
            self._finish_battle(self._battle)
        for key in list(self._streaks):
            self._finish_streak(key, self._streaks.pop(key).gift)

    def _finish_streak(self, key: tuple, gift: GiftReceived) -> None:
        if key[2] is not None:              # só há controle confiável com group_id
            already = self._finished.get(key, 0)
            if gift.quantity <= already:
                return
            self._finished.remember(key, gift.quantity)
            if already:
                gift = replace(gift, quantity=gift.quantity - already)
        self._on_gift(replace(gift, timestamp=self._now()))

    def _is_duplicate(self, kind: str, event_id: str | None) -> bool:
        if event_id is None:
            return False
        key = (kind, event_id)
        if key in self._seen:
            return True
        self._seen.remember(key)
        return False


def _image_url(image: Any) -> str | None:
    """Primeiro endereço https da imagem (o TikTok manda alguns espelhos)."""
    for url in getattr(image, "url_list", None) or []:
        if isinstance(url, str) and url.startswith("https://"):
            return url
    return None


def _avatar_url(user: Any) -> str | None:
    """Foto de perfil, de preferência a pequena, num formato que os navegadores abrem (HEIC não abre)."""
    found = [url for size in ("avatar_thumb", "avatar_medium", "avatar_jpg", "avatar_large")
             for url in getattr(getattr(user, size, None), "url_list", None) or []
             if isinstance(url, str) and url.startswith("https://")]
    return next((url for url in found if ".heic" not in url.lower()), None)


def _enum_value(value: Any) -> int:
    try:
        return int(getattr(value, "value", value))
    except (TypeError, ValueError):
        return 0


def _participant(wrapper: Any) -> Participant | None:
    info = getattr(getattr(wrapper, "value", None), "user", None)
    user_id = _positive(getattr(info, "user_id", 0)) or _positive(getattr(wrapper, "key", 0))
    if info is None and user_id is None:
        return None
    room = _positive(getattr(info, "room_id", 0))
    return Participant(user_id, _text(getattr(info, "nick_name", "")),
                       _text(getattr(info, "display_id", "")).lstrip("@"), str(room) if room else None, _avatar_url(info))


def _filled(new: Participant, old: Participant | None) -> Participant:
    if old is None:
        return new
    return Participant(new.user_id, new.nickname or old.nickname, new.username or old.username, new.room_id or old.room_id,
                       new.avatar_url or old.avatar_url)


def _merge(old: GiftReceived, new: GiftReceived) -> GiftReceived:
    return replace(
        new, quantity=max(old.quantity, new.quantity),
        gift_name=new.gift_name or old.gift_name, image_url=new.image_url or old.image_url,
        diamond_unit_price=new.diamond_unit_price or old.diamond_unit_price,
        nickname=new.nickname or old.nickname, username=new.username or old.username,
        avatar_url=new.avatar_url or old.avatar_url,
    )


def _positive(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _raw(event: Any) -> Any:
    try:
        return event.to_dict()
    except Exception as ex:                # só serve para conferência: nunca atrapalha o resto
        return f"não foi possível ler ({type(ex).__name__})"


def _event_id(event: Any) -> str | None:
    number = _positive(getattr(getattr(event, "common", None), "msg_id", 0))
    return str(number) if number else None


def _source_time(event: Any) -> datetime | None:
    value = _positive(getattr(getattr(event, "common", None), "create_time", 0))
    if value is None:
        return None
    seconds = value / 1000 if value > 10_000_000_000 else value
    if not 1_400_000_000 < seconds < 4_000_000_000:
        return None
    return datetime.fromtimestamp(seconds, timezone.utc).astimezone()


def _identity(event: Any) -> Identity | None:
    """Se a pessoa segue o dono da live.

    O TikTok informa isso em dois lugares, e nem sempre nos dois: o status de seguir
    nos dados da pessoa (0 = não segue, 1 = segue, 2 = vocês se seguem; é o que outras
    ferramentas usam) e a "identidade" mais nova do comentário. Vale o que vier."""
    info = getattr(event, "user_identity", None)
    user = getattr(event, "user", None)
    follow_info = getattr(user, "follow_info", None)
    status = getattr(follow_info, "follow_status", None) if follow_info is not None else None
    status = status if isinstance(status, int) else None
    fan_level, super_fan = _fan_level(user), _super_fan(user)
    if info is None and status is None and fan_level is None and not super_fan:
        return None
    try:
        moderator_badge = bool(getattr(user, "is_moderator", False))
    except Exception:
        moderator_badge = False
    return Identity(follower=bool(getattr(info, "is_follower_of_anchor", False)) or (status or 0) >= 1,
                    mutual=bool(getattr(info, "is_mutual_following_with_anchor", False)) or (status or 0) >= 2,
                    moderator=bool(getattr(info, "is_moderator_of_anchor", False)) or moderator_badge,
                    subscriber=bool(getattr(info, "is_subscriber_of_anchor", False)) or super_fan,
                    gift_giver=bool(getattr(info, "is_gift_giver_of_anchor", False)),
                    fan_level=fan_level, follow_known=info is not None or status is not None)


def _badges(user: Any, scenes: tuple[int, ...]) -> list[Any]:
    return [b for b in getattr(user, "badge_list", None) or [] if _enum_value(getattr(b, "scene_type", 0)) in scenes]


def _fan_level(user: Any) -> int | None:
    """Nível no fã-clube do dono da live (entra-se com o presente Heart Me). O TikTok informa em até três
    lugares, e nem sempre em todos. 0: fora do fã-clube ou com o selo inativo. None: não informou."""
    club = getattr(getattr(user, "fans_club", None), "data", None)
    info = getattr(user, "fans_club_info", None)
    if club is not None and _enum_value(getattr(club, "user_fans_club_status", 0)) == FAN_INACTIVE:
        return 0
    if info is not None and getattr(info, "is_sleeping", False):
        return 0
    levels = [_positive(getattr(club, "level", 0)), _positive(getattr(info, "fans_level", 0))]
    levels += [_positive(getattr(getattr(b, "privilege_log_extra", None), "level", 0))
               for b in _badges(user, (BADGE_FANS,))]
    known = [level for level in levels if level]
    if known:
        return max(known)
    # Os selos vieram, mas sem o do fã-clube: a pessoa não faz parte.
    return 0 if club is not None or info is not None or getattr(user, "badge_list", None) else None


def _super_fan(user: Any) -> bool:
    """Super fã: a assinatura mensal da live."""
    return (bool(getattr(getattr(user, "subscribe_info", None), "is_subscribed_to_anchor", False))
            or bool(_badges(user, BADGE_SUBSCRIBER)))


def _person(event: Any) -> tuple[str, str, Any]:
    """(nickname, username, chave). No protocolo atual o @username vem em display_id."""
    user = getattr(event, "user", None)
    nickname = _text(getattr(user, "nickname", ""))
    username = _text(getattr(user, "display_id", "")).lstrip("@")
    return nickname, username, _positive(getattr(user, "id", 0)) or username or nickname
