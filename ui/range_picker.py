"""Janelinha de calendário para escolher um intervalo de datas: um clique no início, outro no fim."""
from __future__ import annotations

from datetime import date, timedelta

import qtawesome as qta
from PySide6.QtCore import QDate, QLocale, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QTextCharFormat
from PySide6.QtWidgets import (QCalendarWidget, QDateEdit, QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from ui.theme import Palette

QUICK = {7: "Últimos 7 dias", 15: "Últimos 15 dias", 30: "Últimos 30 dias", 60: "Últimos 60 dias",
         90: "Últimos 90 dias"}


class RangeCalendar(QCalendarWidget):
    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self._p = palette
        self.first = self.last = date.today()
        self.marked: set[date] = set()           # dias que têm live
        self.setLocale(QLocale(QLocale.Portuguese, QLocale.Brazil))
        self.setFirstDayOfWeek(Qt.Monday)
        self.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
        self.setMinimumSize(310, 260)

    def set_range(self, first: date, last: date) -> None:
        self.first, self.last = first, last
        self.updateCells()

    def paintCell(self, painter: QPainter, rect: QRect, day: QDate) -> None:
        p, value = self._p, day.toPython()
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(rect, QColor(p.card))
        inside = self.first <= value <= self.last
        edge = value in (self.first, self.last)
        strip = rect.adjusted(0, 3, 0, -3)
        if inside and self.first != self.last:
            band = QRect(strip)                  # a faixa liga o começo ao fim
            if value == self.first:
                band.setLeft(rect.center().x())
            if value == self.last:
                band.setRight(rect.center().x())
            painter.fillRect(band, QColor(p.selection))
        if edge:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(p.accent))
            painter.drawRoundedRect(strip.adjusted(3, 0, -3, 0), 7, 7)
        other = day.month() != self.monthShown() or value > self.maximumDate().toPython()
        color = p.on_accent if edge else p.border_strong if other and not inside else p.text
        painter.setPen(QColor(color))
        painter.drawText(rect, Qt.AlignCenter, str(day.day()))
        if value in self.marked:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(p.on_accent if edge else p.accent))
            painter.drawEllipse(rect.center().x() - 1, rect.bottom() - 8, 4, 4)
        painter.restore()


