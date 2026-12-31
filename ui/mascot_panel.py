"""Guarda-roupa e reações do mascote: o lado esquerdo da peça "Mascote" na aba do overlay."""
from __future__ import annotations

import copy

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QGridLayout, QHBoxLayout, QInputDialog,
                               QLabel, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from services.config_store import ConfigStore
from services.mascot import (EVENTS, FACES, HABITS, POWERS, READY, SLOTS, clean_look, face_for, face_thumbnail, habits_on,
                             item_color, powers_on, random_look, thumbnail)
from services.paths import resource_path
from ui.theme import Palette

COLUMNS = 5
OWN = "own:"                     # visuais salvos por você, na lista de visuais


class _Combo(QComboBox):
    """Rolar a página com o mouse em cima não troca a escolha."""
    def wheelEvent(self, event) -> None:
        event.ignore()


class _Spin(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


def _icon(name: str) -> QIcon:
    return QIcon(str(resource_path(thumbnail(name))))


def _face_icon(face: str) -> QIcon:
    return QIcon(str(resource_path(face_thumbnail(face))))


class MascotPanel(QWidget):
    changed = Signal()
    test_requested = Signal(str, bool)       # mostrar a reação a um acontecimento: na prévia e, se True, na live também
    habit_requested = Signal(str)            # mostrar uma mania agora
    power_requested = Signal(str)            # mostrar a cena de um poder da batalha agora

    def __init__(self, store: ConfigStore, palette: Palette, parent=None):
        super().__init__(parent)
        self.store, self._p = store, palette
        self.look = clean_look(store.config.mascot_look)
        self.slot = next(iter(SLOTS))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # ---- visuais inteiros
        layout.addWidget(self._title("Visual"))
        self.looks = _Combo()
        self.looks.setAccessibleName("Visual do mascote")
        self.dice = QPushButton()
        self.dice.setToolTip("Sortear um visual")
        self.dice.setAccessibleName("Sortear um visual")
        self.save = QPushButton("Salvar")
        self.save.setToolTip("Guardar o visual de agora com um nome")
        self.delete = QPushButton()
        self.delete.setToolTip("Apagar este visual salvo")
        self.delete.setAccessibleName("Apagar este visual salvo")
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.looks, 1)
        for button in (self.dice, self.save, self.delete):
            row.addWidget(button)
        for button in (self.dice, self.delete):
            button.setFixedWidth(40)
            button.setStyleSheet("padding: 7px 0;")
        layout.addLayout(row)

        # ---- guarda-roupa
        layout.addSpacing(4)
        layout.addWidget(self._title("Guarda-roupa"))
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        group = QButtonGroup(self)
        self.slot_buttons: dict[str, QPushButton] = {}
        for slot, (name, _items) in SLOTS.items():
            button = QPushButton(name)
            button.setObjectName("segment")
            button.setStyleSheet("padding: 5px 7px;")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, s=slot: self.show_slot(s))
            group.addButton(button)
            tabs.addWidget(button)
            self.slot_buttons[slot] = button
        tabs.addStretch(1)
        layout.addLayout(tabs)
        self.item_buttons: dict[str, dict[str, QToolButton]] = {}
        self._grids: dict[str, QWidget] = {}
        for slot, (_name, items) in SLOTS.items():
            box, self.item_buttons[slot] = self._grid(slot, items)
            self._grids[slot] = box
            layout.addWidget(box)
        self.color = QPushButton("Escolher cor")
        self.color.setAccessibleName("Cor do item")
        self.color.setToolTip("Abre a paleta para mudar a cor do item escolhido")
        self.color_reset = QPushButton("Original")
        self.color_reset.setToolTip("Voltar à cor original do item")
        color = QHBoxLayout()
        color.setSpacing(8)
        color.addWidget(QLabel("Cor"))
        color.addWidget(self.color)
        color.addWidget(self.color_reset)
        color.addStretch(1)
        layout.addLayout(color)

        # ---- reações
        layout.addSpacing(4)
        layout.addWidget(self._title("Reações"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        self.face_boxes: dict[str, QComboBox] = {}
        self.play_buttons: list[QPushButton] = []
        for line, (event, (name, *_rest)) in enumerate(EVENTS.items()):
            box = _Combo()
            box.setIconSize(QSize(30, 30))
            box.setAccessibleName(f"Reação: {name}")
            box.addItem("Não reagir", "")
            for face, label in FACES.items():
                box.addItem(_face_icon(face), label, face)
            box.setCurrentIndex(max(0, box.findData(face_for(store.config, event))))
            box.currentIndexChanged.connect(lambda _i, e=event: self._face_changed(e))
            play = self._play("Mostrar agora, na prévia e na live (na live vai sem o balão)", f"Mostrar a reação agora: {name}")
            play.clicked.connect(lambda _=False, e=event: self.test_requested.emit(e, True))
            grid.addWidget(QLabel(name), line, 0)
            grid.addWidget(box, line, 1)
            grid.addWidget(play, line, 2)
            self.face_boxes[event] = box
        layout.addLayout(grid)
        self.big = _Spin()
        self.big.setRange(1, 100_000)
        self.big.setGroupSeparatorShown(True)
        self.big.setSuffix(" moeda(s)")
        self.big.setValue(store.config.mascot_big_gift)
        self.big.setToolTip("Presentes (ou combos) a partir desse valor usam a reação de presente grande")
        self.sleep = _Spin()
        self.sleep.setRange(0, 120)
        self.sleep.setSuffix(" min")
        self.sleep.setSpecialValueText("Nunca")
        self.sleep.setValue(store.config.mascot_sleep)
        self.sleep.setToolTip("Depois desse tempo sem novidades na live, ele cochila")
        extra = QGridLayout()
        extra.setHorizontalSpacing(12)
        extra.setVerticalSpacing(8)
        extra.setColumnStretch(1, 1)
        for line, (text, widget) in enumerate((("Presente grande a partir de", self.big),
                                               ("Dormir sem novidades", self.sleep))):
            label = QLabel(text)
            label.setBuddy(widget)
            widget.setAccessibleName(text)
            widget.setButtonSymbols(QSpinBox.NoButtons)
            widget.setFixedWidth(120)
            extra.addWidget(label, line, 0)
            extra.addWidget(widget, line, 1, Qt.AlignLeft)
        layout.addLayout(extra)
        self.bubble = QCheckBox("Falar num balão (ex.: \"Valeu, Ana!\")")
        self.bubble.setChecked(store.config.mascot_bubble)
        layout.addWidget(self.bubble)

        # ---- poderes da batalha e manias
        layout.addSpacing(4)
        layout.addWidget(self._title("Poderes da batalha, a favor da sua live"))
        self.power_checks, self.power_buttons = self._switches(
            layout, POWERS, powers_on(store.config), "Marcado, ele faz a cena quando alguém usa este poder a favor da sua live",
            "Mostrar agora, na prévia e na live (na live vai sem o balão)", "Mostrar o poder agora", self.power_requested)
        layout.addSpacing(4)
        layout.addWidget(self._title("Manias, quando está parado"))
        self.habit_checks, self.habit_buttons = self._switches(
            layout, HABITS, habits_on(store.config), "Marcada, ele faz sozinho de vez em quando",
            "Mostrar agora, na prévia e na live", "Mostrar a mania agora", self.habit_requested)
        self.every = _Spin()
        self.every.setRange(1, 120)
        self.every.setSuffix(" min")
        self.every.setValue(store.config.mascot_habit_minutes)
        self.every.setToolTip("Tempo médio entre uma mania e outra. Se for maior que o tempo de dormir, numa live parada ele cochila antes")
        self.every.setButtonSymbols(QSpinBox.NoButtons)
        self.every.setFixedWidth(120)
        self.every.setAccessibleName("Fazer uma mania a cada")
        self.every.valueChanged.connect(self._options_changed)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(QLabel("Fazer uma a cada"))
        row.addWidget(self.every)
        row.addStretch(1)
        layout.addLayout(row)

        self.looks.activated.connect(self._pick_look)
        self.dice.clicked.connect(lambda: self.wear(random_look()))
        self.save.clicked.connect(self._save_look)
        self.delete.clicked.connect(self._delete_look)
        self.color.clicked.connect(self._pick_color)
        self.color_reset.clicked.connect(lambda: self._paint(None))
        self.big.valueChanged.connect(self._options_changed)
        self.sleep.valueChanged.connect(self._options_changed)
        self.bubble.toggled.connect(self._options_changed)
        self.set_palette(palette)
        self._fill_looks()
        self.show_slot(self.slot)

    @staticmethod
    def _title(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("statLabel")
        return label

    def _play(self, tip: str, name: str) -> QPushButton:
        button = QPushButton()
        button.setFixedWidth(38)
        button.setStyleSheet("padding: 7px 0;")
        button.setToolTip(tip)
        button.setAccessibleName(name)
        self.play_buttons.append(button)
        return button

    def _switches(self, layout: QVBoxLayout, items: dict[str, tuple], on: list[str], tip: str, play_tip: str, play_name: str,
                  requested: Signal) -> tuple[dict[str, QCheckBox], dict[str, QPushButton]]:
        """Uma linha por item, para ligar ou desligar, com o botão de mostrar agora."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 1)
        checks, buttons = {}, {}
        for line, (key, (name, *_rest)) in enumerate(items.items()):
            check = QCheckBox(name)
            check.setChecked(key in on)
            check.setToolTip(tip)
            check.toggled.connect(self._options_changed)
            play = self._play(play_tip, f"{play_name}: {name}")
            play.clicked.connect(lambda _=False, k=key: requested.emit(k))
            grid.addWidget(check, line, 0)
            grid.addWidget(play, line, 1)
            checks[key], buttons[key] = check, play
        layout.addLayout(grid)
        return checks, buttons

    def _grid(self, slot: str, items: dict[str, str]) -> tuple[QWidget, dict[str, QToolButton]]:
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(5)
        group = QButtonGroup(box)
        buttons = {}
        for index, (item, name) in enumerate({"": "Nada", **items}.items()):
            button = QToolButton()
            button.setCheckable(True)
            button.setFixedSize(60, 60)
            button.setIconSize(QSize(48, 48))
            button.setToolTip(name)
            button.setAccessibleName(name)
            if item:
                button.setIcon(_icon(f"{slot}-{item}"))
            button.clicked.connect(lambda _=False, i=item: self._pick_item(slot, i))
            group.addButton(button)
            grid.addWidget(button, index // COLUMNS, index % COLUMNS)
            buttons[item] = button
        grid.setColumnStretch(COLUMNS, 1)
        return box, buttons

    # -------------------------------------------------------------- guarda-roupa
    def show_slot(self, slot: str) -> None:
        self.slot = slot
        self.slot_buttons[slot].setChecked(True)
        for key, box in self._grids.items():
            box.setVisible(key == slot)
        self._show_look()

    def _show_look(self) -> None:
        for slot, buttons in self.item_buttons.items():
            buttons[self.look.get(slot, {}).get("item", "")].setChecked(True)
        worn = self.look.get(self.slot)
        self.color.setEnabled(worn is not None)
        self.color.setIcon(qta.icon("mdi6.circle", color=item_color(self.slot, worn) if worn else self._p.muted))
        self.color_reset.setEnabled(bool(worn and (worn["hue"] or "color" in worn)))
        self._show_look_name()

    def _pick_item(self, slot: str, item: str) -> None:
        if item:
            self.look[slot] = {"item": item, "hue": 0}
        else:
            self.look.pop(slot, None)
        self._look_changed()

    def _pick_color(self) -> None:
        worn = self.look.get(self.slot)
        if worn is None:
            return
        name = SLOTS[self.slot][1][worn["item"]]
        color = QColorDialog.getColor(QColor(item_color(self.slot, worn)), self, f"Cor do item: {name}")
        if color.isValid():
            self._paint(color.name())

    def _paint(self, color: str | None) -> None:
        """Troca a cor do item da parte aberta; None = a cor original."""
        if self.slot in self.look:
            self.look[self.slot] = {"item": self.look[self.slot]["item"], "hue": 0} | ({"color": color} if color else {})
            self._look_changed()

    def wear(self, look: dict) -> None:
        self.look = clean_look(copy.deepcopy(look))
        self._look_changed()

    def _look_changed(self) -> None:
        self.store.config.mascot_look = copy.deepcopy(self.look)
        self._show_look()
        self.changed.emit()

    # -------------------------------------------------------------- visuais salvos
    def _all_looks(self) -> dict[str, dict]:
        own = {OWN + name: clean_look(look) for name, look in self.store.config.mascot_looks.items()}
        return {**{name: clean_look(look) for name, look in READY.items()}, **own}

    def _fill_looks(self) -> None:
        self.looks.clear()
        self.looks.addItem("Personalizado", None)
        for key in self._all_looks():
            self.looks.addItem(key.removeprefix(OWN) + (" (seu)" if key.startswith(OWN) else ""), key)
        self._show_look_name()

    def _show_look_name(self) -> None:
        """Mostra o nome do visual que ele está usando; um que você salvou vem antes de um pronto igual."""
        same = [key for key, look in self._all_looks().items() if look == self.look]
        key = next((k for k in same if k.startswith(OWN)), same[0] if same else None)
        self.looks.setCurrentIndex(max(0, self.looks.findData(key)) if key else 0)
        self.delete.setVisible(bool(key and key.startswith(OWN)))

    def _pick_look(self, _index: int) -> None:
        look = self._all_looks().get(self.looks.currentData())
        if look is not None:
            self.wear(look)

    def _save_look(self) -> None:
        name, ok = QInputDialog.getText(self, "Salvar visual", "Nome do visual:")
        name = " ".join(name.split())[:30]
        if ok and name:
            self.store.config.mascot_looks[name] = copy.deepcopy(self.look)
            self.changed.emit()
            self._fill_looks()

    def _delete_look(self) -> None:
        key = self.looks.currentData()
        if key and key.startswith(OWN):
            self.store.config.mascot_looks.pop(key.removeprefix(OWN), None)
            self.changed.emit()
            self._fill_looks()

    # -------------------------------------------------------------- reações
    def _face_changed(self, event: str) -> None:
        face = self.face_boxes[event].currentData()
        self.store.config.mascot_reactions[event] = {"face": face}
        self.changed.emit()
        if face:
            self.test_requested.emit(event, False)

    def _options_changed(self, *_args) -> None:
        config = self.store.config
        config.mascot_big_gift, config.mascot_sleep = self.big.value(), self.sleep.value()
        config.mascot_bubble = self.bubble.isChecked()
        config.mascot_powers_off = [kind for kind, check in self.power_checks.items() if not check.isChecked()]
        config.mascot_habits_off = [habit for habit, check in self.habit_checks.items() if not check.isChecked()]
        config.mascot_habit_minutes = self.every.value()
        self.changed.emit()

    def set_palette(self, palette: Palette) -> None:
        self._p = p = palette
        self.dice.setIcon(qta.icon("mdi6.dice-multiple-outline", color=p.accent))
        self.save.setIcon(qta.icon("mdi6.content-save-outline", color=p.accent))
        self.delete.setIcon(qta.icon("mdi6.delete-outline", color=p.error))
        if self.slot not in self.look:
            self.color.setIcon(qta.icon("mdi6.circle", color=p.muted))
        for button in self.play_buttons:
            button.setIcon(qta.icon("mdi6.play", color=p.accent))
        style = (f"QToolButton {{ background: {p.field}; border: 1px solid {p.border_strong}; border-radius: 10px; }}"
                 f"QToolButton:hover {{ border-color: {p.accent}; }}"
                 f"QToolButton:checked {{ border: 2px solid {p.accent}; background: {p.selection}; }}")
        for buttons in self.item_buttons.values():
            for item, button in buttons.items():
                button.setStyleSheet(style)
                if not item:
                    button.setIcon(qta.icon("mdi6.cancel", color=p.muted))
