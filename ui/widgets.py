"""Componentes reutilizados pela janela principal."""
from __future__ import annotations

import re
import unicodedata
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import qtawesome as qta
from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QGuiApplication, QImage, QPainter, QPixmap, QTextCharFormat,
                           QTextCursor, QTextFormat)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton,
                               QSizePolicy, QSplitter, QSplitterHandle, QToolTip, QVBoxLayout)

from models.events import single_line
from ui.theme import Palette



_RTL = re.compile(r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]")


def one_line(text: str) -> str:
    text = single_line(text)
    # Árabe/hebraico: isola o trecho para o horário continuar no início da linha.
    return f"\u2068{text}\u2069" if _RTL.search(text) else text


class _Folding(dict):
    """Tabela para str.translate: ignora acentos e maiúsculas sem mudar o tamanho do texto."""

    def __missing__(self, code: int) -> str:
        char = unicodedata.normalize("NFD", chr(code))[0].lower()[:1] or chr(code)
        self[code] = char
        return char


_FOLDING = _Folding()


def fold(text: str) -> str:
    return text.translate(_FOLDING)


IMAGE = "image"          # papel de um trecho que é a imagem do presente: o texto é (chave, endereço)
ICON_SPACE = "\u2003\u2002"   # espaço reservado na linha; o ícone é desenhado por cima
ICON_PROPERTY = QTextFormat.UserProperty + 1


def without_icons(text: str) -> str:
    return text.replace(ICON_SPACE + " ", "").replace(ICON_SPACE, "")


@dataclass(frozen=True, slots=True)
class Line:
    """Uma linha do histórico: trechos (texto, papel), dica e, se houver, quem a enviou."""
    parts: tuple[tuple[str, str], ...]
    tooltip: str = ""
    nickname: str = ""
    username: str = ""
    message: str = ""
    live_username: str = ""

    def matches(self, terms: list[str]) -> bool:
        """Todas as palavras precisam aparecer no nome, no @ ou na mensagem."""
        if not (self.nickname or self.username or self.message):
            return False                     # divisórias de sessão não são mensagens
        text = fold("".join(text for text, role in self.parts if role not in ("time", IMAGE)))
        return all(term in text for term in terms)


def split_matches(text: str, terms: list[str]) -> list[tuple[str, bool]]:
    """Divide o texto em trechos, dizendo quais coincidem com a busca."""
    folded, hits = fold(text), [False] * len(text)
    for term in terms:
        start = folded.find(term)
        while start >= 0:
            hits[start:start + len(term)] = [True] * len(term)
            start = folded.find(term, start + len(term))
    result, begin = [], 0
    for index in range(1, len(text) + 1):
        if index == len(text) or hits[index] != hits[begin]:
            result.append((text[begin:index], hits[begin]))
            begin = index
    return result


class StayOpenMenu(QMenu):
    """Menu que continua aberto ao marcar opções; fecha ao clicar fora ou com Esc."""

    def mouseReleaseEvent(self, event) -> None:
        action = self.actionAt(event.position().toPoint())
        if action is not None and action.isCheckable() and action.isEnabled():
            action.trigger()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        action = self.activeAction()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and action is not None and action.isCheckable():
            action.trigger()
            return
        super().keyPressEvent(event)


