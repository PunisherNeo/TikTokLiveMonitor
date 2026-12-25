"""Janela com o resumo da live: números, tops e batalhas; copia o texto ou salva como imagem."""
from __future__ import annotations

from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, QStandardPaths, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from models.events import format_int
from services.summary import LiveSummary, Ranked, battle_text, period_text, plural, summary_text
from ui.theme import Palette
from ui.widgets import one_line

BRONZE = "#C2763D"


class SummaryDialog(QDialog):
    def __init__(self, summary: LiveSummary, palette: Palette, on_log=None, parent=None, on_history=None,
                 on_export=None):
        super().__init__(parent)
        self.summary = summary
        self._p = palette
        self._log = on_log or (lambda level, text: None)
        self.setWindowTitle(f"Resumo da live de @{summary.username}")
        self.card = self._build_card()
        self.copy = QPushButton("Copiar texto")
        self.copy.setIcon(qta.icon("mdi6.content-copy", color=palette.accent))
        self.copy.setToolTip("Copia o resumo em texto, pronto para colar no TikTok, WhatsApp…")
        self.save = QPushButton("Salvar imagem")
        self.save.setIcon(qta.icon("mdi6.image-outline", color=palette.accent))
        self.close_button = QPushButton("Fechar")
        self.close_button.setObjectName("primary")
        buttons = QHBoxLayout()
        self.history = None
        if on_history is not None:
            self.history = QPushButton("Resumos anteriores")
            self.history.setIcon(qta.icon("mdi6.history", color=palette.accent))
            self.history.clicked.connect(on_history)
            buttons.addWidget(self.history)
        buttons.addStretch(1)
        buttons.addWidget(self.copy)
        buttons.addWidget(self.save)
        self.export = None
        if on_export is not None and not summary.live_now:
            self.export = QPushButton("Exportar")
            self.export.setIcon(qta.icon("mdi6.tray-arrow-up", color=palette.accent))
            self.export.setToolTip("Salva esta live num arquivo, com todo o histórico, para importar em outro computador.")
            self.export.clicked.connect(lambda: on_export(self, [self.summary]))
            buttons.addWidget(self.export)
        buttons.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self.card)
        layout.addLayout(buttons)
        self.copy.clicked.connect(self.copy_text)
        self.save.clicked.connect(self._choose_image)
        self.close_button.clicked.connect(self.accept)
        self.setMinimumWidth(640 if self.export is None else 780)

    # ------------------------------------------------------------- montagem
    def _build_card(self) -> QFrame:
        s, p = self.summary.stats, self._p
        card = QFrame()
        card.setObjectName("card")
        title = QLabel(f"Resumo da live de @{one_line(self.summary.username)}"
                       + (" · parcial" if self.summary.live_now else ""))
        title.setObjectName("panelTitle")
        period = QLabel(period_text(self.summary))
        period.setObjectName("muted")

        numbers = QGridLayout()
        numbers.setHorizontalSpacing(18)
        numbers.setVerticalSpacing(10)
        items = [("mdi6.diamond-stone", format_int(s.diamonds), "diamantes"),
                 ("mdi6.gift-outline", format_int(s.gift_events), f"envios ({format_int(s.gift_units)} unid.)"),
                 ("mdi6.message-text-outline", format_int(s.messages), "comentários"),
                 ("mdi6.heart-outline", format_int(s.likes), "curtidas"),
                 ("mdi6.account-plus-outline", format_int(s.follows), "novos seguidores"),
                 ("mdi6.share-variant-outline", format_int(s.shares), "compartilhamentos"),
                 ("mdi6.login-variant", format_int(s.joins), "entradas"),
                 ("mdi6.eye-outline", format_int(s.peak_viewers), "pico de espectadores")]
        for index, (icon, value, label) in enumerate(items):
            numbers.addWidget(self._number(icon, value, label), index // 4, index % 4)

        extra = [f"Batalhas: {battle_text(self.summary)}"]
        if self.summary.most_sent:
            name, units = self.summary.most_sent
            extra.append(f"Presente mais enviado: {one_line(name)} × {format_int(units)}")
        extra_label = QLabel(" · ".join(extra))
        extra_label.setWordWrap(True)

        tops = QHBoxLayout()
        tops.setSpacing(12)
        for title_text, icon, people, one, many in (
                ("Top presenteadores", "mdi6.crown", self.summary.top_gifts, "moeda", "moedas"),
                ("Top comentários", "mdi6.message-text-outline", self.summary.top_comments, "comentário",
                 "comentários"),
                ("Top curtidas", "mdi6.heart-outline", self.summary.top_likes, "curtida", "curtidas")):
            tops.addWidget(self._top(title_text, icon, people, one, many), 1)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(period)
        layout.addLayout(numbers)
        layout.addWidget(extra_label)
        layout.addLayout(tops)
        return card

    def _number(self, icon: str, value: str, label: str) -> QWidget:
        box = QWidget()
        image = QLabel()
        image.setPixmap(qta.icon(icon, color=self._p.accent).pixmap(QSize(24, 24)))
        number = QLabel(value)
        number.setObjectName("statValue")
        caption = QLabel(label)
        caption.setObjectName("muted")
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(number)
        text.addWidget(caption)
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(image)
        row.addLayout(text, 1)
        return box

    def _top(self, title: str, icon: str, people: list[Ranked], one: str, many: str) -> QFrame:
        box = QFrame()
        box.setObjectName("card")
        head = QLabel(title)
        head.setObjectName("statLabel")
        image = QLabel()
        image.setPixmap(qta.icon(icon, color=self._p.accent).pixmap(QSize(18, 18)))
        top = QHBoxLayout()
        top.addWidget(image)
        top.addWidget(head, 1)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(6)
        layout.addLayout(top)
        if not people:
            empty = QLabel("Ninguém nesta live")
            empty.setObjectName("muted")
            layout.addWidget(empty)
        for rank, person in enumerate(people, 1):
            medal = QLabel()
            color = (self._p.diamond, self._p.muted, BRONZE)[rank - 1]      # ouro, prata, bronze
            medal.setPixmap(qta.icon("mdi6.medal", color=color).pixmap(QSize(18, 18)))
            name = QLabel(one_line(person.nickname or f"@{person.username}"))
            name.setToolTip(person.label())
            amount = QLabel(plural(person.amount, one, many))
            amount.setObjectName("muted")
            amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(medal)
            row.addWidget(name, 1)
            row.addWidget(amount)
            layout.addLayout(row)
        layout.addStretch(1)
        return box

    # ---------------------------------------------------------------- ações
    def text(self) -> str:
        return summary_text(self.summary)

    def copy_text(self) -> None:
        QGuiApplication.clipboard().setText(self.text())
        self._log("info", "Resumo da live copiado.")

    def default_image_name(self) -> str:
        return f"resumo-{self.summary.username}-{self.summary.started:%Y-%m-%d-%H%M}.png"

    def _choose_image(self) -> None:
        folder = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation) or str(Path.home())
        path, _ = QFileDialog.getSaveFileName(self, "Salvar resumo como imagem",
                                              str(Path(folder) / self.default_image_name()), "Imagem PNG (*.png)")
        if path:
            self.save_image(Path(path))

    def save_image(self, path: Path) -> bool:
        if path.suffix.lower() != ".png":
            path = path.with_suffix(".png")
        pixmap = self.card.grab()
        ok = pixmap.save(str(path), "PNG")
        if ok:
            self._log("success", f"Resumo salvo em {path}.")
        else:
            self._log("error", f"Não foi possível salvar a imagem em {path}.")
        return ok
