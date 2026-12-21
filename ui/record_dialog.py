"""Pergunta, ao conectar, o que gravar daquela live."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout


@dataclass
class RecordChoice:
    chat: bool = True
    gifts: bool = True
    battles: bool = True
    goals: bool = True          # somar os presentes nas metas de moedas
    sounds: bool = True         # tocar os sons das interações
    ask: bool = True            # perguntar de novo na próxima vez que conectar a esta live
    activity: bool = True       # gravar seguidores, compartilhamentos e entradas

    def summary(self) -> str:
        saved = [name for name, on in (("chat", self.chat), ("presentes", self.gifts),
                                       ("batalhas", self.battles), ("atividade", self.activity)) if on]
        if not saved:
            return "nada é gravado em arquivo"
        text = ", ".join(saved[:-1]) + (" e " if len(saved) > 1 else "") + saved[-1]
        return f"gravando {text}"

    @classmethod
    def from_dict(cls, data: object) -> "RecordChoice":
        choice = cls()
        if isinstance(data, dict):
            for key in ("chat", "gifts", "battles", "goals", "sounds", "ask", "activity"):
                if isinstance(data.get(key), bool):
                    setattr(choice, key, data[key])
        return choice


class RecordDialog(QDialog):
    def __init__(self, username: str, choice: RecordChoice, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Conectar a @{username}")
        title = QLabel(f"O que guardar da live de @{username}?")
        title.setObjectName("panelTitle")
        hint = QLabel("Desmarque tudo para só acompanhar a live, sem gravar nada no computador.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.chat = QCheckBox("Gravar o histórico do chat")
        self.gifts = QCheckBox("Gravar o histórico de presentes")
        self.battles = QCheckBox("Gravar as batalhas (com o chat e os presentes do adversário)")
        self.activity = QCheckBox("Gravar seguidores, compartilhamentos e entradas")
        self.goals = QCheckBox("Somar os presentes nas metas de moedas")
        self.sounds = QCheckBox("Tocar os sons das interações")
        self.remember = QCheckBox(f"Não perguntar de novo para @{username}")
        self.remember.setToolTip("Para voltar a ver esta pergunta: Configurações > Perguntar o que gravar ao conectar")
        for box, value in ((self.chat, choice.chat), (self.gifts, choice.gifts),
                           (self.battles, choice.battles), (self.activity, choice.activity),
                           (self.goals, choice.goals), (self.sounds, choice.sounds)):
            box.setChecked(value)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Conectar")
        buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addSpacing(4)
        for box in (self.chat, self.gifts, self.battles, self.activity, self.goals, self.sounds):
            layout.addWidget(box)
        layout.addSpacing(8)
        layout.addWidget(self.remember)
        layout.addSpacing(6)
        layout.addWidget(buttons)
        self.setMinimumWidth(460)

    def choice(self) -> RecordChoice:
        return RecordChoice(self.chat.isChecked(), self.gifts.isChecked(), self.battles.isChecked(),
                            self.goals.isChecked(), self.sounds.isChecked(), ask=not self.remember.isChecked(),
                            activity=self.activity.isChecked())
