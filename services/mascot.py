"""Mascote do overlay: o que ele veste, as expressões e como reage ao que acontece na live."""
from __future__ import annotations

import math
import random
import re
from typing import Any

from services.mascot_rig import PIECES

FOLDER = "assets/overlay/mascote"
# parte do corpo -> (nome, itens). A ordem aqui é a da tela.
SLOTS: dict[str, tuple[str, dict[str, str]]] = {
    "cabeca": ("Cabeça", {"festa": "Chapéu de festa", "natal": "Gorro de Natal", "coroa": "Coroa", "bone": "Boné",
                          "bruxa": "Chapéu de bruxa", "cartola": "Cartola", "fones": "Fones", "laco": "Laço",
                          "flores": "Coroa de flores", "capacete": "Capacete tático",
                          "capacete-orelhas": "Capacete com orelhas", "pirata": "Chapéu de pirata"}),
    "rosto": ("Rosto", {"escuros": "Óculos escuros", "redondos": "Óculos redondos", "coracoes": "Óculos de coração",
                        "estrelas": "Óculos de estrela", "balaclava": "Balaclava", "tapaolho": "Tapa-olho"}),
    "pescoco": ("Pescoço", {"borboleta": "Gravata-borboleta", "guizo": "Coleira com guizo", "cachecol": "Cachecol",
                            "bandana": "Bandana", "medalha": "Medalha"}),
    "roupa": ("Roupa", {"moletom": "Moletom", "sueter": "Suéter de corações", "camisa": "Camisa 10",
                        "smoking": "Smoking", "pirata": "Casaco de pirata"}),
    "costas": ("Costas", {"capa": "Capa de herói", "asas": "Asas de anjo"}),
}
# Cor principal de cada item no desenho: é ela que vira a cor escolhida. "" = de várias cores, tinge tudo.
TINTS = {
    "cabeca": {"festa": "#455bad", "natal": "#d03641", "coroa": "#d6a94f", "bone": "#e25063", "bruxa": "#865fc6",
               "cartola": "#b24471", "fones": "#eb82b4", "laco": "#e074a3", "flores": "",
               "capacete": "#404044", "capacete-orelhas": "#404044", "pirata": "#6a5894"},
    "rosto": {"escuros": "#e7c064", "redondos": "#e9c061", "coracoes": "#f276aa", "estrelas": "#f5d56f",
              "balaclava": "#242429", "tapaolho": "#5d4b7d"},
    "pescoco": {"borboleta": "#b7812d", "guizo": "#bf5353", "cachecol": "#bd3e50", "bandana": "#3576c3", "medalha": "#3a6dda"},
    "roupa": {"moletom": "#c497e8", "sueter": "#d53d50", "camisa": "#f4d82d", "smoking": "#51649a", "pirata": "#ad2850"},
    "costas": {"capa": "#df323f", "asas": "#dddee8"},
}
FACES = {"normal": "Normal", "feliz": "Feliz", "festa": "Comemorando", "apaixonado": "Apaixonado",
         "piscadinha": "Piscadinha", "pedinte": "Pedinte", "surpreso": "Surpreso", "triste": "Triste", "bravo": "Bravo",
         "dormindo": "Dormindo"}
# O que ele faz sozinho quando está parado -> (nome na tela, duração em segundos, a mesma de MANIA em services/mascot_rig.py)
HABITS = {"celular": ("Curtir a live no celular", 12.6), "pao": ("Amassar pãozinho", 9.6), "lambe": ("Lamber a patinha", 11.4), "esfrega": ("Esfregar a cabeça", 7.4),
          "espreguica": ("Espreguiçar e bocejar", 6.6), "vagalume": ("Caçar um vaga-lume", 11.6),
          "rabo": ("Vigiar o próprio rabo", 7.2), "beijinho": ("Piscada lenta", 6.4), "pesca": ("Pescar de sono", 9.4),
          "sacode": ("Sacudir a cabeça", 3.0)}
# Poderes da batalha usados a favor da live -> (nome na tela, duração em segundos, a mesma de PODER em services/mascot_rig.py,
# texto do balão, segunda linha do balão)
POWERS = {"luva": ("Luva", 7.7, "{name} mandou a luva!", "Presente pode valer 5x"),
          "nevoa": ("Névoa", 8.9, "{name} mandou a névoa!", "O rival não vê nossos pontos"),
          "raio": ("Raio (boosters)", 6.9, "{name} mandou o raio!", "Pontos turbinados"),
          "musica": ("Impulso musical", 9.3, "{name} mandou o impulso musical!", "Solta o som!"),
          "martelo": ("Martelo", 7.9, "{name} mandou o martelo!", "Toma, adversário!")}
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
         "Pirata": _look(cabeca="pirata", rosto="tapaolho", roupa="pirata"),
         "Pop star": _look(cabeca="laco", rosto="estrelas", pescoco="bandana")}