class RangePicker(QFrame):
    chosen = Signal(object, object)              # primeiro dia, último dia

    def __init__(self, palette: Palette, parent: QWidget | None = None):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("rangePicker")
        self._waiting_end = False
        self.calendar = RangeCalendar(palette)
        today = QDate.currentDate()
        self.calendar.setMaximumDate(today)
        self.calendar.clicked.connect(lambda day: self.pick(day.toPython()))

        quick = QVBoxLayout()
        quick.setSpacing(6)
        self.quick_buttons: dict[int, QPushButton] = {}
        for days, name in QUICK.items():
            button = QPushButton(name)
            button.clicked.connect(lambda _=False, n=days: self._finish(date.today() - timedelta(days=n - 1),
                                                                        date.today()))
            quick.addWidget(button)
            self.quick_buttons[days] = button
        quick.addStretch(1)

        self.first_edit, self.last_edit = QDateEdit(), QDateEdit()
        for edit, name in ((self.first_edit, "De"), (self.last_edit, "Até")):
            edit.setDisplayFormat("dd/MM/yyyy")
            edit.setMaximumDate(today)
            edit.setButtonSymbols(QDateEdit.NoButtons)
            edit.setAccessibleName(name)
            edit.setFixedWidth(108)
            edit.dateChanged.connect(self._typed)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.apply = QPushButton("Ver período")
        self.apply.setObjectName("primary")
        self.apply.clicked.connect(self._apply)
        fields = QHBoxLayout()
        fields.setSpacing(8)
        fields.addWidget(QLabel("De"))
        fields.addWidget(self.first_edit)
        fields.addWidget(QLabel("até"))
        fields.addWidget(self.last_edit)
        fields.addStretch(1)
        fields.addWidget(self.apply)
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(self.hint)
        right.addWidget(self.calendar, 1)
        right.addLayout(fields)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(16)
        layout.addLayout(quick)
        layout.addLayout(right, 1)
        self.set_palette(palette)

    def set_palette(self, p: Palette) -> None:
        self.calendar._p = p
        self.setStyleSheet(
            f"QFrame#rangePicker {{ background: {p.card}; border: 1px solid {p.border_strong}; }}"
            f"QDateEdit {{ background: {p.field}; color: {p.text}; border: 1px solid {p.border_strong}; "
            f"border-radius: 8px; padding: 6px 9px; selection-background-color: {p.selection}; }}"
            f"QDateEdit:focus {{ border-color: {p.accent}; }}"
            f"QCalendarWidget QWidget {{ background: {p.card}; color: {p.text}; alternate-background-color: {p.card}; }}"
            f"QCalendarWidget QAbstractItemView {{ border: none; outline: 0; }}"
            f"QCalendarWidget QToolButton {{ background: {p.card}; color: {p.text}; border: none; padding: 5px 9px; "
            f"border-radius: 6px; font-weight: 600; }}"
            f"QCalendarWidget QToolButton:hover {{ background: {p.hover}; }}"
            "QCalendarWidget QToolButton::menu-indicator { image: none; }"
            f"QCalendarWidget QSpinBox {{ background: {p.field}; color: {p.text}; }}")
        header = QTextCharFormat()
        header.setForeground(QColor(p.muted))
        header.setBackground(QColor(p.card))
        self.calendar.setHeaderTextFormat(header)
        for day in (Qt.Monday, Qt.Tuesday, Qt.Wednesday, Qt.Thursday, Qt.Friday, Qt.Saturday, Qt.Sunday):
            self.calendar.setWeekdayTextFormat(day, header)
        for name, icon in (("qt_calendar_prevmonth", "mdi6.chevron-left"), ("qt_calendar_nextmonth", "mdi6.chevron-right")):
            button = self.calendar.findChild(QToolButton, name)
            if button is not None:
                button.setIcon(qta.icon(icon, color=p.text))

    # ---------------------------------------------------------------- escolha
    def open_at(self, anchor: QWidget, first: date, last: date, marked: set[date]) -> None:
        today = date.today()
        for widget in (self.calendar, self.first_edit, self.last_edit):      # o programa pode virar a noite aberto
            widget.setMaximumDate(QDate(today))
        self.calendar.marked = marked
        self._waiting_end = False
        last = min(last, today)
        self._show(min(first, last), last)
        self.calendar.setCurrentPage(last.year, last.month)
        self.adjustSize()
        spot = anchor.mapToGlobal(anchor.rect().bottomLeft())
        screen = (anchor.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(max(screen.left(), min(spot.x(), screen.right() - self.width())),
                  max(screen.top(), min(spot.y() + 4, screen.bottom() - self.height())))
        self.show()

    def _show(self, first: date, last: date) -> None:
        self.calendar.set_range(first, last)
        for edit, value in ((self.first_edit, first), (self.last_edit, last)):
            edit.blockSignals(True)
            edit.setDate(QDate(value))
            edit.blockSignals(False)
        self.hint.setText("Agora clique no último dia" if self._waiting_end else
                          "Clique no primeiro dia e depois no último")

    def pick(self, day: date) -> None:
        """Primeiro clique começa um intervalo novo; o segundo termina (em qualquer ordem)."""
        if self._waiting_end:
            first = self.calendar.first
            self._waiting_end = False
            self._show(min(first, day), max(first, day))
        else:
            self._waiting_end = True
            self._show(day, day)

    def _typed(self, _day) -> None:
        first, last = self.first_edit.date().toPython(), self.last_edit.date().toPython()
        self._waiting_end = False
        self.calendar.set_range(min(first, last), max(first, last))

    def _apply(self) -> None:
        self._finish(self.calendar.first, self.calendar.last)

    def _finish(self, first: date, last: date) -> None:
        self.hide()
        self.chosen.emit(first, last)
