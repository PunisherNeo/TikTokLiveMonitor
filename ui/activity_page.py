"""Aba Atividade: quem seguiu, compartilhou a live ou entrou nela."""
from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from models.events import Activity, SessionStats, format_int, format_moment, person_label
from ui.theme import Palette
from ui.widgets import HistoryView, Line, StatCard, one_line

KINDS = (("follow", "Seguiu", "mdi6.account-plus-outline"),
         ("share", "Compartilhou", "mdi6.share-variant-outline"),
         ("join", "Entrou", "mdi6.login-variant"))
ROLES = {"follow": "success", "share": "diamond", "join": "muted"}


def activity_line(activity: Activity) -> Line:
    return Line((
        (f"[{format_moment(activity.timestamp)}] ", "time"),
        (one_line(person_label(activity.nickname, activity.username)), "name"),
        (f" {activity.action_text()}", ROLES.get(activity.kind, "text")),
    ), nickname=activity.nickname, username=activity.username, message=activity.action_text(),
        live_username=activity.live_username, kind=activity.kind)


class ActivityPage(QFrame):
    back_requested = Signal()
    history_requested = Signal()

    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._p = palette
        self._buffer: list[Line] = []
        title = QLabel("Atividade")
        title.setObjectName("panelTitle")
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.back = QPushButton("Voltar ao monitor")
        self.history = QPushButton("Resumos anteriores")
        self.history.setToolTip("Resumo de cada live anterior: números, tops e batalhas")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addWidget(self.summary, 1)
        top.addWidget(self.history)
        top.addWidget(self.back)

        self.follows = StatCard("mdi6.account-plus-outline", "Novos seguidores",
                                "Pessoas diferentes que começaram a seguir você desde que você conectou.\n"
                                "Quem deixa de seguir e segue de novo conta uma vez só.", palette)
        self.shares = StatCard("mdi6.share-variant-outline", "Compartilhamentos",
                               "Vezes que alguém compartilhou a live desde que você conectou.", palette)
        self.joins = StatCard("mdi6.login-variant", "Entradas",
                              "Avisos de entrada na live desde que você conectou.\n"
                              "Em lives cheias o TikTok não avisa todas as entradas.", palette)
        self.viewers = StatCard("mdi6.eye-outline", "Espectadores agora",
                                "Quantas pessoas estão assistindo, segundo o TikTok (atualiza a cada poucos segundos).",
                                palette)
        cards = QHBoxLayout()
        cards.setSpacing(12)
        for card in (self.follows, self.shares, self.joins, self.viewers):
            cards.addWidget(card, 1)

        hint = QLabel("Mostrar:")
        hint.setObjectName("muted")
        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addWidget(hint)
        self.chips: dict[str, QPushButton] = {}
        for kind, label, _icon in KINDS:
            chip = QPushButton(label)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(True)
            chip.setFocusPolicy(Qt.TabFocus)          # clicar não deixa o botão "em foco" (borda azul)
            chip.setToolTip(f"Clique para mostrar ou esconder quem {label.lower()}")
            chip.toggled.connect(self._apply_filter)
            self.chips[kind] = chip
            chips.addWidget(chip)
        chips.addStretch(1)

        self.view = HistoryView(palette, "Quem seguir, compartilhar ou entrar na sua live aparece aqui.")
        self.view.setAccessibleName("Atividade da live")
        self.view.clear_label = "Limpar atividade"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addLayout(cards)
        layout.addLayout(chips)
        layout.addWidget(self.view, 1)
        self.back.clicked.connect(self.back_requested)
        self.history.clicked.connect(self.history_requested)
        self.set_palette(palette)

    def add(self, activity: Activity) -> None:
        self._buffer.append(activity_line(activity))

    def flush(self) -> None:
        if self._buffer:
            lines = self._buffer[-HistoryView.MAX_LINES:]
            self._buffer.clear()
            self.view.append_lines(lines)

    def show_stats(self, stats: SessionStats) -> None:
        self.follows.value.setText(format_int(stats.follows))
        self.shares.value.setText(format_int(stats.shares))
        self.joins.value.setText(format_int(stats.joins))
        self.viewers.value.setText(format_int(stats.viewers))
        self.viewers.setToolTip("Quantas pessoas estão assistindo, segundo o TikTok.\n"
                                f"Maior número nesta sessão: {format_int(stats.peak_viewers)}.")
        self.summary.setText(f"Pico de {format_int(stats.peak_viewers)} espectadores" if stats.peak_viewers else "")

    def new_session(self, username: str, when, resumed: bool = False) -> None:
        self.flush()
        self.view.append_lines([Line(((f"── {'Continuando a live' if resumed else 'Nova sessão'}: @{username}, {when:%d/%m/%Y %H:%M} ──", "muted"),))])
        self.view.scroll_to_end()

    def _apply_filter(self) -> None:
        shown = {kind for kind, chip in self.chips.items() if chip.isChecked()}
        everything = len(shown) == len(self.chips)
        self.view.set_extra_filter(None if everything else (lambda line: line.kind in shown))

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self.history.setIcon(qta.icon("mdi6.history", color=palette.accent))
        for card in (self.follows, self.shares, self.joins, self.viewers):
            card.set_palette(palette)
        for kind, _label, icon in KINDS:
            # Ligado: ícone azul; desligado: cinza
            self.chips[kind].setIcon(qta.icon(icon, color=palette.muted, color_on=palette.accent))
        self.view.set_palette(palette)