class HistoryView(QPlainTextEdit):
    """Lista de linhas que aguenta lives movimentadas.

    Segue o final apenas se o usuário já estiver no final; permite selecionar e
    copiar trechos. Mantém em tela as últimas MAX_LINES; a busca alcança as últimas
    MEMORY_LINES; tudo continua nos arquivos.
    """
    MEMORY_LINES = 30_000
    MAX_LINES = 5000
    TRIM_STEP = 500
    unseen_changed = Signal(int)
    matches_changed = Signal(int)

    def __init__(self, palette: Palette, placeholder: str = "", parent=None):
        super().__init__(parent)
        self._palette = palette
        self._lines: deque[Line] = deque(maxlen=self.MEMORY_LINES)   # tudo que a busca alcança
        self._shown: deque[Line] = deque()                           # o que está na tela
        self._terms: list[str] = []
        self._matches = 0
        self._placeholder = placeholder
        # Preenchido pela janela: acrescenta ao menu as ações sobre a pessoa da linha.
        self.person_actions: Callable[[QMenu, Line], None] | None = None
        self.images = None                   # GiftImages: mostra a imagem dos presentes
        self._icons: dict[str, QPixmap] = {}
        self.clear_label = "Limpar"          # ex.: "Limpar chat"; o menu do botão direito oferece a opção
        self.cleared_by_user = None          # chamado depois que o usuário limpa
        self._press = None
        self.viewport().setMouseTracking(True)
        self._unseen = 0
        self.auto_scroll = True
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setPlaceholderText(placeholder)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)

    # ------------------------------------------------------------- conteúdo
    @property
    def line_count(self) -> int:
        return len(self._shown)

    def at_bottom(self) -> bool:
        bar = self.verticalScrollBar()
        return bar.value() >= bar.maximum() - 1

    def append_lines(self, lines: list[Line]) -> None:
        self._lines.extend(lines)
        if self._terms:
            lines = [line for line in lines if line.matches(self._terms)]
            self._matches += len(lines)
            if lines:
                self.matches_changed.emit(self._matches)
        if not lines:
            return
        bar = self.verticalScrollBar()
        follow = self.auto_scroll and self.at_bottom()
        position = bar.value()
        selection = self.textCursor()
        anchor, caret = selection.anchor(), selection.position()

        self._insert(lines)
        self._shown.extend(lines)
        removed = self._trim(follow)

        if selection.hasSelection() and not removed:
            restored = self.textCursor()
            restored.setPosition(anchor)
            restored.setPosition(caret, QTextCursor.KeepAnchor)
            self.setTextCursor(restored)
        if follow:
            self.scroll_to_end()
        else:
            bar.setValue(position)
            self._set_unseen(self._unseen + len(lines))

    def _insert(self, lines: list[Line]) -> None:
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.End)
        formats: dict[tuple[str, bool], QTextCharFormat] = {}
        for line in lines:
            if not (self.document().isEmpty()):
                cursor.insertBlock()
            for text, role in line.parts:
                if role == IMAGE:
                    self._insert_image(cursor, *text)
                    continue
                pieces = split_matches(text, self._terms) if self._terms and role != "time" else [(text, False)]
                for piece, hit in pieces:
                    key = (role, hit)
                    if key not in formats:
                        formats[key] = self._format(role, hit)
                    cursor.insertText(piece, formats[key])
        cursor.endEditBlock()

    def _insert_image(self, cursor: QTextCursor, key: str, url: str | None) -> None:
        if self.images is None:
            return
        if key not in self._icons:
            image = self.images.image(key, url)          # None: ainda baixando
            if image is not None:
                self._icons[key] = QPixmap.fromImage(image)
        placeholder = QTextCharFormat()
        placeholder.setProperty(ICON_PROPERTY, key)
        cursor.insertText(ICON_SPACE, placeholder)
        cursor.insertText(" ", QTextCharFormat())

    def update_image(self, key: str, image: QImage) -> None:
        """Uma imagem terminou de baixar: as linhas visíveis passam a mostrá-la."""
        self._icons[key] = QPixmap.fromImage(image)
        self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._icons:
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        size = self.fontMetrics().height()
        block = self.firstVisibleBlock()
        offset = self.contentOffset()
        bottom = event.rect().bottom()
        while block.isValid():
            top = self.blockBoundingGeometry(block).translated(offset).top()
            if top > bottom:
                break
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                key = fragment.charFormat().property(ICON_PROPERTY)
                pixmap = self._icons.get(key) if key else None
                if pixmap is not None:
                    cursor = QTextCursor(block)
                    cursor.setPosition(fragment.position())
                    rect = self.cursorRect(cursor)
                    target = QRect(rect.left() + 1, rect.center().y() - size // 2, size, size)
                    painter.drawPixmap(target, pixmap)
                it += 1
            block = block.next()
        painter.end()

    def createMimeDataFromSelection(self):
        data = super().createMimeDataFromSelection()
        data.setText(without_icons(data.text()))
        return data

    def _trim(self, follow: bool) -> int:
        # Enquanto o usuário lê mensagens antigas, nada é retirado debaixo dos olhos dele
        # (até um teto de segurança).
        limit = self.MAX_LINES + self.TRIM_STEP if follow else self.MAX_LINES * 4
        if len(self._shown) <= limit:
            return 0
        excess = len(self._shown) - self.MAX_LINES
        for _ in range(excess):
            self._shown.popleft()
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.Start)
        cursor.movePosition(QTextCursor.NextBlock, QTextCursor.KeepAnchor, excess)
        cursor.removeSelectedText()
        return excess

    def _format(self, role: str, hit: bool = False) -> QTextCharFormat:
        p = self._palette
        colors = {"time": p.muted, "name": p.accent, "rival": p.error, "ally": p.ok, "muted": p.muted, "diamond": p.diamond,
                  "success": p.ok, "warning": p.warn, "error": p.error}
        result = QTextCharFormat()
        result.setForeground(QColor(colors.get(role, p.text)))
        if role in ("name", "strong", "rival", "ally"):
            result.setFontWeight(QFont.DemiBold)
        if role in ("name", "rival", "ally") and self.person_actions is not None:
            result.setAnchor(True)           # torna o nome clicável
            result.setAnchorHref("pessoa")
        if hit:
            result.setBackground(QColor(p.selection))
            result.setForeground(QColor(p.text))
        return result

    # ---------------------------------------------------------------- busca
    def set_filter(self, text: str) -> None:
        """Mostra só as linhas que contêm o texto; vazio volta a mostrar tudo."""
        terms = fold(text).split()
        if terms == self._terms:
            return
        self._terms = terms
        found = [line for line in self._lines if line.matches(terms)] if terms else list(self._lines)
        self._matches = len(found) if terms else 0
        self._shown = deque(found[-self.MAX_LINES:])
        self.setPlaceholderText("Nenhuma mensagem encontrada." if terms else self._placeholder)
        self.setUpdatesEnabled(False)
        self.clear()
        self._insert(list(self._shown))
        self.setUpdatesEnabled(True)
        self.scroll_to_end()
        self.matches_changed.emit(self._matches)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        at_bottom, position = self.at_bottom(), self.verticalScrollBar().value()
        self.clear()
        self._insert(list(self._shown))
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum() if at_bottom else position)

    # -------------------------------------------------------------- rolagem
    def scroll_to_end(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
        self._set_unseen(0)

    def _on_scroll(self) -> None:
        if self._unseen and self.at_bottom():
            self._set_unseen(0)

    def _set_unseen(self, value: int) -> None:
        if value != self._unseen:
            self._unseen = value
            self.unseen_changed.emit(value)

    def resizeEvent(self, event) -> None:
        follow = self.auto_scroll and self.at_bottom()
        super().resizeEvent(event)
        if follow:
            self.scroll_to_end()

    # -------------------------------------------------------- copiar / dicas
    def line_text_at(self, point) -> str:
        return without_icons(self.cursorForPosition(point).block().text())

    def line_at(self, point) -> Line | None:
        index = self.cursorForPosition(point).blockNumber()
        return self._shown[index] if index < len(self._shown) else None

    def _add_person_actions(self, menu: QMenu, line: Line | None) -> bool:
        if self.person_actions is None or line is None or not (line.username or line.nickname):
            return False
        self.person_actions(menu, line)
        return True

    def mousePressEvent(self, event) -> None:
        self._press = event.position().toPoint() if event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        if not event.buttons():
            over_name = bool(self.anchorAt(event.position().toPoint()))
            self.viewport().setCursor(Qt.PointingHandCursor if over_name else Qt.IBeamCursor)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        point = event.position().toPoint()
        press, self._press = self._press, None
        # Clique simples no nome abre as ações; arrastar continua selecionando texto.
        if press is None or (point - press).manhattanLength() > 3 or not self.anchorAt(point):
            return
        menu = QMenu(self)
        if self._add_person_actions(menu, self.line_at(point)):
            menu.exec(event.globalPosition().toPoint())

    def contextMenuEvent(self, event) -> None:
        text = self.line_text_at(event.pos())
        menu = QMenu(self)
        if self._add_person_actions(menu, self.line_at(event.pos())):
            menu.addSeparator()
        copy_selection = menu.addAction("Copiar seleção")
        copy_selection.setEnabled(self.textCursor().hasSelection())
        copy_selection.triggered.connect(self.copy)
        copy_line = menu.addAction("Copiar esta linha")
        copy_line.setEnabled(bool(text))
        copy_line.triggered.connect(lambda: QGuiApplication.clipboard().setText(text))
        menu.addSeparator()
        menu.addAction("Selecionar tudo").triggered.connect(self.selectAll)
        clear = menu.addAction(self.clear_label)
        clear.setToolTip("Some só da tela. O que já foi gravado nos arquivos continua lá.")
        clear.setEnabled(bool(self._lines))
        clear.triggered.connect(self.clear_lines)
        menu.setToolTipsVisible(True)
        menu.exec(event.globalPos())

    def clear_lines(self) -> None:
        """Limpa a tela (e o que a busca alcança); arquivos e contadores não mudam."""
        self._lines.clear()
        self._shown.clear()
        self.clear()
        if self._terms:
            self._matches = 0
            self.matches_changed.emit(0)
        self._set_unseen(0)
        if self.cleared_by_user:
            self.cleared_by_user()

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.ToolTip:
            line = self.line_at(event.pos())
            QToolTip.showText(event.globalPos(), line.tooltip if line else "", self)
            return True
        return super().viewportEvent(event)


class HistoryPanel(QFrame):
    """Cartão com título e histórico; mostra quantas linhas novas chegaram fora da vista."""

    def __init__(self, title: str, icon: str, placeholder: str, palette: Palette, searchable: bool = False,
                 parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._icon_name = icon
        self._icon = QLabel()
        self.title_label = title_label = QLabel(title)
        title_label.setObjectName("panelTitle")
        self.jump = QPushButton()
        self.jump.setObjectName("jump")
        self.jump.setCursor(Qt.PointingHandCursor)
        policy = self.jump.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.jump.setSizePolicy(policy)
        self.jump.hide()
        self.view = HistoryView(palette, placeholder)
        self.view.setAccessibleName(title)

        header = QHBoxLayout()
        header.setSpacing(8)
        header.addStrut(36)                  # mesma altura nos dois painéis, com ou sem busca
        header.addWidget(self._icon)
        header.addWidget(title_label)
        header.addStretch(1)
        header.addWidget(self.jump)
        self.search = None
        if searchable:
            self._build_search(header)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(8)
        layout.addLayout(header)
        layout.addWidget(self.view, 1)
        self.setMinimumWidth(260)

        self.jump.clicked.connect(self.view.scroll_to_end)
        self.view.unseen_changed.connect(self._update_jump)
        self._recolor(palette)

    def _build_search(self, header: QHBoxLayout) -> None:
        self.found = QLabel()
        self.found.setObjectName("muted")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar nome ou mensagem")
        self.search.setAccessibleName("Buscar no chat por nome ou mensagem")
        self.search.setToolTip("Mostra só as mensagens com esse texto. Apague para voltar ao chat completo. (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(130)
        self.search.setMaximumWidth(260)
        self._search_icon = QAction(qta.icon("mdi6.magnify"), "", self.search)   # referência própria: o Qt
        self.search.addAction(self._search_icon, QLineEdit.LeadingPosition)     # apaga a ação interna ao mover
        header.addWidget(self.found)
        header.addWidget(self.search, 2)
        timer = QTimer(self, singleShot=True, interval=150)
        timer.timeout.connect(lambda: self.view.set_filter(self.search.text()))
        self.search.textChanged.connect(lambda: timer.start())
        self.view.matches_changed.connect(self._update_found)

    def _update_found(self, count: int) -> None:
        active = bool(self.search.text().strip())
        self.found.setText(f"{count} {'encontrada' if count == 1 else 'encontradas'}" if active else "")

    def _update_jump(self, count: int) -> None:
        self.jump.setVisible(count > 0)
        self.jump.setText(f"{count} {'nova' if count == 1 else 'novas'}")

    def _recolor(self, palette: Palette) -> None:
        self._icon.setPixmap(qta.icon(self._icon_name, color=palette.accent).pixmap(QSize(20, 20)))
        self.jump.setIcon(qta.icon("mdi6.arrow-down", color=palette.on_accent))
        if self.search is not None:
            self._search_icon.setIcon(qta.icon("mdi6.magnify", color=palette.muted))

    def set_palette(self, palette: Palette) -> None:
        self._recolor(palette)
        self.view.set_palette(palette)


class StatCard(QFrame):
    def __init__(self, icon: str, label: str, tooltip: str, palette: Palette, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setToolTip(tooltip)
        self._icon_name = icon
        self._icon = QLabel()
        self.value = QLabel("0")
        self.value.setObjectName("statValue")
        caption = QLabel(label)
        caption.setObjectName("statLabel")
        self.value.setAccessibleName(label)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(self.value)
        text.addWidget(caption)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 12)
        layout.setSpacing(14)
        layout.addWidget(self._icon)
        layout.addLayout(text, 1)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.set_palette(palette)

    def set_palette(self, palette: Palette) -> None:
        self._icon.setPixmap(qta.icon(self._icon_name, color=palette.accent).pixmap(QSize(30, 30)))


class StatusDot(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(12, 12)

    def set_color(self, color: str) -> None:
        self.setStyleSheet(f"background: {color}; border-radius: 6px;")


class _GripHandle(QSplitterHandle):
    """Divisória com uma alça curta no centro, destacada ao passar o mouse."""

    def enterEvent(self, event) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        if not self.isEnabled():
            return
        p = self.splitter().colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p.accent if self.underMouse() else p.border_strong))
        length, thick = 44, 4
        width, height = (thick, length) if self.orientation() == Qt.Horizontal else (length, thick)
        painter.drawRoundedRect((self.width() - width) // 2, (self.height() - height) // 2, width, height, 2, 2)


class GripSplitter(QSplitter):
    def __init__(self, orientation, colors: Palette, parent=None):
        super().__init__(orientation, parent)
        self.colors = colors
        self.setHandleWidth(12)
        self.setChildrenCollapsible(False)

    def createHandle(self) -> QSplitterHandle:
        return _GripHandle(self.orientation(), self)

    def set_palette(self, colors: Palette) -> None:
        self.colors = colors
        for index in range(self.count()):
            self.handle(index).update()
