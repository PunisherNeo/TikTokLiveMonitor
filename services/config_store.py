"""config.json: leitura tolerante e gravação atômica. Nunca guarda senhas ou tokens."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


@dataclass
class Config:
    last_live_username: str = ""
    theme: str = "dark"
    auto_reconnect: bool = False
    auto_scroll_chat: bool = True
    auto_scroll_gifts: bool = True
    save_history: bool = True          # versões até 1.4: vira o padrão da pergunta ao conectar
    ask_history: bool = True           # perguntar o que gravar ao conectar
    history_choices: dict = field(default_factory=dict)   # @ da live -> escolhas de gravação
    window_width: int = 1400
    window_height: int = 850
    window_maximized: bool = False
    log_expanded: bool = True
    battle_auto: bool = True
    check_updates: bool = True         # procurar versões novas no GitHub
    skipped_update: str = ""           # versão em que o usuário clicou "Depois"
    show_summary: bool = True          # abrir o resumo da live ao desconectar
    social_in_chat: bool = True        # mostrar novos seguidores e compartilhamentos no chat
    splitter_panels: list[int] = field(default_factory=list)
    splitter_log: list[int] = field(default_factory=list)


def _valid(default, value) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool) and 200 <= value <= 20000
    if isinstance(default, dict):
        return isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, dict) for k, v in value.items())
    if isinstance(default, list):
        return (isinstance(value, list) and len(value) in (0, 2)
                and all(isinstance(v, int) and v >= 0 for v in value))
    return isinstance(value, str)


class ConfigStore:
    def __init__(self, path: Path):
        self.path = path
        self.warning: str | None = None
        self.config = self._load()

    def _load(self) -> Config:
        config = Config()
        if not self.path.exists():
            return config
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError("formato inesperado")
        except (OSError, ValueError) as ex:
            self.warning = f"config.json ilegível, usando configurações padrão ({ex})"
            try:
                os.replace(self.path, self.path.with_suffix(".json.bak"))
            except OSError:
                pass
            return config
        for item in fields(Config):
            if item.name in raw and _valid(getattr(config, item.name), raw[item.name]):
                setattr(config, item.name, raw[item.name])
        if config.theme not in ("dark", "light"):
            config.theme = "dark"
        return config

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(asdict(self.config), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self.path)
