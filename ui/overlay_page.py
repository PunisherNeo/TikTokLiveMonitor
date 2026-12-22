"""Página "Overlay da live": ligar, copiar os links para o OBS / LIVE Studio e escolher o que aparece."""
from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import QLocale, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from services.config_store import ConfigStore
from services.overlay import GOAL_KINDS, OverlayServer, overlay_url, valid_color
from ui.theme import Palette

SOURCES = (("alerta", "Alerta de presentes", "800 × 300", "Aparece quando chega um presente ou um novo seguidor"),
           ("top", "Top presenteadores", "", "Quem mais enviou moedas nesta live"),
           ("meta", "Barra de meta", "800 × 130", "Quanto falta para a meta da live"),
           ("tudo", "Tudo junto", "1080 × 1920", "As três peças numa fonte só, do tamanho da tela da live"))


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


class OverlayPage(QFrame):
    back_requested = Signal()
    sounds_requested = Signal()
    changed = Signal()                       # alguma opção mudou (a janela atualiza o overlay)
    test_requested = Signal()

    def __init__(self, store: ConfigStore, server: OverlayServer, palette: Palette, on_log, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.store, self.server, self._p, self._log = store, server, palette, on_log
        self._color = valid_color(store.config.overlay_color)
        c = store.config

        title = QLabel("Overlay da live")
        title.setObjectName("panelTitle")
        self.sounds = QPushButton("Sons de presentes")
        self.back = QPushButton("Voltar ao monitor")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.sounds)
        top.addWidget(self.back)

        # ---- opções (esquerda)
        self.enabled = QCheckBox("Ligar o overlay")
        self.enabled.setStyleSheet("font-weight: 600;")
        self.enabled.setChecked(c.overlay_enabled)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.min_coins = _spin(1, 50000, c.overlay_alert_min, 1, " moeda(s)")
        self.min_coins.setToolTip("Presentes (ou combos) abaixo desse valor não mostram alerta")
        self.seconds = _spin(2, 20, c.overlay_alert_seconds, 1, " segundos")
        self.follow = QCheckBox("Avisar novos seguidores")
        self.follow.setChecked(c.overlay_alert_follow)
        self.share = QCheckBox("Avisar compartilhamentos")
        self.share.setChecked(c.overlay_alert_share)
        self.top_count = _spin(1, 10, c.overlay_top_count, 1, " pessoa(s)")
        self.goal_kind = QComboBox()
        for key, label in GOAL_KINDS.items():
            self.goal_kind.addItem(label, key)
        self.goal_kind.setCurrentIndex(max(0, self.goal_kind.findData(c.overlay_goal_kind)))
        self.goal_kind.setFixedWidth(200)
        self.goal_target = _spin(1, 100_000_000, c.overlay_goal_target, 100)
        self.goal_title = QLineEdit(c.overlay_goal_title)
        self.goal_title.setMaxLength(60)
        self.goal_repeat = QCheckBox("Ao bater a meta, começar a próxima")
        self.goal_repeat.setToolTip("Ex.: com meta de 1.000, depois de 1.000 a barra passa a mostrar 2.000")
        self.goal_repeat.setChecked(c.overlay_goal_repeat)
        self.color = QPushButton("Escolher cor")
        self.port = _spin(80, 65535, c.overlay_port)
        self.port.setGroupSeparatorShown(False)
        self.port.setToolTip("Só mude se a porta estiver em uso, ou para 80 se o LIVE Studio recusar o link.\n"
                             "Os links mudam junto.")

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)
        row = 0

        def section(text: str) -> None:
            nonlocal row
            label = QLabel(text)
            label.setObjectName("statLabel")
            label.setContentsMargins(0, 8 if row else 0, 0, 0)
            form.addWidget(label, row, 0, 1, 2)
            row += 1

        def field(text: str, widget: QWidget) -> None:
            nonlocal row
            if text:
                label = QLabel(text)
                label.setBuddy(widget)
                form.addWidget(label, row, 0)
                widget.setAccessibleName(text)
                holder = QHBoxLayout()
                holder.addWidget(widget)
                if widget is not self.goal_title:
                    holder.addStretch(1)
                form.addLayout(holder, row, 1)
            else:
                form.addWidget(widget, row, 0, 1, 2)
            row += 1
        section("Alerta")
        field("Presentes a partir de", self.min_coins)
        field("Tempo na tela", self.seconds)
        field("", self.follow)
        field("", self.share)
        section("Top presenteadores")
        field("Mostrar", self.top_count)
        section("Barra de meta")
        field("Contar", self.goal_kind)
        field("Meta", self.goal_target)
        field("Título", self.goal_title)
        field("", self.goal_repeat)
        section("Aparência e conexão")
        field("Cor de destaque", self.color)
        field("Porta", self.port)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 10, 0)
        left.setSpacing(10)
        left.addWidget(self.enabled)
        left.addWidget(self.status)
        left.addLayout(form)
        left.addStretch(1)
        inner = QWidget()
        inner.setObjectName("plain")
        inner.setStyleSheet("QWidget#plain { background: transparent; }")
        inner.setLayout(left)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget#qt_scrollarea_viewport "
                             "{ background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(inner)
        scroll.setFixedWidth(440)

        # ---- links (direita)
        right = QVBoxLayout()
        right.setSpacing(8)
        links_title = QLabel("Copiar o link para:")
        links_title.setObjectName("statLabel")
        right.addWidget(links_title)
        self.copy_buttons: dict[str, QPushButton] = {}
        self.open_buttons: dict[str, QPushButton] = {}
        self.studio_buttons: dict[str, QPushButton] = {}
        self.link_labels: dict[str, QLabel] = {}
        self._sizes: dict[str, str] = {}
        for view, name, size, about in SOURCES:
            box = QFrame()
            box.setObjectName("card")
            head = QLabel(name)
            head.setStyleSheet("font-weight: 600;")
            head.setToolTip(about)
            detail = QLabel()
            detail.setObjectName("muted")
            detail.setToolTip(about)
            copy, studio, look = QPushButton("OBS"), QPushButton("LIVE Studio"), QPushButton()
            copy.setToolTip("Copia o link para a fonte Navegador do OBS")
            studio.setToolTip("Copia o link para a fonte Link do TikTok LIVE Studio")
            look.setToolTip("Abre no navegador, para ver como fica")
            look.setAccessibleName(f"Abrir {name} no navegador")
            studio.clicked.connect(lambda _=False, v=view: self.copy_link(v, studio=True))
            copy.clicked.connect(lambda _=False, v=view: self.copy_link(v))
            look.clicked.connect(lambda _=False, v=view: QDesktopServices.openUrl(QUrl(self.link(v))))
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(head)
            text.addWidget(detail)
            line = QHBoxLayout(box)
            line.setContentsMargins(14, 8, 10, 8)
            line.addLayout(text, 1)
            line.addWidget(copy)
            line.addWidget(studio)
            line.addWidget(look)
            right.addWidget(box)
            self.studio_buttons[view] = studio
            self.copy_buttons[view], self.open_buttons[view], self.link_labels[view] = copy, look, detail
            self._sizes[view] = size
        self.test = QPushButton("Mostrar exemplo")
        self.test.setToolTip("Mostra um alerta, um top e uma meta de mentira por alguns segundos,\n"
                             "para você posicionar as peças na cena")
        self.help = QLabel(
            "<b>OBS:</b> Fontes &gt; + &gt; Navegador, cole o link em URL e use a largura e a altura indicadas.<br>"
            "<b>TikTok LIVE Studio:</b> Adicionar fonte &gt; Link, cole o link e ligue \"Resolução personalizada\" com "
            "o tamanho indicado. Se ele recusar o link, mude a porta para 80 e copie de novo.<br>"
            "O fundo é transparente. Abra este programa antes do OBS; se a peça não aparecer, atualize a fonte.")
        self.help.setObjectName("muted")
        self.help.setWordWrap(True)
        line = QHBoxLayout()
        line.addWidget(self.test)
        line.addStretch(1)
        right.addLayout(line)
        right.addWidget(self.help)
        right.addStretch(1)

        body = QHBoxLayout()
        body.setSpacing(18)
        body.addWidget(scroll)
        body.addLayout(right, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(body, 1)

        self._port_timer = QTimer(self, singleShot=True, interval=700)
        self._port_timer.timeout.connect(self.apply_server)
        self.back.clicked.connect(self.back_requested)
        self.sounds.clicked.connect(self.sounds_requested)
        self.test.clicked.connect(self.test_requested)
        self.color.clicked.connect(self._pick_color)
        self.enabled.toggled.connect(lambda _on: (self._save(), self.apply_server()))
        self.port.valueChanged.connect(lambda _v: (self._save(), self._port_timer.start()))
        for box in (self.min_coins, self.seconds, self.top_count, self.goal_target):
            box.valueChanged.connect(self._save)
        for check in (self.follow, self.share, self.goal_repeat):
            check.toggled.connect(self._save)
        self.goal_kind.currentIndexChanged.connect(self._save)
        self.goal_title.textChanged.connect(self._save)
        self.set_palette(palette)
        self.apply_server()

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
                problem = f"A porta {c.overlay_port} já está em uso por outro programa. Escolha outra porta abaixo."
                self._log("error", f"Overlay: não foi possível abrir a porta {c.overlay_port} ({ex.strerror or ex}).")
        self._show_status(problem)
        self.changed.emit()

    def _show_status(self, problem: str = "") -> None:
        on = self.server.running
        if problem:
            text, color = problem, self._p.error
        elif on:
            text, color = "Ligado. Adicione os links ao lado na sua live.", self._p.ok
        else:
            text, color = "Desligado: os links não funcionam.", self._p.muted
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")
        for view in self.copy_buttons:
            self.copy_buttons[view].setEnabled(on)
            self.studio_buttons[view].setEnabled(on)
            self.open_buttons[view].setEnabled(on)
            self.link_labels[view].setText(self.size_text(view))
        self.test.setEnabled(on)

    def link(self, view: str, studio: bool = False) -> str:
        return overlay_url(view, self.store.config.overlay_port, studio)

    def size_text(self, view: str) -> str:
        """Largura × altura para a fonte no OBS; o top cresce com o número de pessoas."""
        return self._sizes[view] or f"500 × {100 + 52 * self.store.config.overlay_top_count}"

    def copy_link(self, view: str, studio: bool = False) -> None:
        QGuiApplication.clipboard().setText(self.link(view, studio))
        button = (self.studio_buttons if studio else self.copy_buttons)[view]
        button.setText("Copiado!")
        QTimer.singleShot(1500, button, lambda: button.setText("LIVE Studio" if studio else "OBS"))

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
        c.overlay_goal_kind = self.goal_kind.currentData()
        c.overlay_goal_target = self.goal_target.value()
        c.overlay_goal_title = self.goal_title.text().strip()
        c.overlay_goal_repeat = self.goal_repeat.isChecked()
        c.overlay_color = self._color
        self.store.save()
        self._hint_title()
        self.link_labels["top"].setText(self.size_text("top"))
        self.changed.emit()

    def _hint_title(self) -> None:
        self.goal_title.setPlaceholderText("Meta de " + self.goal_kind.currentText().lower())

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, "Cor de destaque do overlay")
        if color.isValid():
            self.set_color(color.name())

    def set_color(self, color: str) -> None:
        self._color = valid_color(color)
        self.color.setIcon(qta.icon("mdi6.circle", color=self._color))
        self._save()

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self.sounds.setIcon(qta.icon("mdi6.music-note", color=palette.accent))
        self.color.setIcon(qta.icon("mdi6.circle", color=self._color))
        self.test.setIcon(qta.icon("mdi6.play-circle-outline", color=palette.accent))
        for view in self.copy_buttons:
            self.copy_buttons[view].setIcon(qta.icon("mdi6.content-copy", color=palette.accent))
            self.studio_buttons[view].setIcon(qta.icon("mdi6.content-copy", color=palette.accent))
            self.open_buttons[view].setIcon(qta.icon("mdi6.open-in-new", color=palette.accent))
        self._hint_title()
        self._show_status()
