"""Página da blacklist: quem foi marcado durante as lives e o que já foi feito."""
from __future__ import annotations

from collections.abc import Callable

import qtawesome as qta
from PySide6.QtCore import QItemSelectionModel, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QMenu, QMessageBox,
                               QPushButton, QStackedLayout, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from services.blacklist import BANNED, PENDING, RESOLVED, STATUS_LABELS, Blacklist
from ui.theme import Palette
from ui.widgets import one_line

COLUMNS = ("Situação", "Nome", "Usuário", "Mensagem", "Live", "Adicionado em")
STATUS_ICONS = {PENDING: "mdi6.clock-outline", BANNED: "mdi6.cancel", RESOLVED: "mdi6.check-circle-outline"}


def status_color(status: str, p: Palette) -> str:
    return {PENDING: p.warn, BANNED: p.error, RESOLVED: p.ok}[status]


class BlacklistPage(QFrame):
    changed = Signal()
    back_requested = Signal()

    def __init__(self, blacklist: Blacklist, palette: Palette, on_log: Callable[[str, str], None], parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.blacklist = blacklist
        self._p = palette
        self._log = on_log

        self.back = QPushButton("Voltar ao monitor")
        title = QLabel("Blacklist")
        title.setObjectName("panelTitle")
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addWidget(self.summary, 1)
        top.addWidget(self.back)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setAccessibleName("Blacklist")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((125, 180, 180, 300, 150, 165)):
            self.table.setColumnWidth(column, width)
        header.setSectionResizeMode(3, QHeaderView.Stretch)

        empty = QLabel("Ninguém na blacklist.\nNo chat, clique no nome de uma pessoa para adicioná-la.")
        empty.setObjectName("muted")
        empty.setAlignment(Qt.AlignCenter)
        holder = QWidget()
        self.stack = QStackedLayout(holder)
        self.stack.addWidget(empty)
        self.stack.addWidget(self.table)

        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.status_buttons = {status: QPushButton(label) for status, label in STATUS_LABELS.items()}
        self.profile = QPushButton("Abrir perfil")
        self.copy = QPushButton("Copiar @")
        self.remove = QPushButton("Remover")
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(self.hint)
        for status, button in self.status_buttons.items():
            button.clicked.connect(lambda _=False, s=status: self._set_status(s))
            bottom.addWidget(button)
        bottom.addStretch(1)
        for button, action in ((self.profile, self._open_profiles), (self.copy, self._copy),
                               (self.remove, self._remove)):
            button.clicked.connect(action)
            bottom.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(holder, 1)
        layout.addLayout(bottom)

        self.back.clicked.connect(self.back_requested)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.set_palette(palette)

    # ------------------------------------------------------------- conteúdo
    def reload(self) -> None:
        selected = {name.casefold() for name in self.selected()}
        entries = self.blacklist.entries()
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            color = QColor(status_color(entry.status, self._p))
            values = (STATUS_LABELS[entry.status], one_line(entry.nickname), f"@{entry.username}",
                      one_line(entry.message), f"@{entry.live_username}" if entry.live_username else "",
                      entry.added_text())
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setIcon(qta.icon(STATUS_ICONS[entry.status], color=color))
                    item.setForeground(color)
                    item.setData(Qt.UserRole, entry.username)
                elif entry.status != PENDING:       # já tratado: fica apagado
                    item.setForeground(QColor(self._p.muted))
                if column == 3:
                    item.setToolTip(value)
                self.table.setItem(row, column, item)
            if entry.username.casefold() in selected:
                self.table.selectionModel().select(
                    self.table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.table.blockSignals(False)
        pending = self.blacklist.pending_count()
        self.summary.setText(f"{pending} {'pendente' if pending == 1 else 'pendentes'} de {len(entries)}"
                             if entries else "")
        self.stack.setCurrentIndex(1 if entries else 0)
        self._update_buttons()

    def selected(self) -> list[str]:
        return [self.table.item(index.row(), 0).data(Qt.UserRole)
                for index in self.table.selectionModel().selectedRows()]

    def select(self, username: str) -> None:
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).data(Qt.UserRole).casefold() == username.casefold():
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, 0))

    def _update_buttons(self) -> None:
        count = len(self.selected())
        self.hint.setText("Marcar como:" if count else "Selecione alguém para marcar o que foi feito:")
        for button in (*self.status_buttons.values(), self.profile, self.copy, self.remove):
            button.setEnabled(count > 0)

    # ----------------------------------------------------------------- ações
    def _apply(self, action: Callable[[], None]) -> None:
        try:
            action()
        except OSError as ex:
            self._log("error", f"Não foi possível salvar a blacklist ({ex.strerror or ex}).")
        self.reload()
        self.changed.emit()

    def _set_status(self, status: str) -> None:
        names = self.selected()
        if names:
            self._apply(lambda: self.blacklist.set_status(names, status))

    def _remove(self) -> None:
        names = self.selected()
        if not names:
            return
        who = f"@{names[0]}" if len(names) == 1 else f"{len(names)} pessoas"
        box = QMessageBox(QMessageBox.Question, "Remover da blacklist", f"Remover {who} da blacklist?", parent=self)
        confirm = box.addButton("Remover", QMessageBox.AcceptRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is confirm:
            self._apply(lambda: self.blacklist.remove(names))

    def _open_profiles(self) -> None:
        for name in self.selected()[:10]:       # evita abrir dezenas de abas sem querer
            QDesktopServices.openUrl(QUrl(f"https://www.tiktok.com/@{name}"))

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText("\n".join(f"@{name}" for name in self.selected()))

    def _context_menu(self, point) -> None:
        if not self.selected():
            return
        menu = QMenu(self)
        for status, label in STATUS_LABELS.items():
            action = menu.addAction(qta.icon(STATUS_ICONS[status], color=status_color(status, self._p)),
                                    f"Marcar como {label.lower()}")
            action.triggered.connect(lambda _=False, s=status: self._set_status(s))
        menu.addSeparator()
        menu.addAction("Abrir perfil no TikTok").triggered.connect(self._open_profiles)
        menu.addAction("Copiar @").triggered.connect(self._copy)
        menu.addAction("Remover da blacklist").triggered.connect(self._remove)
        menu.exec(self.table.viewport().mapToGlobal(point))

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.table.setIconSize(QSize(18, 18))
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        for status, button in self.status_buttons.items():
            button.setIcon(qta.icon(STATUS_ICONS[status], color=status_color(status, palette)))
        self.reload()
