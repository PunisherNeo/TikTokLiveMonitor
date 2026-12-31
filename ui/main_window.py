"""Janela principal: só apresenta dados e repassa comandos ao Monitor."""
from __future__ import annotations

import itertools
import time
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from models.events import (Activity, BattleRecord, BattleUpdate, ChatMessage, GiftReceived, Identity, StickersSent,
                           format_int, format_moment, person_label, single_line)
from services.alert_sounds import AlertSounds
from services.blacklist import RESOLVED, STATUS_LABELS, Blacklist
from services.tts import TtsWorker, audience_text, may_be_read, speech_for
from services.config_store import ConfigStore
from services.friendly_errors import KEY_HINT
from services.goals import GoalBoard, Reached
from services.interactions import FOLLOW_ID, SHARE_ID, STICKER_ID, InteractionStore, sticker_key
from services.library_sync import LibrarySyncWorker
from services.event_processor import LimitedMemory
from services.likes import CommentBoard, FanBook, FollowBook, GiftBoard, LikeBoard
from services.live_session import (NOTE_MINUTES, SAVE_EVERY, LiveFile, SavedLive, UpdateNote, dump_board,
                                   restore_board)
from services.summary import (LiveSummary, build_summary, duration_text, load_summaries, plural, replace_summary,
                              save_summary)
from services.sound_player import SoundPlayer
from services.app_log import logger
from services.updater import CheckWorker, DownloadWorker, current_executable, end_process_after, is_newer
from services.usernames import clean_username
from version import VERSION
from services.monitor import STOPPING, Monitor
from services.secret_store import SecretStore
from services.tiktok_client import CONNECTED, CONNECTING, DISCONNECTED
from ui import theme
from ui.battle import BattleBar, BattleHistoryDialog, BonusStrip, load_battles
from ui.blacklist_page import BlacklistPage
from ui.goals_page import GoalsPage
from ui.interactions_page import InteractionsPage
from services.battle_bonus import BonusClock, BonusUpdate
from services.battle_powers import PowerUse
from services.battle_series import BattleSeries
from services.gift_jar import GiftJar
from services.mascot import BATTLE_EVENTS, power, reaction
from services.overlay import (OverlayServer, activity_alert, build_state, example_alerts, example_state,
                              gift_alert)
from ui.overlay_page import OverlayPage
from ui.overlay_preview import JAR_EXAMPLES
from ui.tts_page import TtsPage
from ui.activity_page import ActivityPage, activity_line
from ui.likes_page import CommentsPage, GiftsPage, LikesPage, RankingsPage
from ui.summary_dialog import SummaryDialog
from ui.live_transfer import ask_export
from ui.summary_history import SummaryHistoryDialog
from ui.reports_page import ReportsPage
from ui.record_dialog import RecordChoice, RecordDialog
from ui.update_banner import UpdateBanner
from services.gift_images import GiftImages, _safe_url, image_key
from ui.widgets import (BADGE, IMAGE, GripSplitter, HistoryPanel, HistoryView, Line, StatCard, StatusDot, StayOpenMenu,
                        one_line)

REFRESH_MS = 100
RIVAL_OFF_MS = 60_000        # depois do fim da batalha, tempo até sair da live do adversário
CANCELLED = "cancelou"
CLOSE_LIMIT = 60             # segundos para o programa terminar depois de fechar a janela
ALERT_GRACE = .7             # segundos esperando a página avisar que o alerta apareceu
ALERT_WAIT_MAX = 60          # numa chuva de presentes, o som não fica esperando mais que isso
RESUME_CHOICES = {0: "Não perguntar", 30: "Perguntar se voltar em até 30 minutos", 60: "Perguntar se voltar em até 1 hora",
                  180: "Perguntar se voltar em até 3 horas", 720: "Perguntar se voltar em até 12 horas"}
UPDATE_EVERY_MS = 3 * 60 * 60 * 1000      # procura versão nova a cada 3 horas
UPDATE_FIRST_MS = 5_000                   # e alguns segundos depois de abrir     # a tela é atualizada em lotes; os eventos nunca travam a interface


Mark = tuple[str, str] | None     # (papel da cor do nome, explicação) para quem esteve na outra live


def badges(identity: Identity | None) -> tuple[tuple[str, str], ...]:
    """Selos depois do nome: segue (ou vocês se seguem), moderador, assinante."""
    if identity is None:
        return ()
    names = ["mutuo" if identity.mutual else "segue" if identity.follower else ""]
    names += ["moderador" if identity.moderator else "", "assinante" if identity.subscriber else ""]
    return tuple((name, BADGE) for name in names if name)


def _follows(identity: Identity | None) -> bool | None:
    return identity.follows if identity is not None and identity.follow_known else None


def identity_tip(identity: Identity | None, host: str) -> str:
    if identity is None:
        return ""
    return identity.describe(host)


def _tip(*parts: str) -> str:
    return "\n".join(part for part in parts if part)


def chat_line(message: ChatMessage, mark: Mark = None, host: str = "você") -> Line:
    return Line((
        (f"[{format_moment(message.timestamp)}] ", "time"),
        (one_line(person_label(message.nickname, message.username)), mark[0] if mark else "name"),
        *badges(message.identity),
        (f": {one_line(message.message)}", "text"),
    ), tooltip=_tip(mark[1] if mark else "", identity_tip(message.identity, host)), nickname=message.nickname,
        username=message.username, message=message.message, live_username=message.live_username,
        follows=_follows(message.identity), kind="chat")


def social_line(activity: Activity) -> Line:
    """Novo seguidor ou compartilhamento, no meio do chat."""
    line = activity_line(activity)
    return Line(line.parts, tooltip="Também aparece na aba Atividade", nickname=line.nickname,
                username=line.username, message=line.message, live_username=line.live_username,
                follows=True if activity.kind == "follow" else None, kind=activity.kind)


def gift_line(gift: GiftReceived, mark: Mark = None, host: str = "você") -> Line:
    details = [mark[1]] if mark else []
    if gift.identity is not None:
        details.append(identity_tip(gift.identity, host))
    if gift.gift_id:
        details.append(f"ID do presente: {gift.gift_id}")
    if gift.diamond_unit_price is not None:
        details.append(f"Valor unitário: {format_int(gift.diamond_unit_price)}")
    key = image_key(gift.gift_id, gift.image_url)
    icon = (((key, gift.image_url), IMAGE),) if key and gift.image_url else ()
    return Line((
        (f"[{format_moment(gift.timestamp)}] ", "time"),
        (one_line(person_label(gift.nickname, gift.username)), mark[0] if mark else "name"),
        *badges(gift.identity),
        (": enviou ", "text"),
        *icon,
        (f"{one_line(gift.gift_label())} × {format_int(gift.quantity)}", "strong"),
        (" — ", "text"),
        (gift.coins_text(), "muted" if gift.diamond_total is None else "diamond"),
    ), tooltip="\n".join(details), nickname=gift.nickname, username=gift.username,
        message=f"enviou {gift.gift_label()} × {format_int(gift.quantity)}", live_username=gift.live_username,
        follows=_follows(gift.identity), kind="gift")


def goal_text(reached: Reached) -> str:
    """Ex.: "somou 900 moedas — Nome no mural (3ª vez)"."""
    text = f"somou {format_int(reached.supporter.coins)} moedas — {reached.tier.reward}"
    if reached.new > 1:
        return f"{text} ×{reached.new} (total {reached.times})"
    return f"{text} ({reached.times}ª vez)" if reached.times > 1 else text


def goal_line(reached: Reached, when: datetime) -> Line:
    person = reached.supporter
    return Line((
        (f"[{format_moment(when)}] ", "time"),
        ("Meta atingida: ", "success"),
        (one_line(person_label(person.nickname, person.username)), "name"),
        (f" {one_line(goal_text(reached))}", "success"),
    ), nickname=person.nickname, username=person.username, message=f"meta {reached.tier.reward}")