def art() -> dict[str, str]:
    """Imagens que o servidor do overlay pode entregar: nome no link -> arquivo."""
    names = ["parado-corpo", "parado-cabeca", "costas-capa-frente", "capacete-so-orelhas"]
    names += [f"{slot}-{item}" for slot, (_name, items) in SLOTS.items() for item in items]
    return ({f"m-{name}.webp": f"{FOLDER}/{name}.webp" for name in names}
            | {f"m2-{name}.webp": f"{FOLDER}/v2/{name}.webp" for name in PIECES})


def thumbnail(name: str) -> str:
    return f"{FOLDER}/mini/{name}.webp"


def face_thumbnail(face: str) -> str:
    return thumbnail(f"v2-{face}")


def clean_look(raw: Any) -> dict[str, dict[str, Any]]:
    """Só o que existe de verdade: o arquivo de configurações pode ter vindo de outra versão."""
    look = {}
    for slot, (_name, items) in SLOTS.items():
        chosen = raw.get(slot) if isinstance(raw, dict) else None
        if isinstance(chosen, dict) and chosen.get("item") in items:
            hue = chosen.get("hue")
            look[slot] = {"item": chosen["item"], "hue": hue % 360 if type(hue) is int else 0}
            color = chosen.get("color")
            if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                look[slot] |= {"hue": 0, "color": color.lower()}
    return look


def item_color(slot: str, worn: dict[str, Any]) -> str:
    """A cor em que o item aparece: a escolhida, ou a do desenho (girada, nos visuais sorteados e nos antigos)."""
    if worn.get("color"):
        return worn["color"]
    base = TINTS[slot][worn["item"]] or "#eea379"
    r, g, b = (int(base[i:i + 2], 16) for i in (1, 3, 5))
    c, s = math.cos(math.radians(worn["hue"])), math.sin(math.radians(worn["hue"]))    # a conta do hue-rotate do navegador
    rows = ((.213 + c * .787 - s * .213, .715 - c * .715 - s * .715, .072 - c * .072 + s * .928),
            (.213 - c * .213 + s * .143, .715 + c * .285 + s * .14, .072 - c * .072 - s * .283),
            (.213 - c * .213 - s * .787, .715 - c * .715 + s * .715, .072 + c * .928 + s * .072))
    return "#" + "".join(f"{round(min(255, max(0, x * r + y * g + z * b))):02x}" for x, y, z in rows)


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
            "key": key} | ({"result": True} if event in BATTLE_EVENTS.values() else {})


def habits_on(config) -> list[str]:
    """As manias ligadas. Só as desligadas ficam guardadas: uma mania nova já chega ligada."""
    off = config.mascot_habits_off if isinstance(config.mascot_habits_off, list) else []
    return [key for key in HABITS if key not in off]


def habit(key: str) -> dict[str, Any]:
    """Uma mania pedida na hora, no botão de tocar."""
    return {"face": key, "text": "", "detail": "", "seconds": HABITS[key][1], "key": "", "habit": True}


def powers_on(config) -> list[str]:
    off = config.mascot_powers_off if isinstance(config.mascot_powers_off, list) else []
    return [key for key in POWERS if key not in off]


def power(config, key: str, name: str = "", multiple: int = 0, test: bool = False) -> dict[str, Any] | None:
    """A cena de um poder da batalha, ou None se ele não reage a esse. Passa na frente das outras e é mostrada inteira."""
    if key not in POWERS or not test and key not in powers_on(config):
        return None
    _name, seconds, text, detail = POWERS[key]
    text = text.format(name=name or "Alguém") if config.mascot_bubble else ""
    return {"face": key, "text": text, "detail": (f"Valendo {multiple}x" if multiple else detail) if text else "",
            "seconds": seconds, "key": "", "power": True}


def mascot_state(config) -> dict[str, Any]:
    look = clean_look(config.mascot_look)
    for slot, worn in look.items():
        if "color" in worn:
            worn["base"] = TINTS[slot][worn["item"]]
    return {"look": look, "sleep": config.mascot_sleep, "habits": habits_on(config), "every": config.mascot_habit_minutes * 60}
