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
    # Leitura do chat em voz alta
    tts_enabled: bool = False
    tts_prefix: str = "!"              # só mensagens que começam com isso ("" = todas)
    tts_everyone: bool = True          # False: só os grupos abaixo (basta estar em um deles)
    tts_followers: bool = True
    tts_superfans: bool = False
    tts_fans: bool = False             # fã-clube (Heart Me) a partir do nível abaixo
    tts_fan_level: int = 1
    tts_read_name: bool = True         # "Ana: …"
    tts_voice: str = ""                # "win:Microsoft Maria…" ou "piper:pt_BR-faber-medium"
    tts_speed: int = 100               # % da velocidade normal
    tts_volume: int = 80
    tts_max_chars: int = 150
    tts_skip_blocked: bool = True      # não ler quem está como "Banido" na lista de alerta
    # Overlay para OBS / TikTok LIVE Studio
    overlay_enabled: bool = False
    overlay_port: int = 8777
    overlay_alert_min: int = 1         # moedas do presente (ou combo) para mostrar o alerta
    overlay_alert_seconds: int = 5
    overlay_alert_follow: bool = True
    overlay_alert_share: bool = False
    overlay_top_count: int = 3
    overlay_top_photos: bool = True    # foto de perfil ao lado do nome
    overlay_likes_count: int = 3       # ranking de curtidas
    overlay_likes_photos: bool = True
    overlay_likes_in_all: bool = False  # mostrar também na peça "Tudo junto"
    overlay_goal_kind: str = "diamonds"
    overlay_goal_target: int = 1000
    overlay_goal_title: str = ""       # vazio: "Meta de moedas", conforme o que conta
    overlay_goal_repeat: bool = False
    overlay_color: str = "#22D3EE"
    overlay_theme: str = "padrao"
    overlay_cats: bool = True          # os gatinhos dos estilos (o mascote e o do pote têm a opção deles)
    overlay_color_before: str = ""     # a cor escolhida antes de entrar no estilo Ano Novo, que é sempre dourado
    overlay_sound: bool = True         # tocar um som quando o alerta aparece
    overlay_sound_volume: int = 80
    overlay_sound_generic: str = "padrao"
    overlay_sound_gift: str = "generico"
    overlay_sound_follow: str = "generico"
    overlay_sound_share: str = "generico"
    # Pote de presentes (services/gift_jar.py)
    overlay_jar_title: str = ""        # vazio: "Pote de presentes"
    overlay_jar_size: int = 100        # % do tamanho dos presentes
    overlay_jar_min: int = 1           # moedas do presente para cair no pote
    overlay_jar_full: str = "esvaziar"      # services/gift_jar.py: FULL
    overlay_jar_notice: str = ""       # vazio: "Pote cheio!"
    overlay_jar_notice_font: str = "Fredoka"
    overlay_jar_notice_color: str = "#FFD35C"
    overlay_jar_total: bool = True     # mostrar moedas e potes cheios
    overlay_jar_cat: bool = True       # o gatinho ao lado, com a roupa do mascote
    overlay_jar_hue: int = 0           # cor da fita
    # Placar da batalha (services/battle_page.py)
    overlay_battle_layout: str = "fotos"    # services/overlay.py: BATTLE_LAYOUTS
    overlay_battle_names: bool = False
    overlay_battle_mine: str = "#FF4F7B"    # cor do aro e dos ganhos de cada lado
    overlay_battle_rival: str = "#38B6FF"
    overlay_battle_hold: int = 10           # segundos na tela depois que a batalha acaba; 0 = até a próxima
    overlay_battle_wins: bool = False       # vitórias de cada lado contra o mesmo oponente
    overlay_battle_best_of: int = 3         # services/battle_series.py: BEST_OF
    overlay_neon_show: str = "duas"         # services/overlay.py: NEON_SHOW
    overlay_neon_count: int = 10
    overlay_neon_font: str = "Tilt Neon"
    overlay_neon_gifters: str = "#FF3DA5"   # cor de cada painel
    overlay_neon_likes: str = "#22E0FF"
    overlay_neon_names: str = "#FFFFFF"     # branco: o nome brilha na cor do painel
    overlay_neon_speed: int = 100           # %
    overlay_neon_back: int = 70             # fundo escuro, em %
    overlay_neon_values: bool = True        # moedas e curtidas ao lado do nome
    overlay_neon_frame: bool = True         # o tubo em volta
    # Mascote do overlay (services/mascot.py)
    mascot_look: dict = field(default_factory=dict)         # parte do corpo -> {"item", "hue"}
    mascot_looks: dict = field(default_factory=dict)        # visuais salvos pelo usuário: nome -> look
    mascot_reactions: dict = field(default_factory=dict)    # acontecimento -> {"face"}
    mascot_bubble: bool = True
    mascot_big_gift: int = 100         # moedas para contar como presente grande
    mascot_sleep: int = 5              # minutos sem novidade até dormir; 0 = nunca
    mascot_habits_off: list = field(default_factory=list)   # manias desligadas (services/mascot.py: HABITS)
    mascot_habit_minutes: int = 2      # minutos entre uma mania e outra
    mascot_powers_off: list = field(default_factory=list)   # poderes da batalha a que ele não reage (services/mascot.py: POWERS)
    goals_daily: bool = False          # guardar e zerar o placar das metas todo dia
    goals_daily_time: str = "06:00"
    goals_daily_from: str = ""         # não zera por um horário anterior a este momento
    battle_disconnect: bool = True     # sair da live do adversário 1 minuto depois do fim da batalha
    resume_minutes: int = 180          # até quanto tempo depois oferecer continuar a mesma live (0 = nunca)
    splitter_panels: list[int] = field(default_factory=list)
    splitter_log: list[int] = field(default_factory=list)