class MainWindow(QMainWindow):
    _alert_shown = Signal(int)            # um alerta apareceu no overlay (vem da thread do servidor)

    def __init__(self, monitor: Monitor, store: ConfigStore, secrets: SecretStore, history_root: Path,
                 blacklist: Blacklist, goals: GoalBoard | None = None):
        super().__init__()
        self.monitor = monitor
        self.store = store
        self.config = store.config
        self.secrets = secrets
        self.history_root = history_root
        self.blacklist = blacklist
        self.goals = goals or GoalBoard(store.path.parent / "metas.json")
        self.rival = Monitor(history_root, self, opponent=True)    # live do adversário no modo batalha
        self._rival_chat_buffer: list[Line] = []
        self._rival_gift_buffer: list[Line] = []
        self._rival_seen: dict[str, str] = {}    # quem apareceu na live do adversário -> @ do adversário
        self._my_seen: set[str] = set()          # quem apareceu na sua live
        self._battle: BattleUpdate | None = None
        self._pending_rival: tuple[str, str | None] | None = None
        self._rival_off_timer = QTimer(self, singleShot=True, interval=RIVAL_OFF_MS)
        self._rival_off_timer.timeout.connect(self._leave_rival)
        self._rival_title = ""
        self._recording = RecordChoice()
        self._crossed = LimitedMemory(5_000)  # presentes que chegaram pela outra live (para marcar na linha)
        self.likes = LikeBoard()
        self.comments = CommentBoard()
        self.gifters = GiftBoard()
        self.follow_book = FollowBook()
        self.fan_book = FanBook()
        self._session_battles: list[BattleRecord] = []
        self._earlier_results: list[str | None] = []      # batalhas de antes da interrupção
        self.live_file = LiveFile(store.path.parent / "sessao.json")
        self._saved_live = self.live_file.load()
        self.update_note = store.path.parent / "voltar_para_a_live.json"      # só existe durante uma atualização
        self._resuming: SavedLive | None = None
        self._resumed = False
        self._live_timer = QTimer(self, interval=SAVE_EVERY * 1000)
        self._live_timer.timeout.connect(self._keep_live_tick)
        self._live_timer.start()
        self._session_start: datetime | None = None
        self._session_end: datetime | None = None
        self._was_connected = False
        self.summary_dialog: SummaryDialog | None = None
        self.history_dialog: SummaryHistoryDialog | None = None
        self._likes_tick = 0
        self.gift_images = GiftImages(store.path.parent / "cache" / "presentes", self)
        self.interactions = InteractionStore(store.path.parent / "interacoes")
        self.monitor.gift_name = self.rival.gift_name = self.interactions.official_name
        self.monitor.gift_coins = self.rival.gift_coins = self.interactions.price
        self.sound_player = SoundPlayer(self)
        self.tts = TtsWorker(store.path.parent / "voz", self)
        if store.config.tts_voice:                       # vozes que saíram do programa
            voice = self.tts.current_key(store.config.tts_voice)
            if voice != store.config.tts_voice:
                store.config.tts_voice = voice
                store.save()
        self._tts_dropped = False
        self._tts_filtered = False               # já avisou que alguém ficou de fora nesta live
        self.overlay = OverlayServer(on_shown=self._alert_shown.emit)
        self.alert_sounds = AlertSounds(self.config, self.interactions)
        self._alert_ids = itertools.count(1)
        self._alert_waiting = LimitedMemory(200)          # alerta -> tipo, até ele aparecer na tela
        self._alert_combo = ("", "", 0, 0.0)              # último combo que já tocou (sem página aberta)
        self._alerts_until = 0.0                          # até quando a fila da tela está ocupada
        self._page_reports = True                         # a página está conseguindo avisar?
        self._alert_shown.connect(self._alert_appeared)
        self._sticker_played: dict[str, float] = {}      # pessoa -> quando uma figurinha dela tocou
        self._overlay_example = False            # mostrando dados de exemplo
        self.jar = GiftJar()                     # pote de presentes desta live
        self._jar_shape: tuple = ()              # tamanho e jeito de encher com que o pote foi mandado para a página
        self._goal_seen: tuple | None = None     # última situação da barra de meta, para o mascote comemorar
        self._overlay_timer = QTimer(self, singleShot=True, interval=15000)
        self._overlay_timer.timeout.connect(self._end_overlay_example)
        self._overlay_battle: BattleUpdate | None = None     # o placar na tela da live (fica um pouco depois do fim)
        self._series = BattleSeries()                        # vitórias de cada lado contra o mesmo oponente
        self._battle_off_timer = QTimer(self, singleShot=True)
        self._battle_off_timer.timeout.connect(self._hide_battle)
        self._sound_problems: set[str] = set()
        self._closing = False
        self.restart_path: str | None = None      # main.py abre esta versão nova ao fechar
        self._release = None
        self._update_worker = None
        self._library_worker = None
        self._manual_check = False
        self._p = theme.palette(self.config.theme)
        self._chat_buffer: list[Line] = []
        self._gift_buffer: list[Line] = []
        self._log_buffer: list[Line] = []
        self._stats_dirty = False
        self._save_failed = False

        self.setWindowTitle(f"TikTok LIVE Monitor {VERSION}")
        self.setMinimumSize(1020, 560)
        self.resize(self.config.window_width, self.config.window_height)

        self._save_timer = QTimer(self, singleShot=True, interval=500)
        self._save_timer.timeout.connect(self._save_config)
        self._refresh_timer = QTimer(self, interval=REFRESH_MS)
        self._refresh_timer.timeout.connect(self.refresh)
        self._bonus_timer = QTimer(self, interval=200)       # só anda enquanto há bônus na batalha
        self._bonus_timer.timeout.connect(self._tick_bonus)
        self._countdown_timer = QTimer(self, interval=1000)
        self._countdown_timer.timeout.connect(self._tick_countdown)
        self._countdown = 0
        self._state = (DISCONNECTED, "", "")

        self._build()
        self._apply_theme(rerender=False)
        self._connect_signals()

        monitor.auto_reconnect = self.config.auto_reconnect
        monitor.sign_api_key = secrets.get()
        self.rival.auto_reconnect = self.config.auto_reconnect
        self.rival.sign_api_key = secrets.get()
        self._show_state(DISCONNECTED, "", "")
        self._refresh_timer.start()
        for warning in (store.warning, blacklist.warning, self.goals.warning, self.interactions.warning):
            if warning:
                monitor.log.emit("warning", warning)
        monitor.log.emit("info", "Aplicativo pronto. Informe um usuário e clique em Conectar.")
        self._fit_to_screen()

    # ----------------------------------------------------------- construção
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        layout.addWidget(self._build_header())
        layout.addLayout(self._build_stats())

        self.chat_panel = HistoryPanel("Histórico do Chat", "mdi6.message-text-outline",
                                       "As mensagens da live aparecerão aqui.", self._p, searchable=True)
        self.gift_panel = HistoryPanel("Histórico de Presentes", "mdi6.gift-outline",
                                       "Os presentes recebidos aparecerão aqui.", self._p)
        self.chat_panel.view.auto_scroll = self.config.auto_scroll_chat
        self.gift_panel.view.auto_scroll = self.config.auto_scroll_gifts

        self.rival_chat = HistoryPanel("Chat do adversário", "mdi6.message-text-outline",
                                       "O chat do adversário aparecerá aqui durante a batalha.", self._p,
                                       searchable=True)
        self.rival_gifts = HistoryPanel("Presentes do adversário", "mdi6.gift-outline",
                                        "Os presentes do adversário aparecerão aqui.", self._p)
        for panel in (self.chat_panel, self.gift_panel, self.rival_chat, self.rival_gifts):
            panel.view.person_actions = lambda menu, line, panel=panel: self._person_actions(menu, line, panel)
        for panel, label in ((self.chat_panel, "Limpar chat"), (self.gift_panel, "Limpar presentes"),
                             (self.rival_chat, "Limpar chat do adversário"),
                             (self.rival_gifts, "Limpar presentes do adversário")):
            panel.view.clear_label = label
        for panel in (self.gift_panel, self.rival_gifts):
            panel.view.images = self.gift_images
        self.gift_images.ready.connect(self._gift_image_ready)
        self.rival_chat.view.auto_scroll = self.config.auto_scroll_chat
        self.rival_gifts.view.auto_scroll = self.config.auto_scroll_gifts
        self.my_bonus, self.rival_bonus = BonusStrip(self._p), BonusStrip(self._p)
        self.chat_panel.layout().insertWidget(1, self.my_bonus)
        self.rival_chat.layout().insertWidget(1, self.rival_bonus)
        self._bonuses = ((BonusClock(), self.my_bonus, self._chat_buffer),
                         (BonusClock(), self.rival_bonus, self._rival_chat_buffer))
        self.mine_column = GripSplitter(Qt.Vertical, self._p)
        self.rival_column = GripSplitter(Qt.Vertical, self._p)
        self.rival_column.addWidget(self.rival_chat)
        self.rival_column.addWidget(self.rival_gifts)

        self.panels = GripSplitter(Qt.Horizontal, self._p)
        self.panels.addWidget(self.chat_panel)
        self.panels.addWidget(self.gift_panel)
        self.panels.addWidget(self.mine_column)
        self.panels.addWidget(self.rival_column)
        self.mine_column.hide()
        self.rival_column.hide()
        self.panels.setStretchFactor(0, 1)
        self.panels.setStretchFactor(1, 1)
        self.panels.setSizes([*(self.config.splitter_panels or [700, 700]), 0, 0])
        self.panels.handle(1).setToolTip("Arraste para redimensionar")

        self.body = GripSplitter(Qt.Vertical, self._p)
        self.body.addWidget(self.panels)
        self.body.addWidget(self._build_log())
        self.body.setStretchFactor(0, 1)
        self.body.setStretchFactor(1, 0)
        self._log_sizes = self.config.splitter_log or [460, 170]
        self.blacklist_page = BlacklistPage(self.blacklist, self._p, self.monitor.log.emit)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.body)
        self.pages.addWidget(self.blacklist_page)
        self.goals_page = GoalsPage(self.goals, self._p, self.monitor.log.emit, self.store)
        self.pages.addWidget(self.goals_page)
        follows = self.follow_book.follows
        self.gifts_page = GiftsPage(self.gifters, self._p, self.monitor.log.emit, follows)
        self.comments_page = CommentsPage(self.comments, self._p, self.monitor.log.emit, follows)
        self.likes_page = LikesPage(self.likes, self._p, self.monitor.log.emit, lambda: self.monitor.stats.likes,
                                    follows)
        self.ranking_pages = (self.gifts_page, self.comments_page, self.likes_page)
        self.rankings_page = RankingsPage(list(self.ranking_pages), self._p)
        self.pages.addWidget(self.rankings_page)
        self.activity_page = ActivityPage(self._p)
        self.activity_page.view.person_actions = lambda menu, line: self._person_actions(menu, line)
        self.pages.addWidget(self.activity_page)
        self.reports_page = ReportsPage(self.history_root, self._p, self.monitor.log.emit,
                                        lambda: self.build_summary() if self.monitor.active and self._was_connected
                                        else None, lambda: self.config.last_live_username)
        self.pages.addWidget(self.reports_page)
        self.interactions_page = InteractionsPage(self.interactions, self.sound_player, self.gift_images, self._p,
                                                  self.monitor.log.emit)
        self.pages.addWidget(self.interactions_page)
        self.tts_page = TtsPage(self.store, self.tts, self._p, self.monitor.log.emit)
        self.pages.addWidget(self.tts_page)
        self.overlay_page = OverlayPage(self.store, self.overlay, self._p, self.monitor.log.emit,
                                        self.store.path.parent / "cache" / "previa", self.alert_sounds)
        self.pages.addWidget(self.overlay_page)
        self.update_banner = UpdateBanner(self._p)
        layout.insertWidget(1, self.update_banner)
        self.battle_bar = BattleBar(self._p)
        self.battle_bar.auto.setChecked(self.config.battle_auto)
        self.battle_bar.hide()
        layout.addWidget(self.battle_bar)
        layout.addWidget(self.pages, 1)
        self._set_log_expanded(self.config.log_expanded, save=False)

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("card")
        self.logo = QLabel()
        self.title = QLabel("TikTok LIVE Monitor")
        self.title.setObjectName("appTitle")

        self.user_input = QLineEdit(self.config.last_live_username)
        self.user_input.setPlaceholderText("Usuário da live, ex.: @nome")
        self.user_input.setAccessibleName("Usuário da live")
        self.user_input.setToolTip("Nome de usuário, com ou sem @, ou o link da live")
        self.user_input.setMinimumWidth(215)
        self.user_input.setMaximumWidth(300)
        self.connect_button = QPushButton()
        self.connect_button.setMinimumWidth(138)

        self.status_dot = StatusDot()
        self.status_text = QLabel()
        self.status_text.setObjectName("statusText")
        self.status_detail = QLabel()
        self.status_detail.setObjectName("muted")
        self.status_detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        status = QVBoxLayout()
        status.setSpacing(0)
        status.addWidget(self.status_text)
        status.addWidget(self.status_detail)

        self.folder_button = QPushButton("Abrir pasta dos históricos")
        self.folder_button.setToolTip("Abrir pasta dos históricos")
        self.battle_button = QPushButton()      # marcado = modo batalha ligado (mesmo vendo outra aba)
        self.battle_button.setObjectName("toggle")
        self.battle_button.setCheckable(True)
        self.battle_button.setToolTip("Modo batalha: sua live e a do adversário lado a lado")
        self.battle_button.setAccessibleName("Modo batalha")
        self.goals_button = QPushButton()
        self.goals_button.setObjectName("toggle")
        self.goals_button.setCheckable(True)
        self.rankings_button = QPushButton()
        self.rankings_button.setObjectName("toggle")
        self.rankings_button.setCheckable(True)
        self.rankings_button.setToolTip("Rankings desta live: presentes, comentários e curtidas")
        self.rankings_button.setAccessibleName("Rankings")
        self.activity_button = QPushButton()
        self.activity_button.setObjectName("toggle")
        self.activity_button.setCheckable(True)
        self.activity_button.setToolTip("Atividade: novos seguidores, compartilhamentos e entradas")
        self.activity_button.setAccessibleName("Atividade")
        self.reports_button = QPushButton()
        self.reports_button.setObjectName("toggle")
        self.reports_button.setCheckable(True)
        self.reports_button.setToolTip("Relatórios: crescimento e números das lives anteriores")
        self.reports_button.setAccessibleName("Relatórios")
        self.interactions_button = QPushButton()
        self.interactions_button.setObjectName("toggle")
        self.interactions_button.setCheckable(True)
        self.interactions_button.setToolTip("Interações: um som para cada presente")
        self.interactions_button.setAccessibleName("Interações")
        self.overlay_button = QPushButton()
        self.overlay_button.setObjectName("toggle")
        self.overlay_button.setCheckable(True)
        self.overlay_button.setToolTip("Overlay da live: alertas, top e meta no OBS ou no TikTok LIVE Studio")
        self.overlay_button.setAccessibleName("Overlay da live")
        self.blacklist_button = QPushButton()
        self.blacklist_button.setObjectName("toggle")
        self.blacklist_button.setCheckable(True)
        self.theme_button = QToolButton()
        self.settings_button = QToolButton()
        self.settings_button.setToolTip("Configurações")
        self.settings_button.setAccessibleName("Configurações")
        self.settings_button.setPopupMode(QToolButton.InstantPopup)
        self.settings_button.setMenu(self._build_settings_menu())

        row = self._header_row = QHBoxLayout(header)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(10)
        row.addWidget(self.logo)
        row.addWidget(self.title)
        row.addSpacing(10)
        row.addWidget(self.user_input, 1)
        row.addWidget(self.connect_button)
        row.addSpacing(6)
        row.addWidget(self.status_dot)
        row.addLayout(status)
        row.addStretch(1)
        for button in (self.battle_button, self.goals_button, self.rankings_button, self.activity_button,
                       self.reports_button, self.interactions_button, self.overlay_button, self.blacklist_button):
            # Clicar não deixa o foco do teclado no botão: o contorno azul fica só para a aba aberta.
            button.setFocusPolicy(Qt.TabFocus)
        row.addWidget(self.battle_button)
        row.addWidget(self.goals_button)
        row.addWidget(self.rankings_button)
        row.addWidget(self.activity_button)
        row.addWidget(self.reports_button)
        row.addWidget(self.interactions_button)
        row.addWidget(self.overlay_button)
        row.addWidget(self.blacklist_button)
        row.addWidget(self.folder_button)
        row.addWidget(self.theme_button)
        row.addWidget(self.settings_button)
        return header

    def _build_settings_menu(self) -> QMenu:
        menu = StayOpenMenu(self)

        def option(text: str, key: str, apply) -> QAction:
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(getattr(self.config, key))

            def changed(value: bool) -> None:
                setattr(self.config, key, value)
                apply(value)
                self._save_timer.start()
            action.toggled.connect(changed)
            return action

        self.reconnect_action = option("Reconectar automaticamente", "auto_reconnect", lambda value: (
            self.monitor.set_auto_reconnect(value), self.rival.set_auto_reconnect(value)))
        self.ask_action = option("Perguntar o que gravar ao conectar", "ask_history", self._set_ask_history)
        option("Mostrar novos seguidores e compartilhamentos no chat", "social_in_chat", lambda value: None)
        self.resume_menu = menu.addMenu("Continuar a mesma live depois de uma queda")
        group = QActionGroup(self.resume_menu)
        for minutes, text in RESUME_CHOICES.items():
            action = self.resume_menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(minutes == self.config.resume_minutes)
            action.triggered.connect(lambda _=False, m=minutes: (setattr(self.config, "resume_minutes", m),
                                                                 self._save_timer.start()))
            group.addAction(action)
        menu.addSeparator()
        self.summary_action = menu.addAction("Ver resumo desta live")
        self.summary_action.triggered.connect(lambda: self.show_summary())
        menu.addAction("Resumos das lives anteriores…").triggered.connect(self.show_summary_history)
        # Só aparece depois de um erro que se resolve com a chave (a mensagem manda abrir este menu).
        self.key_action = menu.addAction("Chave da Euler Stream…")
        self.key_action.triggered.connect(self._edit_key)
        self.key_action.setVisible(False)
        for monitor in (self.monitor, self.rival):
            monitor.log.connect(self._offer_key)
        menu.addAction("Verificar atualizações agora").triggered.connect(lambda: self.check_updates(manual=True))
        version = menu.addAction(f"Versão {VERSION}")
        version.setEnabled(False)
        return menu

    def _build_stats(self) -> QHBoxLayout:
        self.stat_diamonds = StatCard("mdi6.diamond-stone", "Diamantes recebidos",
                                      "Diamantes informados pelos eventos do TikTok nesta sessão.\n"
                                      "Não é receita líquida nem valor sacado. Presentes sem preço\n"
                                      "conhecido não entram na soma.", self._p)
        self.stat_viewers = StatCard("mdi6.eye-outline", "Espectadores agora",
                                     "Quantas pessoas estão assistindo, segundo o TikTok.", self._p)
        self.stat_units = StatCard("mdi6.gift-outline", "Presentes recebidos",
                                   "Total de unidades de presentes, somando as quantidades.", self._p)
        self.stat_messages = StatCard("mdi6.message-text-outline", "Mensagens no chat",
                                      "Mensagens recebidas nesta sessão.", self._p)
        self.stat_likes = StatCard("mdi6.heart-outline", "Curtidas na live",
                                   "Total de curtidas da live, como o TikTok informa.\n"
                                   "Inclui curtidas de antes de você conectar.", self._p)
        self.stat_cards = (self.stat_diamonds, self.stat_viewers, self.stat_units, self.stat_messages,
                           self.stat_likes)
        row = QHBoxLayout()
        row.setSpacing(12)
        for card in self.stat_cards:
            row.addWidget(card, 1)
        return row

    def _build_log(self) -> QFrame:
        self.log_card = QFrame()
        self.log_card.setObjectName("card")
        self.log_toggle = QPushButton("Log do Sistema")
        self.log_toggle.setObjectName("flat")
        self.log_toggle.setCursor(Qt.PointingHandCursor)
        self.log_last = QLabel()
        self.log_last.setObjectName("muted")
        self.log_last.setMinimumWidth(10)
        self.log_view = HistoryView(self._p)
        self.log_view.setObjectName("log")
        self.log_view.clear_label = "Limpar log"
        self.log_view.setAccessibleName("Log do Sistema")
        self.log_view.setMinimumHeight(60)
        header = QHBoxLayout()
        header.addWidget(self.log_toggle)
        header.addWidget(self.log_last, 1)
        layout = QVBoxLayout(self.log_card)
        layout.setContentsMargins(10, 6, 14, 6)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self.log_view, 1)
        return self.log_card

    def _connect_signals(self) -> None:
        self.connect_button.clicked.connect(self._toggle_connection)
        self.user_input.returnPressed.connect(self._connect_if_idle)
        self.user_input.textEdited.connect(self._username_edited)
        self.folder_button.clicked.connect(self.open_history_folder)
        self.theme_button.clicked.connect(self._toggle_theme)
        self._page_buttons = {self.blacklist_button: self.blacklist_page, self.goals_button: self.goals_page,
                              self.rankings_button: self.rankings_page, self.activity_button: self.activity_page,
                              self.reports_button: self.reports_page,
                              self.interactions_button: self.interactions_page,
                              self.overlay_button: self.overlay_page}
        for button in self._page_buttons:
            button.toggled.connect(lambda checked, b=button: self._show_page(b, checked))
        self.blacklist_page.back_requested.connect(lambda: self.blacklist_button.setChecked(False))
        self.goals_page.back_requested.connect(lambda: self.goals_button.setChecked(False))
        self.rankings_page.back_requested.connect(lambda: self.rankings_button.setChecked(False))
        self.activity_page.back_requested.connect(lambda: self.activity_button.setChecked(False))
        self.monitor.activity_received.connect(self._my_activity)
        self.reports_page.back_requested.connect(lambda: self.reports_button.setChecked(False))
        self.reports_page.history_requested.connect(self.show_summary_history)
        self.reports_page.summary_requested.connect(self.show_summary)
        self.activity_page.history_requested.connect(self.show_summary_history)
        self.monitor.battle_saved.connect(self._session_battles.append)
        self.interactions_page.back_requested.connect(lambda: self.interactions_button.setChecked(False))
        self.interactions_page.tts_requested.connect(lambda: self._open_subpage(self.tts_page))
        self.overlay_page.back_requested.connect(lambda: self.overlay_button.setChecked(False))
        self.overlay_page.changed.connect(self._update_overlay)
        self.overlay_page.wins_edited.connect(self._edit_wins)
        self.overlay_page.listen_requested.connect(self.play_alert_sound)
        self.overlay_page.test_requested.connect(self.show_overlay_example)
        self.overlay_page.empty_jar_requested.connect(self.empty_jar)
        self._update_overlay()
        self.tts_page.sounds_requested.connect(lambda: self._open_subpage(self.interactions_page))
        self.tts_page.back_requested.connect(lambda: self.interactions_button.setChecked(False))
        self.tts_page.stop_requested.connect(self.stop_reading)
        self.tts.ready.connect(self._speech_ready)
        self.tts.failed.connect(self._speech_failed)
        self.monitor.gift_sent.connect(self._gift_sent)
        self.monitor.gift_units.connect(self._gift_units)
        self.monitor.stickers_received.connect(self._stickers)
        self.monitor.gift_catalog.connect(self._gift_catalog)
        self.sound_player.failed.connect(self._sound_failed)
        self.interactions_page.sync_requested.connect(lambda: self.sync_library(manual=True))
        self.interactions_page.catalog_requested.connect(self._request_catalog)
        self.monitor.like_received.connect(self._my_like)
        self.goals_page.changed.connect(self._update_goals_button)
        self.battle_button.toggled.connect(self._set_battle_mode)
        self.battle_bar.rival_button.clicked.connect(self._toggle_rival)
        self.battle_bar.rival_input.returnPressed.connect(self._toggle_rival)
        self.battle_bar.history.clicked.connect(self._show_battle_history)
        self.battle_bar.auto.toggled.connect(self._set_battle_auto)
        self.update_banner.update_requested.connect(self._start_update)
        self.update_banner.notes_requested.connect(self._show_release_notes)
        self.update_banner.site_requested.connect(
            lambda: QDesktopServices.openUrl(QUrl(self._release.page_url)) if self._release else None)
        self.update_banner.dismissed.connect(self._skip_update)
        self._update_timer = QTimer(self, interval=UPDATE_EVERY_MS)
        self._update_timer.timeout.connect(self.check_updates)
        if self.config.check_updates:
            self._update_timer.start()
            QTimer.singleShot(UPDATE_FIRST_MS, self.check_updates)
        self.blacklist_page.changed.connect(self._update_blacklist_button)
        QShortcut(QKeySequence.Find, self, activated=self._focus_search)
        QShortcut(QKeySequence(Qt.Key_Escape), self.chat_panel.search, activated=self.chat_panel.search.clear,
                  context=Qt.WidgetShortcut)
        self.log_toggle.clicked.connect(lambda: self._set_log_expanded(not self.config.log_expanded))
        self.panels.splitterMoved.connect(self._remember_layout)
        self.body.splitterMoved.connect(self._remember_layout)

        self.monitor.session_started.connect(self._session_started)
        self.monitor.state_changed.connect(self._show_state)
        self.monitor.retry_scheduled.connect(self._start_countdown)
        self.monitor.chat_received.connect(self._my_chat)
        self.monitor.gift_received.connect(self._my_gift)
        self.monitor.battle_changed.connect(self._on_battle)
        self.monitor.bonus_changed.connect(lambda update: self._on_bonus(0, update))
        self.monitor.power_used.connect(self._on_power)
        self.rival.bonus_changed.connect(lambda update: self._on_bonus(1, update))
        self.rival.chat_received.connect(self._rival_message)
        self.rival.gift_received.connect(self._rival_gift)
        self.monitor.foreign_gift.connect(lambda gift: self._route_foreign(gift, self.rival, self.monitor))
        self.rival.foreign_gift.connect(lambda gift: self._route_foreign(gift, self.monitor, self.rival))
        self.rival.state_changed.connect(self._rival_state)
        self.rival.session_started.connect(self._rival_session)
        self.rival.log.connect(lambda level, text: self._add_log(level, f"Adversário: {text}"))
        self.monitor.stats_changed.connect(lambda: setattr(self, "_stats_dirty", True))
        self.monitor.log.connect(self._add_log)
        self._recover_interrupted()
        self.goals_page.check_day()
        self._day_timer = QTimer(self, interval=20_000)
        self._day_timer.timeout.connect(self.goals_page.check_day)
        self._day_timer.start()

    # -------------------------------------------------------------- conexão
    def _toggle_connection(self) -> None:
        if self.monitor.active:
            self.monitor.stop()
        else:
            self._connect_if_idle()

    def _connect_if_idle(self) -> None:
        if self.monitor.active:
            return
        username = clean_username(self.user_input.text())
        if username:
            resume = self._live_to_resume(username)
            if resume == CANCELLED:
                return
            # Continuando, vale o que já estava sendo gravado: não pergunta de novo.
            choice = RecordChoice.from_dict(resume.recording) if resume else self._record_choice(username)
            if choice is None:
                return                                   # cancelou na pergunta
            self._prepare(resume, choice)
        self._start_monitor(username)

    def _prepare(self, resume: SavedLive | None, choice: RecordChoice) -> None:
        self._resuming = resume
        self._recording = choice
        self.monitor.set_saving(choice.chat, choice.gifts, choice.battles, choice.activity)
        # Adversário: chat e presentes dele só são gravados junto com as batalhas.
        self.rival.set_saving(choice.battles and choice.chat, choice.battles and choice.gifts, False)

    def continue_after_update(self) -> None:
        """O programa se atualizou no meio de uma live: volta para ela, com os números de antes, sem perguntar."""
        now = datetime.now().astimezone()
        note = UpdateNote.take(self.update_note, now)
        if note is None or self.monitor.active:
            return
        saved = self._saved_live if note.resume else None
        if saved is not None and not saved.can_resume(note.username, NOTE_MINUTES, now):
            saved = None
        self.monitor.log.emit("info", f"Programa atualizado para a versão {VERSION}. Voltando para a live de "
                                      f"@{note.username}…")
        self.user_input.setText(note.username)
        self._prepare(saved, RecordChoice.from_dict(note.recording))
        self._start_monitor(note.username)
        if not self._records_something():         # só foi para o disco para atravessar a atualização
            self.live_file.forget()

    def _start_monitor(self, username: str) -> None:
        if self.monitor.start(self.user_input.text(), resume=self._resuming if username else None):
            self.user_input.setText(self.monitor.username)
            self.config.last_live_username = self.monitor.username
            self._save_timer.start()
        elif not self.monitor.active:
            self.user_input.setFocus()

    def _live_to_resume(self, username: str) -> SavedLive | str | None:
        """A live de antes, se for para continuá-la; None = começar do zero; CANCELLED = não conectar."""
        minutes = self.config.resume_minutes
        saved = self._saved_live if minutes else None
        if saved is None or not saved.can_resume(username, minutes, datetime.now().astimezone()):
            return None
        return self._ask_resume(saved)

    def _ask_resume(self, saved: SavedLive) -> SavedLive | str | None:
        now = datetime.now().astimezone()
        box = QMessageBox(QMessageBox.Question, "Continuar a live?",
                          f"Você estava monitorando a live de @{saved.username} até {saved.last_alive:%H:%M} "
                          f"(há {duration_text(saved.last_alive, now)}). É a mesma live?", parent=self)
        s = saved.stats
        box.setInformativeText(f"Desde {saved.started:%d/%m às %H:%M}: {plural(s.diamonds, 'diamante', 'diamantes')}, "
                               f"{plural(s.messages, 'comentário', 'comentários')} e "
                               f"{plural(s.follows, 'novo seguidor', 'novos seguidores')}.\n\n"
                               "Continuando, os números e os rankings seguem de onde pararam, e a live fica num "
                               "resumo só.")
        resume = box.addButton("Continuar a live", QMessageBox.AcceptRole)
        fresh = box.addButton("Começar do zero", QMessageBox.DestructiveRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(resume)
        box.exec()
        return saved if box.clickedButton() is resume else None if box.clickedButton() is fresh else CANCELLED

    # ---- live em andamento guardada em disco
    def _records_something(self) -> bool:
        r = self._recording
        return r.chat or r.gifts or r.battles or r.activity

    def _keep_live(self, finished: bool = False) -> None:
        """Guarda a live como está agora, para poder continuá-la se o computador desligar."""
        if self._session_start is None or not self._was_connected:
            return
        if not self._records_something() and self.restart_path is None:
            return
        end = self._session_end or datetime.now().astimezone()
        self._saved_live = SavedLive(
            username=self.monitor.username, started=self._session_start, last_alive=end, finished=finished,
            boards={"gifters": dump_board(self.gifters), "comments": dump_board(self.comments),
                    "likes": dump_board(self.likes)},
            units=dict(self.gifters.units), battles=list(self._battle_results()), follows=self.follow_book.dump(),
            recording=asdict(self._recording), jar=self.jar.dump(), **self.monitor.snapshot())
        self.live_file.save(self._saved_live, wait=finished)

    def _keep_live_tick(self) -> None:
        if self.monitor.active and self.monitor.state == CONNECTED:
            self._keep_live()

    def _recover_interrupted(self) -> None:
        """O programa fechou no meio de uma live: o resumo do que já tinha chegado não se perde."""
        saved = self._saved_live
        if saved is None or saved.finished:
            return
        try:
            replace_summary(self.history_root, saved.summary())
        except OSError as ex:
            self.monitor.log.emit("warning", f"Não foi possível gravar o resumo da live ({ex.strerror or ex}).")
            return
        saved.finished = True
        self.live_file.save(saved, wait=True)
        self.monitor.log.emit("info", f"A live de @{saved.username} foi interrompida às {saved.last_alive:%H:%M}. "
                                      "O resumo até ali foi guardado; se ela ainda estiver no ar, conecte de novo "
                                      "para continuar.")

    def _record_choice(self, username: str) -> RecordChoice | None:
        """Pergunta (ou lembra) o que gravar desta live. None = cancelou."""
        key = username.casefold()
        saved = self.config.history_choices.get(key)
        if saved is None:
            choice = RecordChoice() if self.config.save_history else RecordChoice(False, False, False, activity=False)
        else:
            choice = RecordChoice.from_dict(saved)
        if self.config.ask_history and choice.ask:
            dialog = RecordDialog(username, choice, self)
            if dialog.exec() != QDialog.Accepted:
                return None
            choice = dialog.choice()
            self.config.history_choices[key] = asdict(choice)
            self._save_timer.start()
        return choice

    def _username_edited(self, text: str) -> None:
        self.config.last_live_username = text.strip()
        self._save_timer.start()

    def _gift_sent(self, gift: GiftReceived) -> None:
        if self.interactions.learn(gift):
            self.interactions_page.catalog_changed()
        if not self.interactions.settings.repeat:
            self._play_sound(gift.gift_id, gift.gift_label())       # uma vez por envio

    def _gift_units(self, gift: GiftReceived, added: int) -> None:
        if self.overlay.running and (gift.diamond_total or 0) >= self.config.overlay_alert_min:
            self._overlay_alert(gift_alert(gift), gift.gift_id)
        self._gift_in_jar(gift, added)
        self._mascot("big" if (gift.diamond_total or 0) >= self.config.mascot_big_gift else "gift",
                     gift.nickname or "@" + gift.username, gift.gift_label()
                     + (f" ×{format_int(gift.quantity)}" if gift.quantity > 1 else ""),
                     f"{gift.username}/{gift.gift_id}")
        if self.interactions.settings.repeat:                      # uma vez por unidade, a cada toque do combo
            self._play_sound(gift.gift_id, gift.gift_label(), times=added)

    def _stickers(self, sent: StickersSent) -> None:
        if self.interactions.learn_stickers(sent):
            self.interactions_page.catalog_changed()
        settings, person = self.interactions.settings, (sent.username or sent.nickname).casefold()
        # O som de cada figurinha; sem som próprio, o de "Qualquer figurinha".
        counts: dict[int, int] = {}
        for sticker_id, _url in sent.stickers:
            key = sticker_key(sticker_id)
            key = key if self.interactions.rule(key) else STICKER_ID
            rule = self.interactions.rule(key)
            if rule and rule.enabled:
                counts[key] = counts.get(key, 0) + 1
        now = time.monotonic()
        if not counts or now - self._sticker_played.get(person, -1e9) < settings.sticker_wait:
            return
        self._sticker_played[person] = now
        for key, count in counts.items():
            self._play_sound(key, "figurinha", times=count if settings.repeat else 1)

    # ---- som dos alertas do overlay
    def _overlay_alert(self, data: dict, own_rule: int | None) -> None:
        """Manda o alerta para a tela. O som toca quando ele aparece (pode haver fila).

        A página avisa o momento exato, mas o aviso pode não chegar (o navegador do OBS / LIVE Studio tem
        limite de conexões): por isso o programa também calcula a hora e toca sozinho."""
        data["id"] = number = next(self._alert_ids)
        again = self._same_combo(data)                      # o combo cresceu: a tela só troca o número
        now, seconds = time.monotonic(), self.config.overlay_alert_seconds + .35
        delay = 0.0
        if again:
            self._alerts_until = max(self._alerts_until, now + seconds)
        elif self.overlay.shows_alerts():
            delay = min(max(0.0, self._alerts_until - now), ALERT_WAIT_MAX)
            self._alerts_until = now + delay + seconds
        if self.config.overlay_sound and not again and not self._has_own_sound(own_rule):
            if self.overlay.shows_alerts():
                self._alert_waiting.remember(number, data["kind"])
                grace = ALERT_GRACE if self._page_reports else 0.0
                QTimer.singleShot(int((delay + grace) * 1000), self, lambda: self._alert_overdue(number))
            else:
                self.play_alert_sound(data["kind"])         # nenhuma página aberta: toca já
        self.overlay.alert(data)

    def _has_own_sound(self, rule_id: int | None) -> bool:
        """O presente ou evento vai tocar o som dele, da aba de sons?"""
        rule = self.interactions.rule(rule_id) if rule_id is not None else None
        return bool(rule and rule.enabled and self.interactions.settings.enabled and self._recording.sounds
                    and self.interactions.path(rule).exists())

    def _same_combo(self, data: dict) -> bool:
        """Cada toque de um combo chega como alerta: só o primeiro faz som."""
        user, gift, count, when = self._alert_combo
        now = time.monotonic()
        same = (bool(data.get("combo")) and (data["user"], data["gift"]) == (user, gift) and data["count"] > count
                and now - when < self.config.overlay_alert_seconds)
        if data.get("combo"):
            self._alert_combo = (data["user"], data["gift"], data["count"], now)
        return same

    def _alert_appeared(self, number: int) -> None:
        self._page_reports = True
        kind = self._alert_waiting.pop(number, None)        # com duas páginas abertas, toca uma vez só
        if kind is not None:
            self.play_alert_sound(kind)

    def _alert_overdue(self, number: int) -> None:
        kind = self._alert_waiting.pop(number, None)
        if kind is not None:
            if self._page_reports:
                logger.info("O overlay não avisou que o alerta %d apareceu; som tocado pelo tempo", number)
            self._page_reports = False                      # as próximas não esperam o aviso
            self.play_alert_sound(kind)

    def play_alert_sound(self, kind: str) -> None:
        path = self.alert_sounds.path(kind)
        if path is not None:
            self.sound_player.play(path, self.alert_sounds.volume, now=True)

    def _play_sound(self, rule_id: int | None, label: str, times: int = 1) -> None:
        settings = self.interactions.settings
        rule = self.interactions.rule(rule_id)
        if not (rule and rule.enabled and settings.enabled and self._recording.sounds):
            return
        path = self.interactions.path(rule)
        if not path.exists():
            self._sound_failed(f"o áudio {path.name} de {label} não foi encontrado")
            return
        self.sound_player.play(path, settings.volume / 100 * rule.volume / 100, times=times)

    def _my_activity(self, activity: Activity) -> None:
        self.activity_page.add(activity)
        if activity.kind == "follow":
            self.follow_book.followed(activity.username)
            for page in self.ranking_pages:
                page.mark_dirty()
        if activity.kind in ("follow", "share"):
            self._mascot(activity.kind, activity.nickname or "@" + activity.username)
            if self.overlay.running and (self.config.overlay_alert_follow if activity.kind == "follow"
                                         else self.config.overlay_alert_share):
                self._overlay_alert(activity_alert(activity),
                                    FOLLOW_ID if activity.kind == "follow" else SHARE_ID)
            if self.config.social_in_chat:
                self._chat_buffer.append(social_line(activity))
            self._play_sound(FOLLOW_ID if activity.kind == "follow" else SHARE_ID,
                             "novo seguidor" if activity.kind == "follow" else "compartilhamento")

    def _request_catalog(self) -> None:
        if self.monitor.request_catalog():
            self.monitor.log.emit("info", "Pedindo a lista de presentes ao TikTok…")
        else:
            self._info("Lista de presentes", "Conecte numa live primeiro: a lista de presentes é pedida ao TikTok "
                                             "pela conexão com a live.")

    def _gift_catalog(self, gifts: list) -> None:
        new, renamed = self.interactions.merge_catalog(gifts)
        self.interactions_page.catalog_changed()
        self.monitor.log.emit("success" if new else "info",
                              f"Lista de presentes do TikTok: {len(gifts)} presentes"
                              + (f", {new} novos nas interações" if new else ", nenhum novo")
                              + (f", {renamed} com o nome atualizado para o português." if renamed else "."))

    # ------------------------------------------------------- overlay (OBS / LIVE Studio)
    def _gift_in_jar(self, gift: GiftReceived, added: int) -> None:
        """Os presentes novos caem no pote do overlay (ele se enche mesmo com o overlay desligado)."""
        coins = gift.diamond_unit_price or 1
        if coins < self.config.overlay_jar_min:
            return
        messages = self.jar.add(gift.image_url if _safe_url(gift.image_url) else gift.gift_label(), coins, added,
                                self.config)
        if not self._overlay_example:                    # durante o teste na live, aparecem quando ele acabar
            self.overlay.drop(messages, self.jar.snapshot(self.config))
        if any(message["full"] for message in messages):
            self._mascot("jar")

    def empty_jar(self) -> None:
        self.jar.clear()
        self.overlay.set_jar(self.jar.snapshot(self.config))

    def _update_overlay(self) -> None:
        shape = (self.config.overlay_jar_size, self.config.overlay_jar_full)
        if self._jar_shape != shape:
            self._jar_shape = shape
            self.jar.fit(self.config)
            self.overlay.set_jar(self.jar.snapshot(self.config))
        if self.overlay.running and not self._overlay_example:
            state = build_state(self.config, self.monitor.stats, self.gifters, self.likes, self._overlay_battle,
                                self.monitor.username, (self._series.mine, self._series.theirs))
            self.overlay.set_state(state)
            self._watch_goal(state["goal"])

    def _show_battle(self, update: BattleUpdate) -> None:
        """O placar da peça "Batalha": some alguns segundos depois do fim, ou fica até a próxima."""
        self._overlay_battle = update
        if self._series.follow(update, self.config.overlay_battle_best_of):
            self.overlay_page.show_wins(self._series.mine, self._series.theirs)
        if update.phase == "end":
            if self.config.overlay_battle_hold or not update.result or not self.monitor.active:
                self._battle_off_timer.start((self.config.overlay_battle_hold or 10) * 1000 if update.result else 0)
        else:
            self._battle_off_timer.stop()
        self._update_overlay()

    def _edit_wins(self, mine: int, theirs: int) -> None:
        """Acerto à mão na aba do overlay (o programa entrou no meio da série, por exemplo)."""
        self._series.mine, self._series.theirs = mine, theirs
        self._update_overlay()

    def _hide_battle(self) -> None:
        self._overlay_battle = None
        self._update_overlay()

    def _mascot(self, event: str, name: str = "", detail: str = "", key: str = "") -> None:
        """O mascote do overlay reage a algo que aconteceu na live."""
        if self.overlay.running:
            data = reaction(self.config, event, single_line(name), single_line(detail), key)
            if data is not None:
                self.overlay.react(data)

    def _watch_goal(self, goal: dict) -> None:
        """Comemora quando a barra de meta enche. Trocar de meta ou de live não conta como bater."""
        c = self.config
        which = (c.overlay_goal_kind, c.overlay_goal_target, c.overlay_goal_repeat, self.monitor.session_id)
        filled = goal["laps"] if c.overlay_goal_repeat else int(goal["value"] >= goal["target"])
        before, self._goal_seen = self._goal_seen, (which, filled)
        if before is not None and before[0] == which and filled > before[1]:
            self._mascot("goal")

    def show_overlay_example(self) -> None:
        """Dados de mentira na live por alguns segundos, para posicionar as peças na cena."""
        self._overlay_example = True
        self.overlay.set_state(example_state(self.config))
        self._overlay_alert(example_alerts(self.config, self._example_gift_image())[0], None)
        self._mascot("gift", "Ana", "Rosa ×5")
        example = GiftJar()
        for image, coins in self._jar_samples() or JAR_EXAMPLES:
            self.overlay.drop(example.add(image, coins, 3 if coins < 30 else 1, self.config),
                              example.snapshot(self.config))
        self._overlay_timer.start()

    def _example_gift_image(self) -> str:
        rose = self.interactions.catalog.get(5655)
        return (rose.image_url or "") if rose else ""

    def _jar_samples(self) -> list[tuple[str, int]]:
        """Presentes de verdade para os exemplos: dos que já chegaram e da lista do TikTok, dos baratos aos caros."""
        known = sorted((g for g in self.interactions.catalog.values() if g.gift_id > 0 and _safe_url(g.image_url) and g.coins),
                       key=lambda g: (g.coins, g.gift_id))
        cheap, dear = [g for g in known if g.coins <= 10][:12], [g for g in known if 10 < g.coins <= 5000]
        return [(g.image_url, g.coins) for g in cheap + dear[::max(1, len(dear) // 8)][:8]]

    def _end_overlay_example(self) -> None:
        if self._overlay_example:
            self.overlay.set_jar(self.jar.snapshot(self.config))
        self._overlay_example = False
        self._update_overlay()

    # ------------------------------------------------------- leitura em voz alta
    def _read_aloud(self, message: ChatMessage) -> None:
        c = self.config
        if not (c.tts_enabled and c.tts_voice and self._recording.sounds):
            return
        if c.tts_skip_blocked:
            entry = self.blacklist.get(message.username)
            if entry is not None and entry.status != RESOLVED:
                return
        text = speech_for(message.message, message.nickname, c.tts_prefix, c.tts_read_name, c.tts_max_chars)
        if text is None:
            return
        host = message.username.casefold() == message.live_username.casefold()      # você mesmo: sempre lê
        if not host and not may_be_read(c, self.follow_book.follows(message.username),
                                        self.fan_book.super_fan(message.username), self.fan_book.level(message.username)):
            if not self._tts_filtered:
                self._tts_filtered = True
                self.monitor.log.emit("info", f"Leitura em voz alta: uma mensagem não foi lida porque só vale para "
                                              f"{audience_text(c) or 'ninguém (nenhum grupo marcado)'}.")
            return
        if not self.tts.speak(c.tts_voice, text, c.tts_speed / 100, c.tts_volume / 100) and not self._tts_dropped:
            self._tts_dropped = True
            self.monitor.log.emit("info", "Leitura em voz alta: muitas mensagens de uma vez, algumas não serão lidas.")

    def _speech_ready(self, path: str, volume: float, tag: str) -> None:
        self.sound_player.play(Path(path), volume, now=(tag == "preview"))

    def _speech_failed(self, message: str, tag: str) -> None:
        if tag == "chat":
            self._sound_failed(message, "Leitura em voz alta")

    def stop_reading(self) -> None:
        self.tts.clear_speech()
        self.sound_player.stop_all()

    def _sound_failed(self, message: str, what: str = "Som de interação") -> None:
        if message not in self._sound_problems:          # avisa uma vez de cada problema
            self._sound_problems.add(message)
            self.monitor.log.emit("warning", f"{what}: {message}.")

    def _my_like(self, batch) -> None:
        self.likes.add(batch)
        self.likes_page.mark_dirty()

    def _session_started(self, username: str) -> None:
        self.refresh()
        for board, page in ((self.likes, self.likes_page), (self.comments, self.comments_page),
                            (self.gifters, self.gifts_page)):
            board.reset()                        # nova conexão: rankings do zero
            page.mark_dirty()
            page.refresh_if_needed()
        self.follow_book.reset()
        self.jar.clear()
        self.fan_book.reset()
        self._tts_filtered = False
        self._session_battles.clear()
        self._jar_shape = ()                     # pote novo (ou o da live retomada): manda inteiro
        self._earlier_results = []
        self._session_start = datetime.now().astimezone()
        resume, self._resuming = self._resuming, None
        self._resumed = resume is not None
        if resume is not None:
            self._session_start = resume.started
            for board, name in ((self.gifters, "gifters"), (self.comments, "comments"), (self.likes, "likes")):
                restore_board(board, resume.boards.get(name))
            self.gifters.units.update(resume.units)
            self.follow_book.restore(resume.follows)
            self.jar.restore(resume.jar)
            self.jar.fit(self.config)
            self._earlier_results = list(resume.battles)
            for page in self.ranking_pages:
                page.mark_dirty()
                page.refresh_if_needed()
            self.monitor.log.emit("success", f"Continuando a live de @{username} iniciada em "
                                             f"{resume.started:%d/%m às %H:%M}.")
        self._session_end = None
        self._was_connected = False
        self.activity_page.new_session(username, datetime.now().astimezone(), self._resumed)
        divider = Line(((f"── {'Continuando a live' if self._resumed else 'Nova sessão'}: @{username}, "
                         f"{datetime.now():%d/%m/%Y %H:%M} ──", "muted"),))
        self.monitor.log.emit("info" if self._recording.chat or self._recording.gifts else "warning",
                              f"@{username}: {self._recording.summary()}"
                              + ("" if self._recording.goals else "; presentes fora das metas") + ".")
        for view in (self.chat_panel.view, self.gift_panel.view):
            view.append_lines([divider])
            view.scroll_to_end()

    def _show_state(self, state: str, username: str, room_id: str) -> None:
        self._countdown_timer.stop()
        self._stats_dirty = True                             # os espectadores de agora dependem da conexão
        previous = self._state[0]
        if state == CONNECTED:
            self._was_connected = True
        elif state == DISCONNECTED and previous != DISCONNECTED and self._was_connected and not self._closing:
            self._clear_bonus(0)
            self._session_end = datetime.now().astimezone()
            QTimer.singleShot(0, self._live_finished)
        color, text, button, style, icon = {
            CONNECTED: (self._p.ok, "Conectado", "Desconectar", "stop", "mdi6.power"),
            CONNECTING: (self._p.warn, "Conectando…", "Cancelar", "stop", "mdi6.close"),
            STOPPING: (self._p.warn, "Desconectando…", "Desconectando…", "stop", "mdi6.power"),
            DISCONNECTED: (self._p.error, "Desconectado", "Conectar", "primary", "mdi6.power"),
        }[state]
        self._state = (state, username, room_id)
        self.update_banner.change_offer(self._update_detail())
        self.status_dot.set_color(color)
        self.status_text.setText(text)
        if state == CONNECTED:
            wide = room_id and self.width() >= 1380
            self.status_detail.setText(f"@{username} · {self._recording_short()}"
                                       + (f"  Sala {room_id}" if wide else ""))
        elif state in (CONNECTING, STOPPING):
            self.status_detail.setText(f"@{username} · {self._recording_short()}")
        else:
            self.status_detail.setText("Nenhuma live monitorada")
        tip = [f"ID da sala: {room_id}"] if room_id else []
        if state != DISCONNECTED:
            tip.append(self._recording.summary().capitalize()
                       + ("" if self._recording.goals else "; presentes fora das metas"))
        self.status_detail.setToolTip("\n".join(tip))
        self.status_text.setToolTip("\n".join([self.status_detail.text(), *tip]))
        self.connect_button.setText(button)
        self.connect_button.setObjectName(style)
        self.connect_button.setEnabled(state != STOPPING)
        icon_color = self._p.on_accent if style == "primary" else self._p.muted if state == STOPPING else self._p.error
        self.connect_button.setIcon(qta.icon(icon, color=icon_color))
        self.connect_button.style().unpolish(self.connect_button)
        self.connect_button.style().polish(self.connect_button)
        self.user_input.setReadOnly(state != DISCONNECTED)

    def _start_countdown(self, seconds: int) -> None:
        self._countdown = seconds + 1
        self._tick_countdown()
        self._countdown_timer.start()

    def _tick_countdown(self) -> None:
        self._countdown -= 1
        if self._countdown <= 0 or self.monitor.state != CONNECTING:
            self._countdown_timer.stop()
            return
        self.status_text.setText(f"Reconectando em {self._countdown} s")

    # ---------------------------------------------------------- atualização
    def refresh(self) -> None:
        """Leva para a tela tudo que chegou desde a última atualização."""
        for buffer, view in ((self._chat_buffer, self.chat_panel.view),
                             (self._gift_buffer, self.gift_panel.view),
                             (self._rival_chat_buffer, self.rival_chat.view),
                             (self._rival_gift_buffer, self.rival_gifts.view),
                             (self._log_buffer, self.log_view)):
            if buffer:
                lines = buffer[-HistoryView.MAX_LINES:]
                buffer.clear()
                view.append_lines(lines)
        if self._stats_dirty:
            self._stats_dirty = False
            stats = self.monitor.stats
            self.stat_diamonds.value.setText(format_int(stats.diamonds))
            live = self._state[0] != DISCONNECTED         # "agora" não vale depois que a live acaba
            self.stat_viewers.value.setText(format_int(stats.viewers if live else 0))
            self.stat_viewers.setToolTip("Quantas pessoas estão assistindo, segundo o TikTok.\n"
                                         f"Maior número nesta sessão: {format_int(stats.peak_viewers)}.")
            self.stat_units.value.setText(format_int(stats.gift_units))
            self.stat_messages.value.setText(format_int(stats.messages))
            self.stat_likes.value.setText(format_int(stats.likes))
            self.activity_page.show_stats(stats)
        self.goals_page.refresh_if_needed()
        self.activity_page.flush()
        if self._likes_tick % 5 == 0:             # rankings: no máximo 2 vezes por segundo
            self._update_overlay()
            for page in self.ranking_pages:
                page.refresh_if_needed()
        self._likes_tick += 1
        if self.rival.active or self.rival.username:
            stats = self.rival.stats
            title = (f"Presentes de @{self.rival.username} · {format_int(stats.diamonds)} moedas"
                     if self.rival.username else "Presentes do adversário")
            if title != self._rival_title:
                self._rival_title = title
                self.rival_gifts.title_label.setText(title)

    def _add_log(self, level: str, text: str) -> None:
        text = one_line(text)
        role = level if level in ("success", "warning", "error") else "text"
        self._log_buffer.append(Line(((f"[{datetime.now():%H:%M:%S}] ", "time"), (text, role))))
        self._last_log = text
        self._elide_last_log()

    def _elide_last_log(self) -> None:
        text = "" if self.config.log_expanded else getattr(self, "_last_log", "")
        self.log_last.setText(self.log_last.fontMetrics().elidedText(
            text, Qt.ElideRight, max(0, self.log_last.width() - 4)))

    # ---------------------------------------------------- busca e blacklist
    def _focus_search(self) -> None:
        for button in self._page_buttons:
            button.setChecked(False)
        self.chat_panel.search.setFocus()
        self.chat_panel.search.selectAll()

    def _person_actions(self, menu: QMenu, line: Line, panel: HistoryPanel | None = None) -> None:
        who = one_line(person_label(line.nickname, line.username)).replace("&", "&&")
        menu.addAction(who).setEnabled(False)
        entry = self.blacklist.get(line.username) if line.username else None
        if entry:
            action = menu.addAction(qta.icon("mdi6.account-cancel-outline", color=self._p.error),
                                    f"Ver na blacklist ({STATUS_LABELS[entry.status].lower()})")
            action.triggered.connect(lambda: self._open_blacklist_at(line.username))
        else:
            action = menu.addAction(qta.icon("mdi6.account-cancel-outline", color=self._p.error),
                                    "Adicionar à blacklist")
            action.setEnabled(bool(line.username))     # sem @ não há como achar a pessoa depois
            action.triggered.connect(lambda: self._add_to_blacklist(line))
        search = menu.addAction(qta.icon("mdi6.magnify", color=self._p.accent), "Ver só mensagens desta pessoa")
        search.triggered.connect(lambda: self._search_person(line, panel))
        if line.username:
            menu.addAction("Copiar @").triggered.connect(
                lambda: QGuiApplication.clipboard().setText(f"@{line.username}"))

    def _search_person(self, line: Line, panel: HistoryPanel | None = None) -> None:
        target = self.rival_chat if panel in (self.rival_chat, self.rival_gifts) else self.chat_panel
        target.search.setText(f"(@{line.username})" if line.username else line.nickname)
        target.search.setFocus()

    def _add_to_blacklist(self, line: Line) -> None:
        try:
            added = self.blacklist.add(line.username, line.nickname, line.message, line.live_username)
        except OSError as ex:
            added = False
            self.monitor.log.emit("error", f"Não foi possível salvar a blacklist em disco ({ex.strerror or ex}).")
        if added:
            self.monitor.log.emit("info", f"{person_label(line.nickname, line.username)} adicionado à blacklist.")
        self.blacklist_page.reload()
        self._update_blacklist_button()

    def _open_blacklist_at(self, username: str) -> None:
        self.blacklist_button.setChecked(True)
        self.blacklist_page.select(username)

    def _show_page(self, button: QPushButton, visible: bool) -> None:
        if visible:
            for other in self._page_buttons:
                if other is not button and other.isChecked():
                    other.blockSignals(True)
                    other.setChecked(False)
                    other.blockSignals(False)
            page = self._page_buttons[button]
            if page is self.goals_page:
                self.goals_page.reload()
            elif page in (self.rankings_page, self.reports_page):
                page.reload()
            elif page is self.overlay_page:
                page.preview.gift_image = self._example_gift_image()
                page.preview.jar_samples = self._jar_samples()
                page.reload_sounds()
            self.pages.setCurrentWidget(page)
        elif self.pages.currentWidget() in self._pages_of(button):
            self.pages.setCurrentWidget(self.body)
        self.battle_bar.setVisible(self.battle_button.isChecked() and self.pages.currentWidget() is self.body)
        self._update_tab_buttons()

    def _update_blacklist_button(self) -> None:
        pending = self.blacklist.pending_count()
        self.blacklist_button.setText(str(pending) if pending else "")
        tip = "Blacklist" + (f": {pending} {'pendente' if pending == 1 else 'pendentes'}" if pending else "")
        self.blacklist_button.setToolTip(tip)
        self.blacklist_button.setAccessibleName(tip)
        color = self._p.accent if self.pages.currentWidget() is self.blacklist_page else \
            self._p.error if pending else self._p.text
        self.blacklist_button.setIcon(qta.icon("mdi6.account-cancel-outline", color=color))

    def _update_goals_button(self) -> None:
        pending = self.goals.pending_count()
        self.goals_button.setText(str(pending) if pending else "")
        tip = "Metas de moedas" + (f": {pending} {'recompensa' if pending == 1 else 'recompensas'} a entregar"
                                   if pending else "")
        self.goals_button.setToolTip(tip)
        self.goals_button.setAccessibleName(tip)
        color = self._p.accent if self.pages.currentWidget() is self.goals_page else \
            self._p.warn if pending else self._p.text
        self.goals_button.setIcon(qta.icon("mdi6.trophy-outline", color=color))

    # ----------------------------------------------------- eventos da live
    def _my_chat(self, message: ChatMessage) -> None:
        self.comments.add_count(message.username, message.nickname, 1, message.timestamp)
        self.follow_book.learn(message.username, message.identity)
        self.fan_book.learn(message.username, message.identity)
        self._read_aloud(message)
        self.comments_page.mark_dirty()
        self._remember(self._my_seen, message.username)
        self._chat_buffer.append(chat_line(message, self._mark_mine(message.username)))

    def _my_gift(self, gift: GiftReceived) -> None:
        self._remember(self._my_seen, gift.username)
        self.gifters.add(gift)
        self.follow_book.learn(gift.username, gift.identity)
        self.fan_book.gift(gift)
        self.gifts_page.mark_dirty()
        crossed = (gift.event_id or id(gift)) in self._crossed
        mark = ("rival", "Enviado da live do adversário para você") if crossed else self._mark_mine(gift.username)
        self._gift_buffer.append(gift_line(gift, mark))
        reached = self.goals.add_gift(gift) if self._recording.goals else []
        if gift.diamond_total and self._recording.goals:
            self.goals_page.mark_dirty()
        for item in reached:
            self._gift_buffer.append(goal_line(item, gift.timestamp))
            who = person_label(item.supporter.nickname, item.supporter.username)
            self.monitor.log.emit("success", f"Meta atingida: {who} {goal_text(item)}.")
        if reached:
            self._update_goals_button()

    def _route_foreign(self, gift: GiftReceived, target: Monitor, source: Monitor) -> None:
        """Presente para o outro criador da batalha: vai para o painel e os números dele.

        Se a live dele não estiver sendo monitorada, conta onde chegou, como antes:
        nenhum presente se perde."""
        if target.active and gift.to_username and gift.to_username.casefold() == target.username.casefold():
            self._crossed.remember(gift.event_id or id(gift))
            target.accept_gift(gift, from_other_live=True)
            logger.info("Presente de @%s para @%s levado ao painel de @%s", gift.username, gift.to_username,
                        target.username)
        else:
            source.accept_gift(gift)

    def _update_battle_hosts(self) -> None:
        """Ensina a cada conexão quem é o outro criador, para separar os presentes."""
        names = {p.username.casefold() for p in (self._battle.opponents if self._battle else ()) if p.username}
        if self.rival.username:
            names.add(self.rival.username.casefold())
        self.monitor.other_hosts = names
        self.monitor.other_host_ids = {p.user_id for p in (self._battle.opponents if self._battle else ())
                                       if p.user_id}
        self.rival.other_hosts = {self.monitor.username.casefold()} if self.monitor.username else set()

    def _rival_message(self, message: ChatMessage) -> None:
        self._rival_seen[message.username.casefold()] = self.rival.username
        self._rival_chat_buffer.append(chat_line(message, self._mark_rival(message.username),
                                                 f"@{self.rival.username}"))

    def _rival_gift(self, gift: GiftReceived) -> None:
        if gift.username:
            self._rival_seen[gift.username.casefold()] = self.rival.username
        crossed = (gift.event_id or id(gift)) in self._crossed
        mark = ("ally", "Enviado da sua live para o adversário") if crossed else self._mark_rival(gift.username)
        self._rival_gift_buffer.append(gift_line(gift, mark, f"@{self.rival.username}"))

    @staticmethod
    def _remember(seen: set[str], username: str) -> None:
        if username:
            seen.add(username.casefold())

    def _mark_mine(self, username: str) -> Mark:
        rival = self._rival_seen.get(username.casefold()) if username else None
        return ("rival", f"Também apareceu na live de @{rival}") if rival else None

    def _mark_rival(self, username: str) -> Mark:
        return ("ally", "Também apareceu na sua live") if username and username.casefold() in self._my_seen else None

    # --------------------------------------------------------- modo batalha
    def _on_battle(self, update: BattleUpdate) -> None:
        self._battle = update
        self._update_battle_hosts()
        self.battle_bar.show_battle(update, self.monitor.username)
        self._show_battle(update)
        rival = update.opponent
        if update.phase == "end":
            self._clear_bonus(0, 1)
            if update.result in BATTLE_EVENTS:
                self._mascot(BATTLE_EVENTS[update.result])
            if self.config.battle_disconnect and self._rival_was_opponent():
                self._rival_off_timer.start()
                self.monitor.log.emit("info", f"Batalha encerrada: a live de @{self.rival.username} será desconectada "
                                              "em 1 minuto, se não começar outra batalha.")
        else:
            self._rival_off_timer.stop()                   # começou outra: continua (ou troca de adversário)
        if update.phase == "start":
            names = ", ".join(p.label() for p in update.opponents)
            self.monitor.log.emit("warning", f"Batalha iniciada contra {names}.")
            self._mascot("start")
            if rival and self.config.battle_auto:
                self.battle_button.setChecked(True)
                self._connect_rival(rival.username, rival.room_id)
            elif rival and not self.rival.active:
                self.battle_bar.rival_input.setText(rival.username)

    # ------------------------------------------- bônus da batalha (2x, 3x)
    def _on_bonus(self, side: int, update: BonusUpdate) -> None:
        """side: 0 = a sua live, 1 = a do adversário."""
        other = 1 - side
        if update.kind in ("battle", "first"):             # valem para os dois lados; o começo, só pelo relógio da sua live
            for each in (0, 1) if side == 0 or update.kind == "first" else ():
                self._bonus_lines(each, self._bonuses[each][0].feed(update, time.time()))
            self._tick_bonus()
            return
        self._bonus_lines(side, self._bonuses[side][0].feed(update, time.time()))
        if update.kind == "both" and self._bonuses[other][0].stage:       # vale para os dois: acerta o relógio do outro
            self._bonus_lines(other, self._bonuses[other][0].feed(update, time.time()))
        self._tick_bonus()

    def _on_power(self, used: PowerUse) -> None:
        """Alguém usou um poder a favor da sua live: o mascote faz a cena dele."""
        if self.overlay.running:
            data = power(self.config, used.kind, single_line(used.who), used.multiple)
            if data is not None:
                self.overlay.react(data)

    def _tick_bonus(self) -> None:
        now, running = time.time(), False
        for side, (clock, strip, _buffer) in enumerate(self._bonuses):
            self._bonus_lines(side, clock.tick(now))
            state = clock.state(now)
            strip.show_state(state)
            running = running or state is not None
        if running and not self._bonus_timer.isActive():
            self._bonus_timer.start()
        elif not running:
            self._bonus_timer.stop()

    def _bonus_lines(self, side: int, lines: list[tuple[str, str]]) -> None:
        for text, role in lines:
            self._bonuses[side][2].append(Line(((f"[{format_moment(datetime.now())}] ", "time"), ("BÔNUS  ", "strong"),
                                                (text, role))))
            logger.info("Bônus da batalha (%s): %s", "adversário" if side else "sua live", text)

    def _clear_bonus(self, *sides: int) -> None:
        for side in sides:
            self._bonuses[side][0].reset()
        self._tick_bonus()

    def _rival_was_opponent(self) -> bool:
        """A live do lado é a do adversário desta batalha (e não outra, aberta à mão)?"""
        names = {p.username.casefold() for p in (self._battle.opponents if self._battle else ())}
        return self.rival.active and self.rival.username.casefold() in names

    def _leave_rival(self) -> None:
        """A batalha acabou faz 1 minuto: para de gastar conexão e processamento com a live do adversário."""
        if self.config.battle_disconnect and self._rival_was_opponent():
            self._pending_rival = None
            self.monitor.log.emit("info", f"Live de @{self.rival.username} desconectada: a batalha já acabou.")
            self.rival.stop()

    def _connect_rival(self, username: str, room_id: str | None) -> None:
        self.battle_bar.rival_input.setText(username)
        if self.rival.active:
            if username and username.casefold() == self.rival.username.casefold():
                return
            self._pending_rival = (username, room_id)       # conecta quando a conexão atual fechar
            self.rival.stop()
            return
        self._pending_rival = None
        self.rival.start(username, room_id)

    def _toggle_rival(self) -> None:
        self._rival_off_timer.stop()                       # escolha sua: não desfaz sozinho
        if self.rival.active:
            self._pending_rival = None
            self.rival.stop()
            return
        rival = self._battle.opponent if self._battle else None
        typed = clean_username(self.battle_bar.rival_input.text())
        room = rival.room_id if rival and typed and typed.casefold() == rival.username.casefold() else None
        if not self.rival.start(typed, room):
            self.battle_bar.rival_input.setFocus()

    def _rival_state(self, state: str, username: str, _room_id: str) -> None:
        self._update_battle_hosts()
        self.battle_bar.show_rival_state(state, username)
        if state == DISCONNECTED and self._bonuses[1][0].stage not in ("before", "first"):     # esse vem da sua live
            self._clear_bonus(1)
        if state == DISCONNECTED and self._pending_rival:
            username, room = self._pending_rival
            self._pending_rival = None
            self.rival.start(username, room)

    def _rival_session(self, username: str) -> None:
        self.refresh()
        self.rival_chat.title_label.setText(f"Chat de @{username}")
        divider = Line(((f"── Nova sessão: @{username}, {datetime.now():%d/%m/%Y %H:%M} ──", "muted"),))
        for view in (self.rival_chat.view, self.rival_gifts.view):
            view.append_lines([divider])
            view.scroll_to_end()

    def _set_battle_mode(self, enabled: bool) -> None:
        if not enabled and self.pages.currentWidget() is not self.body:
            # Ligado e com outra aba aberta: o clique volta para a batalha em vez de desligá-la.
            self.battle_button.blockSignals(True)
            self.battle_button.setChecked(True)
            self.battle_button.blockSignals(False)
            for button in self._page_buttons:
                button.setChecked(False)
            return
        if enabled:
            for button in self._page_buttons:
                button.setChecked(False)
            self._normal_sizes = self.panels.sizes()[:2]
            self.mine_column.insertWidget(0, self.chat_panel)
            self.mine_column.insertWidget(1, self.gift_panel)
            self.mine_column.show()
            self.rival_column.show()
            half = max(1, self.panels.width() // 2)
            self.panels.setSizes([half, half])
            self.mine_column.setSizes([1, 1])
            self.rival_column.setSizes([1, 1])
            self.chat_panel.title_label.setText("Seu chat")
            self.gift_panel.title_label.setText("Seus presentes")
        else:
            self._pending_rival = None
            if self.rival.active:
                self.rival.stop()
            self.panels.insertWidget(0, self.chat_panel)
            self.panels.insertWidget(1, self.gift_panel)
            self.mine_column.hide()
            self.rival_column.hide()
            self.panels.setSizes([*getattr(self, "_normal_sizes", [700, 700]), 0, 0])
            self.chat_panel.title_label.setText("Histórico do Chat")
            self.gift_panel.title_label.setText("Histórico de Presentes")
        self.battle_bar.setVisible(enabled and self.pages.currentWidget() is self.body)
        self._update_tab_buttons()

    def _set_battle_auto(self, enabled: bool) -> None:
        self.config.battle_auto = enabled
        self._save_timer.start()

    def _update_tab_buttons(self) -> None:
        """Destaca só o botão da tela que está aberta."""
        on_monitor = self.pages.currentWidget() is self.body
        current = {self.battle_button: self.battle_button.isChecked() and on_monitor,
                   **{button: self.pages.currentWidget() in self._pages_of(button) for button in self._page_buttons}}
        for button, active in current.items():
            if button.property("current") != active:
                button.setProperty("current", active)
                button.style().unpolish(button)
                button.style().polish(button)
        self._update_blacklist_button()
        self._update_goals_button()
        self._update_page_icons()
        color = self._p.accent if self.pages.currentWidget() in self._pages_of(self.interactions_button) \
            else self._p.text
        self.interactions_button.setIcon(qta.icon("mdi6.music-note-outline", color=color))
        self._update_battle_button()

    def _pages_of(self, button: QPushButton) -> tuple:
        """Telas que pertencem a um botão do topo (a de sons tem também a leitura do chat)."""
        if button is self.interactions_button:
            return self.interactions_page, self.tts_page
        return (self._page_buttons[button],)

    def open_overlay_page(self) -> None:
        self.overlay_button.setChecked(True)

    def _open_subpage(self, page) -> None:
        self.pages.setCurrentWidget(page)
        if page is self.tts_page:
            self.tts_page.reload()
        self._update_tab_buttons()

    def _update_page_icons(self) -> None:
        current = self.pages.currentWidget()
        for button, page, icon in ((self.rankings_button, self.rankings_page, "mdi6.podium"),
                                   (self.activity_button, self.activity_page, "mdi6.account-group-outline"),
                                   (self.reports_button, self.reports_page, "mdi6.chart-line"),
                                   (self.overlay_button, self.overlay_page, "mdi6.monitor-star")):
            button.setIcon(qta.icon(icon, color=self._p.accent if current is page else self._p.text))

    # --------------------------------------------------------- resumo da live
    def _live_finished(self) -> None:
        summary = self.build_summary()
        if summary is None:
            return
        self._save_summary(summary)
        self._keep_live(finished=True)
        if self._overlay_battle is not None and not self._battle_off_timer.isActive():
            self._battle_off_timer.start(10_000)           # o placar que ficava "até a próxima" não espera mais nada
        if self.pages.currentWidget() is self.reports_page:
            self.reports_page.reload()
        if self.config.show_summary:
            self.show_summary(summary)

    def build_summary(self) -> LiveSummary | None:
        if self._session_start is None or not self.monitor.username:
            return None
        live_now = self.monitor.active
        end = datetime.now().astimezone() if live_now or self._session_end is None else self._session_end

        return build_summary(self.monitor.username, self._session_start, end, live_now, self.monitor.stats,
                             self.gifters, self.comments, self.likes, self._battle_results(),
                             self.gifters.most_sent(), self.monitor.rooms)

    def _battle_results(self) -> list[str | None]:
        return self._earlier_results + [record.result for record in self._session_battles]

    def show_summary(self, summary: LiveSummary | None = None) -> None:
        summary = summary or self.build_summary()
        if summary is None:
            self._info("Resumo da live", "Conecte numa live primeiro: o resumo mostra os números desde que "
                                         "você conectou.")
            return
        if self.summary_dialog is not None:
            self.summary_dialog.close()
        self.summary_dialog = SummaryDialog(summary, self._p, self.monitor.log.emit, self,
                                            on_history=self.show_summary_history, on_export=self.export_lives)
        self.summary_dialog.setAttribute(Qt.WA_DeleteOnClose)
        self.summary_dialog.destroyed.connect(lambda: setattr(self, "summary_dialog", None))
        self.summary_dialog.show()

    def export_lives(self, parent, summaries: list[LiveSummary]) -> None:
        ask_export(parent, self.history_root, summaries, self.monitor.log.emit, self.monitor.storage.run)

    def show_summary_history(self) -> None:
        try:
            summaries = load_summaries(self.history_root)
        except OSError as ex:
            self.monitor.log.emit("error", f"Não foi possível ler os resumos ({ex.strerror or ex}).")
            return
        if self.history_dialog is not None:
            self.history_dialog.close()
        self.history_dialog = SummaryHistoryDialog(summaries, self._p, self.monitor.log.emit, self,
                                                   root=self.history_root,
                                                   live_now=self.monitor.session_id if self.monitor.active else "",
                                                   run=self.monitor.storage.run,
                                                   current=lambda: self.build_summary() if self.monitor.active else None)
        self.history_dialog.setAttribute(Qt.WA_DeleteOnClose)
        self.history_dialog.destroyed.connect(lambda: setattr(self, "history_dialog", None))
        self.history_dialog.finished.connect(                 # resumos juntados, apagados ou recuperados
            lambda _r: self.reports_page.reload() if self.pages.currentWidget() is self.reports_page else None)
        self.history_dialog.show()
        self.history_dialog.raise_()

    def _save_summary(self, summary: LiveSummary) -> None:
        """Guarda o texto do resumo junto do histórico do dia (se algo desta live está sendo gravado)."""
        if not self._records_something():
            return
        try:
            # Continuação: este resumo toma o lugar do que tinha sido guardado na interrupção.
            (replace_summary if self._resumed else save_summary)(self.history_root, summary)
        except OSError as ex:
            self.monitor.log.emit("warning", f"Não foi possível gravar o resumo da live ({ex.strerror or ex}).")

    def _update_battle_button(self) -> None:
        mode = self.battle_button.isChecked()
        on_monitor = self.pages.currentWidget() is self.body
        # Ligado mas em outra aba: espadas vermelhas avisam que a batalha continua.
        color = self._p.accent if mode and on_monitor else self._p.error if mode else self._p.text
        self.battle_button.setIcon(qta.icon("mdi6.sword-cross", color=color))
        self.battle_button.setToolTip("Voltar ao modo batalha (continua ligado)" if mode and not on_monitor else
                                      "Sair do modo batalha" if mode else
                                      "Modo batalha: sua live e a do adversário lado a lado")

    def _show_battle_history(self) -> None:
        BattleHistoryDialog(load_battles(self.history_root), self._p, self).exec()

    def _gift_image_ready(self, key: str, image) -> None:
        for panel in (self.gift_panel, self.rival_gifts):
            panel.view.update_image(key, image)

    # ---------------------------------------------------------- atualização
    def sync_library(self, manual: bool = False, quiet_if_none: bool = False) -> None:
        """Baixa os sons padrão novos do repositório.

        manual: botão "Buscar sons padrão" (sempre responde). quiet_if_none: "Verificar
        atualizações agora" (só avisa se chegaram sons novos)."""
        if self._library_worker is not None:
            return
        worker = LibrarySyncWorker(self.interactions.library_folder, self)
        worker.done.connect(lambda names: self._library_synced(names, manual or (quiet_if_none and bool(names))))
        worker.failed.connect(lambda message: self._library_failed(message, manual))
        worker.finished.connect(self._library_worker_done)
        self._library_worker = worker
        self.interactions_page.sync_button.setEnabled(False)
        worker.start()

    def _library_worker_done(self) -> None:
        worker, self._library_worker = self._library_worker, None
        self.interactions_page.sync_button.setEnabled(True)
        if worker is not None:
            worker.deleteLater()

    def _library_synced(self, names: list, manual: bool) -> None:
        if names:
            self.overlay_page.reload_sounds()
            shown = ", ".join(Path(n).name for n in names[:5]) + ("…" if len(names) > 5 else "")
            self.monitor.log.emit("success", f"Sons padrão: {len(names)} "
                                             f"{'novo' if len(names) == 1 else 'novos'} na biblioteca ({shown}).")
        if manual:
            self._info("Sons padrão", f"{len(names)} {'som novo baixado' if len(names) == 1 else 'sons novos baixados'}"
                       " para a pasta Padrão da biblioteca." if names else "A biblioteca padrão já está em dia.")

    def _library_failed(self, message: str, manual: bool) -> None:
        if manual:
            self._info("Sons padrão", f"Não foi possível buscar os sons padrão: {message}.")
        else:
            logger.info("Sons padrão: %s", message)

    def check_updates(self, manual: bool = False) -> None:
        # Sons padrão vêm junto: no "Verificar atualizações agora", avisa se chegaram sons novos.
        self.sync_library(quiet_if_none=manual)
        if self._update_worker is not None:
            return
        self._manual_check = manual
        worker = CheckWorker(self)
        worker.found.connect(self._update_checked)
        worker.failed.connect(self._update_check_failed)
        worker.finished.connect(self._update_worker_done)
        self._update_worker = worker
        worker.start()

    def _update_worker_done(self) -> None:
        worker, self._update_worker = self._update_worker, None
        if worker is not None:
            worker.deleteLater()

    def _update_checked(self, release) -> None:
        if release is None or not is_newer(release.version):
            if self._manual_check:
                self._info("Atualizações", f"Você já está na versão mais recente ({VERSION}).")
            return
        if not self._manual_check and release.version == self.config.skipped_update:
            return
        self._release = release
        self.update_banner.offer(release.version, self._update_detail())
        self.monitor.log.emit("info", f"Versão {release.version.lstrip('vV')} disponível (você usa a {VERSION}).")

    def _update_detail(self) -> str:
        if current_executable() is None:
            return "Abra a página da versão para baixar."
        if self.monitor.active:
            return ("O programa baixa, reabre e volta sozinho para a live, com os números de antes. "
                    "Os overlays somem por alguns segundos.")
        return "O programa baixa, troca o arquivo e reabre sozinho."

    def _update_check_failed(self, message: str) -> None:
        if self._manual_check:
            self._info("Atualizações", f"Não foi possível procurar atualizações: {message}.")
        else:
            logger.info("Procura automática de atualização falhou: %s", message)

    def _show_release_notes(self) -> None:
        if self._release:
            notes = self._release.notes or "Nenhuma descrição foi publicada para esta versão."
            self._info(f"Novidades da versão {self._release.version.lstrip('vV')}", notes)

    def _skip_update(self) -> None:
        if self._release:
            self.config.skipped_update = self._release.version
            self._save_timer.start()
        self.update_banner.hide()

    def _start_update(self) -> None:
        release, executable = self._release, current_executable()
        if release is None:
            return
        if executable is None:            # rodando pelo código-fonte: só abre a página
            QDesktopServices.openUrl(QUrl(release.page_url))
            return
        worker = DownloadWorker(release, executable, self)
        worker.progress.connect(self.update_banner.downloading)
        worker.failed.connect(self._update_failed)
        worker.ready.connect(self._restart_into)
        worker.finished.connect(worker.deleteLater)
        self.update_banner.downloading(0)
        self.monitor.log.emit("info", f"Baixando a versão {release.version.lstrip('vV')}…")
        worker.start()

    def _update_failed(self, message: str) -> None:
        self.update_banner.failed(message)
        self.monitor.log.emit("error", f"A atualização não foi instalada: {message}.")

    def _restart_into(self, path: str) -> None:
        self.restart_path = path
        self.monitor.log.emit("success", "Versão nova instalada. Reabrindo…")
        if self.monitor.active and self.monitor.state != STOPPING:
            UpdateNote(self.monitor.username, datetime.now().astimezone(), self._was_connected or self._resumed,
                       asdict(self._recording)).leave(self.update_note)
        self.close()

    def _info(self, title: str, text: str) -> None:
        box = QMessageBox(QMessageBox.Information, title, text, parent=self)
        box.addButton("OK", QMessageBox.AcceptRole)
        box.exec()

    # -------------------------------------------------------- configurações
    def _recording_short(self) -> str:
        r = self._recording
        return "gravando" if (r.chat or r.gifts or r.battles or r.activity) else "sem gravar"

    def _set_ask_history(self, enabled: bool) -> None:
        if enabled:                       # volta a perguntar também nas lives marcadas "não perguntar"
            for choice in self.config.history_choices.values():
                choice["ask"] = True

    def _offer_key(self, _level: str, text: str) -> None:
        if KEY_HINT in text:
            self.key_action.setVisible(True)

    def _edit_key(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Chave da Euler Stream")
        text = QLabel("Para entrar em uma live, o programa usa o servidor de assinatura da Euler Stream, "
                      "que limita o número de conexões por dia. Se aparecer aviso de limite, crie uma chave "
                      "gratuita em <a href='https://www.eulerstream.com/'>eulerstream.com</a> e cole aqui. "
                      "A chave fica cifrada pelo Windows, fora do config.json.")
        text.setWordWrap(True)
        text.setOpenExternalLinks(True)
        field = QLineEdit(self.secrets.get())
        field.setEchoMode(QLineEdit.Password)
        field.setPlaceholderText("Deixe vazio para usar sem chave")
        field.setAccessibleName("Chave da Euler Stream")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Salvar")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        for widget in (text, field, buttons):
            layout.addWidget(widget)
        dialog.setMinimumWidth(460)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self.secrets.set(field.text())
            self.monitor.log.emit("info", "Chave atualizada; vale a partir da próxima conexão.")
        except OSError as ex:
            self.monitor.log.emit("error", f"A chave vale só até fechar o programa; não foi possível gravá-la ({ex}).")
        self.monitor.sign_api_key = self.rival.sign_api_key = self.secrets.get()

    def open_history_folder(self) -> None:
        try:
            self.history_root.mkdir(parents=True, exist_ok=True)
        except OSError as ex:
            self.monitor.log.emit("error", f"Não foi possível criar a pasta dos históricos ({ex.strerror}).")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.history_root))):
            self.monitor.log.emit("error", f"Não foi possível abrir a pasta. Ela está em: {self.history_root}")

    def _toggle_theme(self) -> None:
        self.config.theme = "light" if self.config.theme == "dark" else "dark"
        self._p = theme.palette(self.config.theme)
        self._apply_theme()
        self._save_timer.start()

    @staticmethod
    def _check_image(p) -> str:
        """Desenha o "✓" das caixas de seleção num arquivo temporário (a folha de estilo pede uma imagem)."""
        path = Path(QStandardPaths.writableLocation(QStandardPaths.TempLocation)) / f"ttlm_check_{p.on_accent[1:]}.png"
        if not path.exists():
            qta.icon("mdi6.check-bold", color=p.on_accent).pixmap(QSize(28, 28)).save(str(path))
        return path.as_posix()

    @staticmethod
    def _arrow_image(p) -> str:
        """A seta das listas de escolha, também num arquivo temporário."""
        path = Path(QStandardPaths.writableLocation(QStandardPaths.TempLocation)) / f"ttlm_seta_{p.muted[1:]}.png"
        if not path.exists():
            qta.icon("mdi6.chevron-down", color=p.muted).pixmap(QSize(32, 32)).save(str(path))
        return path.as_posix()

    def _apply_theme(self, rerender: bool = True) -> None:
        p = self._p
        QApplication.instance().setStyleSheet(theme.stylesheet(p, self._check_image(p), self._arrow_image(p)))
        dark = self.config.theme == "dark"
        self.logo.setPixmap(qta.icon("mdi6.access-point", color=p.accent).pixmap(QSize(28, 28)))
        self.folder_button.setIcon(qta.icon("mdi6.folder-open-outline", color=p.accent))
        self.theme_button.setIcon(qta.icon("mdi6.white-balance-sunny" if dark else "mdi6.weather-night", color=p.text))
        self.theme_button.setToolTip("Usar tema claro" if dark else "Usar tema escuro")
        self.theme_button.setAccessibleName(self.theme_button.toolTip())
        self.settings_button.setIcon(qta.icon("mdi6.cog-outline", color=p.text))
        self._update_log_icon()
        self._update_blacklist_button()
        self._update_goals_button()
        self._update_battle_button()
        self._update_page_icons()
        sounds = self.pages.currentWidget() in self._pages_of(self.interactions_button)
        self.interactions_button.setIcon(qta.icon("mdi6.music-note-outline", color=p.accent if sounds else p.text))
        self.blacklist_page.set_palette(p)
        self.goals_page.set_palette(p)
        self.rankings_page.set_palette(p)
        self.activity_page.set_palette(p)
        self.reports_page.set_palette(p)
        self.interactions_page.set_palette(p)
        self.tts_page.set_palette(p)
        self.overlay_page.set_palette(p)
        self.battle_bar.set_palette(p)
        self.my_bonus.set_palette(p)
        self.rival_bonus.set_palette(p)
        self.update_banner.set_palette(p)
        self.battle_bar.show_battle(self._battle, self.monitor.username)
        self.battle_bar.show_rival_state(self.rival.state, self.rival.username)
        self.mine_column.set_palette(p)
        self.rival_column.set_palette(p)
        for card in self.stat_cards:
            card.set_palette(p)
        self.panels.set_palette(p)
        self.body.set_palette(p)
        if rerender:
            self.chat_panel.set_palette(p)
            self.gift_panel.set_palette(p)
            self.rival_chat.set_palette(p)
            self.rival_gifts.set_palette(p)
            self.log_view.set_palette(p)
            self._show_state(*self._state)

    # --------------------------------------------------------------- layout
    def _update_log_icon(self) -> None:
        self.log_toggle.setIcon(qta.icon(
            "mdi6.chevron-down" if self.config.log_expanded else "mdi6.chevron-right", color=self._p.accent))
        self.log_toggle.setToolTip("Recolher" if self.config.log_expanded else "Expandir")

    def _set_log_expanded(self, expanded: bool, save: bool = True) -> None:
        if self.config.log_expanded and not expanded and self.isVisible():
            self._log_sizes = self.body.sizes()
        self.config.log_expanded = expanded
        self.log_view.setVisible(expanded)
        if expanded:
            self.log_card.setMaximumHeight(16777215)
            self.body.setSizes(self._log_sizes)
        else:
            margins = self.log_card.layout().contentsMargins()
            height = self.log_toggle.sizeHint().height() + margins.top() + margins.bottom() + 2
            self.log_card.setMaximumHeight(height)
            self.body.setSizes([max(1, self.body.height() - height), height])
        self.body.handle(1).setEnabled(expanded)
        self._update_log_icon()
        self._elide_last_log()
        if save:
            self._save_timer.start()

    def _remember_layout(self, *_args) -> None:
        if not self.battle_button.isChecked():
            self.config.splitter_panels = self.panels.sizes()[:2]
        if self.config.log_expanded:
            self._log_sizes = self.config.splitter_log = self.body.sizes()
        self._save_timer.start()

    def _fit_to_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.resize(min(self.width(), area.width()), min(self.height(), area.height() - 32))
            self.move(area.x() + (area.width() - self.width()) // 2,
                      area.y() + max(0, (area.height() - self.height()) // 2 - 12))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "log_last"):
            self._elide_last_log()
            self.title.setVisible(self.width() >= 1420)
            narrow = self.width() < 1200             # janela estreita: o detalhe fica só na dica do mouse
            self.status_detail.setVisible(not narrow)
            self.user_input.setMinimumWidth(150 if narrow else 215)
            self.connect_button.setMinimumWidth(120 if narrow else 138)
            self._header_row.setSpacing(6 if narrow else 10)
            self.folder_button.setText("Abrir pasta dos históricos" if self.width() >= 1500 else "")
            if self._state[0] == CONNECTED:
                self._show_state(*self._state)
        if self.isVisible() and not self.isMaximized():
            self.config.window_width, self.config.window_height = self.width(), self.height()
            self._save_timer.start()

    def _save_config(self) -> None:
        try:
            self.store.save()
            self._save_failed = False
        except OSError as ex:
            if not self._save_failed:
                self._save_failed = True
                self.monitor.log.emit("error", f"Não foi possível salvar as configurações ({ex.strerror}).")

    def closeEvent(self, event) -> None:
        end_process_after(CLOSE_LIMIT)
        self._closing = True                       # daqui em diante, quem guarda a live é este método
        self.config.window_maximized = self.isMaximized()
        self._remember_layout()
        self._save_timer.stop()
        self._save_config()
        self.hide()
        self._refresh_timer.stop()
        self.goals_page.flush()
        self.interactions_page.flush()
        self.overlay.stop()
        self.overlay_page.preview.release()
        self.tts.shutdown()
        self.reports_page.shutdown()
        self.sound_player.shutdown()
        self.gift_images.shutdown()
        for worker in (self._library_worker, self._update_worker):
            if worker is not None:
                worker.wait(5000)
        if self.monitor.active and self._was_connected and self._session_end is None:
            self._session_end = datetime.now().astimezone()        # fechou o programa no meio da live
            summary = self.build_summary()
            if summary is not None:
                self._save_summary(replace(summary, live_now=False))
                self._keep_live(finished=True)
        self.rival.shutdown()
        self.monitor.shutdown()
        super().closeEvent(event)


def show(window: MainWindow) -> None:
    if window.config.window_maximized:
        window.showMaximized()
    else:
        window.show()


def app_icon(path: Path) -> QIcon:
    return QIcon(str(path))
