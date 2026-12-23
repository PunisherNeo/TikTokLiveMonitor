"""Aba Relatórios: crescimento e números das lives anteriores, por semana, mês, trimestre, ano ou tudo."""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, QStandardPaths, Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from models.events import format_int, person_label
from services.app_log import logger
from services.reports import (METRICS, PERIODS, PREVIOUS, Bar, GiftHistory, Report, Span, build_report, change_text,
                              custom_span, hours, hours_text, period, save_csv, shift, span_text)
from services.summary import LiveSummary, load_summaries, plural
from ui.charts import BarChart
from ui.range_picker import RangePicker
from ui.theme import Palette
from ui.widgets import one_line

LIVE_COLUMNS = ("Início", "Live", "Duração", "Diamantes", "Seguidores", "Comentários", "Curtidas", "Pico")
TOP_GIVERS = 10
TABLE_HEIGHT = 250


class GiftHistoryWorker(QThread):
    done = Signal()

    def __init__(self, history: GiftHistory, parent=None):
        super().__init__(parent)
        self._history = history

    def run(self) -> None:
        try:
            self._history.refresh()
        except Exception:
            logger.exception("Falha ao ler o histórico de presentes")
        self.done.emit()


class MetricCard(QFrame):
    """Número do período e quanto mudou."""

    def __init__(self, key: str, palette: Palette, parent=None):
        super().__init__(parent)
        self.setObjectName("metric")
        self.measure = METRICS[key]
        self._p, self._direction = palette, 0
        self.icon = QLabel()
        self.value = QLabel("0")
        self.value.setObjectName("statValue")
        self.value.setAccessibleName(self.measure.label)
        caption = QLabel(self.measure.label)
        caption.setObjectName("statLabel")
        self.arrow = QLabel()
        self.change = QLabel()
        head = QHBoxLayout()
        head.setSpacing(7)
        head.addWidget(self.icon)
        head.addWidget(caption, 1)
        foot = QHBoxLayout()
        foot.setSpacing(3)
        foot.addWidget(self.arrow)
        foot.addWidget(self.change, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.setSpacing(1)
        layout.addLayout(head)
        layout.addWidget(self.value)
        layout.addLayout(foot)

    def show_values(self, now: float, before: float | None) -> None:
        text, self._direction = change_text(now, before)
        self.value.setText(self.measure.text(now))
        self.change.setText({1: f"subiu {text}", -1: f"caiu {text}"}.get(self._direction, text) or " ")
        tip = [self.measure.help] if self.measure.help else []
        if before is not None:
            tip.append(f"Antes: {self.measure.text(before)}")
        self.setToolTip("\n".join(tip))
        self.set_palette(self._p)

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.setStyleSheet(f"QFrame#metric {{ background: {palette.field}; border: 1px solid {palette.border}; "
                           "border-radius: 10px; }")
        self.icon.setPixmap(qta.icon(self.measure.icon, color=palette.accent).pixmap(QSize(16, 16)))
        color = {1: palette.ok, -1: palette.error, 0: palette.muted}[self._direction]
        self.change.setStyleSheet(f"color: {color};")
        self.arrow.setVisible(self._direction != 0)
        if self._direction:
            self.arrow.setPixmap(qta.icon("mdi6.arrow-up" if self._direction > 0 else "mdi6.arrow-down",
                                          color=color).pixmap(QSize(14, 14)))


def _table(columns, name: str) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setAccessibleName(name)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(32)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return table


class ReportsPage(QFrame):
    back_requested = Signal()
    summary_requested = Signal(object)       # LiveSummary
    history_requested = Signal()

    def __init__(self, root: Path, palette: Palette, on_log, current: Callable[[], LiveSummary | None],
                 last_username: Callable[[], str], parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._root, self._p, self._log = root, palette, on_log
        self._current, self._last_username = current, last_username
        self._summaries: list[LiveSummary] = []
        self._gifts = GiftHistory(root)
        self._gifts_ready = False
        self._worker: GiftHistoryWorker | None = None
        self.kind = "month"
        self.day = date.today()
        self.report: Report | None = None

        title = QLabel("Relatórios")
        title.setObjectName("panelTitle")
        self.live = QComboBox()
        self.live.setAccessibleName("Live do relatório")
        self.live.setMinimumWidth(190)
        self.export = QPushButton("Planilha")
        self.export.setToolTip("Salva as lives deste período numa planilha (CSV, abre no Excel)")
        self.image = QPushButton("Imagem")
        self.image.setToolTip("Salva este relatório como imagem")
        self.history = QPushButton("Resumos")
        self.history.setToolTip("Lista de resumos: abrir, juntar, apagar ou recuperar")
        self.back = QPushButton("Voltar ao monitor")
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(title)
        top.addSpacing(6)
        top.addWidget(self.live)
        top.addStretch(1)
        for button in (self.export, self.image, self.history, self.back):
            top.addWidget(button)

        self.kind_buttons: dict[str, QPushButton] = {}
        group = self._kind_group = QButtonGroup(self)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        for key, name in PERIODS.items():
            button = QPushButton(name)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setChecked(key == self.kind)
            button.setFocusPolicy(Qt.TabFocus)
            button.clicked.connect(lambda _=False, k=key: self.set_kind(k))
            group.addButton(button)
            bar.addWidget(button)
            self.kind_buttons[key] = button
        self.calendar = QToolButton()
        self.calendar.setToolTip("Escolher as datas de início e fim")
        self.calendar.setAccessibleName("Escolher período no calendário")
        self.calendar.clicked.connect(self._open_picker)
        self.picker = RangePicker(palette, self)
        self.picker.chosen.connect(self.set_range)
        self.chosen: Span | None = None
        bar.addWidget(self.calendar)
        bar.addSpacing(12)
        self.earlier, self.later = QToolButton(), QToolButton()
        self.earlier.setToolTip("Período anterior")
        self.later.setToolTip("Período seguinte")
        for button, step in ((self.earlier, -1), (self.later, 1)):
            button.setAccessibleName(button.toolTip())
            button.clicked.connect(lambda _=False, s=step: self.move_period(s))
        self.span = QLabel()
        self.span.setObjectName("panelTitle")
        self.span.setAlignment(Qt.AlignCenter)
        bar.addWidget(self.earlier)
        bar.addWidget(self.span)
        bar.addWidget(self.later)
        self.compare = QLabel()
        self.compare.setObjectName("muted")
        bar.addSpacing(8)
        bar.addWidget(self.compare, 1)

        # ---- o que rola (e o que vai para a imagem)
        self.body = QWidget()
        self.body.setObjectName("report")
        self.cards = {key: MetricCard(key, palette) for key in METRICS}
        cards = QGridLayout()
        cards.setSpacing(10)
        for index, card in enumerate(self.cards.values()):
            cards.addWidget(card, index // 4, index % 4)
            cards.setColumnStretch(index % 4, 1)
        self.insights = QLabel()
        self.insights.setWordWrap(True)
        self.insights.setTextFormat(Qt.PlainText)

        self.measure = QComboBox()
        self.measure.setAccessibleName("O que mostrar nos gráficos")
        for key, metric in METRICS.items():
            self.measure.addItem(metric.label, key)
        chart_label = QLabel("Evolução de")
        chart_label.setObjectName("panelTitle")
        self.legend = QLabel()
        self.legend.setTextFormat(Qt.RichText)
        self.chart = BarChart(palette, "Evolução no período")
        self.week_title = QLabel("Média por live em cada dia")
        self.week_title.setObjectName("panelTitle")
        self.week_chart = BarChart(palette, "Média por live em cada dia da semana")
        left_head = QHBoxLayout()
        left_head.setSpacing(8)
        left_head.addWidget(chart_label)
        left_head.addWidget(self.measure)
        left_head.addStretch(1)
        left_head.addWidget(self.legend)
        charts = QGridLayout()                       # em grade: os dois gráficos ficam alinhados
        charts.setHorizontalSpacing(20)
        charts.addLayout(left_head, 0, 0)
        charts.addWidget(self.week_title, 0, 1)
        charts.addWidget(self.chart, 1, 0)
        charts.addWidget(self.week_chart, 1, 1)
        charts.setRowStretch(1, 1)
        charts.setColumnStretch(0, 2)
        charts.setColumnStretch(1, 1)

        lives_title = QLabel("Lives do período")
        lives_title.setObjectName("panelTitle")
        self.table = _table(LIVE_COLUMNS, "Lives do período")
        self.table.setToolTip("Clique duas vezes para abrir o resumo da live")
        for column, width in enumerate((132, 120, 92, 88, 92, 100, 82, 60)):
            self.table.setColumnWidth(column, width)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.givers_title = QLabel("Quem mais presenteou")
        self.givers_title.setObjectName("panelTitle")
        self.givers_note = QLabel()
        self.givers_note.setObjectName("muted")
        self.givers = _table(("#", "Pessoa", "Moedas", "Dias"), "Quem mais presenteou no período")
        self.givers.horizontalHeaderItem(3).setToolTip("Em quantos dias do período a pessoa enviou presente")
        for column, width in enumerate((40, 140, 80, 56)):
            self.givers.setColumnWidth(column, width)
        self.givers.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for table in (self.table, self.givers):
            table.setMinimumHeight(TABLE_HEIGHT)
        people_head = QHBoxLayout()
        people_head.addWidget(self.givers_title)
        people_head.addStretch(1)
        people_head.addWidget(self.givers_note)
        tables = QGridLayout()
        tables.setHorizontalSpacing(20)
        tables.addWidget(lives_title, 0, 0)
        tables.addLayout(people_head, 0, 1)
        tables.addWidget(self.table, 1, 0)
        tables.addWidget(self.givers, 1, 1)
        tables.setRowStretch(1, 1)
        tables.setColumnStretch(0, 2)
        tables.setColumnStretch(1, 1)

        content = QVBoxLayout(self.body)
        content.setContentsMargins(0, 0, 8, 0)
        content.setSpacing(14)
        content.addLayout(cards)
        content.addWidget(self.insights)
        content.addLayout(charts, 1)
        content.addLayout(tables, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("QScrollArea, QWidget#qt_scrollarea_viewport, QWidget#report "
                                  "{ background: transparent; }")
        self.scroll.setWidget(self.body)
        self.empty = QLabel("Nenhuma live guardada ainda.\n\nO relatório usa o resumo que o programa grava ao fim de "
                            "cada live, se algo dela estiver sendo gravado.")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(bar)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(self.empty, 1)

        self.back.clicked.connect(self.back_requested)
        self.history.clicked.connect(self.history_requested)
        self.export.clicked.connect(self._choose_csv)
        self.image.clicked.connect(self._choose_image)
        self.live.currentIndexChanged.connect(lambda _i: self.refresh())
        self.measure.currentIndexChanged.connect(lambda _i: self._show_charts())
        self.table.cellDoubleClicked.connect(lambda row, _c: self.summary_requested.emit(self.report.lives[row]))
        self.set_palette(palette)

    # ------------------------------------------------------------------ dados
    def reload(self) -> None:
        """Relê os resumos do disco (ao abrir a aba ou quando uma live termina)."""
        try:
            self._summaries = load_summaries(self._root)
        except OSError as ex:
            self._log("error", f"Não foi possível ler os resumos ({ex.strerror or ex}).")
        live = self._current()                       # a live de agora entra com o que já tem
        if live is not None:
            self._summaries = [live] + [s for s in self._summaries if s.key() != live.key()]
        self._fill_lives()
        self.refresh()
        if self._worker is None:
            self._worker = GiftHistoryWorker(self._gifts, self)
            self._worker.done.connect(self._gifts_loaded)
            self._worker.finished.connect(self._worker_done)
            self._worker.start()

    def _worker_done(self) -> None:
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.deleteLater()

    def shutdown(self) -> None:
        if self._worker is not None:
            self._worker.wait(5000)

    def _gifts_loaded(self) -> None:
        self._gifts_ready = True
        self._show_givers()

    def _fill_lives(self) -> None:
        chosen = self.live.currentData() if self.live.count() else self._last_username()
        names: dict[str, tuple[str, int]] = {}
        for summary in self._summaries:
            key = summary.username.casefold()
            names[key] = (names[key][0] if key in names else summary.username, names.get(key, ("", 0))[1] + 1)
        self.live.blockSignals(True)
        self.live.clear()
        for key, (name, _count) in sorted(names.items(), key=lambda item: -item[1][1]):
            self.live.addItem(f"@{name}", key)
        if len(names) > 1:
            self.live.addItem("Todas as lives", "")
        self.live.setCurrentIndex(max(0, self.live.findData((chosen or "").casefold()) if chosen != "" else
                                      self.live.findData("")))
        self.live.blockSignals(False)
        self.live.setVisible(bool(names))

    # ---------------------------------------------------------------- período
    def _open_picker(self) -> None:
        today = date.today()
        span = self.report.span if self.report else period("month", today)
        who = self.live.currentData() or ""
        marked = {s.started.date() for s in self._summaries if not who or s.username.casefold() == who}
        self.picker.open_at(self.calendar, span.start, span.end - timedelta(days=1), marked)

    def set_range(self, first: date, last: date) -> None:
        """Mostra só o intervalo escolhido no calendário."""
        self.chosen, self.kind = custom_span(first, last), "custom"
        self._mark_kind()
        self.refresh()

    def _mark_kind(self) -> None:
        self._kind_group.setExclusive(False)         # com datas escolhidas, nenhum dos botões fica marcado
        for key, button in self.kind_buttons.items():
            button.setChecked(key == self.kind)
        self._kind_group.setExclusive(True)
        custom, p = self.kind == "custom", self._p
        self.calendar.setIcon(qta.icon("mdi6.calendar-range", color=p.on_accent if custom else p.accent))
        self.calendar.setStyleSheet(f"QToolButton {{ background: {p.accent}; border-color: {p.accent}; }}"
                                    if custom else "")

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self._mark_kind()
        self.day = date.today()
        self.refresh()

    def move_period(self, step: int) -> None:
        if self.kind == "custom":                    # anda a mesma quantidade de dias
            size = (self.chosen.end - self.chosen.start) * step
            self.chosen = Span(self.chosen.start + size, self.chosen.end + size)
            self.refresh()
        elif self.kind != "all":
            self.day = shift(self.kind, self.day, step)
            self.refresh()

    def refresh(self) -> None:
        today = date.today()
        report = self.report = build_report(self._summaries, self.kind, self.day, today, self.live.currentData() or "",
                                            self.chosen)
        self.scroll.setVisible(bool(self._summaries))
        self.empty.setVisible(not self._summaries)
        for button in (self.export, self.image):
            button.setEnabled(bool(report.lives))
        moving = self.kind != "all"
        self.earlier.setVisible(moving)
        self.later.setVisible(moving)
        self.later.setEnabled(moving and report.span.end <= today)
        self.earlier.setEnabled(any(s.started.date() < report.span.start for s in self._summaries))
        self.span.setText(span_text(self.kind, report.span))
        self.compare.setText(self._compare_text(report, today))
        self.compare.setToolTip(self.compare.text())           # em janela estreita o texto é cortado
        for key, card in self.cards.items():
            # Sem live ainda (segunda de manhã, por exemplo), "caiu 100%" só assustaria.
            card.show_values(report.total(key), report.total_before(key) if report.lives else None)
        self.insights.setText(self._insights(report))
        self._show_charts()
        self._show_lives()
        self._show_givers()

    def _compare_text(self, report: Report, today: date) -> str:
        if report.before is None:
            return ""
        if self.kind == "custom":
            days = (report.span.end - report.span.start).days
            before = "o dia anterior" if days == 1 else f"os {days} dias anteriores"
            old = f" ({report.before.start:%d/%m} a {report.before.end - timedelta(days=1):%d/%m})" if days > 1 else ""
            return f"Comparado com {before}{old}" if report.old_lives else f"Sem lives n{before} para comparar"
        if not report.old_lives:
            return f"Sem lives n{PREVIOUS[self.kind]} para comparar" if not report.span.has(today) else \
                f"Sem lives no mesmo trecho d{PREVIOUS[self.kind]} para comparar"
        text = f"Comparado com o mesmo trecho d{PREVIOUS[self.kind]}" if report.span.has(today) else \
            f"Comparado com {PREVIOUS[self.kind]}"
        first = report.old_lives[-1].started.date()
        if report.first == first and first > report.before.start + timedelta(days=1):
            text += f" (parcial: sua primeira live guardada é de {first:%d/%m})"
        return text

    def _insights(self, report: Report) -> str:
        if not report.lives:
            return "Nenhuma live neste período."
        parts = [f"{format_int(round(report.per_hour('diamonds')))} diamantes e "
                 f"{format_int(round(report.per_hour('follows')))} novos seguidores por hora ao vivo",
                 f"{hours_text(report.total('hours') / len(report.lives))} por live, em média"]
        best = report.best("diamonds")
        if best is not None and len(report.lives) > 1:
            parts.append(f"melhor live: {best.started:%d/%m às %H:%M}, com "
                         f"{plural(best.stats.diamonds, 'diamante', 'diamantes')}")
        wins, losses, draws = report.battles()
        if wins + losses + draws:
            parts.append("batalhas: " + ", ".join((plural(wins, "vitória", "vitórias"),
                                                  plural(losses, "derrota", "derrotas"),
                                                  plural(draws, "empate", "empates"))))
        text = " · ".join(parts)
        return text[0].upper() + text[1:]

    # --------------------------------------------------------------- na tela
    def _show_charts(self) -> None:
        report = self.report
        if report is None:
            return
        key = self.measure.currentData()
        metric = METRICS[key]

        def tip(bar: Bar) -> str:
            lines = [bar.title[0].upper() + bar.title[1:], f"{metric.label}: {metric.text(bar.value)}"]
            if key != "lives":
                lines.append(plural(bar.lives, "live", "lives"))
            if bar.before is not None:
                lines.append(f"Período anterior: {metric.text(bar.before)}")
            return "\n".join(lines)

        def mean_tip(bar: Bar) -> str:
            if not bar.lives:
                return f"{bar.title[0].upper() + bar.title[1:]}: nenhuma live"
            return (f"{bar.title[0].upper() + bar.title[1:]}\n{metric.label}: {metric.text(bar.value)} por live\n"
                    f"{plural(bar.lives, 'live', 'lives')} no período")
        whole, unit = key != "hours", " h" if key == "hours" else ""
        self.chart.set_bars(report.bars(key), metric.text, tip, whole, unit)
        by_day = key != "lives"
        self.week_title.setText("Média por live em cada dia" if by_day else "Lives em cada dia da semana")
        week = report.weekdays(key)
        if not by_day:
            week = [Bar(b.label, b.title, b.lives, None, b.lives) for b in week]
        self.week_chart.set_bars(week, metric.text, mean_tip if by_day else
                                 (lambda b: f"{b.title}: {plural(b.lives, 'live', 'lives')}"), whole, unit)
        self._show_legend()

    def _show_legend(self) -> None:
        paired = self.report is not None and self.report.paired
        self.legend.setVisible(paired)
        p = self._p
        self.legend.setText(f"<span style='color:{p.accent}'>■</span> <span style='color:{p.muted}'>Este período</span>"
                            f"&nbsp;&nbsp;&nbsp;<span style='color:{p.border_strong}'>■</span> "
                            f"<span style='color:{p.muted}'>Anterior</span>")

    def _show_lives(self) -> None:
        p, lives = self._p, self.report.lives
        self.table.setRowCount(len(lives))
        for row, live in enumerate(lives):
            s = live.stats
            values = (f"{live.started:%d/%m/%Y %H:%M}", f"@{live.username}" + (" (agora)" if live.live_now else ""),
                      hours_text(hours(live)), format_int(s.diamonds), format_int(s.follows), format_int(s.messages),
                      format_int(s.likes), format_int(s.peak_viewers) if s.peak_viewers else "—")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setForeground(QColor(p.muted))
                elif column == 3:
                    item.setForeground(QColor(p.diamond))
                self.table.setItem(row, column, item)

    def _show_givers(self) -> None:
        if self.report is None:
            return
        people = self._gifts.givers(self.report.span, self.live.currentData() or "") if self._gifts_ready else []
        new = sum(person.new for person in people)
        if not self._gifts_ready:
            note = "Lendo…"
        elif not people:
            note = "Nenhum presente gravado"
        else:
            note = plural(len(people), "pessoa", "pessoas")
            if self.report.kind != "all":
                note += f", {plural(new, 'nova', 'novas')}"
        self.givers_note.setText(note)
        self.givers_note.setToolTip("Novas: nunca tinham enviado presente antes deste período, pelo histórico gravado")
        shown = people[:TOP_GIVERS]
        self.givers.setRowCount(len(shown))
        for row, person in enumerate(shown):
            label = one_line(person_label(person.nickname, person.username))
            for column, value in enumerate((str(row + 1), label, format_int(person.coins), str(person.days))):
                item = QTableWidgetItem(value)
                item.setToolTip(label if column == 1 else "")
                item.setForeground(QColor((self._p.muted, self._p.text, self._p.diamond, self._p.text)[column]))
                self.givers.setItem(row, column, item)

    # ---------------------------------------------------------------- salvar
    def _file_name(self) -> str:
        span: Span = self.report.span
        who = self.live.currentData() or "todas"
        if self.kind == "custom":
            return f"relatorio-{who}-{span.start:%Y-%m-%d}-a-{span.end - timedelta(days=1):%Y-%m-%d}"
        return f"relatorio-{who}-{span.start:%Y-%m-%d}-{PERIODS[self.kind].lower().replace('ê', 'e')}"

    def _ask_path(self, suffix: str, kind: str) -> Path | None:
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        name, _ = QFileDialog.getSaveFileName(self, "Salvar relatório", str(Path(folder) / (self._file_name() + suffix)),
                                              kind)
        return Path(name) if name else None

    def _choose_csv(self) -> None:
        path = self._ask_path(".csv", "Planilha CSV (*.csv)")
        if path:
            self.save_table(path)

    def save_table(self, path: Path) -> bool:
        path = path if path.suffix.lower() == ".csv" else Path(f"{path}.csv")
        try:
            save_csv(path, self.report.lives)
        except OSError as ex:
            self._log("error", f"A planilha não foi salva ({ex.strerror or ex}). Se ela estiver aberta no Excel, "
                               "feche e tente de novo.")
            return False
        self._log("success", f"Relatório salvo em {path}.")
        return True

    def _choose_image(self) -> None:
        path = self._ask_path(".png", "Imagem PNG (*.png)")
        if path:
            self.save_image(path)

    def save_image(self, path: Path) -> bool:
        path = path if path.suffix.lower() == ".png" else Path(f"{path}.png")
        margin, head = 24, 52
        # Na imagem não dá para rolar: as tabelas crescem para mostrar as linhas (até 25).
        rows = min(25, max(self.table.rowCount(), self.givers.rowCount()))
        height = max(TABLE_HEIGHT, 32 * rows + 46)
        for table in (self.table, self.givers):
            table.setMinimumHeight(height)
        self.body.layout().activate()
        self.body.resize(self.body.width(), max(self.body.height(), self.body.minimumSizeHint().height()))
        try:
            return self._paint_image(path, margin, head)
        finally:
            for table in (self.table, self.givers):
                table.setMinimumHeight(TABLE_HEIGHT)

    def _paint_image(self, path: Path, margin: int, head: int) -> bool:
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QPainter, QPixmap, QRegion
        ratio = max(2.0, self.devicePixelRatioF())
        size = QSize(self.body.width() + 2 * margin, self.body.height() + head + 2 * margin)
        picture = QPixmap(size * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(QColor(self._p.card))
        painter = QPainter(picture)
        painter.setPen(QColor(self._p.text))
        font = self.font()
        font.setPointSize(15)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(margin, margin + 24, f"{self.live.currentText()} · {self.span.text()}")
        self.body.render(painter, QPoint(margin, margin + head), QRegion(),
                         QWidget.RenderFlag.DrawChildren)
        painter.end()
        if not picture.save(str(path), "PNG"):
            self._log("error", f"A imagem não foi salva em {path}.")
            return False
        self._log("success", f"Relatório salvo em {path}.")
        return True

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        a = palette.accent
        for button, icon in ((self.export, "mdi6.table-arrow-down"), (self.image, "mdi6.image-outline"),
                             (self.history, "mdi6.history"), (self.back, "mdi6.arrow-left")):
            button.setIcon(qta.icon(icon, color=a))
        for button, icon in ((self.earlier, "mdi6.chevron-left"), (self.later, "mdi6.chevron-right")):
            button.setIcon(qta.icon(icon, color=palette.text, color_disabled=palette.border_strong))
        self.picker.set_palette(palette)
        self._mark_kind()
        for card in self.cards.values():
            card.set_palette(palette)
        self.chart.set_palette(palette)
        self.week_chart.set_palette(palette)
        if self.report is not None:
            self.refresh()
