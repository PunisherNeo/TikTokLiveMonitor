"""Lista dos resumos das lives anteriores; abre cada um na janela de resumo."""
from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QStackedLayout, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from models.events import format_int
from services.summary import LiveSummary, duration_text, plural
from ui.summary_dialog import SummaryDialog
from ui.theme import Palette
from ui.widgets import fold

COLUMNS = ("Data", "Live", "Duração", "Diamantes", "Comentários", "Curtidas", "Novos seguidores", "Batalhas")


class SummaryHistoryDialog(QDialog):
    def __init__(self, summaries: list[LiveSummary], palette: Palette, on_log=None, parent=None):
        super().__init__(parent)
        self.summaries = summaries
        self._p = palette
        self._log = on_log
        self._shown: list[LiveSummary] = []
        self.opened: SummaryDialog | None = None
        self.setWindowTitle("Resumos das lives anteriores")

        title = QLabel("Resumos das lives anteriores")
        title.setObjectName("panelTitle")
        self.totals = QLabel()
        self.totals.setObjectName("muted")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar live ou data")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(240)
        self._search_icon = QAction(qta.icon("mdi6.magnify", color=palette.muted), "", self.search)
        self.search.addAction(self._search_icon, QLineEdit.LeadingPosition)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addWidget(self.totals, 1)
        top.addWidget(self.search)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setAccessibleName("Resumos das lives anteriores")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((150, 180, 100, 110, 110, 100, 130, 130)):
            self.table.setColumnWidth(column, width)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        empty = QLabel("Nenhum resumo ainda.\n\nO resumo de cada live é guardado quando você desconecta, "
                       "se algo daquela live estiver sendo gravado.")
        empty.setObjectName("muted")
        empty.setAlignment(Qt.AlignCenter)
        empty.setWordWrap(True)
        holder = QWidget()
        self.stack = QStackedLayout(holder)
        self.stack.addWidget(empty)
        self.stack.addWidget(self.table)

        self.open_button = QPushButton("Abrir resumo")
        self.open_button.setObjectName("primary")
        self.close_button = QPushButton("Fechar")
        buttons = QHBoxLayout()
        hint = QLabel("Clique duas vezes numa live para abrir o resumo completo.")
        hint.setObjectName("muted")
        buttons.addWidget(hint, 1)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.close_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(holder, 1)
        layout.addLayout(buttons)
        self.resize(1080, 560)

        self.search.textChanged.connect(self.reload)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.cellDoubleClicked.connect(lambda row, _column: self.open_row(row))
        self.open_button.clicked.connect(lambda: self.open_row(self.table.currentRow()))
        self.close_button.clicked.connect(self.accept)
        self.reload()

    def reload(self) -> None:
        p = self._p
        terms = fold(self.search.text()).split()
        self._shown = [s for s in self.summaries
                       if all(t in fold(f"@{s.username} {s.started:%d/%m/%Y}") for t in terms)]
        self.table.setRowCount(len(self._shown))
        for row, summary in enumerate(self._shown):
            stats = summary.stats
            battles = (f"{summary.wins}V · {summary.losses}D · {summary.draws}E" if summary.battles else "—")
            values = (f"{summary.started:%d/%m/%Y %H:%M}", f"@{summary.username}",
                      duration_text(summary.started, summary.ended), format_int(stats.diamonds),
                      format_int(stats.messages), format_int(stats.likes), format_int(stats.follows), battles)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setForeground(QColor(p.muted))
                elif column == 3:
                    item.setForeground(QColor(p.diamond))
                elif column == 6 and stats.follows:
                    item.setForeground(QColor(p.ok))
                elif column == 7:
                    item.setToolTip("Vitórias · derrotas · empates")
                self.table.setItem(row, column, item)
        if self._shown:
            self.table.selectRow(0)
        total = sum(s.stats.diamonds for s in self._shown)
        self.totals.setText(f"{plural(len(self._shown), 'live', 'lives')} · "
                            f"{plural(total, 'diamante', 'diamantes')} no total" if self._shown else "")
        self.stack.setCurrentIndex(1 if self.summaries else 0)
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.open_button.setEnabled(0 <= self.table.currentRow() < len(self._shown))

    def open_row(self, row: int) -> SummaryDialog | None:
        if not 0 <= row < len(self._shown):
            return None
        if self.opened is not None:
            self.opened.close()
        self.opened = SummaryDialog(self._shown[row], self._p, self._log, self)
        self.opened.setAttribute(Qt.WA_DeleteOnClose)
        self.opened.destroyed.connect(lambda: setattr(self, "opened", None))
        self.opened.show()
        return self.opened
