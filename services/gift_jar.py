"""Pote de presentes do overlay: o que já caiu nele nesta live e quando ele enche.

Quem decide que o pote encheu é o programa (pela área que os presentes ocupam), e não a página: assim a
prévia, o OBS e uma página recém-aberta mostram sempre a mesma coisa."""
from __future__ import annotations

import itertools
import math
import re
from collections import deque
from typing import Any

FULL = {"esvaziar": "Comemorar e esvaziar", "transbordar": "Transbordar para fora",
        "continuar": "Continuar (os mais antigos somem)"}
ROOM = 110_000               # área que os presentes ocupam com o pote cheio (peça de 500 x 700)
BRIM = 140_000               # no modo transbordar: até a borda, quando os novos começam a cair para fora
FLOOR = 25_000               # e quanto cabe no chão, dos lados do pote
NOTICE_COLOR = "#FFD35C"
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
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
        self._outside: deque[tuple[str, int]] = deque()      # os que transbordaram e ainda estão no chão

    def __len__(self) -> int:
        return len(self._items) + len(self._outside)

    def clear(self) -> None:
        self._items.clear()
        self._outside.clear()
        self.coins = self.filled = 0

    def _used(self, size: int) -> float:
        return sum(space(coins, size) for _image, coins in self._items)

    def add(self, image: str, coins: int, units: int, config) -> list[dict[str, Any]]:
        """Presentes novos. Devolve os avisos para a página, em ordem."""
        size, over = config.overlay_jar_size, config.overlay_jar_full == "transbordar"
        empties = not over and config.overlay_jar_full != "continuar"
        self.coins += coins * units
        r = radius(coins, size)
        area, used = space(coins, size), self._used(size)
        messages: list[dict[str, Any]] = []
        falling = removed = 0

        def close(full: bool) -> None:
            nonlocal falling, removed
            messages.append({"img": image, "r": r, "n": falling, "drop": removed, "full": full, "over": full and over,
                             "coins": self.coins, "filled": self.filled})
            falling = removed = 0
        for _ in range(min(units, MOST_AT_ONCE)):
            falling += 1
            if over and used + area > BRIM:
                first = not self._outside
                self._outside.append((image, coins))
                if first:                                    # comemora uma vez, quando o primeiro cai para fora
                    self.filled += 1
                    close(True)
                continue
            self._items.append((image, coins))
            used += area
            if empties and used >= ROOM:
                self._items.clear()
                self.filled += 1
                used = 0.0
                close(True)
            while not empties and not over and used > ROOM and len(self._items) > 1:
                _old, worth = self._items.popleft()
                used -= space(worth, size)
                removed += 1
        if falling:
            close(False)
        self._sweep(size)
        return messages

    def _sweep(self, size: int) -> None:
        """No chão cabe um tanto: os primeiros que caíram vão sumindo."""
        used = sum(space(coins, size) for _image, coins in self._outside)
        while used > FLOOR and len(self._outside) > 1:
            _image, coins = self._outside.popleft()
            used -= space(coins, size)

    def almost_full(self, samples: list[tuple[str, int]], config) -> None:
        """Completa o pote quase até a borda com exemplos (só na prévia)."""
        size, used, cheap = config.overlay_jar_size, self._used(config.overlay_jar_size), sorted(samples, key=lambda s: s[1])[:12]
        for image, coins in itertools.cycle(cheap):
            used += space(coins, size)
            if used > BRIM * .96:
                break
            self._items.append((image, coins))

    def fit(self, config) -> None:
        """O tamanho ou o jeito de encher mudou: se não cabe mais tudo, saem os mais antigos."""
        size, over = config.overlay_jar_size, config.overlay_jar_full == "transbordar"
        used = self._used(size)
        while self._items and used > (BRIM if over else ROOM):
            _image, coins = self._items.popleft()
            used -= space(coins, size)
        if over:
            self._sweep(size)
        else:
            self._outside.clear()

    def snapshot(self, config) -> dict[str, Any]:
        """O pote inteiro, para a página que acabou de abrir."""
        images: dict[str, int] = {}
        items, outside = ([[images.setdefault(image, len(images)), radius(coins, config.overlay_jar_size)]
                           for image, coins in pile] for pile in (self._items, self._outside))
        return {"images": list(images), "items": items, "outside": outside, "coins": self.coins, "filled": self.filled}

    # ---- para continuar a live depois de uma queda
    def dump(self) -> dict[str, Any]:
        return {"items": [list(item) for item in self._items], "outside": [list(item) for item in self._outside],
                "coins": self.coins, "filled": self.filled}

    def restore(self, raw: dict[str, Any]) -> None:
        self.clear()
        try:
            self._items.extend((str(image), int(coins)) for image, coins in raw.get("items", []))
            self._outside.extend((str(image), int(coins)) for image, coins in raw.get("outside", []))
            self.coins, self.filled = int(raw.get("coins", 0)), int(raw.get("filled", 0))
        except (TypeError, ValueError, AttributeError):
            self.clear()


def notice_color(text: str) -> str:
    return text if _COLOR.match(text or "") else NOTICE_COLOR


def jar_state(config) -> dict[str, Any]:
    return {"title": config.overlay_jar_title.strip() or "Pote de presentes", "total": config.overlay_jar_total,
            "cat": config.overlay_jar_cat, "hue": config.overlay_jar_hue, "mode": config.overlay_jar_full,
            "notice": config.overlay_jar_notice.strip()[:40] or "Pote cheio!",
            "notice_font": config.overlay_jar_notice_font[:60] or "Fredoka",
            "notice_color": notice_color(config.overlay_jar_notice_color)}
