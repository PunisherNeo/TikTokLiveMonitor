"""Poderes da batalha (luva, névoa, booster, impulso musical e martelo): qual foi usado, por quem e a favor de quem."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from TikTokLiveProto.v3.webcast.model.message import UseTop3Card

from services.battle_bonus import BOOSTS

# BattleCardMsgType -> (campo da mensagem, animação do mascote). Vistos de verdade: 2 e 11. O 8 (onda) é um palpite para o
# impulso musical; o 7 (poção) e os que o TikTok criar depois só valem se o nome disser o que são.
CARDS = {2: ("use_critical_strike_card", "luva"), 3: ("use_smoke_card", "nevoa"), 6: ("use_special_effect_card", "martelo"),
         7: ("use_potion_card", ""), 8: ("use_wave_card", "musica"), 10: ("use_top2_card", "raio"),
         11: ("use_top3_card", "raio"), 12: ("use_vault_glove_card", "luva")}
NOT_POWERS = (0, 1, 4, 5, 9)          # guia, aviso de quem ganhou, tempo extra (sem animação) e o fim de um efeito
WORDS = (("musica", ("song", "music", "singing")), ("martelo", ("hammer", "stun")), ("nevoa", ("mist", "smoke")),
         ("luva", ("glove", "crit")))


@dataclass(frozen=True)
class PowerUse:
    kind: str                 # a animação: luva, nevoa, raio, musica ou martelo
    battle_id: str
    helped: int               # ID do criador que ganhou o poder (0: não veio)
    who: str = ""
    multiple: int = 0         # quanto o booster multiplica, quando se sabe


def _number(value: Any) -> int:
    try:
        return max(0, int(getattr(value, "value", value) or 0))
    except (TypeError, ValueError):
        return 0


def _new_card(event: Any) -> Any:
    """Um poder criado depois da biblioteca: o conteúdo fica nos campos desconhecidos, no mesmo formato dos boosters."""
    data = getattr(event, "_unknown_fields", b"") or b""
    at = 0

    def varint() -> int:
        nonlocal at
        value = shift = 0
        while True:
            byte = data[at]
            at += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    try:
        while at < len(data):
            wire = varint() & 7
            if wire == 2:
                size = varint()
                chunk = data[at:at + size]
                at += size
                try:
                    card = UseTop3Card.parse(chunk)
                except Exception:
                    continue
                if _helped(card):
                    return card
            elif wire == 0:
                varint()
            else:
                at += {1: 8, 5: 4}[wire]
    except (IndexError, KeyError):            # cortado ou de outro jeito: fica sem animação
        pass
    return None


def _info(card: Any) -> Any:
    """Nome, imagem e quem mandou. Nos boosters e na luva do cofre isso vem um nível mais para dentro."""
    info = getattr(card, "card_info", None)
    return getattr(info, "common", None) or info


def _helped(card: Any) -> int:
    for pair in getattr(card, "affected_anchor_pairs", None) or []:       # martelo: de quem partiu, e não quem levou
        if _number(getattr(pair, "source_anchor_id", 0)):
            return _number(pair.source_anchor_id)
    return _number(getattr(_info(card), "to_anchor_id", 0)) or _number(getattr(card, "anchor_id", 0))


def read_power(event: Any) -> PowerUse | None:
    """O poder que alguém acabou de usar, ou None se a mensagem é outra coisa ou não tem animação."""
    number = _number(getattr(event, "msg_type", 0))
    if number in NOT_POWERS:
        return None
    field, kind = CARDS.get(number, ("", ""))
    card = getattr(event, field, None) if field else _new_card(event)
    if card is None or getattr(card, "community_heart_me_info", None) is not None:       # efeito do Coração em Mim: não é o martelo
        return None
    info = _info(card)
    name = f"{getattr(info, 'card_name_key', '')} {getattr(getattr(info, 'card_image', None), 'uri', '')}".casefold()
    kind = next((power for power, words in WORDS if any(word in name for word in words)), kind)
    if not kind:
        return None
    user = getattr(getattr(info, "send_user", None), "user", None)
    return PowerUse(kind, str(_number(getattr(event, "battle_id", 0)) or ""), _helped(card),
                    str(getattr(user, "nick_name", "") or getattr(user, "display_id", "") or ""), BOOSTS.get(number - 8, 0))
