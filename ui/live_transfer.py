"""Exportar lives para um arquivo e importar no outro computador, perguntando o que fazer quando já existe uma."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from services.live_transfer import (ADD, EXTENSION, MERGE, REPLACE, SKIP, Arrival, LiveData, TransferError, analyse, apply,
                                    export_lives, file_name, read_file)
from services.summary import LiveSummary, period_text, plural
from ui.theme import Palette

Run = Callable[[Callable], object]             # executa a tarefa onde ninguém mais mexe nos arquivos do histórico
FILTER = f"Lives exportadas (*{EXTENSION})"


def numbers_text(summary: LiveSummary) -> str:
    s = summary.stats
    return " · ".join((plural(s.diamonds, "diamante", "diamantes"), plural(s.messages, "comentário", "comentários"),
                       plural(s.follows, "novo seguidor", "novos seguidores"))
                      + ((plural(summary.battles, "batalha", "batalhas"),) if summary.battles else ()))


def history_text(lives: list[LiveData]) -> str:
    """O que vai de histórico, e o que não estava sendo gravado."""
    count = lambda kind: sum(len(live.of(kind)) for live in lives)
    parts = [plural(count(kind), one, many) for kind, one, many in
             (("chat", "comentário", "comentários"), ("presentes", "envio de presente", "envios de presentes"),
              ("atividade", "aviso de atividade", "avisos de atividade"), ("batalhas", "batalha", "batalhas")) if count(kind)]
    missing = [name for name, kind, total in
               (("os comentários", "chat", sum(live.summary.stats.messages for live in lives)),
                ("os presentes", "presentes", sum(live.summary.stats.gift_events for live in lives)))
               if total and not count(kind)]
    text = f"Histórico no arquivo: {', '.join(parts)}." if parts else "O histórico não estava sendo gravado: vão só os totais e os tops."
    if parts and missing:
        text += f"\nNão estavam sendo gravados {' e '.join(missing)}: deles vão só os totais."
    return text


def _busy(run: Run, task: Callable):
    QGuiApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return run(task)
    finally:
        QGuiApplication.restoreOverrideCursor()


def ask_export(parent: QWidget, root: Path, summaries: list[LiveSummary], log, run: Run) -> Path | None:
    """Pergunta onde salvar, grava e explica o que fazer com o arquivo."""
    if not summaries:
        return None
    folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    name, _ = QFileDialog.getSaveFileName(parent, "Exportar lives", str(Path(folder) / file_name(summaries)), FILTER)
    if not name:
        return None
    path = Path(name)
    if path.suffix.lower() != EXTENSION:
        path = path.with_name(path.name + EXTENSION)
    try:
        lives = _busy(run, lambda: export_lives(root, summaries, path))
    except Exception as ex:                                   # disco cheio, pasta sem permissão…
        reason = getattr(ex, "strerror", None) or str(ex) or type(ex).__name__
        log("error", f"Não foi possível exportar ({reason}).")
        QMessageBox.warning(parent, "Exportar lives", f"Não foi possível salvar o arquivo ({reason}).")
        return None
    log("success", f"{plural(len(lives), 'live exportada', 'lives exportadas')} em {path}.")
    show_exported(parent, path, lives)
    return path


def show_exported(parent: QWidget, path: Path, lives: list[LiveData]) -> None:
    box = QMessageBox(QMessageBox.Information, "Exportar lives",
                      f"{plural(len(lives), 'live salva', 'lives salvas')} em {path.name}", parent=parent)
    box.setInformativeText(f"{history_text(lives)}\n\nMande esse arquivo para a outra pessoa. No computador dela: "
                           "Resumos das lives anteriores > Importar.\n\nO programa dela precisa estar na versão 1.39.0 "
                           "ou mais nova.")
    folder = box.addButton("Abrir pasta", QMessageBox.ActionRole)
    box.addButton("Fechar", QMessageBox.AcceptRole)
    box.exec()
    if box.clickedButton() is folder:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


def ask_import(parent: QWidget, root: Path, palette: Palette, log, run: Run,
               current: Callable[[], LiveSummary | None]) -> list[LiveSummary]:
    """Escolhe o arquivo, mostra o que tem nele, pergunta o que fazer e importa. Devolve os resumos que entraram."""
    folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or str(Path.home())
    name, _ = QFileDialog.getOpenFileName(parent, "Importar lives", folder, f"{FILTER};;Todos os arquivos (*)")
    if not name:
        return []
    now = current()
    try:
        arrivals = _busy(run, lambda: analyse(root, read_file(Path(name)), now))
    except TransferError as ex:
        QMessageBox.warning(parent, "Importar lives", str(ex))
        return []
    except Exception as ex:
        reason = getattr(ex, "strerror", None) or str(ex) or type(ex).__name__
        QMessageBox.warning(parent, "Importar lives", f"Não foi possível ler o arquivo ({reason}). Nada foi mudado.")
        return []
    dialog = ImportDialog(arrivals, palette, parent)
    if dialog.exec() != QDialog.Accepted:
        return []
    try:
        done = _busy(run, lambda: apply(root, arrivals))
    except Exception as ex:
        reason = getattr(ex, "strerror", None) or str(ex) or type(ex).__name__
        log("error", f"Não foi possível importar ({reason}). Nada foi mudado.")
        QMessageBox.warning(parent, "Importar lives", f"Não foi possível importar ({reason}).\n\nNada foi mudado.")
        return []
    if done:
        log("success", f"{plural(len([a for a in arrivals if a.choice != SKIP]), 'live importada', 'lives importadas')}.")
    return done


class ImportDialog(QDialog):
    """Uma ficha por live do arquivo. Nas que já existem aqui, a pessoa escolhe o que fazer."""

    def __init__(self, arrivals: list[Arrival], palette: Palette, parent=None):
        super().__init__(parent)
        self.arrivals, self._p = arrivals, palette
        self.setWindowTitle("Importar lives")
        self.options: list[dict[str, QRadioButton]] = []
        waiting = [a for a in arrivals if a.here and not a.known and not a.busy]
        title = QLabel(plural(len(arrivals), "live no arquivo", "lives no arquivo"))
        title.setObjectName("panelTitle")
        note = QLabel("Já existe uma live neste computador que combina com a do arquivo. Escolha o que fazer." if len(waiting) == 1 else
                      f"{len(waiting)} delas combinam com lives que já existem neste computador. Escolha o que fazer com cada uma."
                      if waiting else "Confira e clique em Importar.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        holder = QWidget()
        cards = QVBoxLayout(holder)
        cards.setContentsMargins(0, 0, 6, 0)
        cards.setSpacing(10)
        for arrival in arrivals:
            cards.addWidget(self._card(arrival))
        cards.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(holder)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for part in (scroll.viewport(), holder):
            part.setAutoFillBackground(False)
        holder.setStyleSheet(f"QRadioButton {{ font-weight: 600; spacing: 9px; }}"
                             f"QRadioButton::indicator {{ width: 12px; height: 12px; border-radius: 8px; background: {palette.field};"
                             f" border: 2px solid {palette.muted}; }}"
                             f"QRadioButton::indicator:hover {{ border-color: {palette.accent}; }}"
                             f"QRadioButton::indicator:checked {{ width: 6px; height: 6px; border: 5px solid {palette.accent}; }}")
        self.ok = QPushButton("Importar")
        self.ok.setObjectName("primary")
        self.cancel = QPushButton("Cancelar")
        safe = QLabel("Antes de mudar qualquer coisa, o programa guarda uma cópia do que já existe.")
        safe.setObjectName("muted")
        safe.setWordWrap(True)
        safe.setVisible(bool(waiting))
        buttons = QHBoxLayout()
        buttons.addWidget(safe, 1)
        if not waiting:
            buttons.addStretch(1)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(note)
        layout.addWidget(scroll, 1)
        layout.addLayout(buttons)
        self.ok.clicked.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
        self._update()
        self.resize(720, min(760, 190 + sum(365 if a in waiting else 110 for a in arrivals)))

    def _label(self, text: str, name: str = "") -> QLabel:
        label = QLabel(text)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        if name:
            label.setObjectName(name)
        return label

    def _card(self, arrival: Arrival) -> QFrame:
        live = arrival.data.summary
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 12, 14, 12)
        box.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(qta.icon("mdi6.tray-arrow-down", color=self._p.accent).pixmap(18, 18))
        name = self._label(f"@{live.username}")
        name.setStyleSheet("font-weight: 600;")
        head.addWidget(icon)
        head.addWidget(name, 1)
        box.addLayout(head)
        if arrival.here and not arrival.known:
            box.addWidget(self._label("A que está no arquivo:", "muted"))
        box.addWidget(self._label(f"{period_text(live)}\n{numbers_text(live)}"))
        options: dict[str, QRadioButton] = {}
        self.options.append(options)
        if arrival.busy:
            box.addWidget(self._label("Você está monitorando esta live agora. Importe de novo depois que ela terminar.", "muted"))
        elif arrival.known:
            box.addWidget(self._label("Já está neste computador, igual. Não precisa importar.", "muted"))
        elif arrival.here:
            when = "que se cruza com ela" if arrival.same_live else "no mesmo dia, em outro horário"
            box.addSpacing(4)
            box.addWidget(self._label(f"Já existe aqui uma live de @{live.username} {when}:" if len(arrival.here) == 1 else
                                      f"Já existem aqui {len(arrival.here)} lives de @{live.username} "
                                      + ("que se cruzam com ela:" if arrival.same_live else "no mesmo dia, em outro horário:"), "muted"))
            for summary in arrival.here:
                box.addWidget(self._label(f"{period_text(summary)}\n{numbers_text(summary)}"))
            box.addSpacing(4)
            merged = arrival.merged
            choices = [(MERGE, "Juntar tudo num resumo só",
                        f"Vai ficar: {period_text(merged)}, com {numbers_text(merged)}. O que aparece nas duas conta uma vez só."),
                       (REPLACE, "Ficar só com a que está chegando",
                        "A que está aqui sai, junto com o chat e os presentes gravados dela.")]
            if not arrival.same_live:
                choices.append((ADD, "Deixar separadas", "As duas ficam na lista, uma embaixo da outra."))
            choices.append((SKIP, "Ficar só com a que já está aqui", "Esta live do arquivo não entra."))
            group = QButtonGroup(card)
            for choice, text, detail in choices:
                button = QRadioButton(text)
                button.setChecked(choice == arrival.choice)
                button.toggled.connect(lambda on, a=arrival, c=choice: self._choose(a, c) if on else None)
                group.addButton(button)
                about = self._label(detail, "muted")
                about.setContentsMargins(26, 0, 0, 4)
                box.addWidget(button)
                box.addWidget(about)
                options[choice] = button
        return card

    def _choose(self, arrival: Arrival, choice: str) -> None:
        arrival.choice = choice
        self._update()

    def _update(self) -> None:
        count = sum(a.choice != SKIP for a in self.arrivals)
        self.ok.setEnabled(count > 0)
        self.ok.setText("Importar" if count < 2 else f"Importar {count} lives")
