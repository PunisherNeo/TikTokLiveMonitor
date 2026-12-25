"""Vitórias de cada lado nas batalhas seguidas contra o mesmo oponente (melhor de 3, de 5…)."""
from __future__ import annotations

from models.events import BattleUpdate

BEST_OF = {3: "Melhor de 3", 5: "Melhor de 5", 7: "Melhor de 7", 0: "Só contar"}


def needed(best_of: int) -> int:
    """Vitórias para fechar a série; 0 = não fecha."""
    return best_of // 2 + 1 if best_of else 0


class BattleSeries:
    def __init__(self):
        self.mine = self.theirs = 0
        self._against: frozenset | None = None
        self._counted: set[str] = set()          # batalhas já contadas (o fim pode ser avisado duas vezes)

    def clear(self) -> None:
        self.mine = self.theirs = 0

    def decided(self, best_of: int) -> bool:
        return bool(best_of) and max(self.mine, self.theirs) >= needed(best_of)

    def follow(self, battle: BattleUpdate, best_of: int) -> bool:
        """Acompanha a batalha. Oponente novo, ou série já fechada: recomeça do zero. True se o número mudou."""
        before = self.mine, self.theirs
        if battle.phase == "start":
            against = frozenset(p.user_id or p.username.casefold() for p in battle.opponents)
            if (self._against is not None and against != self._against) or self.decided(best_of):
                self.clear()
            self._against = against
        elif battle.phase == "end" and battle.battle_id not in self._counted:
            self._counted.add(battle.battle_id)
            self.mine += battle.result == "vitoria"
            self.theirs += battle.result == "derrota"
        return before != (self.mine, self.theirs)
