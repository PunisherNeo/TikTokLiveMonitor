"""Aba "Overlay da live": escolher a peça, ajustar vendo a prévia e copiar o link para o OBS / LIVE Studio."""
from __future__ import annotations

from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QLocale, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox, QVBoxLayout,
                               QWidget)

from services.alert_sounds import KINDS, AlertSounds
from services.battle_series import BEST_OF
from services.config_store import Config, ConfigStore
from services.gift_jar import FULL, notice_color
from services.mascot import habit, power, reaction
from services.neon_page import FONTS as NEON_FONTS
from services.overlay import (BATTLE_LAYOUTS, GOAL_KINDS, NEON_SHOW, THEMES, OverlayServer, overlay_url, piece_size, valid_color,
                              valid_theme)
from ui.mascot_panel import MascotPanel
from ui.overlay_preview import OverlayPreview
from ui.theme import Palette

# peça -> (nome, descrição)
PIECES = {"tudo": ("Tudo junto", "As peças numa fonte só, do tamanho da tela da live"),
          "alerta": ("Alerta", "Aparece quando chega um presente ou um novo seguidor"),
          "top": ("Top presenteadores", "Quem mais enviou moedas nesta live"),
          "curtidas": ("Top curtidas", "Quem mais curtiu nesta live"),
          "meta": ("Barra de meta", "Quanto falta para a meta da live"),
          "batalha": ("Batalha", "A sua foto, a do oponente e os pontos da batalha ao vivo"),
          "mascote": ("Mascote", "O gatinho que reage a presentes, seguidores e batalhas"),
          "pote": ("Pote", "Cada presente recebido cai num pote de vidro, que vai enchendo"),
          "neon": ("Painel Neon", "Um letreiro de neon com os nomes do Top gifters e do Top curtidas passando")}
OWN_STYLE = ("batalha", "mascote", "pote", "neon")             # não seguem o layout nem entram no "Tudo junto"
UPLOAD = "enviar"
NEON_PANELS = {"neon": "Os dois juntos", "neon-gifters": "Só o Top gifters", "neon-curtidas": "Só o Top curtidas"}   # cada um é um link
NEON_COLORS = {"gifters": "Top gifters", "likes": "Top curtidas", "names": "Nomes"}      # o que tem cor própria
BACKGROUNDS = {"live": "Live", "escuro": "Escuro", "claro": "Claro"}
HELP = ("<b>OBS:</b> Fontes &gt; + &gt; Navegador. Cole o link em URL e use a largura e a altura indicadas.<br><br>"
        "<b>TikTok LIVE Studio:</b> Adicionar fonte &gt; Link. Cole o link e ligue \"Resolução personalizada\" com o "
        "tamanho indicado. Se ele recusar o link, mude a porta para 80 e copie de novo.<br><br>"
        "O fundo é transparente. Abra este programa antes do OBS; se a peça não aparecer, atualize a fonte.<br><br>"
        "<b>Testar na live</b> mostra dados de mentira por alguns segundos na sua cena, para posicionar as peças.")


def _spin(low: int, high: int, value: int, step: int = 1, suffix: str = "") -> QSpinBox:
    box = QSpinBox()
    box.setLocale(QLocale(QLocale.Portuguese, QLocale.Brazil))
    box.setRange(low, high)
    box.setSingleStep(step)
    box.setGroupSeparatorShown(True)
    box.setValue(value)
    box.setSuffix(suffix)
    box.setFixedWidth(150)
    return box


def _font_box(current: str, first: dict[str, str] | None = None) -> QComboBox:
    """As fontes que vêm com o programa e as instaladas no computador, estas escritas nelas mesmas."""
    box = QComboBox()
    for family, about in {**(first or {}), "Fredoka": "arredondada", "Grandstander": "divertida"}.items():
        box.addItem(f"{family} ({about})", family)
    box.insertSeparator(box.count())
    for family in QFontDatabase.families(QFontDatabase.WritingSystem.Latin):
        if not family.startswith("@") and not QFontDatabase.isPrivateFamily(family) and QFontDatabase.isSmoothlyScalable(family):
            box.addItem(family, family)
            box.setItemData(box.count() - 1, QFont(family, 11), Qt.FontRole)
    if box.findData(current) < 0:                # fonte que não está mais instalada: continua marcada
        box.addItem(current, current)
    box.setCurrentIndex(box.findData(current))
    box.setMaxVisibleItems(14)
    box.setFixedWidth(205)
    return box


