"""Gráfico de barras simples, desenhado com o próprio Qt (o módulo de gráficos dele pesaria no .exe)."""
from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from models.events import format_int
from services.reports import Bar
from ui.theme import Palette


def nice_ceiling(value: float) -> tuple[float, float]:
    """(topo do eixo, intervalo entre as linhas), em números redondos: 1, 2 ou 5 × 10ⁿ."""
    if value <= 0:
        return 1, 1
    raw = value / 3
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= raw)
    return math.ceil(value / step - 1e-9) * step, step


def short(value: float) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " mi"
    if value >= 10_000:
        return f"{value / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " mil"
    return format_int(round(value)) if value == round(value) else f"{value:.1f}".replace(".", ",")


class BarChart(QWidget):
    def __init__(self, palette: Palette, name: str, parent=None):
        super().__init__(parent)
        self._p = palette
        self.bars: list[Bar] = []
        self._text: Callable[[float], str] = short
        self._tip: Callable[[Bar], str] = lambda bar: bar.title
        self._whole, self._unit = True, ""
        self.hovered = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName(name)

    def set_bars(self, bars: list[Bar], text: Callable[[float], str], tip: Callable[[Bar], str],
                 whole: bool = True, unit: str = "") -> None:
        self.bars, self._text, self._tip, self._whole, self._unit = bars, text, tip, whole, unit
        self.hovered = -1
        self.update()

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.update()

    def _axis(self) -> tuple[float, float]:
        highest = max((max(b.value, b.before or 0) for b in self.bars), default=0)
        top, step = nice_ceiling(highest)
        return (max(top, 1), max(1, step)) if self._whole else (top, step)

    def _plot(self) -> QRectF:
        metrics = QFontMetricsF(self.font())
        top, step = self._axis()
        left = max(metrics.horizontalAdvance(short(step * n) + self._unit) for n in range(int(round(top / step)) + 1)) + 10
        return QRectF(left, metrics.height() + 6, max(1.0, self.width() - left - 4),
                      max(1.0, self.height() - 2 * metrics.height() - 16))

    def bar_at(self, x: float) -> int:
        plot = self._plot()
        if not self.bars or not plot.left() <= x <= plot.right():
            return -1
        return min(len(self.bars) - 1, int((x - plot.left()) / plot.width() * len(self.bars)))

    def mouseMoveEvent(self, event) -> None:
        index = self.bar_at(event.position().x())
        if index != self.hovered:
            self.hovered = index
            self.update()
        if index >= 0:
            QToolTip.showText(event.globalPosition().toPoint(), self._tip(self.bars[index]), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event) -> None:
        self.hovered = -1
        self.update()
        super().leaveEvent(event)

    @staticmethod
    def _bar(x: float, width: float, base: float, height: float) -> QPainterPath:
        """Cantos arredondados só na ponta; a base fica reta, apoiada no eixo."""
        radius = min(4.0, width / 2, height)
        path = QPainterPath(QPointF(x, base))
        path.lineTo(x, base - height + radius)
        path.quadTo(x, base - height, x + radius, base - height)
        path.lineTo(x + width - radius, base - height)
        path.quadTo(x + width, base - height, x + width, base - height + radius)
        path.lineTo(x + width, base)
        path.closeSubpath()
        return path

    def paintEvent(self, _event) -> None:
        p, plot = self._p, self._plot()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        metrics = QFontMetricsF(self.font())
        if not any(b.value or b.before for b in self.bars):
            painter.setPen(QColor(p.muted))
            painter.drawText(self.rect(), Qt.AlignCenter, "Nada neste período.")
            return
        top, step = self._axis()
        for line in range(int(round(top / step)) + 1):
            y = plot.bottom() - plot.height() * line * step / top
            painter.setPen(QPen(QColor(p.border if line else p.border_strong), 1))
            painter.drawLine(QPointF(plot.left(), round(y) + .5), QPointF(plot.right(), round(y) + .5))
            painter.setPen(QColor(p.muted))
            painter.drawText(QRectF(0, y - metrics.height() / 2, plot.left() - 8, metrics.height()),
                             Qt.AlignRight | Qt.AlignVCenter, short(line * step) + (self._unit if line else ""))
        slot = plot.width() / len(self.bars)
        paired = any(b.before is not None for b in self.bars)
        width = min(24.0, max(2.0, (slot * .72 - (2 if paired else 0)) / (2 if paired else 1)))
        labels = max(metrics.horizontalAdvance(b.label) for b in self.bars) + 10
        every = max(1, math.ceil(labels / slot))
        best = max(range(len(self.bars)), key=lambda i: self.bars[i].value)
        for index, bar in enumerate(self.bars):
            center = plot.left() + slot * (index + .5)
            if index == self.hovered:
                painter.fillRect(QRectF(center - slot / 2, plot.top(), slot, plot.height()), QColor(p.hover))
            painter.setPen(Qt.NoPen)
            x = center - (width + 1 if paired else width / 2)
            if paired:
                if bar.before:
                    painter.setBrush(QColor(p.border_strong))
                    painter.drawPath(self._bar(x, width, plot.bottom(), max(1.5, plot.height() * bar.before / top)))
                x += width + 2
            if bar.value:
                painter.setBrush(QColor(p.accent))
                painter.drawPath(self._bar(x, width, plot.bottom(), max(1.5, plot.height() * bar.value / top)))
            if index == best:
                best_x = x + width / 2
            if index % every == 0:
                painter.setPen(QColor(p.muted))
                painter.drawText(QRectF(center - 60, plot.bottom() + 5, 120, metrics.height()), Qt.AlignHCenter,
                                 bar.label)
        if self.bars[best].value:                # só o maior leva número (os outros, na dica do mouse)
            text = self._text(self.bars[best].value)
            span = metrics.horizontalAdvance(text)
            left = min(max(best_x - span / 2, plot.left()), self.width() - span - 3)
            y = plot.bottom() - plot.height() * self.bars[best].value / top - 5
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(p.card))     # por cima da barra vizinha e da linha de fundo
            painter.drawRoundedRect(QRectF(left - 3, y - metrics.ascent(), span + 6, metrics.height()), 3, 3)
            painter.setPen(QColor(p.text))
            painter.drawText(QPointF(left, y), text)
        painter.end()
