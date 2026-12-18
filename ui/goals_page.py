"""Página de metas: faixas de moedas, placar por pessoa e recompensas entregues."""
from __future__ import annotations

from collections.abc import Callable

import qtawesome as qta
from PySide6.QtCore import QItemSelectionModel, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QFormLayout,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QStackedLayout, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from models.events import format_int, person_label
from services.goals import GoalBoard, Reward, Supporter
from ui.theme import Palette
from ui.widgets import fold, one_line

COLUMNS = ("#", "Nome", "Usuário", "Moedas", "Próxima meta", "Recompensas")


def _table(columns, widths) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(34)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for column, width in enumerate(widths):
        table.setColumnWidth(column, width)
    header.setSectionResizeMode(len(columns) - 1, QHeaderView.Stretch)
    return table


class NumberField(QSpinBox):
    """Campo só de número: ao clicar ou entrar nele, o valor fica selecionado para digitar por cima."""

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def mousePressEvent(self, event) -> None:
        already = self.hasFocus()
        super().mousePressEvent(event)
        if not already:
            QTimer.singleShot(0, self.selectAll)


def _reward_text(reward: Reward, status: bool = True) -> str:
    name = f"{reward.tier.reward} ×{reward.earned}" if reward.earned > 1 else reward.tier.reward
    if not status:
        return name
    if reward.pending == 0:
        state = "entregue" if reward.earned == 1 else "tudo entregue"
    elif reward.delivered == 0:
        state = "a entregar"
    else:
        state = f"{reward.delivered} entregue, {reward.pending} a entregar"
    return f"{name} ({state})"


