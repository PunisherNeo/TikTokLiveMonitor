"""Barra do modo batalha e janela com o histórico de batalhas."""
from __future__ import annotations

import json
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from models.events import BattleRecord, BattleUpdate, format_int, format_moment
from services.tiktok_client import CONNECTED, CONNECTING, DISCONNECTED
from ui.theme import Palette
from ui.widgets import StatusDot, one_line


class BattleBar(QFrame):
    """Placar da batalha e conexão com a live do adversário."""

    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._p = palette
        self.icon = QLabel()
        title = QLabel("Modo batalha")
        title.setObjectName("panelTitle")
        self.score = QLabel()
        self.score.setTextFormat(Qt.RichText)
        self.score.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.rival_input = QLineEdit()
        self.rival_input.setPlaceholderText("@ do adversário")
        self.rival_input.setAccessibleName("Usuário do adversário")
        self.rival_input.setToolTip("Preenchido sozinho quando uma batalha começa. Você também pode digitar.")
        self.rival_input.setMinimumWidth(150)
        self.rival_input.setMaximumWidth(220)
        self.rival_button = QPushButton()
        self.dot = StatusDot()
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.auto = QCheckBox("Abrir sozinho")
        self.auto.setToolTip("Quando uma batalha começar, entra no modo batalha e conecta à live do adversário.")
        self.history = QPushButton("Batalhas")
        self.history.setToolTip("Histórico de batalhas, com placar e resultado")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(10)
        row.addWidget(self.icon)
        row.addWidget(title)
        self.title = title
        row.addSpacing(8)
        row.addWidget(self.score, 1)
        row.addWidget(self.rival_input)
        row.addWidget(self.rival_button)
        row.addWidget(self.dot)
        row.addWidget(self.status)
        row.addSpacing(8)
        row.addWidget(self.auto)
        row.addWidget(self.history)
        self.show_battle(None, "")
        self.show_rival_state(DISCONNECTED)

    def show_battle(self, update: BattleUpdate | None, my_name: str) -> None:
        p = self._p
        if update is None:
            self.score.setText(f"<span style='color:{p.muted}'>Nenhuma batalha detectada nesta sessão</span>")
            return
        rival = update.opponent.label() if update.opponent else "adversário"
        mine = "—" if update.my_score is None else format_int(update.my_score)
        theirs = "—" if update.opponent_score is None else format_int(update.opponent_score)
        if update.phase == "end":
            result = {"vitoria": ("Vitória", p.ok), "derrota": ("Derrota", p.error),
                      "empate": ("Empate", p.warn)}.get(update.result or "", ("Encerrada", p.muted))
        else:
            result = ("Em andamento", p.accent)
        escape = lambda text: one_line(text).replace("&", "&amp;").replace("<", "&lt;")  # noqa: E731
        self.score.setText(
            f"<b style='color:{result[1]}'>{result[0]}</b>&nbsp;&nbsp;"
            f"<span style='color:{p.muted}'>Você</span> <b style='font-size:13pt'>{mine}</b> <span style='color:{p.muted}'>×</span> "
            f"<b style='font-size:13pt'>{theirs}</b> <span style='color:{p.error}'>{escape(rival)}</span>")

    def show_rival_state(self, state: str, username: str = "") -> None:
        p = self._p
        color, text, button, style = {
            CONNECTED: (p.ok, f"Monitorando @{username}", "Desconectar", "stop"),
            CONNECTING: (p.warn, f"Conectando a @{username}…" if username else "Conectando…", "Cancelar", "stop"),
            "stopping": (p.warn, "Desconectando…", "Desconectando…", "stop"),
            DISCONNECTED: (p.error, "Adversário desconectado", "Conectar", "primary"),
        }[state]
        self.dot.set_color(color)
        self.status.setText(text)
        self.rival_button.setText(button)
        self.rival_button.setToolTip(f"{button} a live do adversário" if state != "stopping" else "")
        self.rival_button.setObjectName(style)
        self.rival_button.setEnabled(state != "stopping")
        self.rival_button.style().unpolish(self.rival_button)
        self.rival_button.style().polish(self.rival_button)
        self.rival_input.setVisible(state == DISCONNECTED)    # conectado: o nome já aparece ao lado

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.title.setVisible(self.width() >= 1250)

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.icon.setPixmap(qta.icon("mdi6.sword-cross", color=palette.error).pixmap(QSize(22, 22)))
        self.history.setIcon(qta.icon("mdi6.history", color=palette.accent))


