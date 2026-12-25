"""Lista dos resumos das lives anteriores; abre cada um na janela de resumo."""
from __future__ import annotations

import qtawesome as qta
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu,
                               QMessageBox, QPushButton, QStackedLayout, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from models.events import format_int
from services.summary import LiveSummary, delete_summaries, duration_text, load_summaries, period_text, plural
from services.summary_merge import can_merge, merge_summaries, recover_summaries, replace_with_merged
from ui.live_transfer import ask_export, ask_import
from ui.summary_dialog import SummaryDialog
from ui.theme import Palette
from ui.widgets import fold

COLUMNS = ("Data", "Live", "Duração", "Diamantes", "Comentários", "Curtidas", "Novos seguidores", "Batalhas")


class SummaryHistoryDialog(QDialog):
    def __init__(self, summaries: list[LiveSummary], palette: Palette, on_log=None, parent=None,
                 root: Path | None = None, live_now: str = "", run=None, current=None):
        super().__init__(parent)
        self.summaries = summaries
        self.root = root                      # pasta dos históricos (para apagar)
        self.live_now = live_now              # sessão sendo monitorada agora
        self._run = run or (lambda task: task())             # mexe nos arquivos sem atrapalhar a gravação ao vivo
        self._current = current or (lambda: None)            # resumo parcial da live sendo monitorada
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
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)      # Ctrl/Shift para vários
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self._delete_key = QAction(self.table)
        self._delete_key.setShortcut(QKeySequence.Delete)
        self._delete_key.setShortcutContext(Qt.WidgetShortcut)
        self._delete_key.triggered.connect(self.delete_selected)
        self.table.addAction(self._delete_key)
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

        self.delete_button = QPushButton("Apagar")
        self.delete_button.setObjectName("stop")
        self.delete_button.setIcon(qta.icon("mdi6.delete-outline", color=palette.error))
        self.delete_button.setToolTip("Apaga os resumos selecionados (tecla Delete).\n"
                                      "O chat e os presentes gravados daquela live continuam guardados.")
        self.delete_button.setVisible(root is not None)
        self.merge_button = QPushButton("Juntar")
        self.merge_button.setIcon(qta.icon("mdi6.call-merge", color=palette.accent))
        self.merge_button.setToolTip("Junta os resumos selecionados num só: para quando a mesma live ficou dividida.\n"
                                     "Selecione dois ou mais da mesma pessoa com Ctrl+clique.")
        self.recover_button = QPushButton("Procurar lives sem resumo")
        self.recover_button.setIcon(qta.icon("mdi6.backup-restore", color=palette.accent))
        self.recover_button.setToolTip("Monta o resumo das lives que têm histórico gravado, mas\n"
                                       "ficaram sem resumo (o computador desligou no meio, por exemplo).")
        self.export_button = QPushButton("Exportar")
        self.export_button.setIcon(qta.icon("mdi6.tray-arrow-up", color=palette.accent))
        self.export_button.setToolTip("Salva as lives selecionadas num arquivo só, com todo o histórico,\n"
                                      "para importar em outro computador.")
        self.import_button = QPushButton("Importar")
        self.import_button.setIcon(qta.icon("mdi6.tray-arrow-down", color=palette.accent))
        self.import_button.setToolTip("Traz para cá as lives de um arquivo exportado em outro computador.\n"
                                      "Se alguma já existir, o programa pergunta o que fazer.")
        for button in (self.merge_button, self.recover_button, self.export_button, self.import_button):
            button.setVisible(root is not None)
        self.open_button = QPushButton("Abrir resumo")
        self.open_button.setObjectName("primary")
        self.close_button = QPushButton("Fechar")
        buttons = QHBoxLayout()
        hint = QLabel("Ctrl+clique seleciona vários.")
        hint.setObjectName("muted")
        buttons.addWidget(hint, 1)
        buttons.addWidget(self.import_button)
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.recover_button)
        buttons.addWidget(self.merge_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.close_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(holder, 1)
        layout.addLayout(buttons)
        self.resize(1140, 580)

        self.search.textChanged.connect(self.reload)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.cellDoubleClicked.connect(lambda row, _column: self.open_row(row))
        self.open_button.clicked.connect(lambda: self.open_row(self.table.currentRow()))
        self.close_button.clicked.connect(self.accept)
        self.delete_button.clicked.connect(self.delete_selected)
        self.merge_button.clicked.connect(self.merge_selected)
        self.recover_button.clicked.connect(self.recover)
        self.export_button.clicked.connect(lambda: self.export_selected())
        self.import_button.clicked.connect(self.import_file)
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
            self.table.setCurrentCell(0, 0)
            self.table.selectRow(0)
        total = sum(s.stats.diamonds for s in self._shown)
        self.totals.setText(f"{plural(len(self._shown), 'live', 'lives')} · "
                            f"{plural(total, 'diamante', 'diamantes')} no total" if self._shown else "")
        self.stack.setCurrentIndex(1 if self.summaries else 0)
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.open_button.setEnabled(0 <= self.table.currentRow() < len(self._shown))
        chosen = self.selected()
        self.delete_button.setEnabled(bool(chosen))
        self.merge_button.setEnabled(can_merge(chosen))
        self.export_button.setEnabled(bool(chosen))

    def selected(self) -> list[LiveSummary]:
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        return [self._shown[row] for row in rows if row < len(self._shown)]

    def _context_menu(self, position) -> None:
        row = self.table.rowAt(position.y())
        if row < 0:
            return
        if row not in {index.row() for index in self.table.selectionModel().selectedRows()}:
            self.table.selectRow(row)
        menu = QMenu(self)
        menu.addAction(qta.icon("mdi6.open-in-new", color=self._p.accent), "Abrir resumo").triggered.connect(
            lambda: self.open_row(row))
        if self.root is not None:
            count = len(self.selected())
            if can_merge(self.selected()):
                menu.addAction(qta.icon("mdi6.call-merge", color=self._p.accent),
                               f"Juntar {count} resumos num só").triggered.connect(self.merge_selected)
            menu.addAction(qta.icon("mdi6.tray-arrow-up", color=self._p.accent),
                           "Exportar live" if count == 1 else f"Exportar {count} lives").triggered.connect(
                lambda: self.export_selected())
            menu.addAction(qta.icon("mdi6.delete-outline", color=self._p.error),
                           "Apagar resumo" if count == 1 else f"Apagar {count} resumos").triggered.connect(
                self.delete_selected)
        menu.exec(self.table.viewport().mapToGlobal(position))

    def confirm_delete(self, chosen: list[LiveSummary]) -> bool:
        if len(chosen) == 1:
            s = chosen[0]
            text = (f"Apagar o resumo da live de @{s.username} de {s.started:%d/%m/%Y %H:%M} "
                    f"({duration_text(s.started, s.ended)})?")
        else:
            text = f"Apagar {len(chosen)} resumos selecionados?"
        box = QMessageBox(QMessageBox.Warning, "Apagar resumo", text, parent=self)
        box.setInformativeText("Não dá para desfazer. O chat, os presentes e as batalhas gravados dessas lives "
                               "continuam guardados.")
        yes = box.addButton("Apagar", QMessageBox.DestructiveRole)
        cancel = box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(cancel)               # Enter sem querer não apaga
        box.exec()
        return box.clickedButton() is yes

    def delete_selected(self) -> int:
        chosen = self.selected()
        if not chosen or self.root is None or not self.confirm_delete(chosen):
            return 0
        try:
            removed = delete_summaries(self.root, chosen)
        except OSError as ex:
            if self._log:
                self._log("error", f"Não foi possível apagar o resumo ({ex.strerror or ex}).")
            return 0
        keys = {s.key() for s in chosen}
        self.summaries = [s for s in self.summaries if s.key() not in keys]
        if self.opened is not None and self.opened.summary.key() in keys:
            self.opened.close()
        if self._log:
            self._log("info", "Resumo apagado." if len(chosen) == 1 else f"{len(chosen)} resumos apagados.")
        self.reload()
        return removed

    def _tell(self, title: str, text: str) -> None:
        QMessageBox.information(self, title, text)

    def confirm_merge(self, chosen: list[LiveSummary], merged: LiveSummary) -> bool:
        box = QMessageBox(QMessageBox.Question, "Juntar resumos",
                          f"Juntar {len(chosen)} resumos de @{merged.username} num só?", parent=self)
        parts = "\n".join(f"• {period_text(s)}" for s in sorted(chosen, key=lambda s: s.started))
        box.setInformativeText(f"{parts}\n\nVai virar: {period_text(merged)}, com "
                               f"{plural(merged.stats.diamonds, 'diamante', 'diamantes')} e "
                               f"{plural(merged.stats.messages, 'comentário', 'comentários')}.\n\n"
                               "O resumo novo toma o lugar dos separados, e não dá para desfazer.")
        yes = box.addButton("Juntar", QMessageBox.AcceptRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def merge_selected(self) -> LiveSummary | None:
        chosen = self.selected()
        if self.root is None or not can_merge(chosen):
            return None
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)      # lê o histórico para refazer os tops
        try:
            merged = merge_summaries(chosen, self.root)
        finally:
            QGuiApplication.restoreOverrideCursor()
        if not self.confirm_merge(chosen, merged):
            return None
        try:
            replace_with_merged(self.root, chosen, merged)
        except OSError as ex:
            if self._log:
                self._log("error", f"Não foi possível juntar os resumos ({ex.strerror or ex}).")
            return None
        if self.opened is not None:
            self.opened.close()
        self._reload_from_disk(merged)
        if self._log:
            self._log("success", f"{len(chosen)} resumos de @{merged.username} viraram um só.")
        return merged

    def recover(self) -> int:
        if self.root is None:
            return 0
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            found = recover_summaries(self.root, date.today(), self.live_now)
        except OSError as ex:
            if self._log:
                self._log("error", f"Não foi possível ler o histórico ({ex.strerror or ex}).")
            return 0
        finally:
            QGuiApplication.restoreOverrideCursor()
        if found:
            self._reload_from_disk(found[-1])
            self._tell("Lives recuperadas",
                       f"{plural(len(found), 'resumo montado', 'resumos montados')} a partir do histórico gravado.\n\n"
                       "Curtidas e espectadores não ficam no histórico, por isso aparecem zerados. Se for parte de "
                       "uma live que já está na lista, selecione as duas com Ctrl+clique e use Juntar.")
        else:
            self._tell("Lives sem resumo", "Todas as lives gravadas já têm resumo.")
        return len(found)

    def export_selected(self, parent=None, chosen: list[LiveSummary] | None = None) -> Path | None:
        if self.root is None:
            return None
        return ask_export(parent or self, self.root, chosen or self.selected(), self._log or (lambda *_a: None), self._run)

    def import_file(self) -> list[LiveSummary]:
        if self.root is None:
            return []
        done = ask_import(self, self.root, self._p, self._log or (lambda *_a: None), self._run, self._current)
        if done:
            if self.opened is not None:
                self.opened.close()
            self._reload_from_disk(done[-1])
        return done

    def _reload_from_disk(self, select: LiveSummary) -> None:
        self.summaries = load_summaries(self.root)
        self.search.clear()
        self.reload()
        for row, summary in enumerate(self._shown):
            if summary.key() == select.key():
                self.table.selectRow(row)

    def open_row(self, row: int) -> SummaryDialog | None:
        if not 0 <= row < len(self._shown):
            return None
        if self.opened is not None:
            self.opened.close()
        self.opened = SummaryDialog(self._shown[row], self._p, self._log, self,
                                    on_export=self.export_selected if self.root is not None else None)
        self.opened.setAttribute(Qt.WA_DeleteOnClose)
        self.opened.destroyed.connect(lambda: setattr(self, "opened", None))
        self.opened.show()
        return self.opened
