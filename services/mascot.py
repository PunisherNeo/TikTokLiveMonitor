"""Mascote do overlay: o que ele veste, as expressões e como reage ao que acontece na live."""
from __future__ import annotations

import random
from typing import Any

from services.mascot_rig import PIECES

FOLDER = "assets/overlay/mascote"
# O V2 é o gatinho articulado (services/mascot_rig.py); o V1, o de imagens (services/mascot_page.py).
VERSIONS = {"v2": "Mascote V2", "v1": "Mascote V1"}
# parte do corpo -> (nome, itens). A ordem aqui é a da tela.
SLOTS: dict[str, tuple[str, dict[str, str]]] = {
    "cabeca": ("Cabeça", {"festa": "Chapéu de festa", "natal": "Gorro de Natal", "coroa": "Coroa", "bone": "Boné",
                          "bruxa": "Chapéu de bruxa", "cartola": "Cartola", "fones": "Fones", "laco": "Laço",
                          "flores": "Coroa de flores"}),
    "rosto": ("Rosto", {"escuros": "Óculos escuros", "redondos": "Óculos redondos", "coracoes": "Óculos de coração",
                        "estrelas": "Óculos de estrela"}),
    "pescoco": ("Pescoço", {"borboleta": "Gravata-borboleta", "guizo": "Coleira com guizo", "cachecol": "Cachecol",
                            "bandana": "Bandana", "medalha": "Medalha"}),
    "roupa": ("Roupa", {"moletom": "Moletom", "sueter": "Suéter de corações", "camisa": "Camisa 10",
                        "smoking": "Smoking"}),
    "costas": ("Costas", {"capa": "Capa de herói", "asas": "Asas de anjo"}),
}
FACES = {"normal": "Normal", "feliz": "Feliz", "festa": "Comemorando", "apaixonado": "Apaixonado",
         "piscadinha": "Piscadinha", "surpreso": "Surpreso", "triste": "Triste", "bravo": "Bravo",
         "dormindo": "Dormindo"}
# acontecimento -> (nome na tela, expressão de fábrica, texto do balão, segunda linha do balão)
EVENTS = {"gift": ("Presente", "feliz", "Valeu, {name}!", ""),
          "big": ("Presente grande", "festa", "UAU! Valeu, {name}!", ""),
          "follow": ("Novo seguidor", "apaixonado", "Oi, {name}!", "Que bom ter você aqui"),
          "share": ("Compartilhamento", "piscadinha", "Valeu, {name}!", "Compartilhou a live"),
          "goal": ("Meta batida", "festa", "Batemos a meta!", ""),
          "jar": ("Pote cheio", "festa", "Enchemos o pote!", ""),
          "start": ("Começo de batalha", "bravo", "Bora pra batalha!", ""),
          "win": ("Vitória na batalha", "festa", "Ganhamos a batalha!", ""),
          "lose": ("Derrota na batalha", "triste", "Essa não deu...", "Bora pra próxima!"),
          "tie": ("Empate na batalha", "surpreso", "Empatou!", "")}
SECONDS = {"gift": 5, "big": 7, "goal": 8, "jar": 7, "win": 10, "lose": 8}
BATTLE_EVENTS = {"vitoria": "win", "derrota": "lose", "empate": "tie"}


def _look(**items: str) -> dict[str, dict[str, Any]]:
    return {slot: {"item": item, "hue": 0} for slot, item in items.items()}


READY = {"Natural": {},
         "Natal": _look(cabeca="natal", pescoco="guizo", roupa="sueter"),
         "Ano Novo": _look(cabeca="festa", pescoco="borboleta"),
         "Gamer": _look(cabeca="fones", roupa="moletom"),
         "Super-herói": _look(rosto="escuros", costas="capa"),
         "Gala": _look(cabeca="cartola", pescoco="borboleta", roupa="smoking"),
         "Realeza": _look(cabeca="coroa", pescoco="medalha", costas="capa"),
         "Craque": _look(cabeca="bone", pescoco="medalha", roupa="camisa"),
         "Bruxinho": _look(cabeca="bruxa", rosto="redondos", pescoco="cachecol"),
         "Anjinho": _look(cabeca="flores", costas="asas"),
         "Pop star": _look(cabeca="laco", rosto="estrelas", pescoco="bandana")}


def art() -> dict[str, str]:
    """Imagens que o servidor do overlay pode entregar: nome no link -> arquivo."""
    names = [f"cara-{face}" for face in FACES] + ["rabo", "corpo", "olhos-fechados", "costas-capa-frente"]
    names += [f"{slot}-{item}" for slot, (_name, items) in SLOTS.items() for item in items]
    return ({f"m-{name}.webp": f"{FOLDER}/{name}.webp" for name in names}
            | {f"m2-{name}.webp": f"{FOLDER}/v2/{name}.webp" for name in PIECES})


def thumbnail(name: str) -> str:
    return f"{FOLDER}/mini/{name}.webp"


def face_thumbnail(face: str, version: str) -> str:
    return thumbnail(f"cara-{face}" if version == "v1" else f"v2-{face}")


def valid_version(version: str) -> str:
    return version if version in VERSIONS else "v2"


def clean_look(raw: Any) -> dict[str, dict[str, Any]]:
    """Só o que existe de verdade: o arquivo de configurações pode ter vindo de outra versão."""
    look = {}
    for slot, (_name, items) in SLOTS.items():
        chosen = raw.get(slot) if isinstance(raw, dict) else None
        if isinstance(chosen, dict) and chosen.get("item") in items:
            hue = chosen.get("hue")
            look[slot] = {"item": chosen["item"], "hue": hue % 360 if type(hue) is int else 0}
    return look


def random_look() -> dict[str, dict[str, Any]]:
    look = {}
    for slot, (_name, items) in SLOTS.items():
        if random.random() < (.9 if slot == "cabeca" else .3 if slot == "costas" else .6):
            look[slot] = {"item": random.choice(list(items)), "hue": random.choice((0, 0, random.randrange(360)))}
    return look


def face_for(config, event: str) -> str:
    """A expressão escolhida para o acontecimento; "" = não reage."""
    chosen = config.mascot_reactions.get(event, {}).get("face", EVENTS[event][1])
    return chosen if chosen in FACES or chosen == "" else EVENTS[event][1]


def reaction(config, event: str, name: str = "", detail: str = "", key: str = "") -> dict[str, Any] | None:
    """O que mandar para a página, ou None se ele não reage a isso."""
    face = face_for(config, event)
    if not face:
        return None
    text = EVENTS[event][2].format(name=name) if config.mascot_bubble else ""
    return {"face": face, "text": text, "detail": (detail or EVENTS[event][3]) if text else "", "seconds": SECONDS.get(event, 6),
            "key": key}


def mascot_state(config) -> dict[str, Any]:
    return {"look": clean_look(config.mascot_look), "sleep": config.mascot_sleep,
            "version": valid_version(config.mascot_version)}
