"""Páginas de ranking (curtidas, comentários): quem mais participou nesta live."""
from __future__ import annotations

from collections.abc import Callable

import qtawesome as qta
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QStackedLayout, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from models.events import format_int, person_label
from dataclasses import dataclass

from services.likes import RankBoard
from ui.theme import Palette
from ui.widgets import fold, one_line

@dataclass(frozen=True)
class RankingText:
    title: str
    singular: str                   # "curtida"
    plural: str                     # "curtidas"
    last_column: str                # "Última curtida"
    note: str
    empty: str
    top_icon: str                   # ícone dos 3 primeiros
    top_color: str                  # nome da cor na paleta
    room_total_label: str = ""      # ex.: "curtidas na live" (vazio: mostra a soma do ranking)


LIKES = RankingText(
    "Curtidas", "curtida", "curtidas", "Última curtida",
    "Em lives movimentadas o TikTok não informa todas as curtidas de cada pessoa: o ranking mostra bem quem "
    "curte mais, mas a soma das pessoas fica abaixo do total da live.",
    "Nenhuma curtida nesta live ainda.\nO ranking começa do zero a cada vez que você conecta.",
    "mdi6.heart", "error", "curtidas na live")

COMMENTS = RankingText(
    "Comentários", "comentário", "comentários", "Último comentário",
    "Conta os comentários que chegaram desde que você conectou, na sua live (não na do adversário). "
    "Os três primeiros ganham medalha.",
    "Nenhum comentário nesta live ainda.\nO ranking começa do zero a cada vez que você conecta.",
    "mdi6.medal", "diamond")


class RankingPage(QFrame):
    back_requested = Signal()

    def __init__(self, board: RankBoard, palette: Palette, on_log: Callable[[str, str], None],
                 room_total: Callable[[], int] | None = None, text: RankingText = LIKES, parent=None):
        super().__init__(parent)
        self.text = text
        self.setObjectName("card")
        self.board = board
        self._p = palette
        self._log = on_log
        self._room_total = room_total
        self._dirty = True

        title = QLabel(text.title)
        title.setObjectName("panelTitle")
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.back = QPushButton("Voltar ao monitor")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addWidget(self.summary, 1)
        top.addWidget(self.back)

        self.note = QLabel(text.note)
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar pessoa")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(f"Buscar pessoa no ranking de {text.plural}")
        self.search.setMaximumWidth(260)
        self._search_icon = QAction(qta.icon("mdi6.magnify"), "", self.search)
        self.search.addAction(self._search_icon, QLineEdit.LeadingPosition)
        head = QHBoxLayout()
        head.addWidget(self.note, 1)
        head.addSpacing(12)
        head.addWidget(self.search)

        columns = ("#", "Nome", "Usuário", text.title, text.last_column)
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setAccessibleName(f"Ranking de {text.plural}")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((50, 220, 220, 120, 160)):
            self.table.setColumnWidth(column, width)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        empty = QLabel(text.empty)
        empty.setObjectName("muted")
        empty.setAlignment(Qt.AlignCenter)
        holder = QWidget()
        self.stack = QStackedLayout(holder)
        self.stack.addWidget(empty)
        self.stack.addWidget(self.table)

        self.copy = QPushButton("Copiar lista")
        self.reset = QPushButton("Zerar agora")
        self.reset.setToolTip("O ranking também zera sozinho quando você conecta de novo")
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.copy)
        actions.addWidget(self.reset)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addLayout(head)
        layout.addWidget(holder, 1)
        layout.addLayout(actions)

        self.back.clicked.connect(self.back_requested)
        self.copy.clicked.connect(self._copy)
        self.reset.clicked.connect(self._reset)
        self.search.textChanged.connect(self.reload)
        self.set_palette(palette)

    def mark_dirty(self) -> None:
        self._dirty = True

    def refresh_if_needed(self) -> None:
        if self._dirty and self.isVisible():
            self.reload()

    def reload(self) -> None:
        self._dirty = False
        p = self._p
        terms = fold(self.search.text()).split()
        everyone = self.board.ranking()
        rows = [(rank, person) for rank, person in enumerate(everyone, 1)
                if not terms or all(t in fold(f"{person.nickname} {person.username}") for t in terms)]
        selected = {i.row() for i in self.table.selectionModel().selectedRows()}
        names = {self.table.item(r, 0).data(Qt.UserRole) for r in selected if self.table.item(r, 0)}
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(rows))
        for row, (rank, person) in enumerate(rows):
            values = (str(rank), one_line(person.nickname), f"@{person.username}", format_int(person.likes),
                      f"{person.last_at:%H:%M:%S}" if person.last_at else "")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, person.username)
                    item.setForeground(QColor(p.muted))
                    if rank <= 3:
                        item.setIcon(qta.icon(self.text.top_icon, color=getattr(p, self.text.top_color)))
                elif column == 3:
                    item.setForeground(QColor(getattr(p, self.text.top_color)))
                elif column == 4:
                    item.setForeground(QColor(p.muted))
                self.table.setItem(row, column, item)
        self.table.clearSelection()
        for row, (_, person) in enumerate(rows):
            if person.username in names:
                self.table.selectRow(row)
        self.table.setUpdatesEnabled(True)
        parts = [f"Desde {self.board.since:%H:%M}", f"{len(everyone)} {'pessoa' if len(everyone) == 1 else 'pessoas'}"]
        total = self._room_total() if self._room_total else 0
        if total and self.text.room_total_label:
            parts.append(f"{format_int(total)} {self.text.room_total_label}")
        elif not self.text.room_total_label and everyone:
            counted = self.board.counted()
            parts.append(f"{format_int(counted)} {self.text.singular if counted == 1 else self.text.plural}")
        self.summary.setText(" · ".join(parts))
        self.stack.setCurrentIndex(1 if everyone else 0)
        self.copy.setEnabled(bool(everyone))
        self.reset.setEnabled(bool(everyone))

    def _copy(self) -> None:
        t = self.text
        lines = [f"{rank}. {person_label(p.nickname, p.username)}: {format_int(p.likes)} "
                 f"{t.singular if p.likes == 1 else t.plural}" for rank, p in enumerate(self.board.ranking(), 1)]
        QGuiApplication.clipboard().setText("\n".join(lines))
        self._log("info", f"Ranking de {t.plural} copiado.")

    def _reset(self) -> None:
        self.board.reset()
        self.reload()
        self._log("info", f"Ranking de {self.text.plural} zerado.")

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self._search_icon.setIcon(qta.icon("mdi6.magnify", color=palette.muted))
        self.reload()


class LikesPage(RankingPage):
    def __init__(self, board, palette, on_log, room_total, parent=None):
        super().__init__(board, palette, on_log, room_total, LIKES, parent)


class CommentsPage(RankingPage):
    def __init__(self, board, palette, on_log, parent=None):
        super().__init__(board, palette, on_log, None, COMMENTS, parent)