RANGES = {"tts_speed": (50, 200), "tts_volume": (0, 100), "tts_max_chars": (20, 500), "tts_fan_level": (1, 50), "mascot_big_gift": (1, 100_000), "mascot_sleep": (0, 120), "mascot_habit_minutes": (1, 120),
          "overlay_jar_size": (70, 200), "overlay_jar_min": (1, 50_000), "overlay_jar_hue": (0, 359), "overlay_battle_hold": (0, 120), "overlay_battle_best_of": (0, 7),
          "overlay_neon_count": (1, 20), "overlay_neon_speed": (30, 300), "overlay_neon_back": (0, 100),
          "overlay_port": (80, 65535), "overlay_alert_min": (1, 50000), "overlay_alert_seconds": (2, 20),
          "overlay_top_count": (1, 10), "overlay_likes_count": (1, 10), "overlay_sound_volume": (0, 100), "overlay_goal_target": (1, 100_000_000),
          "resume_minutes": (0, 1440)}


def _valid(default, value, name: str = "") -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        low, high = RANGES.get(name, (200, 20000))
        return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
    if isinstance(default, dict):
        return isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, dict) for k, v in value.items())
    if isinstance(default, list):
        if not name.startswith("splitter_"):
            return isinstance(value, list) and all(isinstance(v, str) for v in value)
        return (isinstance(value, list) and len(value) in (0, 2)
                and all(isinstance(v, int) and v >= 0 for v in value))
    return isinstance(value, str)


# Saíram do menu e ficam sempre ligadas: um "desligado" salvo por uma versão antiga não vale mais.
ALWAYS_ON = {"auto_scroll_chat", "auto_scroll_gifts", "check_updates", "show_summary", "battle_disconnect"}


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
            if item.name in raw and item.name not in ALWAYS_ON and _valid(getattr(config, item.name), raw[item.name], item.name):
                setattr(config, item.name, raw[item.name])
        seconds = raw.get("mascot_habit_every")                        # na 1.45.0 o tempo das manias era em segundos (40 de fábrica)
        if "mascot_habit_minutes" not in raw and type(seconds) is int and 10 <= seconds <= 600 and seconds != 40:
            config.mascot_habit_minutes = -(-seconds // 60)
        if config.theme not in ("dark", "light"):
            config.theme = "dark"
        return config

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(asdict(self.config), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self.path)
