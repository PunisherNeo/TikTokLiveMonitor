"""Sons dos alertas do overlay: um para cada tipo, ou o som genérico."""
from __future__ import annotations

from pathlib import Path

from services.interactions import InteractionStore
from services.paths import resource_path

KINDS = {"gift": "Presente", "follow": "Novo seguidor", "share": "Compartilhamento"}
FACTORY, GENERIC, SILENT = "padrao", "generico", "nenhum"      # o resto é um áudio da pasta interacoes
FACTORY_FILE = "assets/sons/alerta.mp3"


class AlertSounds:
    def __init__(self, config, store: InteractionStore):
        self._config, self._store = config, store

    def choice(self, kind: str) -> str:
        return getattr(self._config, f"overlay_sound_{kind}")

    def _file(self, choice: str) -> Path | None:
        """Só aceita áudios de dentro da pasta de interações (o config.json pode ter sido editado)."""
        folder = self._store.folder.resolve()
        path = (folder / choice).resolve()
        return path if path.is_relative_to(folder) and path.is_file() else None

    def path(self, kind: str) -> Path | None:
        """O áudio desse tipo de alerta. Se o arquivo escolhido sumiu, vale o de fábrica."""
        choice = self.choice(kind)
        if choice == GENERIC and kind != "generic":
            choice = self.choice("generic")
        if choice == SILENT:
            return None
        found = None if choice in (FACTORY, GENERIC, "") else self._file(choice)
        return found or resource_path(FACTORY_FILE)

    @property
    def volume(self) -> float:
        return self._config.overlay_sound_volume / 100

    def options(self, kind: str) -> list[tuple[str, str]]:
        """(nome, valor) para a lista de escolha."""
        items = [("Sino (padrão)", FACTORY)] if kind == "generic" else [("Som genérico", GENERIC),
                                                                        ("Sino (padrão)", FACTORY)]
        items.append(("Sem som", SILENT))
        names = []
        for path in self._store.library()[:300]:
            names.append((path.stem, path.relative_to(self._store.folder).as_posix()))
        current = self.choice(kind)
        if current not in {value for _name, value in items + names} and self._file(current):
            names.append((Path(current).stem, current))
        return items + names

    def add(self, source: Path) -> str:
        return self._store.import_audio(source)
