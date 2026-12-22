"""Página de interações: escolher um som para cada presente."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPushButton, QSlider, QSpinBox, QStackedLayout,
                               QToolButton, QVBoxLayout, QWidget)

from models.events import format_int
from services.gift_images import GiftImages, image_key
from services.interactions import SPECIAL, InteractionStore, KnownGift, is_sticker
from services.sound_player import SoundPlayer
from ui.theme import Palette
from ui.widgets import fold, one_line


def _slider(value: int) -> QSlider:
    slider = QSlider(Qt.Horizontal)
    slider.setRange(0, 100)
    slider.setValue(value)
    slider.setFixedWidth(160)
    return slider


class InteractionsPage(QFrame):
    back_requested = Signal()
    tts_requested = Signal()                     # abrir "Leitura do chat em voz alta"
    overlay_requested = Signal()                 # abrir "Overlay da live"
    sync_requested = Signal()
    catalog_requested = Signal()

    def __init__(self, store: InteractionStore, player: SoundPlayer, images: GiftImages, palette: Palette,
                 on_log: Callable[[str, str], None], parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.store = store
        self.player = player
        self.images = images
        self._p = palette
        self._log = on_log
        self._icons: dict[str, QIcon] = {}
        self._save_timer = QTimer(self, singleShot=True, interval=600)
        self._save_timer.timeout.connect(self._save)
        self._catalog_timer = QTimer(self, singleShot=True, interval=3000)
        self._catalog_timer.timeout.connect(self._save_catalog)
        self._dirty = True

        title = QLabel("Interações")
        title.setObjectName("panelTitle")
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.back = QPushButton("Voltar ao monitor")
        self.tts_button = QPushButton("Leitura do chat")
        self.tts_button.setToolTip("Ler em voz alta as mensagens do chat que começam com um prefixo")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(title)
        top.addWidget(self.summary, 1)
        self.overlay_button = QPushButton("Overlay da live")
        self.overlay_button.setToolTip("Alertas, top presenteadores e meta na tela da live (OBS / TikTok LIVE Studio)")
        top.addWidget(self.overlay_button)
        top.addWidget(self.tts_button)
        top.addWidget(self.back)

        settings = store.settings
        self.enabled = QCheckBox("Tocar os sons")
        self.enabled.setToolTip("Toca o som de cada presente (e de figurinhas, novos seguidores e compartilhamentos) "
                                "quando chegar na sua live")
        self.enabled.setChecked(settings.enabled)
        self.volume = _slider(settings.volume)
        self.volume.setAccessibleName("Volume geral")
        self.volume_label = QLabel()
        self.volume_label.setObjectName("muted")
        self.overlap = QCheckBox("Tocar ao mesmo tempo")
        self.overlap.setToolTip("Desligado: os sons esperam um ao outro numa fila de até 10.\n"
                                "Ligado: vários sons podem tocar juntos.")
        self.overlap.setChecked(settings.overlap)
        player.overlap = settings.overlap
        self.repeat = QCheckBox("Repetir pela quantidade")
        self.repeat.setToolTip("Ligado: o som toca uma vez para cada unidade enviada (5 rosas = 5 vezes),\n"
                               "um depois do outro, inclusive a cada toque de um combo. Até 30 vezes por envio.\n"
                               "Desligado: toca uma vez por envio.")
        self.repeat.setChecked(settings.repeat)
        self.stop = QPushButton("Parar sons")
        self.library_button = QPushButton("Pasta da biblioteca")
        self.library_button.setToolTip("Áudios desta pasta aparecem em \"Da biblioteca\" para qualquer presente")
        self.sync_button = QPushButton("Buscar sons padrão")
        self.sync_button.setToolTip("Baixa os sons novos da pasta \"biblioteca\" do repositório do GitHub")
        bar = QHBoxLayout()
        bar.setSpacing(10)
        bar.addWidget(self.enabled)
        bar.addSpacing(10)
        bar.addWidget(QLabel("Volume geral"))
        bar.addWidget(self.volume)
        bar.addWidget(self.volume_label)
        bar.addStretch(1)
        bar.addWidget(self.stop)
        bar.addWidget(self.sync_button)
        bar.addWidget(self.library_button)
        how = QLabel("Como tocar:")
        how.setObjectName("muted")
        bar2 = QHBoxLayout()
        bar2.setSpacing(16)
        bar2.addWidget(how)
        bar2.addWidget(self.overlap)
        bar2.addWidget(self.repeat)
        self.sticker_wait = QSpinBox()
        self.sticker_wait.setRange(0, 60)
        self.sticker_wait.setValue(settings.sticker_wait)
        self.sticker_wait.setSuffix(" s por pessoa")
        self.sticker_wait.setSpecialValueText("sem limite")
        self.sticker_wait.setAccessibleName("Intervalo entre sons de figurinha")
        self.sticker_wait.setToolTip("Figurinhas são de graça e podem vir em rajada. Depois de um som, as figurinhas\n"
                                     "da mesma pessoa esperam esse tempo para tocar de novo. 0 = sem limite.")
        sticker_label = QLabel("Figurinhas: um som a cada")
        sticker_label.setToolTip(self.sticker_wait.toolTip())
        bar2.addWidget(sticker_label)
        bar2.addWidget(self.sticker_wait)
        bar2.addStretch(1)

        # ---- lista de presentes
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar na lista")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Buscar presente")
        self._search_icon = QAction(qta.icon("mdi6.magnify"), "", self.search)
        self.search.addAction(self._search_icon, QLineEdit.LeadingPosition)
        self.only_sound = QCheckBox("Só com som")
        self.fetch_catalog = QToolButton()
        self.fetch_catalog.setToolTip("Pedir a lista de presentes ao TikTok de novo (precisa estar conectado)")
        self.fetch_catalog.setAccessibleName("Pedir a lista de presentes ao TikTok")
        self.list = QListWidget()
        self.list.setAccessibleName("Presentes")
        self.list.setIconSize(QSize(28, 28))
        self.list.setUniformItemSizes(True)
        empty = QLabel("Nenhum presente conhecido ainda.\n\nAo conectar numa live, o programa pede a lista de "
                       "presentes ao TikTok, e cada presente que chega também entra aqui. Se a lista não vier, "
                       "o Log do Sistema diz o motivo; o botão ao lado da busca pede de novo.")
        empty.setObjectName("muted")
        empty.setAlignment(Qt.AlignCenter)
        empty.setWordWrap(True)
        holder = QWidget()
        self.list_stack = QStackedLayout(holder)
        self.list_stack.addWidget(empty)
        self.list_stack.addWidget(self.list)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.only_sound)
        filters.addWidget(self.fetch_catalog)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        left.addLayout(filters)
        left.addWidget(holder, 1)
        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setFixedWidth(360)

        # ---- editor do presente escolhido
        self.gift_icon = QLabel()
        self.gift_icon.setFixedSize(64, 64)
        self.gift_name = QLabel()
        self.gift_name.setObjectName("appTitle")
        self.gift_info = QLabel()
        self.gift_info.setObjectName("muted")
        self.sound_label = QLabel()
        self.sound_label.setWordWrap(True)
        self.upload = QPushButton("Enviar áudio…")
        self.upload.setObjectName("primary")
        self.from_library = QToolButton()
        self.from_library.setText("Da biblioteca")
        self.from_library.setPopupMode(QToolButton.InstantPopup)
        self.from_library.setMenu(QMenu(self.from_library))
        self.from_library.menu().aboutToShow.connect(self._fill_library_menu)
        self.listen = QPushButton("Ouvir")
        self.remove = QPushButton("Remover som")
        self.rule_enabled = QCheckBox("Ativo")
        self.rule_volume = _slider(100)
        self.rule_volume.setAccessibleName("Volume deste som")
        self.rule_volume_label = QLabel()
        self.rule_volume_label.setObjectName("muted")
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(self.gift_icon)
        names = QVBoxLayout()
        names.setSpacing(2)
        names.addWidget(self.gift_name)
        names.addWidget(self.gift_info)
        head.addLayout(names, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        for widget in (self.upload, self.from_library, self.listen, self.remove):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        volume_row = QHBoxLayout()
        volume_row.setSpacing(10)
        volume_row.addWidget(self.rule_enabled)
        volume_row.addSpacing(10)
        volume_row.addWidget(QLabel("Volume deste som"))
        volume_row.addWidget(self.rule_volume)
        volume_row.addWidget(self.rule_volume_label)
        volume_row.addStretch(1)
        hint = QLabel("O som toca assim que o presente é enviado; numa sequência, toca uma vez, no começo. "
                      "Só os presentes da sua live tocam (não os do adversário).")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        editor = QVBoxLayout()
        editor.setContentsMargins(0, 0, 0, 0)
        editor.setSpacing(14)
        editor.addLayout(head)
        editor.addWidget(self.sound_label)
        editor.addLayout(buttons)
        editor.addLayout(volume_row)
        editor.addWidget(hint)
        editor.addStretch(1)
        editor_box = QWidget()
        editor_box.setLayout(editor)
        choose = QLabel("Escolha um presente na lista para definir o som dele.")
        choose.setObjectName("muted")
        choose.setAlignment(Qt.AlignCenter)
        right_holder = QWidget()
        self.editor_stack = QStackedLayout(right_holder)
        self.editor_stack.addWidget(choose)
        self.editor_stack.addWidget(editor_box)

        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(left_box)
        body.addWidget(right_holder, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(bar)
        layout.addLayout(bar2)
        layout.addLayout(body, 1)

        self.back.clicked.connect(self.back_requested)
        self.tts_button.clicked.connect(self.tts_requested)
        self.overlay_button.clicked.connect(self.overlay_requested)
        self.enabled.toggled.connect(self._settings_changed)
        self.overlap.toggled.connect(self._settings_changed)
        self.repeat.toggled.connect(self._settings_changed)
        self.sticker_wait.valueChanged.connect(self._settings_changed)
        self.volume.valueChanged.connect(self._settings_changed)
        self.stop.clicked.connect(self.player.stop_all)
        self.library_button.clicked.connect(self._open_library)
        self.sync_button.clicked.connect(self.sync_requested)
        self.fetch_catalog.clicked.connect(self.catalog_requested)
        self.search.textChanged.connect(self.reload)
        self.only_sound.toggled.connect(self.reload)
        self.list.currentItemChanged.connect(lambda *_: self._show_selected())
        self.upload.clicked.connect(self._upload)
        self.listen.clicked.connect(self._listen)
        self.remove.clicked.connect(self._remove)
        self.rule_enabled.toggled.connect(self._rule_changed)
        self.rule_volume.valueChanged.connect(self._rule_changed)
        images.ready.connect(self._image_ready)
        self._update_labels()
        self.set_palette(palette)

    # ------------------------------------------------------------- lista
    def catalog_changed(self) -> None:
        self._dirty = True
        self._catalog_timer.start()
        if self.isVisible():
            self.reload()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._dirty:
            self.reload()

    def reload(self) -> None:
        self._dirty = False
        current = self.selected_id()
        terms = fold(self.search.text()).split()
        gifts = [g for g in self.store.gifts()
                 if (not terms or all(t in fold(f"{g.name} {g.gift_id}") for t in terms))
                 and (not self.only_sound.isChecked() or self.store.rule(g.gift_id))]
        self.list.blockSignals(True)
        self.list.clear()
        for gift in gifts:
            item = QListWidgetItem(self._item_text(gift))
            item.setData(Qt.UserRole, gift.gift_id)
            item.setIcon(self._icon(gift))
            if self.store.rule(gift.gift_id):
                item.setForeground(QColor(self._p.accent))
            self.list.addItem(item)
            if gift.gift_id == current:
                self.list.setCurrentItem(item)
        if not self.store.gift_count():
            hint = QListWidgetItem("Conecte numa live para ver os presentes.")
            hint.setToolTip("Ao conectar, o programa pede a lista de presentes ao TikTok.")
            hint.setFlags(Qt.NoItemFlags)
            hint.setForeground(QColor(self._p.muted))
            self.list.addItem(hint)
        self.list.blockSignals(False)
        total = self.store.gift_count()
        with_sound = len(self.store.settings.rules)
        self.summary.setText(f"{total} {'presente' if total == 1 else 'presentes'} conhecidos · "
                             f"{with_sound} com som")
        self.list_stack.setCurrentIndex(1)
        self._show_selected()

    def _item_text(self, gift: KnownGift) -> str:
        if gift.gift_id in SPECIAL:
            return f"{gift.name}  ·  evento{'  ♪' if self.store.rule(gift.gift_id) else ''}"
        if is_sticker(gift.gift_id):
            return f"{gift.name}{'  ♪' if self.store.rule(gift.gift_id) else ''}"
        price = f"{format_int(gift.coins)} {'moeda' if gift.coins == 1 else 'moedas'}" if gift.coins else "preço ?"
        sound = "  ♪" if self.store.rule(gift.gift_id) else ""
        return f"{one_line(gift.name) or f'Presente #{gift.gift_id}'}  ·  {price}{sound}"

    def _icon(self, gift: KnownGift) -> QIcon:
        if gift.gift_id in SPECIAL:
            return qta.icon(SPECIAL[gift.gift_id][1], color=self._p.accent)
        key = image_key(gift.gift_id, gift.image_url)
        if key in self._icons:
            return self._icons[key]
        image = self.images.image(key, gift.image_url) if key else None
        if image is None:
            return qta.icon("mdi6.sticker-emoji" if is_sticker(gift.gift_id) else "mdi6.gift-outline",
                            color=self._p.muted)
        self._icons[key] = QIcon(QPixmap.fromImage(image))
        return self._icons[key]

    def _image_ready(self, key: str, image: QImage) -> None:
        self._icons[key] = QIcon(QPixmap.fromImage(image))
        for row in range(self.list.count()):
            item = self.list.item(row)
            gift = self.store.catalog.get(item.data(Qt.UserRole))
            if gift and image_key(gift.gift_id, gift.image_url) == key:
                item.setIcon(self._icons[key])
        if self.selected_id() and self._gift_key(self.selected_id()) == key:
            self._show_selected()

    def _gift_key(self, gift_id: int) -> str | None:
        gift = self.store.catalog.get(gift_id)
        return image_key(gift.gift_id, gift.image_url) if gift else None

    def selected_id(self) -> int | None:
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def select(self, gift_id: int) -> None:
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.UserRole) == gift_id:
                self.list.setCurrentRow(row)

    # ------------------------------------------------------------ editor
    def _show_selected(self) -> None:
        gift = self.store.catalog.get(self.selected_id()) if self.selected_id() else None
        self.editor_stack.setCurrentIndex(1 if gift else 0)
        if gift is None:
            return
        icon = self._icon(gift)
        sizes = icon.availableSizes()
        pixmap = icon.pixmap(sizes[0] if sizes else QSize(64, 64)) if sizes else icon.pixmap(QSize(64, 64))
        self.gift_icon.setPixmap(pixmap.scaled(QSize(56, 56), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.gift_name.setText(one_line(gift.name) or f"Presente #{gift.gift_id}")
        price = f"{format_int(gift.coins)} moedas" if gift.coins else "preço não informado"
        seen = "já chegou numa live sua" if gift.seen_at else "do catálogo do TikTok"
        self.gift_info.setText(SPECIAL[gift.gift_id][2] if gift.gift_id in SPECIAL
                               else "Figurinha que já apareceu na sua live." if is_sticker(gift.gift_id)
                               else f"ID {gift.gift_id} · {price} · {seen}")
        rule = self.store.rule(gift.gift_id)
        exists = bool(rule) and self.store.path(rule).exists()
        if rule is None:
            self.sound_label.setText("Sem som. Envie um áudio seu ou escolha um da biblioteca.")
        elif not exists:
            self.sound_label.setText(f"O arquivo {Path(rule.file).name} não foi encontrado. Escolha outro áudio.")
        else:
            self.sound_label.setText(f"Som: {Path(rule.file).name}")
        for widget in (self.listen, self.remove, self.rule_enabled, self.rule_volume):
            widget.setEnabled(rule is not None)
        self.listen.setEnabled(exists)
        for widget in (self.rule_enabled, self.rule_volume):
            widget.blockSignals(True)
        self.rule_enabled.setChecked(rule.enabled if rule else True)
        self.rule_volume.setValue(rule.volume if rule else 100)
        for widget in (self.rule_enabled, self.rule_volume):
            widget.blockSignals(False)
        self._update_labels()

    def _update_labels(self) -> None:
        self.volume_label.setText(f"{self.volume.value()}%")
        self.rule_volume_label.setText(f"{self.rule_volume.value()}%")

    def _upload(self) -> None:
        gift_id = self.selected_id()
        if gift_id is None:
            return
        name, _ = QFileDialog.getOpenFileName(self, "Escolher áudio", str(Path.home()),
                                              "Áudios (*.mp3 *.wav *.ogg *.flac *.opus)")
        if name:
            self.use_audio(gift_id, Path(name))

    def use_audio(self, gift_id: int, source: Path) -> bool:
        try:
            relative = self.store.import_audio(source)
        except (OSError, ValueError) as ex:
            self._log("error", f"Áudio não adicionado: {getattr(ex, 'strerror', None) or ex}.")
            return False
        old = self.store.rule(gift_id)
        self.store.set_sound(gift_id, relative, old.volume if old else 100)
        self.player.forget(self.store.folder / relative)
        self._changed()
        self._log("info", f"Som definido para {self.gift_name.text() or gift_id}: {Path(relative).name}.")
        return True

    def _fill_library_menu(self) -> None:
        menu = self.from_library.menu()
        menu.clear()
        for old in getattr(self, "_submenus", []):
            old.deleteLater()
        self._submenus: list[QMenu] = []        # referência própria: senão o submenu é apagado na hora
        files = self.store.library()
        if not files:
            none = menu.addAction("A biblioteca está vazia")
            none.setEnabled(False)
        folders: dict[str, QMenu] = {}
        for path in files[:300]:
            parts = path.relative_to(self.store.library_folder).parts
            target = menu
            if len(parts) > 1:                      # uma subpasta por menu: Meus áudios, Padrão…
                if parts[0] not in folders:
                    submenu = QMenu(parts[0], menu)
                    submenu.setIcon(qta.icon("mdi6.folder-music-outline", color=self._p.accent))
                    menu.addMenu(submenu)
                    folders[parts[0]] = submenu
                    self._submenus.append(submenu)
                target = folders[parts[0]]
            action = target.addAction("/".join(parts[1:]) if len(parts) > 1 else parts[0])
            action.triggered.connect(lambda _=False, p=path: self.selected_id() and
                                     self.use_audio(self.selected_id(), p))
        menu.addSeparator()
        menu.addAction("Abrir pasta da biblioteca").triggered.connect(self._open_library)

    def _listen(self) -> None:
        rule = self.store.rule(self.selected_id())
        if rule:
            self.player.play(self.store.path(rule), self.volume.value() / 100 * rule.volume / 100, now=True)

    def _remove(self) -> None:
        gift_id = self.selected_id()
        if gift_id is not None:
            self.store.remove_sound(gift_id)
            self._changed()

    def _rule_changed(self) -> None:
        rule = self.store.rule(self.selected_id())
        if rule:
            rule.enabled = self.rule_enabled.isChecked()
            rule.volume = self.rule_volume.value()
            self._update_labels()
            self._save_timer.start()

    def _settings_changed(self) -> None:
        settings = self.store.settings
        settings.enabled = self.enabled.isChecked()
        settings.overlap = self.player.overlap = self.overlap.isChecked()
        settings.repeat = self.repeat.isChecked()
        settings.sticker_wait = self.sticker_wait.value()
        settings.volume = self.volume.value()
        self._update_labels()
        self._save_timer.start()

    def _changed(self) -> None:
        self._save_timer.start()
        self.reload()

    def _open_library(self) -> None:
        try:
            self.store.library_folder.mkdir(parents=True, exist_ok=True)
        except OSError as ex:
            self._log("error", f"Não foi possível criar a pasta da biblioteca ({ex.strerror}).")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.library_folder)))

    def _save(self) -> None:
        try:
            self.store.save()
        except OSError as ex:
            self._log("error", f"Não foi possível salvar as interações ({ex.strerror or ex}).")

    def _save_catalog(self) -> None:
        try:
            self.store.save_catalog()
        except OSError as ex:
            self._log("warning", f"Não foi possível salvar a lista de presentes ({ex.strerror or ex}).")

    def flush(self) -> None:
        for timer, action in ((self._save_timer, self._save), (self._catalog_timer, self._save_catalog)):
            if timer.isActive():
                timer.stop()
                action()

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self.tts_button.setIcon(qta.icon("mdi6.account-voice", color=palette.accent))
        self.overlay_button.setIcon(qta.icon("mdi6.monitor-star", color=palette.accent))
        self._search_icon.setIcon(qta.icon("mdi6.magnify", color=palette.muted))
        self.upload.setIcon(qta.icon("mdi6.upload", color=palette.on_accent))
        self.from_library.setIcon(qta.icon("mdi6.music-box-multiple-outline", color=palette.accent))
        self.listen.setIcon(qta.icon("mdi6.play", color=palette.accent))
        self.stop.setIcon(qta.icon("mdi6.stop", color=palette.error))
        self.library_button.setIcon(qta.icon("mdi6.folder-music-outline", color=palette.accent))
        self.sync_button.setIcon(qta.icon("mdi6.cloud-download-outline", color=palette.accent))
        self.fetch_catalog.setIcon(qta.icon("mdi6.refresh", color=palette.accent))
        self.from_library.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.reload()
