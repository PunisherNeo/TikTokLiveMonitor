"""Faixa que avisa sobre uma versão nova e acompanha o download."""
from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton

from ui.theme import Palette


class UpdateBanner(QFrame):
    update_requested = Signal()
    notes_requested = Signal()
    dismissed = Signal()
    site_requested = Signal()

    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.icon = QLabel()
        self.text = QLabel()
        self.text.setObjectName("statusText")
        self.detail = QLabel()
        self.detail.setObjectName("muted")
        self.detail.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(180)
        self.bar.setFixedHeight(8)
        self.bar.hide()
        self.notes = QPushButton("Novidades")
        self.update_button = QPushButton("Atualizar agora")
        self.update_button.setObjectName("primary")
        self.site = QPushButton("Baixar pelo site")
        self.site.setToolTip("Abre a página da versão. Baixe o arquivo, feche o programa e coloque o novo no lugar do antigo.")
        self.site.hide()
        self.later = QPushButton("Depois")
        self.later.setObjectName("flat")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 12, 8)
        row.setSpacing(10)
        row.addWidget(self.icon)
        row.addWidget(self.text)
        row.addWidget(self.detail, 1)
        row.addWidget(self.bar)
        row.addWidget(self.notes)
        row.addWidget(self.site)
        row.addWidget(self.update_button)
        row.addWidget(self.later)
        self.notes.clicked.connect(self.notes_requested)
        self.update_button.clicked.connect(self.update_requested)
        self.site.clicked.connect(self.site_requested)
        self.later.clicked.connect(self.dismissed)
        self._offering = False
        self.set_palette(palette)
        self.hide()

    def offer(self, version: str, detail: str) -> None:
        self._offering = True
        self.text.setText(f"Versão {version.lstrip('vV')} disponível")
        self.detail.setText(detail)
        self.bar.hide()
        for button in (self.notes, self.update_button, self.later):
            button.setEnabled(True)
        self.show()

    def change_offer(self, detail: str) -> None:
        """Conectou ou desconectou com a faixa aberta: muda a explicação, se ela ainda está oferecendo a versão."""
        if self._offering:
            self.detail.setText(detail)

    def downloading(self, percent: int) -> None:
        self._offering = False
        self.detail.setText(f"Baixando… {percent}%" if percent else "Baixando…")
        self.bar.setValue(percent)
        self.bar.show()
        for button in (self.update_button, self.later):
            button.setEnabled(False)

    def failed(self, message: str) -> None:
        self.detail.setText(f"Não deu certo: {message}.")
        self.detail.setToolTip(self.detail.text())
        self.site.show()
        self.bar.hide()
        for button in (self.update_button, self.later):
            button.setEnabled(True)
        self.update_button.setText("Tentar de novo")

    def set_palette(self, palette: Palette) -> None:
        self.icon.setPixmap(qta.icon("mdi6.download-circle-outline", color=palette.accent).pixmap(QSize(22, 22)))
        self.setStyleSheet(f"QProgressBar {{ background: {palette.field}; border: none; border-radius: 4px; }}"
                           f"QProgressBar::chunk {{ background: {palette.accent}; border-radius: 4px; }}")
