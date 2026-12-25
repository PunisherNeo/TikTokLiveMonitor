"""Pote de presentes do overlay: o que já caiu nele nesta live e quando ele enche.

Quem decide que o pote encheu é o programa (pela área que os presentes ocupam), e não a página: assim a
prévia, o OBS e uma página recém-aberta mostram sempre a mesma coisa."""
from __future__ import annotations

import math
from collections import deque
from typing import Any

FULL = {"esvaziar": "Comemorar e esvaziar", "continuar": "Continuar (os mais antigos somem)"}
ROOM = 110_000               # área que os presentes ocupam com o pote cheio (peça de 500 x 700)
MOST_AT_ONCE = 400           # presentes que caem de uma vez só; o resto conta nas moedas
ART = {f"pote-{name}.webp": f"assets/overlay/pote/{name}.webp" for name in ("tras", "frente", "fita")}


def radius(coins: int, size: int) -> float:
    """Presente mais caro cai maior: 1 moeda = 13, 100 = 27, 10.000 = 51 (com o tamanho em 100%)."""
    level = math.log10(max(1, coins))
    return round((13 + 5 * level + 1.1 * level * level) * size / 100, 1)


def space(coins: int, size: int) -> float:
    """Quanto um presente ocupa. Os grandes deixam mais vão entre eles."""
    r = radius(coins, size)
    return math.pi * r * r * (1 + r / 250)


class GiftJar:
    def __init__(self):
        self._items: deque[tuple[str, int]] = deque()        # (imagem, moedas), do mais antigo para o mais novo
        self.coins = 0                                       # moedas desde o começo da live
        self.filled = 0                                      # quantos potes já encheram

    def __len__(self) -> int:
        return len(self._items)

    def clear(self) -> None:
        self._items.clear()
        self.coins = self.filled = 0

    def _used(self, size: int) -> float:
        return sum(space(coins, size) for _image, coins in self._items)

    def add(self, image: str, coins: int, units: int, config) -> list[dict[str, Any]]:
        """Presentes novos. Devolve os avisos para a página, em ordem."""
        size, empties = config.overlay_jar_size, config.overlay_jar_full != "continuar"
        self.coins += coins * units
        r = radius(coins, size)
        area, used = space(coins, size), self._used(size)
        messages: list[dict[str, Any]] = []
        falling = removed = 0

        def close(full: bool) -> None:
            nonlocal falling, removed
            messages.append({"img": image, "r": r, "n": falling, "drop": removed, "full": full, "coins": self.coins,
                             "filled": self.filled})
            falling = removed = 0
        for _ in range(min(units, MOST_AT_ONCE)):
            self._items.append((image, coins))
            falling += 1
            used += area
            if empties and used >= ROOM:
                self._items.clear()
                self.filled += 1
                used = 0.0
                close(True)
            while not empties and used > ROOM and len(self._items) > 1:
                _old, worth = self._items.popleft()
                used -= space(worth, size)
                removed += 1
        if falling:
            close(False)
        return messages

    def fit(self, config) -> None:
        """O tamanho mudou: se não cabe mais tudo, saem os mais antigos."""
        used = self._used(config.overlay_jar_size)
        while self._items and used > ROOM:
            _image, coins = self._items.popleft()
            used -= space(coins, config.overlay_jar_size)

    def snapshot(self, config) -> dict[str, Any]:
        """O pote inteiro, para a página que acabou de abrir."""
        images: dict[str, int] = {}
        items = [[images.setdefault(image, len(images)), radius(coins, config.overlay_jar_size)]
                 for image, coins in self._items]
        return {"images": list(images), "items": items, "coins": self.coins, "filled": self.filled}

    # ---- para continuar a live depois de uma queda
    def dump(self) -> dict[str, Any]:
        return {"items": [list(item) for item in self._items], "coins": self.coins, "filled": self.filled}

    def restore(self, raw: dict[str, Any]) -> None:
        self.clear()
        try:
            self._items.extend((str(image), int(coins)) for image, coins in raw.get("items", []))
            self.coins, self.filled = int(raw.get("coins", 0)), int(raw.get("filled", 0))
        except (TypeError, ValueError, AttributeError):
            self.clear()


def jar_state(config) -> dict[str, Any]:
    return {"title": config.overlay_jar_title.strip() or "Pote de presentes", "total": config.overlay_jar_total,
            "cat": config.overlay_jar_cat, "hue": config.overlay_jar_hue}