class GoalsPage(QFrame):
    changed = Signal()
    back_requested = Signal()

    def __init__(self, board: GoalBoard, palette: Palette, on_log: Callable[[str, str], None], parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.board = board
        self._p = palette
        self._log = on_log
        self._dirty = False
        self._save_timer = QTimer(self, singleShot=True, interval=1000)
        self._save_timer.timeout.connect(self._save)

        title = QLabel("Metas de moedas")
        title.setObjectName("panelTitle")
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.back = QPushButton("Voltar ao monitor")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addWidget(self.summary, 1)
        top.addWidget(self.back)

        # ---- faixas
        tiers_title = QLabel("Faixas")
        tiers_title.setObjectName("panelTitle")
        tiers_hint = QLabel("Quem somar o valor ganha a recompensa. Vale a soma de todos os presentes da pessoa. "
                            "Faixas que se repetem dão a recompensa de novo a cada vez que o valor é somado.")
        tiers_hint.setObjectName("muted")
        tiers_hint.setWordWrap(True)
        self.tiers = _table(("Moedas", "Recompensa"), (110, 150))
        self.tiers.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tiers.setAccessibleName("Faixas de metas")
        self.coins = NumberField()
        self.coins.setRange(1, 10_000_000)
        self.coins.setValue(300)
        self.coins.setButtonSymbols(QSpinBox.NoButtons)
        self.coins.setAccessibleName("Moedas da meta")
        self.reward = QLineEdit()
        self.reward.setPlaceholderText("Recompensa, ex.: nome no mural")
        self.reward.setAccessibleName("Recompensa da meta")
        self.repeat = QCheckBox("Repetir a cada 300 moedas")
        self.repeat.setToolTip("Ligado: 900 moedas dão a recompensa 3 vezes.\nDesligado: a recompensa vale uma vez só.")
        self.repeat.setChecked(True)
        self.coins.valueChanged.connect(
            lambda value: self.repeat.setText(f"Repetir a cada {format_int(value)} moedas"))
        self.add_tier = QPushButton("Adicionar faixa")
        self.new_tier = QPushButton("Nova faixa")
        self.new_tier.setToolTip("Sair da edição e cadastrar outra faixa")
        self.new_tier.hide()
        self.add_tier.setObjectName("primary")
        self.remove_tier = QPushButton("Remover faixa")
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(tiers_title)
        left.addWidget(tiers_hint)
        left.addWidget(self.tiers, 1)
        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 0)
        form.setSpacing(8)
        form.addRow("Moedas", self.coins)
        form.addRow("Recompensa", self.reward)
        left.addLayout(form)
        left.addWidget(self.repeat)
        left.addWidget(self.add_tier)
        buttons = QHBoxLayout()
        buttons.addWidget(self.new_tier, 1)
        buttons.addWidget(self.remove_tier, 1)
        left.addLayout(buttons)
        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setFixedWidth(330)
        left.setContentsMargins(0, 0, 0, 0)

        # ---- placar
        board_title = QLabel("Placar")
        board_title.setObjectName("panelTitle")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar pessoa")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Buscar pessoa no placar")
        self.search.setMaximumWidth(240)
        self._search_icon = QAction(qta.icon("mdi6.magnify"), "", self.search)
        self.search.addAction(self._search_icon, QLineEdit.LeadingPosition)
        self.only_pending = QCheckBox("Só com recompensa a entregar")
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(board_title)
        head.addStretch(1)
        head.addWidget(self.only_pending)
        head.addWidget(self.search)
        self.table = _table(COLUMNS, (46, 150, 150, 90, 250, 260))
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAccessibleName("Placar de moedas")
        empty = QLabel("Ninguém enviou presentes ainda.\nO placar soma as moedas de cada pessoa na sua live.")
        empty.setObjectName("muted")
        empty.setAlignment(Qt.AlignCenter)
        holder = QWidget()
        self.stack = QStackedLayout(holder)
        self.stack.addWidget(empty)
        self.stack.addWidget(self.table)
        self.deliver_one = QPushButton("Entregar 1")
        self.deliver_one.setToolTip("Marca uma unidade de cada recompensa pendente como entregue")
        self.deliver = QPushButton("Entregar tudo")
        self.deliver.setToolTip("Marca como entregue tudo que a pessoa ganhou até agora")
        self.undeliver = QPushButton("Desfazer entregas")
        self.copy = QPushButton("Copiar lista")
        self.reset = QPushButton("Zerar placar")
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.deliver_one)
        actions.addWidget(self.deliver)
        actions.addWidget(self.undeliver)
        actions.addStretch(1)
        actions.addWidget(self.copy)
        actions.addWidget(self.reset)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(8)
        right.addLayout(head)
        right.addWidget(holder, 1)
        right.addLayout(actions)

        body = QHBoxLayout()
        body.setSpacing(18)
        body.addWidget(left_box)
        body.addLayout(right, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(body, 1)

        self.back.clicked.connect(self.back_requested)
        self.add_tier.clicked.connect(self._add_tier)
        self.reward.returnPressed.connect(self._add_tier)
        self.remove_tier.clicked.connect(self._remove_tier)
        self.new_tier.clicked.connect(self._stop_editing)
        self.tiers.itemSelectionChanged.connect(self._tier_selected)
        self.deliver.clicked.connect(lambda: self._mark(True))
        self.deliver_one.clicked.connect(self._deliver_one)
        self.undeliver.clicked.connect(lambda: self._mark(False))
        self.copy.clicked.connect(self._copy)
        self.reset.clicked.connect(self._reset)
        self.search.textChanged.connect(self.reload)
        self.only_pending.toggled.connect(self.reload)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.set_palette(palette)

    # ------------------------------------------------------------- conteúdo
    def mark_dirty(self) -> None:
        """Placar mudou: grava em breve e atualiza a tela se estiver visível."""
        self._dirty = True
        self._save_timer.start()

    def refresh_if_needed(self) -> None:
        if self._dirty and self.isVisible():
            self.reload()

    def reload(self) -> None:
        self._dirty = False
        self._reload_tiers()
        selected = {name.casefold() for name in self.selected()}
        terms = fold(self.search.text()).split()
        people = []
        for rank, person in enumerate(self.board.supporters(), 1):
            text = fold(f"{person.nickname} {person.username}")
            if terms and not all(term in text for term in terms):
                continue
            if self.only_pending.isChecked() and not self.board.pending(person):
                continue
            people.append((rank, person))
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(people))
        for row, (rank, person) in enumerate(people):
            self._fill_row(row, rank, person)
            if person.username.casefold() in selected:
                self.table.selectionModel().select(self.table.model().index(row, 0),
                                                   QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.table.blockSignals(False)
        self.table.setUpdatesEnabled(True)
        total = len(self.board.supporters())
        pending = self.board.pending_count()
        parts = [f"Contando desde {self.board.since_text()}", f"{total} {'pessoa' if total == 1 else 'pessoas'}"]
        if pending:
            parts.append(f"{pending} {'recompensa' if pending == 1 else 'recompensas'} a entregar")
        self.summary.setText(" · ".join(parts))
        self.stack.setCurrentIndex(1 if total else 0)
        self._update_buttons()

    def _fill_row(self, row: int, rank: int, person: Supporter) -> None:
        p = self._p
        goal = self.board.next_goal(person)
        if goal:
            target, tier = goal
            next_text = f"faltam {format_int(target - person.coins)} para {tier.reward}"
        else:
            next_text = "todas atingidas" if self.board.tiers else "—"
        rewards = self.board.rewards(person)
        reached = bool(rewards)
        pending = self.board.pending(person)
        rewards_text = ", ".join(_reward_text(r) for r in rewards) or "nenhuma ainda"
        values = (str(rank), one_line(person.nickname), f"@{person.username}", format_int(person.coins),
                  next_text, one_line(rewards_text))
        reward_color = p.warn if pending else p.ok if reached else p.muted
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if column == 0:
                item.setData(Qt.UserRole, person.username)
                item.setForeground(QColor(p.muted))
            elif column == 3:
                item.setForeground(QColor(p.diamond))
            elif column == 4:
                item.setForeground(QColor(p.muted))
                item.setToolTip(value)
            elif column == 5:
                item.setForeground(QColor(reward_color))
                item.setToolTip(value)
                if pending:
                    item.setIcon(qta.icon("mdi6.gift-outline", color=p.warn))
                elif reached:
                    item.setIcon(qta.icon("mdi6.check-circle-outline", color=p.ok))
            self.table.setItem(row, column, item)

    def _reload_tiers(self) -> None:
        signature = [(t.coins, t.reward, t.repeat) for t in self.board.tiers] + [self._p.accent]
        if signature == getattr(self, "_tiers_shown", None):
            return              # nada mudou: não mexe na faixa que está sendo editada
        self._tiers_shown = signature
        self.tiers.setRowCount(len(self.board.tiers))
        for row, tier in enumerate(self.board.tiers):
            coins = QTableWidgetItem(tier.describe())
            coins.setToolTip("Repete a cada vez que a pessoa soma esse valor" if tier.repeat else "Vale uma vez")
            if tier.repeat:
                coins.setIcon(qta.icon("mdi6.repeat", color=self._p.accent))
            coins.setData(Qt.UserRole, tier.coins)
            coins.setForeground(QColor(self._p.diamond))
            self.tiers.setItem(row, 0, coins)
            reward = QTableWidgetItem(one_line(tier.reward))
            reward.setToolTip(tier.reward)
            self.tiers.setItem(row, 1, reward)
        self.remove_tier.setEnabled(bool(self.tiers.selectedItems()))

    def selected(self) -> list[str]:
        return [self.table.item(index.row(), 0).data(Qt.UserRole)
                for index in self.table.selectionModel().selectedRows()]

    def _update_buttons(self) -> None:
        names = self.selected()
        people = [self.board.get(n) for n in names]
        has_pending = any(p and self.board.pending(p) for p in people)
        self.deliver.setEnabled(has_pending)
        self.deliver_one.setEnabled(has_pending)
        self.undeliver.setEnabled(any(p and any(p.delivered.values()) for p in people))
        self.copy.setEnabled(bool(self.board.supporters()))
        self.reset.setEnabled(bool(self.board.supporters()))

    # ----------------------------------------------------------------- ações
    def _changed(self) -> None:
        self.mark_dirty()
        self.reload()
        self.changed.emit()

    def _editing(self) -> int | None:
        """Valor (em moedas) da faixa selecionada, que está sendo editada."""
        items = self.tiers.selectedItems()
        return self.tiers.item(items[0].row(), 0).data(Qt.UserRole) if items else None

    def _tier_selected(self) -> None:
        items = self.tiers.selectedItems()
        self.remove_tier.setEnabled(bool(items))
        self.new_tier.setVisible(bool(items))
        self.add_tier.setText("Salvar alterações" if items else "Adicionar faixa")
        if items:
            row = items[0].row()
            self.coins.setValue(self.tiers.item(row, 0).data(Qt.UserRole))
            self.reward.setText(self.tiers.item(row, 1).toolTip())
            self.repeat.setChecked(self.board.tiers[row].repeat)

    def _stop_editing(self) -> None:
        self.tiers.clearSelection()
        self.reward.clear()
        self.coins.setFocus()
        self.coins.selectAll()

    def _add_tier(self) -> None:
        reward = self.reward.text().strip()
        if not reward:
            self.reward.setFocus()
            self.reward.setPlaceholderText("Escreva a recompensa desta faixa")
            return
        editing = self._editing()
        if editing is not None and editing != self.coins.value():
            self.board.remove_tier(editing)       # mudou o valor: substitui a faixa em vez de criar outra
        self.board.set_tier(self.coins.value(), reward, self.repeat.isChecked())
        self.tiers.clearSelection()
        self.reward.clear()
        self._changed()

    def _remove_tier(self) -> None:
        items = self.tiers.selectedItems()
        if items:
            self.board.remove_tier(self.tiers.item(items[0].row(), 0).data(Qt.UserRole))
            self.tiers.clearSelection()
            self._changed()

    def _deliver_one(self) -> None:
        self.board.deliver_one(self.selected())
        self._changed()

    def _mark(self, delivered: bool) -> None:
        self.board.mark_delivered(self.selected(), delivered)
        self._changed()

    def _copy(self) -> None:
        lines = []
        for person in self.board.supporters():
            rewards = ", ".join(_reward_text(r, status=False) for r in self.board.rewards(person))
            line = f"{person_label(person.nickname, person.username)}: {format_int(person.coins)} moedas"
            lines.append(line + (f" — {rewards}" if rewards else ""))
        QGuiApplication.clipboard().setText("\n".join(lines))
        self._log("info", "Placar das metas copiado.")

    def _reset(self) -> None:
        box = QMessageBox(QMessageBox.Question, "Zerar placar",
                          "Zerar as moedas de todas as pessoas e começar a contar de novo?\n"
                          "As faixas de metas continuam iguais.", parent=self)
        confirm = box.addButton("Zerar", QMessageBox.AcceptRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is confirm:
            self.board.reset()
            self._changed()
            self._log("info", "Placar das metas zerado.")

    def _save(self) -> None:
        try:
            self.board.save()
        except OSError as ex:
            self._log("error", f"Não foi possível salvar as metas ({ex.strerror or ex}).")

    def flush(self) -> None:
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.table.setIconSize(QSize(18, 18))
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self._search_icon.setIcon(qta.icon("mdi6.magnify", color=palette.muted))
        self.add_tier.setIcon(qta.icon("mdi6.plus", color=palette.on_accent))
        self.deliver.setIcon(qta.icon("mdi6.check-circle-outline", color=palette.ok))
        self.reload()