class BonusStrip(QFrame):
    """Faixa em cima do chat, só enquanto há bônus na batalha: o que está acontecendo e quanto falta."""

    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self.setObjectName("bonus")
        self._p, self._role = palette, "warn"
        self.icon, self.text, self.clock = QLabel(), QLabel(), QLabel()
        self.text.setMinimumWidth(40)
        self.text.setWordWrap(True)
        self.setAccessibleName("Bônus da batalha")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(8)
        row.addWidget(self.icon)
        row.addWidget(self.text, 1)
        row.addWidget(self.clock)
        self.set_palette(palette)
        self.hide()

    def show_state(self, state: tuple[str, str, str] | None) -> None:
        if state is None:
            self.hide()
            return
        text, clock, role = state
        if role != self._role:
            self._role = role
            self.set_palette(self._p)
        if self.text.text() != text:
            self.text.setText(text)
        self.clock.setText(clock)
        self.clock.setVisible(bool(clock))
        self.show()

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        color = getattr(palette, self._role)
        self.setStyleSheet(f"QFrame#bonus {{ background: {palette.field}; border: 1px solid {color}; border-radius: 8px; }}"
                           f"QLabel {{ color: {color}; font-weight: 600; }}")
        self.clock.setStyleSheet(f"color: {color}; font-size: 15pt; font-weight: 700;")
        self.icon.setPixmap(qta.icon("mdi6.lightning-bolt", color=color).pixmap(QSize(20, 20)))


def load_battles(history_root: Path) -> list[BattleRecord]:
    records = []
    for path in history_root.glob("????-??-??/batalhas.jsonl"):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            continue
        for line in lines:
            try:
                records.append(BattleRecord.from_record(json.loads(line)))
            except (ValueError, KeyError, TypeError):
                continue
    return sorted(records, key=lambda r: r.timestamp, reverse=True)


class BattleHistoryDialog(QDialog):
    COLUMNS = ("Fim", "Sua live", "Adversário", "Usuário", "Placar", "Resultado")

    def __init__(self, records: list[BattleRecord], palette: Palette, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Histórico de batalhas")
        self.resize(900, 520)
        wins = sum(r.result == "vitoria" for r in records)
        losses = sum(r.result == "derrota" for r in records)
        draws = sum(r.result == "empate" for r in records)
        summary = QLabel(f"{len(records)} {'batalha' if len(records) == 1 else 'batalhas'} · "
                         f"{wins} {'vitória' if wins == 1 else 'vitórias'} · "
                         f"{losses} {'derrota' if losses == 1 else 'derrotas'} · "
                         f"{draws} {'empate' if draws == 1 else 'empates'}")
        summary.setObjectName("muted")
        self.table = QTableWidget(len(records), len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((160, 140, 170, 160, 130, 100)):
            self.table.setColumnWidth(column, width)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        colors = {"vitoria": palette.ok, "derrota": palette.error, "empate": palette.warn}
        for row, record in enumerate(records):
            values = (format_moment(record.timestamp), f"@{record.live_username}", one_line(record.opponent_nickname),
                      f"@{record.opponent_username}" if record.opponent_username else "", record.score_text(),
                      record.result_text().capitalize())
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, record.opponent_username)
                if column == 5:
                    item.setForeground(QColor(colors.get(record.result or "", palette.muted)))
                self.table.setItem(row, column, item)
        profile = QPushButton("Abrir perfil do adversário")
        copy = QPushButton("Copiar @")
        close = QPushButton("Fechar")
        profile.clicked.connect(self._open_profile)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(
            "\n".join(f"@{name}" for name in self._selected())))
        close.clicked.connect(self.accept)
        self.table.itemSelectionChanged.connect(
            lambda: [b.setEnabled(bool(self._selected())) for b in (profile, copy)])
        profile.setEnabled(False)
        copy.setEnabled(False)
        buttons = QHBoxLayout()
        buttons.addWidget(profile)
        buttons.addWidget(copy)
        buttons.addStretch(1)
        buttons.addWidget(close)
        empty = QLabel("Nenhuma batalha registrada ainda.")
        empty.setObjectName("muted")
        empty.setAlignment(Qt.AlignCenter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(summary)
        layout.addWidget(self.table if records else empty, 1)
        layout.addLayout(buttons)

    def _selected(self) -> list[str]:
        names = [self.table.item(i.row(), 0).data(Qt.UserRole) for i in self.table.selectionModel().selectedRows()]
        return [name for name in names if name]

    def _open_profile(self) -> None:
        for name in self._selected()[:10]:
            QDesktopServices.openUrl(QUrl(f"https://www.tiktok.com/@{name}"))