class OverlayPage(QFrame):
    back_requested = Signal()
    changed = Signal()                       # alguma opção mudou (a janela atualiza o overlay)
    test_requested = Signal()
    wins_edited = Signal(int, int)           # vitórias da série acertadas à mão
    empty_jar_requested = Signal()
    listen_requested = Signal(str)           # tipo de alerta: tocar o som dele agora

    def __init__(self, store: ConfigStore, server: OverlayServer, palette: Palette, on_log, preview_data: Path,
                 sounds: AlertSounds, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.store, self.server, self._p, self._log = store, server, palette, on_log
        self._color = valid_color(store.config.overlay_color)
        self.piece = "tudo"
        self.sounds = sounds
        c = store.config

        title = QLabel("Overlay da live")
        title.setObjectName("panelTitle")
        self.enabled = QCheckBox("Ligado")
        self.enabled.setStyleSheet("font-weight: 600;")
        self.enabled.setToolTip("Os links só funcionam na live com o overlay ligado")
        self.enabled.setChecked(c.overlay_enabled)
        self.status = QLabel()
        self.how = QPushButton("Como usar")
        self.back = QPushButton("Voltar ao monitor")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addSpacing(6)
        top.addWidget(self.enabled)
        top.addWidget(self.status, 1)
        top.addWidget(self.how)
        top.addWidget(self.back)

        self.piece_buttons: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        pieces = QHBoxLayout()
        pieces.setSpacing(6)
        for key, (name, about) in PIECES.items():
            button = QPushButton(name)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setFocusPolicy(Qt.TabFocus)
            button.setToolTip(about)
            button.clicked.connect(lambda _=False, k=key: self.show_piece(k))
            group.addButton(button)
            pieces.addWidget(button)
            self.piece_buttons[key] = button
        pieces.addStretch(1)

        # ---- opções (esquerda)
        self.min_coins = _spin(1, 50000, c.overlay_alert_min, 1, " moeda(s)")
        self.min_coins.setToolTip("Presentes (ou combos) abaixo desse valor não mostram alerta")
        self.seconds = _spin(2, 20, c.overlay_alert_seconds, 1, " segundos")
        self.follow = QCheckBox("Avisar novos seguidores")
        self.follow.setChecked(c.overlay_alert_follow)
        self.share = QCheckBox("Avisar compartilhamentos")
        self.share.setChecked(c.overlay_alert_share)
        self.sound = QCheckBox("Tocar um som quando o alerta aparece")
        self.sound.setChecked(c.overlay_sound)
        self.sound.setToolTip("O som sai pelo computador: no OBS ou no LIVE Studio, capture o áudio do computador.\n"
                              "Se o presente ou o evento já tem um som na aba de sons, toca só o dele.")
        self.sound_volume = _spin(0, 100, c.overlay_sound_volume, 5, " %")
        self.sound_boxes: dict[str, QComboBox] = {}
        self.listen_buttons: dict[str, QPushButton] = {}
        sound_rows = [("", self.sound), ("Volume", self.sound_volume)]
        for kind, name in {"generic": "Som genérico", **KINDS}.items():
            box, listen = QComboBox(), QPushButton()
            box.setFixedWidth(158)
            box.setAccessibleName(f"Som: {name}")
            box.currentIndexChanged.connect(lambda _i, k=kind: self._sound_chosen(k))
            listen.setToolTip("Ouvir")
            listen.setAccessibleName(f"Ouvir: {name}")
            listen.setFixedWidth(38)
            listen.setStyleSheet("padding-left: 0; padding-right: 0;")
            listen.clicked.connect(lambda _=False, k=kind: self.listen_requested.emit(k))
            holder = QWidget()
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            line.addWidget(box)
            line.addWidget(listen)
            self.sound_boxes[kind], self.listen_buttons[kind] = box, listen
            sound_rows.append((name, holder))
        self.reload_sounds()
        self.top_count = _spin(1, 10, c.overlay_top_count, 1, " pessoa(s)")
        self.top_photos = QCheckBox("Mostrar a foto do perfil")
        self.top_photos.setToolTip("Quem não tem foto, ou cuja foto não carregar, aparece com a inicial do nome")
        self.top_photos.setChecked(c.overlay_top_photos)
        self.likes_count = _spin(1, 10, c.overlay_likes_count, 1, " pessoa(s)")
        self.likes_photos = QCheckBox("Mostrar a foto do perfil")
        self.likes_photos.setChecked(c.overlay_likes_photos)
        self.likes_in_all = QCheckBox("Mostrar também no \"Tudo junto\"")
        self.likes_in_all.setToolTip("Fica à direita, ao lado do Top presenteadores")
        self.likes_in_all.setChecked(c.overlay_likes_in_all)
        self.jar_title = QLineEdit(c.overlay_jar_title)
        self.jar_title.setMaxLength(40)
        self.jar_title.setPlaceholderText("Pote de presentes")
        self.jar_min = _spin(1, 50_000, c.overlay_jar_min, 1, " moeda(s)")
        self.jar_min.setToolTip("Presentes abaixo desse valor não caem no pote")
        self.jar_size = _spin(70, 200, c.overlay_jar_size, 10, " %")
        self.jar_size.setToolTip("Presentes menores: cabem mais no pote.\nOs mais caros sempre caem maiores.")
        self.jar_full = QComboBox()
        for key, name in FULL.items():
            self.jar_full.addItem(name, key)
        self.jar_full.setCurrentIndex(max(0, self.jar_full.findData(c.overlay_jar_full)))
        self.jar_full.setFixedWidth(205)
        self.jar_full.view().setMinimumWidth(260)          # a lista aberta mostra os nomes inteiros
        self.jar_notice = QLineEdit(c.overlay_jar_notice)
        self.jar_notice.setMaxLength(40)
        self.jar_notice.setPlaceholderText("Pote cheio!")
        self.jar_notice_font = _font_box(c.overlay_jar_notice_font)
        self.jar_notice_color = QPushButton("Escolher cor")
        self._notice_color = notice_color(c.overlay_jar_notice_color)
        self.jar_notice_show = QPushButton("Ver o aviso")
        self.jar_notice_show.setToolTip("Mostra o aviso na prévia ao lado")
        self._notice_timer = QTimer(self, singleShot=True, interval=350)
        self.jar_total = QCheckBox("Mostrar moedas e potes cheios")
        self.jar_total.setChecked(c.overlay_jar_total)
        self.jar_cat = QCheckBox("Gatinho ao lado do pote")
        self.jar_cat.setToolTip("Ele usa a mesma roupa do Mascote")
        self.jar_cat.setChecked(c.overlay_jar_cat)
        self.jar_hue = QSlider(Qt.Horizontal)
        self.jar_hue.setRange(0, 359)
        self.jar_hue.setValue(c.overlay_jar_hue)
        self.jar_hue.setFixedWidth(180)
        self.jar_empty = QPushButton("Esvaziar o pote da live")
        self.jar_empty.setToolTip("Recomeça o pote do zero agora. Ele também esvazia sozinho a cada live nova.")
        self.battle_layout = QComboBox()
        for key, name in BATTLE_LAYOUTS.items():
            self.battle_layout.addItem(name, key)
        self.battle_layout.setCurrentIndex(max(0, self.battle_layout.findData(c.overlay_battle_layout)))
        self.battle_layout.setFixedWidth(205)
        self.battle_names = QCheckBox("Mostrar os nomes")
        self.battle_names.setChecked(c.overlay_battle_names)
        self.battle_hold = _spin(0, 120, c.overlay_battle_hold, 1, " segundos")
        self.battle_hold.setSpecialValueText("Até a próxima")
        self.battle_hold.setToolTip("Quanto tempo o resultado fica na tela depois que a batalha acaba.\n"
                                    "No mínimo (Até a próxima), fica até começar outra batalha ou a live terminar.")
        self.battle_wins = QCheckBox("Mostrar as vitórias de cada um")
        self.battle_wins.setToolTip("Conta as batalhas seguidas contra o mesmo oponente. Com outro oponente, recomeça do zero.")
        self.battle_wins.setChecked(c.overlay_battle_wins)
        self.battle_best = QComboBox()
        for number, name in BEST_OF.items():
            self.battle_best.addItem(name, number)
        self.battle_best.setCurrentIndex(max(0, self.battle_best.findData(c.overlay_battle_best_of)))
        self.battle_best.setFixedWidth(150)
        self.battle_best.setToolTip("Quando alguém fecha a série, a batalha seguinte começa outra.")
        self.wins_mine, self.wins_theirs = _spin(0, 99, 0), _spin(0, 99, 0)
        self.wins_clear = QPushButton("Zerar")
        self.wins_clear.setToolTip("Começa a contar do zero")
        self.wins_now = QWidget()
        line = QHBoxLayout(self.wins_now)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        for box, name in ((self.wins_mine, "Suas vitórias"), (self.wins_theirs, "Vitórias do oponente")):
            box.setButtonSymbols(QSpinBox.NoButtons)
            box.setFixedWidth(44)
            box.setAlignment(Qt.AlignCenter)
            box.setAccessibleName(name)
            box.setToolTip(name + " na série de agora. O programa conta sozinho; mude só se precisar acertar.")
        line.addWidget(self.wins_mine)
        line.addWidget(QLabel("×"))
        line.addWidget(self.wins_theirs)
        line.addWidget(self.wins_clear)
        self.battle_mine, self.battle_rival = QPushButton("Escolher cor"), QPushButton("Escolher cor")
        self._battle_colors = {"mine": valid_color(c.overlay_battle_mine), "rival": valid_color(c.overlay_battle_rival)}
        self.battle_replay = QPushButton("Ver o fim da batalha")
        self.battle_replay.setToolTip("Mostra o resultado na prévia ao lado")
        self.neon_panel = QComboBox()
        for key, name in NEON_PANELS.items():
            self.neon_panel.addItem(name, key)
        self.neon_panel.setFixedWidth(205)
        self.neon_panel.setToolTip("Cada opção tem o seu link. Para usar os dois painéis separados na cena,\n"
                                   "copie o link de um, depois escolha o outro e copie o link dele.")
        self.neon_hint = QLabel("Cada opção tem o seu link: escolha aqui e copie embaixo da prévia.")
        self.neon_hint.setObjectName("statLabel")
        self.neon_hint.setWordWrap(True)
        self.neon_show = QComboBox()
        for key, name in NEON_SHOW.items():
            self.neon_show.addItem(name, key)
        self.neon_show.setCurrentIndex(max(0, self.neon_show.findData(c.overlay_neon_show)))
        self.neon_show.setFixedWidth(205)
        self.neon_count = _spin(1, 20, c.overlay_neon_count, 1, " pessoa(s)")
        self.neon_font = _font_box(c.overlay_neon_font, {name: about.lower() for name, (about, *_rest) in NEON_FONTS.items()})
        self.neon_speed = _spin(30, 300, c.overlay_neon_speed, 10, " %")
        self.neon_back = _spin(0, 100, c.overlay_neon_back, 10, " %")
        self.neon_back.setToolTip("O painel escuro atrás dos nomes. Em 0 %, só o neon aparece sobre a live.")
        self.neon_frame = QCheckBox("Moldura de neon")
        self.neon_frame.setChecked(c.overlay_neon_frame)
        self.neon_values = QCheckBox("Mostrar as moedas e as curtidas")
        self.neon_values.setChecked(c.overlay_neon_values)
        self._neon_colors = {which: valid_color(getattr(c, f"overlay_neon_{which}")) for which in NEON_COLORS}
        self.neon_buttons = {which: QPushButton("Escolher cor") for which in NEON_COLORS}
        self.neon_buttons["names"].setToolTip("No branco, os nomes brilham na cor do painel")
        self.neon_reset = QPushButton("Voltar às cores originais")
        self.goal_kind = QComboBox()
        for key, label in GOAL_KINDS.items():
            self.goal_kind.addItem(label, key)
        self.goal_kind.setCurrentIndex(max(0, self.goal_kind.findData(c.overlay_goal_kind)))
        self.goal_kind.setFixedWidth(180)
        self.goal_target = _spin(1, 100_000_000, c.overlay_goal_target, 100)
        self.goal_title = QLineEdit(c.overlay_goal_title)
        self.goal_title.setMaxLength(60)
        self.goal_repeat = QCheckBox("Ao bater a meta, começar a próxima")
        self.goal_repeat.setToolTip("Ex.: com meta de 1.000, depois de 1.000 a barra passa a mostrar 2.000")
        self.goal_repeat.setChecked(c.overlay_goal_repeat)
        self.theme = QComboBox()
        for key, (name, _color) in THEMES.items():
            self.theme.addItem(name, key)
        self.theme.setCurrentIndex(self.theme.findData(valid_theme(c.overlay_theme)))
        self.theme.setFixedWidth(180)
        self.color = QPushButton("Escolher cor")
        self.cats = QCheckBox("Mostrar os gatinhos")
        self.cats.setToolTip("Desligue se o mascote já está na cena. Vale para os alertas, os tops e a barra de meta.\n"
                             "O painel continua no mesmo lugar. O gatinho do pote tem a opção dele.")
        self.cats.setChecked(c.overlay_cats)
        self.port = _spin(80, 65535, c.overlay_port)
        self.port.setGroupSeparatorShown(False)
        self.port.setToolTip("Só mude se a porta estiver em uso, ou para 80 se o LIVE Studio recusar o link.\n"
                             "Os links mudam junto.")

        options = QVBoxLayout()
        options.setContentsMargins(0, 0, 10, 0)
        options.setSpacing(12)
        self._sections = {
            "layout": self._section("Layout", (("Estilo", self.theme), ("Cor de destaque", self.color), ("", self.cats))),
            "alerta": self._section("Alerta", (("Presentes a partir de", self.min_coins),
                                               ("Tempo na tela", self.seconds), ("", self.follow), ("", self.share))),
            "som": self._section("Som dos alertas", sound_rows),
            "top": self._section("Top presenteadores", (("Mostrar", self.top_count), ("", self.top_photos))),
            "curtidas": self._section("Top curtidas", (("Mostrar", self.likes_count), ("", self.likes_photos),
                                                       ("", self.likes_in_all))),
            "meta": self._section("Barra de meta", (("Contar", self.goal_kind), ("Meta", self.goal_target),
                                                    ("Título", self.goal_title), ("", self.goal_repeat))),
            "batalha": self._section("Placar da batalha", (
                ("Formato", self.battle_layout), ("Sua cor", self.battle_mine), ("Cor do oponente", self.battle_rival),
                ("Depois do fim", self.battle_hold), ("", self.battle_names), ("", self.battle_replay))),
            "vitorias": self._section("Vitórias na série", (
                ("", self.battle_wins), ("Série", self.battle_best), ("Agora na live", self.wins_now))),
            "mascote": MascotPanel(store, palette),
            "pote": self._section("Pote de presentes", (
                ("Título", self.jar_title), ("Presentes a partir de", self.jar_min), ("Tamanho", self.jar_size),
                ("Quando encher", self.jar_full), ("Cor da fita", self.jar_hue), ("", self.jar_total), ("", self.jar_cat),
                ("", self.jar_empty))),
            "aviso": self._section("Aviso de pote cheio", (
                ("Texto", self.jar_notice), ("Fonte", self.jar_notice_font), ("Cor", self.jar_notice_color),
                ("", self.jar_notice_show))),
            "neon": self._section("Painel Neon", (
                ("Painel", self.neon_panel), ("", self.neon_hint), ("Formato", self.neon_show), ("Quantidade", self.neon_count), ("Fonte", self.neon_font),
                *((name, self.neon_buttons[which]) for which, name in NEON_COLORS.items()), ("", self.neon_reset),
                ("Velocidade", self.neon_speed), ("Fundo escuro", self.neon_back), ("", self.neon_frame), ("", self.neon_values))),
            "geral": self._section("Conexão", (("Porta", self.port),))}
        self.mascot: MascotPanel = self._sections["mascote"]
        for section in self._sections.values():
            options.addWidget(section)
        options.addStretch(1)
        inner = QWidget()
        inner.setObjectName("plain")
        inner.setStyleSheet("QWidget#plain { background: transparent; }")
        inner.setLayout(options)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget#qt_scrollarea_viewport "
                             "{ background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(inner)
        scroll.setFixedWidth(345)
        self._options = scroll

        # ---- prévia e links (direita)
        self.preview = OverlayPreview(c, preview_data, on_log)
        self.background = QComboBox()
        for key, name in BACKGROUNDS.items():
            self.background.addItem(name, key)
        self.background.setAccessibleName("Fundo da prévia")
        self.background.setToolTip("Só na prévia: na live o fundo é transparente")
        self.replay = QPushButton("Mostrar alerta")
        self.replay.setToolTip("Repete um alerta de exemplo na prévia")
        preview_title = QLabel("Prévia com dados de exemplo")
        preview_title.setObjectName("statLabel")
        tools = QHBoxLayout()
        tools.setSpacing(8)
        tools.addWidget(preview_title)
        tools.addStretch(1)
        tools.addWidget(self.replay)
        tools.addWidget(QLabel("Fundo"))
        tools.addWidget(self.background)

        self.size_label = QLabel()
        self.size_label.setToolTip("Largura × altura para usar na fonte do OBS ou do LIVE Studio")
        self.copy_obs = QPushButton("OBS")
        self.copy_obs.setToolTip("Copia o link para a fonte Navegador do OBS")
        self.copy_studio = QPushButton("LIVE Studio")
        self.copy_studio.setToolTip("Copia o link para a fonte Link do TikTok LIVE Studio")
        self.test = QPushButton("Testar na live")
        self.test.setToolTip("Mostra um alerta, um top e uma meta de mentira por alguns segundos na sua cena,\n"
                             "para você posicionar as peças")
        links = QHBoxLayout()
        links.setSpacing(8)
        links.addWidget(self.size_label)
        links.addStretch(1)
        links.addWidget(QLabel("Copiar link:"))
        for button in (self.copy_obs, self.copy_studio, self.test):
            links.addWidget(button)
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addLayout(tools)
        right.addWidget(self.preview, 1)
        right.addLayout(links)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(scroll)
        body.addLayout(right, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addLayout(pieces)
        layout.addLayout(body, 1)

        self._port_timer = QTimer(self, singleShot=True, interval=700)
        self._port_timer.timeout.connect(self.apply_server)
        self.back.clicked.connect(self.back_requested)
        self.test.clicked.connect(self.test_requested)
        self.copy_obs.clicked.connect(lambda: self.copy_link())
        self.copy_studio.clicked.connect(lambda: self.copy_link(studio=True))
        self.how.clicked.connect(self._show_help)
        self.replay.clicked.connect(lambda: self.listen_requested.emit(self.preview.play_alert())
                                    if self.sound.isChecked() else self.preview.play_alert())
        self.sound.toggled.connect(self._save)
        self.sound_volume.valueChanged.connect(self._save)
        self.background.currentIndexChanged.connect(
            lambda _i: self.preview.set_background(self.background.currentData()))
        self.color.clicked.connect(self._pick_color)
        self.enabled.toggled.connect(lambda _on: (self._save(), self.apply_server()))
        self.port.valueChanged.connect(lambda _v: (self._save(), self._port_timer.start()))
        for box in (self.min_coins, self.seconds, self.top_count, self.likes_count, self.goal_target):
            box.valueChanged.connect(self._save)
        for check in (self.follow, self.share, self.top_photos, self.likes_photos, self.likes_in_all, self.goal_repeat,
                      self.jar_total, self.jar_cat, self.cats):
            check.toggled.connect(self._save)
        self.goal_kind.currentIndexChanged.connect(self._save)
        self.theme.currentIndexChanged.connect(self._theme_changed)
        self.goal_title.textChanged.connect(self._save)
        for box in (self.jar_min, self.jar_size, self.jar_hue):
            box.valueChanged.connect(self._save)
        self.battle_layout.currentIndexChanged.connect(self._save)
        self.battle_names.toggled.connect(self._save)
        self.battle_hold.valueChanged.connect(self._save)
        self.battle_wins.toggled.connect(self._save)
        self.battle_wins.toggled.connect(self._wins_enabled)
        self.battle_best.currentIndexChanged.connect(self._save)
        for box in (self.wins_mine, self.wins_theirs):
            box.valueChanged.connect(lambda _v: self.wins_edited.emit(self.wins_mine.value(), self.wins_theirs.value()))
        self.wins_clear.clicked.connect(lambda: (self.show_wins(0, 0), self.wins_edited.emit(0, 0)))
        self._wins_enabled(c.overlay_battle_wins)
        self.battle_mine.clicked.connect(lambda: self._pick_battle_color("mine", "Sua cor na batalha"))
        self.battle_rival.clicked.connect(lambda: self._pick_battle_color("rival", "Cor do oponente"))
        self.battle_replay.clicked.connect(self.preview.end_battle)
        self.neon_panel.currentIndexChanged.connect(self._panel_changed)
        for box in (self.neon_show, self.neon_font):
            box.currentIndexChanged.connect(self._save)
        for box in (self.neon_count, self.neon_speed, self.neon_back):
            box.valueChanged.connect(self._save)
        for check in (self.neon_frame, self.neon_values):
            check.toggled.connect(self._save)
        for which, button in self.neon_buttons.items():
            button.clicked.connect(lambda _=False, w=which: self._pick_neon_color(w))
        self.neon_reset.clicked.connect(self._reset_neon_colors)
        self.jar_title.textChanged.connect(self._save)
        self.jar_full.currentIndexChanged.connect(self._save)
        self.jar_empty.clicked.connect(self.empty_jar_requested)
        self._notice_timer.timeout.connect(self.preview.show_jar_notice)
        self.jar_notice.textChanged.connect(self._notice_changed)
        self.jar_notice_font.currentIndexChanged.connect(self._notice_changed)
        self.jar_notice_color.clicked.connect(self._pick_notice_color)
        self.jar_notice_show.clicked.connect(self.preview.show_jar_notice)
        self.mascot.changed.connect(self._save)
        self.mascot.test_requested.connect(self.show_reaction)
        self.mascot.habit_requested.connect(self.show_habit)
        self.mascot.power_requested.connect(self.show_power)
        self.set_palette(palette)
        self.show_piece("tudo")
        self.apply_server()

    # ----------------------------------------------------------- sons dos alertas
    def reload_sounds(self) -> None:
        """Refaz as listas (chegaram sons novos na biblioteca, por exemplo)."""
        for kind, box in self.sound_boxes.items():
            box.blockSignals(True)
            box.clear()
            for name, value in self.sounds.options(kind):
                box.addItem(name, value)
            box.insertSeparator(3 if kind != "generic" else 2)
            box.addItem("Enviar áudio…", UPLOAD)
            index = box.findData(self.sounds.choice(kind))
            box.setCurrentIndex(index if index >= 0 else 0)
            box.blockSignals(False)

    def _sound_chosen(self, kind: str) -> None:
        value = self.sound_boxes[kind].currentData()
        if value == UPLOAD:
            name, _ = QFileDialog.getOpenFileName(self, "Escolher áudio", str(Path.home()),
                                                  "Áudios (*.mp3 *.wav *.ogg *.flac *.opus)")
            if not name or not self.use_sound(kind, Path(name)):
                self.reload_sounds()                    # cancelou: volta para o que estava
            return
        self._set_sound(kind, value)

    def use_sound(self, kind: str, source: Path) -> bool:
        try:
            value = self.sounds.add(source)
        except (OSError, ValueError) as ex:
            self._log("error", f"Áudio não adicionado: {getattr(ex, 'strerror', None) or ex}.")
            return False
        self._set_sound(kind, value)
        self.reload_sounds()
        return True

    def _set_sound(self, kind: str, value: str) -> None:
        setattr(self.store.config, f"overlay_sound_{kind}", value)
        self._save()

    def _section(self, title: str, fields) -> QWidget:
        box = QWidget()
        form = QGridLayout(box)
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)
        label = QLabel(title)
        label.setObjectName("statLabel")
        form.addWidget(label, 0, 0, 1, 2)
        for row, (text, widget) in enumerate(fields, 1):
            if not text:
                form.addWidget(widget, row, 0, 1, 2)
                continue
            label = QLabel(text)
            label.setBuddy(widget)
            widget.setAccessibleName(text)
            form.addWidget(label, row, 0)
            form.addWidget(widget, row, 1, Qt.Alignment() if isinstance(widget, QLineEdit) else Qt.AlignLeft)
        return box

    def show_piece(self, piece: str) -> None:
        self.piece = piece
        self.piece_buttons[piece].setChecked(True)
        for key, section in self._sections.items():
            section.setVisible(key == piece or key == "geral" or (key == "som" and piece == "alerta")
                               or (key == "aviso" and piece == "pote") or (key == "vitorias" and piece == "batalha")
                               or (piece not in OWN_STYLE and key == "layout")
                               or (piece == "tudo" and key not in (*OWN_STYLE, "aviso", "vitorias")))
        self._options.setFixedWidth(400 if piece == "mascote" else 345)
        self.replay.setVisible(piece in ("tudo", "alerta"))
        self._show_size()

    def show_reaction(self, event: str, live: bool = False) -> None:
        """Mostra na prévia como ele reage, com um nome de exemplo. Na live vai só a animação: o balão agradeceria um
        presente que ninguém mandou."""
        detail = {"gift": "Rosa ×5", "big": "Leão"}.get(event, "")
        data = reaction(self.store.config, event, "Ana", detail)
        if data is not None:
            self.preview.react(data)
            if live and self.server.running:
                self.server.react(data | {"text": "", "detail": ""})

    def show_habit(self, key: str) -> None:
        """Uma mania agora, na prévia e na live."""
        self.preview.react(habit(key))
        if self.server.running:
            self.server.react(habit(key))

    def show_power(self, key: str) -> None:
        """A cena de um poder da batalha agora. Na live vai sem o balão: ninguém mandou o poder de verdade."""
        data = power(self.store.config, key, "Ana", test=True)
        self.preview.react(data)
        if self.server.running:
            self.server.react(data | {"text": "", "detail": ""})

    def _show_size(self) -> None:
        self.size_label.setText(self.size_text())
        self.preview.show_view(self.view(), *self.piece_size())

    def _show_help(self) -> None:
        QMessageBox.information(self, "Como usar o overlay", HELP)

    # ------------------------------------------------------------------ servidor
    def apply_server(self) -> None:
        """Liga, desliga ou troca a porta conforme as opções."""
        c = self.store.config
        problem = ""
        if not c.overlay_enabled:
            self.server.stop()
        elif not self.server.running or self.server.port != c.overlay_port:
            try:
                self.server.start(c.overlay_port)
            except OSError as ex:
                problem = f"A porta {c.overlay_port} já está em uso por outro programa. Escolha outra."
                self._log("error", f"Overlay: não foi possível abrir a porta {c.overlay_port} ({ex.strerror or ex}).")
        self._show_status(problem)
        self.changed.emit()

    def _show_status(self, problem: str = "") -> None:
        on = self.server.running
        if problem:
            text, color = problem, self._p.error
        elif on:
            text, color = "Os links já funcionam na sua live.", self._p.ok
        else:
            text, color = "Desligado: os links não funcionam na live.", self._p.muted
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")
        for button in (self.copy_obs, self.copy_studio, self.test):
            button.setEnabled(on)

    def link(self, view: str, studio: bool = False) -> str:
        return overlay_url(view, self.store.config.overlay_port, studio)

    def view(self) -> str:
        """O link da peça na tela: o Painel Neon tem um para cada opção."""
        return self.neon_panel.currentData() if self.piece == "neon" else self.piece

    def piece_size(self) -> tuple[int, int]:
        return piece_size(self.view(), self.store.config)

    def size_text(self) -> str:
        return "{} × {} px".format(*self.piece_size())

    def copy_link(self, studio: bool = False) -> None:
        QGuiApplication.clipboard().setText(self.link(self.view(), studio))
        button, text = (self.copy_studio, "LIVE Studio") if studio else (self.copy_obs, "OBS")
        button.setText("Copiado!")
        QTimer.singleShot(1500, button, lambda: button.setText(text))

    # -------------------------------------------------------------------- opções
    def _save(self, *_args) -> None:
        c = self.store.config
        c.overlay_enabled = self.enabled.isChecked()
        c.overlay_port = self.port.value()
        c.overlay_alert_min = self.min_coins.value()
        c.overlay_alert_seconds = self.seconds.value()
        c.overlay_alert_follow = self.follow.isChecked()
        c.overlay_alert_share = self.share.isChecked()
        c.overlay_top_count = self.top_count.value()
        c.overlay_top_photos = self.top_photos.isChecked()
        c.overlay_likes_count = self.likes_count.value()
        c.overlay_likes_photos = self.likes_photos.isChecked()
        c.overlay_likes_in_all = self.likes_in_all.isChecked()
        c.overlay_jar_title = self.jar_title.text().strip()
        c.overlay_jar_min = self.jar_min.value()
        c.overlay_jar_size = self.jar_size.value()
        c.overlay_jar_full = self.jar_full.currentData()
        c.overlay_jar_notice = self.jar_notice.text().strip()
        c.overlay_jar_notice_font = self.jar_notice_font.currentData()
        c.overlay_jar_notice_color = self._notice_color
        c.overlay_jar_total = self.jar_total.isChecked()
        c.overlay_jar_cat = self.jar_cat.isChecked()
        c.overlay_jar_hue = self.jar_hue.value()
        c.overlay_battle_layout = self.battle_layout.currentData()
        c.overlay_battle_names = self.battle_names.isChecked()
        c.overlay_battle_hold = self.battle_hold.value()
        c.overlay_battle_wins = self.battle_wins.isChecked()
        c.overlay_battle_best_of = self.battle_best.currentData()
        c.overlay_battle_mine, c.overlay_battle_rival = self._battle_colors["mine"], self._battle_colors["rival"]
        c.overlay_neon_show = self.neon_show.currentData()
        c.overlay_neon_count = self.neon_count.value()
        c.overlay_neon_font = self.neon_font.currentData()
        c.overlay_neon_speed = self.neon_speed.value()
        c.overlay_neon_back = self.neon_back.value()
        c.overlay_neon_frame = self.neon_frame.isChecked()
        c.overlay_neon_values = self.neon_values.isChecked()
        for which, color in self._neon_colors.items():
            setattr(c, f"overlay_neon_{which}", color)
        c.overlay_goal_kind = self.goal_kind.currentData()
        c.overlay_goal_target = self.goal_target.value()
        c.overlay_goal_title = self.goal_title.text().strip()
        c.overlay_goal_repeat = self.goal_repeat.isChecked()
        c.overlay_color = self._color
        c.overlay_theme = self.theme.currentData()
        c.overlay_cats = self.cats.isChecked()
        c.overlay_sound = self.sound.isChecked()
        c.overlay_sound_volume = self.sound_volume.value()
        self.store.save()
        self._hint_title()
        self._show_size()
        self.preview.refresh()
        self.changed.emit()

    def _theme_changed(self, *_args) -> None:
        """Cada layout tem a sua cor; uma cor escolhida por você continua valendo."""
        old, new = valid_theme(self.store.config.overlay_theme), self.theme.currentData()
        config, own = self.store.config, self._color.upper() != THEMES[old][1]
        if new == "anonovo" and old != new:              # feito para o dourado; a sua cor volta quando sair dele
            config.overlay_color_before = self._color if own else ""
            self.set_color(THEMES[new][1])
        elif old == "anonovo" and not own:
            self.set_color(config.overlay_color_before or THEMES[new][1])
        elif own:
            self._save()
        else:
            self.set_color(THEMES[new][1])

    def _hint_title(self) -> None:
        self.cats.setVisible(self.theme.currentData() != "padrao")          # o Padrão não tem gatinho
        self.goal_title.setPlaceholderText("Meta de " + self.goal_kind.currentText().lower())

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, "Cor de destaque do overlay")
        if color.isValid():
            self.set_color(color.name())

    def _notice_changed(self, *_args) -> None:
        """O texto, a fonte ou a cor do "Pote cheio!" mudou: salva e mostra na prévia."""
        self._save()
        self._notice_timer.start()

    def _pick_notice_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._notice_color), self, "Cor do aviso de pote cheio")
        if color.isValid():
            self._notice_color = notice_color(color.name())
            self.jar_notice_color.setIcon(qta.icon("mdi6.circle", color=self._notice_color))
            self._notice_changed()

    def _wins_enabled(self, on: bool) -> None:
        for widget in (self.battle_best, self.wins_now):
            widget.setEnabled(on)

    def show_wins(self, mine: int, theirs: int) -> None:
        """As vitórias da série de agora na live (sem avisar de volta)."""
        for box, value in ((self.wins_mine, mine), (self.wins_theirs, theirs)):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)

    def _pick_battle_color(self, side: str, title: str) -> None:
        color = QColorDialog.getColor(QColor(self._battle_colors[side]), self, title)
        if color.isValid():
            self._battle_colors[side] = color.name()
            self._battle_icons()
            self._save()

    def _battle_icons(self) -> None:
        for button, side in ((self.battle_mine, "mine"), (self.battle_rival, "rival")):
            button.setIcon(qta.icon("mdi6.circle", color=self._battle_colors[side]))

    def _panel_changed(self, *_args) -> None:
        self.neon_show.setEnabled(self.neon_panel.currentData() == "neon")       # o formato é só de quando vão juntos
        self._show_size()

    def _pick_neon_color(self, which: str) -> None:
        color = QColorDialog.getColor(QColor(self._neon_colors[which]), self, f"Painel Neon: cor de {NEON_COLORS[which]}")
        if color.isValid():
            self._neon_colors[which] = color.name()
            self._neon_icons()
            self._save()

    def _reset_neon_colors(self) -> None:
        self._neon_colors = {which: getattr(Config, f"overlay_neon_{which}") for which in NEON_COLORS}
        self._neon_icons()
        self._save()

    def _neon_icons(self) -> None:
        for which, button in self.neon_buttons.items():
            button.setIcon(qta.icon("mdi6.circle", color=self._neon_colors[which]))

    def set_color(self, color: str) -> None:
        self._color = valid_color(color)
        self.color.setIcon(qta.icon("mdi6.circle", color=self._color))
        self._save()

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.mascot.set_palette(palette)
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self.color.setIcon(qta.icon("mdi6.circle", color=self._color))
        self.jar_notice_color.setIcon(qta.icon("mdi6.circle", color=self._notice_color))
        self.jar_notice_show.setIcon(qta.icon("mdi6.play", color=palette.accent))
        self._battle_icons()
        self._neon_icons()
        self.neon_reset.setIcon(qta.icon("mdi6.restore", color=palette.accent))
        self.battle_replay.setIcon(qta.icon("mdi6.play", color=palette.accent))
        self.replay.setIcon(qta.icon("mdi6.replay", color=palette.accent))
        self.copy_obs.setIcon(qta.icon("mdi6.content-copy", color=palette.accent))
        self.copy_studio.setIcon(qta.icon("mdi6.content-copy", color=palette.accent))
        self.test.setIcon(qta.icon("mdi6.play-circle-outline", color=palette.accent))
        for button in self.listen_buttons.values():
            button.setIcon(qta.icon("mdi6.play", color=palette.accent))
        self.how.setIcon(qta.icon("mdi6.help-circle-outline", color=palette.accent))
        self._hint_title()
        self._show_status()
