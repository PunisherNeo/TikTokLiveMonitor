"""Página "Leitura do chat": ler em voz alta as mensagens com um prefixo, escolher e ouvir as vozes."""
from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox,
                               QVBoxLayout)

from services.config_store import ConfigStore
from services.tts import TtsWorker, Voice, audience_text, piper_voice
from ui.theme import Palette

KIND_TEXT = {"windows": "voz do Windows", "piper": "voz neural (Piper)", "kokoro": "voz neural (Kokoro)",
             "google": "voz online"}
KIND_ORDER = {"google": 0, "piper": 1, "kokoro": 2, "windows": 3}
ICONS = {"windows": "mdi6.microsoft-windows", "piper": "mdi6.waveform", "kokoro": "mdi6.creation", "google": "mdi6.google-translate"}
NOTHING_TO_DOWNLOAD = ("windows", "google")


def _slider(low: int, high: int, value: int) -> QSlider:
    slider = QSlider(Qt.Horizontal)
    slider.setRange(low, high)
    slider.setValue(value)
    slider.setFixedWidth(170)
    return slider


class TtsPage(QFrame):
    back_requested = Signal()
    sounds_requested = Signal()                  # voltar para "Sons de presentes"
    stop_requested = Signal()

    def __init__(self, store: ConfigStore, worker: TtsWorker, palette: Palette, on_log, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.store = store
        self.worker = worker
        self._p = palette
        self._log = on_log
        self._voices: list[Voice] = []
        self._busy: dict[str, int] = {}          # voz baixando -> porcentagem
        config = store.config

        title = QLabel("Leitura do chat em voz alta")
        title.setObjectName("panelTitle")
        self.sounds = QPushButton("Sons de presentes")
        self.sounds.setToolTip("Voltar para os sons tocados quando chegam presentes")
        self.back = QPushButton("Voltar ao monitor")
        top = QHBoxLayout()
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.sounds)
        top.addWidget(self.back)

        # ---- configurações (esquerda)
        self.enabled = QCheckBox("Ler o chat em voz alta")
        self.enabled.setStyleSheet("font-weight: 600;")
        self.enabled.setChecked(config.tts_enabled)
        self.prefix = QLineEdit(config.tts_prefix)
        self.prefix.setMaxLength(10)
        self.prefix.setFixedWidth(80)
        self.prefix.setAccessibleName("Prefixo das mensagens lidas")
        self.prefix_hint = QLabel()
        self.prefix_hint.setObjectName("muted")
        self.prefix_hint.setWordWrap(True)
        self.read_name = QCheckBox("Falar o nome de quem escreveu (\"Ana disse: …\")")
        self.read_name.setChecked(config.tts_read_name)
        self.skip_blocked = QCheckBox("Não ler quem está na lista de alerta (pendente ou banido)")
        self.skip_blocked.setChecked(config.tts_skip_blocked)
        self.everyone = QCheckBox("Todo mundo")
        self.everyone.setChecked(config.tts_everyone)
        self.everyone.setToolTip("Desmarque para ler só alguns grupos. Suas próprias mensagens são sempre lidas.")
        self.followers = QCheckBox("Seguidores")
        self.followers.setChecked(config.tts_followers)
        self.superfans = QCheckBox("Super fãs")
        self.superfans.setChecked(config.tts_superfans)
        self.superfans.setToolTip("Quem tem a assinatura mensal da sua live")
        self.fans = QCheckBox("Fã-clube (Heart Me) a partir do nível")
        self.fans.setChecked(config.tts_fans)
        self.fans.setToolTip("Quem entrou no seu fã-clube com o presente Heart Me e está com o selo ativo.\n"
                             "Quem mandar um Heart Me durante a live entra na hora, no nível 1.")
        self.fan_level = QSpinBox()
        self.fan_level.setRange(1, 50)
        self.fan_level.setValue(config.tts_fan_level)
        self.fan_level.setAccessibleName("Nível mínimo no fã-clube")
        self.speed = _slider(50, 200, config.tts_speed)
        self.speed.setSingleStep(10)
        self.speed.setPageStep(10)
        self.speed.setAccessibleName("Velocidade da fala")
        self.speed_label = QLabel()
        self.volume = _slider(0, 100, config.tts_volume)
        self.volume.setAccessibleName("Volume da fala")
        self.volume_label = QLabel()
        self.max_chars = QSpinBox()
        self.max_chars.setRange(20, 500)
        self.max_chars.setSingleStep(10)
        self.max_chars.setValue(config.tts_max_chars)
        self.max_chars.setSuffix(" letras")
        self.max_chars.setToolTip("Mensagens maiores são cortadas")
        self.test_text = QLineEdit()
        self.test_text.setPlaceholderText("Escreva uma frase para testar")
        self.test_button = QPushButton("Falar")
        self.stop = QPushButton("Parar leitura")
        self.stop.setToolTip("Para o que está sendo lido e esquece as mensagens que estavam esperando")
        self.status = QLabel()
        self.status.setWordWrap(True)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("Prefixo"), 0, 0)
        prefix_row = QHBoxLayout()
        prefix_row.addWidget(self.prefix)
        prefix_row.addWidget(self.prefix_hint, 1)
        grid.addLayout(prefix_row, 0, 1)
        grid.addWidget(QLabel("Velocidade"), 1, 0)
        speed_row = QHBoxLayout()
        speed_row.addWidget(self.speed)
        speed_row.addWidget(self.speed_label)
        speed_row.addStretch(1)
        grid.addLayout(speed_row, 1, 1)
        grid.addWidget(QLabel("Volume"), 2, 0)
        volume_row = QHBoxLayout()
        volume_row.addWidget(self.volume)
        volume_row.addWidget(self.volume_label)
        volume_row.addStretch(1)
        grid.addLayout(volume_row, 2, 1)
        grid.addWidget(QLabel("Tamanho máximo"), 3, 0)
        size_row = QHBoxLayout()
        size_row.addWidget(self.max_chars)
        size_row.addStretch(1)
        grid.addLayout(size_row, 3, 1)
        test_row = QHBoxLayout()
        test_row.addWidget(self.test_text, 1)
        test_row.addWidget(self.test_button)

        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self.enabled)
        left.addLayout(grid)
        who = QGridLayout()
        who.setHorizontalSpacing(16)
        who.setVerticalSpacing(8)
        who_title = QLabel("Quem pode ser lido")
        who_title.setToolTip("Basta estar em um dos grupos marcados")
        who.addWidget(who_title, 0, 0)
        who.addWidget(self.everyone, 0, 1)
        who.addWidget(self.followers, 1, 0)
        who.addWidget(self.superfans, 1, 1)
        fans_row = QHBoxLayout()
        fans_row.addWidget(self.fans)
        fans_row.addWidget(self.fan_level)
        fans_row.addStretch(1)
        who.addLayout(fans_row, 2, 0, 1, 2)
        who.setColumnStretch(1, 1)
        left.addLayout(who)
        left.addWidget(self.read_name)
        left.addWidget(self.skip_blocked)
        test_title = QLabel("Testar a voz escolhida")
        test_title.setObjectName("statLabel")
        left.addSpacing(6)
        left.addWidget(test_title)
        left.addLayout(test_row)
        stop_row = QHBoxLayout()
        stop_row.addWidget(self.stop)
        stop_row.addStretch(1)
        left.addLayout(stop_row)
        left.addWidget(self.status)
        left.addStretch(1)
        inner = QFrame()
        inner.setObjectName("plain")
        inner.setStyleSheet("QFrame#plain { background: transparent; }")
        inner.setLayout(left)
        left_box = QScrollArea()                 # em janela baixa, rola em vez de espremer
        left_box.setWidget(inner)
        left_box.setWidgetResizable(True)
        left_box.setFrameShape(QFrame.NoFrame)
        left_box.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_box.setStyleSheet("QScrollArea { background: transparent; }")
        left_box.viewport().setAutoFillBackground(False)
        left_box.setFixedWidth(490)

        # ---- vozes (direita)
        voices_title = QLabel("Vozes em português do Brasil")
        voices_title.setObjectName("statLabel")
        self.voice_list = QListWidget()
        self.voice_list.setAccessibleName("Vozes disponíveis")
        self.voice_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.voice_list.setTextElideMode(Qt.ElideRight)              # texto longo termina em "…"
        self.voice_info = QLabel()
        self.voice_info.setObjectName("muted")
        self.voice_info.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(True)
        self.progress.hide()
        self.preview = QPushButton("Ouvir prévia")
        self.download = QPushButton("Baixar voz")
        self.remove = QPushButton("Remover")
        self.use = QPushButton("Usar esta voz")
        self.use.setObjectName("primary")
        buttons = QHBoxLayout()
        buttons.addWidget(self.preview)
        buttons.addWidget(self.download)
        buttons.addWidget(self.remove)
        buttons.addStretch(1)
        buttons.addWidget(self.use)
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(voices_title)
        right.addWidget(self.voice_list, 1)
        right.addWidget(self.voice_info)
        right.addWidget(self.progress)
        right.addLayout(buttons)

        body = QHBoxLayout()
        body.setSpacing(22)
        body.addWidget(left_box)
        body.addLayout(right, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(body, 1)

        self.back.clicked.connect(self.back_requested)
        self.sounds.clicked.connect(self.sounds_requested)
        for widget in (self.enabled, self.read_name, self.skip_blocked, self.everyone, self.followers, self.superfans,
                       self.fans):
            widget.toggled.connect(self._save)
        self.prefix.textChanged.connect(self._save)
        self.speed.valueChanged.connect(self._save)
        self.volume.valueChanged.connect(self._save)
        self.max_chars.valueChanged.connect(self._save)
        self.fan_level.valueChanged.connect(self._save)
        self.voice_list.currentItemChanged.connect(lambda *_: self._update_buttons())
        self.voice_list.itemDoubleClicked.connect(lambda _item: self.use_selected())
        self.preview.clicked.connect(self.preview_selected)
        self.download.clicked.connect(self.download_selected)
        self.remove.clicked.connect(self.remove_selected)
        self.use.clicked.connect(self.use_selected)
        self.test_button.clicked.connect(self.test)
        self.test_text.returnPressed.connect(self.test)
        self.stop.clicked.connect(self.stop_requested)
        worker.progress.connect(self._progress)
        worker.installed.connect(self._installed)
        worker.failed.connect(self._failed)
        worker.ready.connect(self._ready)
        self.set_palette(palette)
        self._update_labels()
        self.reload()

    # ------------------------------------------------------------ vozes
    def reload(self) -> None:
        selected = self.selected_key()
        # As de uso não comercial por último; antes, Google, Piper, Kokoro e Windows.
        self._voices = sorted(self.worker.voices(),
                              key=lambda v: (not v.commercial, KIND_ORDER[v.kind], v.name.casefold()))
        self.voice_list.blockSignals(True)
        self.voice_list.clear()
        for voice in self._voices:
            item = QListWidgetItem(self._item_text(voice))
            item.setData(Qt.UserRole, voice.key)
            item.setIcon(qta.icon(ICONS[voice.kind], color=self._p.accent if voice.installed else self._p.muted))
            if not voice.installed:
                item.setForeground(QColor(self._p.muted))
            item.setToolTip(self._describe(voice))
            self.voice_list.addItem(item)
        self.voice_list.blockSignals(False)
        self.select(selected or self.store.config.tts_voice or (self._voices[0].key if self._voices else ""))
        self._update_labels()

    def _item_text(self, voice: Voice) -> str:
        parts = [voice.name]
        if voice.gender:
            parts.append(voice.gender)
        parts.append(KIND_TEXT[voice.kind])
        if not voice.commercial:
            parts.append("uso não comercial")
        if voice.key in self._busy:
            parts.append(f"baixando {self._busy[voice.key]}%")
        elif voice.detail:
            parts.append(voice.detail)
        mark = "✓ " if voice.key == self.store.config.tts_voice else ""
        return mark + "  ·  ".join(parts)

    def _describe(self, voice: Voice) -> str:
        if voice.kind == "windows":
            return "Voz que já vem instalada no Windows. Funciona sem internet."
        if voice.kind == "google":
            return ("A voz do Google Tradutor. Não precisa baixar, mas só funciona com internet: cada mensagem lida é "
                    "enviada ao Google. Não é um serviço oficial para programas, então o Google pode limitar o uso; "
                    "tenha outra voz baixada de reserva.")
        if voice.kind == "kokoro":
            text = ("Voz neural Kokoro (licença Apache 2.0, uso comercial permitido), lida pelo sherpa-onnx. "
                    "As três vozes vêm num pacote só")
            text += ", já baixado: funciona sem internet." if voice.installed else \
                (f" ({voice.detail.split(' ')[0]} MB) e depois funcionam sem internet. Não há amostra online: "
                 "a prévia funciona depois de baixar.")
            return text
        if voice.source.startswith("Piper"):
            text = "Voz neural oficial do projeto Piper (licença MIT, uso comercial permitido)."
        else:
            text = f"Voz neural da comunidade ({voice.source}), no formato do Piper. Licença {voice.license}."
        if not voice.commercial:
            text += (" Atenção: essa licença não permite uso comercial (por exemplo, em lives que recebem "
                     "presentes) nem modificar a voz.")
        if voice.installed:
            return text + " Já baixada: funciona sem internet."
        return text + (f" É baixada uma vez ({voice.detail.split(' ')[0]} MB) e depois funciona sem internet. "
                       "\"Ouvir prévia\" toca a amostra publicada antes de baixar.")

    def voice(self, key: str | None = None) -> Voice | None:
        key = key or self.selected_key()
        return next((v for v in self._voices if v.key == key), None)

    def selected_key(self) -> str:
        item = self.voice_list.currentItem()
        return item.data(Qt.UserRole) if item else ""

    def select(self, key: str) -> None:
        for row in range(self.voice_list.count()):
            if self.voice_list.item(row).data(Qt.UserRole) == key:
                self.voice_list.setCurrentRow(row)
                self.voice_list.scrollToItem(self.voice_list.item(row))
                break
        self._update_buttons()

    def _update_buttons(self) -> None:
        voice = self.voice()
        busy = voice is not None and voice.key in self._busy
        self.preview.setEnabled(voice is not None and (voice.installed or voice.has_sample))
        self.preview.setToolTip("" if self.preview.isEnabled() or voice is None else
                                "Esta voz não tem amostra online: baixe para ouvir")
        self.download.setVisible(voice is not None and voice.kind not in NOTHING_TO_DOWNLOAD and not voice.installed)
        self.download.setEnabled(not busy)
        self.remove.setVisible(voice is not None and voice.kind not in NOTHING_TO_DOWNLOAD and voice.installed)
        self.use.setEnabled(voice is not None and not busy and voice.key != self.store.config.tts_voice)
        self.use.setText("Baixar e usar esta voz" if voice is not None and not voice.installed else "Usar esta voz")
        self.voice_info.setText(self._describe(voice) if voice else "")
        if busy:
            self.progress.setValue(self._busy[voice.key])
            self.progress.show()
        else:
            self.progress.hide()

    def preview_selected(self) -> None:
        voice = self.voice()
        if voice is not None:
            self.worker.preview(voice.key, self.speed.value() / 100, self.volume.value() / 100, voice.name)
            wait = " (leva alguns segundos)" if voice.kind == "kokoro" else ""
            self._status(f"Preparando a prévia da voz {voice.name}{wait}…")

    def _start_kokoro(self, voice: Voice) -> None:
        for other in self._voices:
            if other.kind == "kokoro":
                self._busy[other.key] = 0

    def download_selected(self) -> None:
        voice = self.voice()
        if voice is None or voice.installed or voice.key in self._busy:
            return
        if not voice.commercial and not self.confirm_non_commercial(voice):
            return
        self._busy[voice.key] = 0
        if voice.kind == "kokoro":
            self._start_kokoro(voice)
        self.worker.install(voice.key)
        self._status(f"Baixando a voz {voice.name}…")
        self._refresh_item(voice.key)
        self._update_buttons()

    def remove_selected(self) -> None:
        voice = self.voice()
        if voice is not None and voice.kind not in NOTHING_TO_DOWNLOAD and voice.installed:
            self.worker.remove(voice.key)

    def confirm_non_commercial(self, voice: Voice) -> bool:
        box = QMessageBox(QMessageBox.Warning, "Voz de uso não comercial",
                          f"A voz {voice.name} ({voice.source}) tem a licença {voice.license.split(':')[0]}, "
                          "que não permite uso comercial.", parent=self)
        box.setInformativeText("Lives que recebem presentes do TikTok podem contar como uso comercial. "
                               "Baixar mesmo assim?")
        yes = box.addButton("Baixar", QMessageBox.AcceptRole)
        cancel = box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is yes

    def use_selected(self) -> None:
        voice = self.voice()
        if voice is None:
            return
        if not voice.installed:
            self._use_after_download = voice.key
            self.download_selected()
            return
        self.store.config.tts_voice = voice.key
        self.store.save()
        self.reload()
        self._status(f"A leitura vai usar a voz {voice.name}.")

    def test(self) -> None:
        text = self.test_text.text().strip() or "Esta é a voz que vai ler o chat da sua live."
        key = self.store.config.tts_voice
        voice = self.voice(key)
        if voice is None or not voice.installed:
            self._status("Escolha uma voz (e clique em \"Usar esta voz\") antes de testar.", error=True)
            return
        self.worker.preview_text(key, text, self.speed.value() / 100, self.volume.value() / 100)

    # ------------------------------------------------------------ eventos do trabalhador
    def _progress(self, key: str, pct: int) -> None:
        if key.startswith("kokoro"):                   # um pacote só: a porcentagem vale para as três
            for other in [k for k in self._busy if k.startswith("kokoro")]:
                self._busy[other] = pct
                self._refresh_item(other)
        if key in self._busy:
            self._busy[key] = pct
            self._refresh_item(key)
            if key == self.selected_key():
                self.progress.setValue(pct)
                self.progress.show()

    def _installed(self, key: str) -> None:
        was_download = self._busy.pop(key, None) is not None
        self.reload()
        voice = self.voice(key)
        if voice is None:
            return
        if not voice.installed:
            self._status(f"A voz {voice.name} foi removida.")
            if self.store.config.tts_voice == key:
                self.store.config.tts_voice = ""
                self.store.save()
                self.reload()
            return
        if was_download:
            self._log("success", f"Voz {voice.name} baixada.")
            self._status(f"Voz {voice.name} baixada.")
            if getattr(self, "_use_after_download", "") == key:
                self._use_after_download = ""
                self.select(key)
                self.use_selected()

    def _ready(self, _path: str, _volume: float, tag: str) -> None:
        if tag == "preview":
            self._status("Tocando a prévia.")

    def _failed(self, message: str, tag: str) -> None:
        if tag in self._busy:
            self._busy.pop(tag, None)
            self.reload()
        if tag == "chat":
            return                                  # a janela registra no log
        self._status(f"Não foi possível: {message}.", error=True)

    def _refresh_item(self, key: str) -> None:
        voice = self.voice(key)
        for row in range(self.voice_list.count()):
            item = self.voice_list.item(row)
            if item.data(Qt.UserRole) == key and voice is not None:
                item.setText(self._item_text(voice))

    # ------------------------------------------------------------ configurações
    def _save(self) -> None:
        config = self.store.config
        config.tts_enabled = self.enabled.isChecked()
        config.tts_prefix = self.prefix.text().strip()
        config.tts_read_name = self.read_name.isChecked()
        config.tts_skip_blocked = self.skip_blocked.isChecked()
        config.tts_everyone = self.everyone.isChecked()
        config.tts_followers = self.followers.isChecked()
        config.tts_superfans = self.superfans.isChecked()
        config.tts_fans = self.fans.isChecked()
        config.tts_fan_level = self.fan_level.value()
        config.tts_speed = self.speed.value()
        config.tts_volume = self.volume.value()
        config.tts_max_chars = self.max_chars.value()
        self.store.save()
        self._update_labels()

    def _update_labels(self) -> None:
        prefix = self.prefix.text().strip()
        self.prefix_hint.setText(f"Lê só mensagens que começam com {prefix} (ex.: {prefix}boa noite)." if prefix
                                 else "Sem prefixo: lê todas as mensagens.")
        self.speed_label.setText(f"{self.speed.value() / 100:.1f}×".replace(".", ","))
        self.volume_label.setText(f"{self.volume.value()}%")
        config = self.store.config
        for widget in (self.followers, self.superfans, self.fans):
            widget.setEnabled(not config.tts_everyone)
        self.fan_level.setEnabled(config.tts_fans and not config.tts_everyone)
        voice = self.voice(config.tts_voice)
        if not config.tts_enabled:
            self._status("A leitura está desligada.")
        elif voice is None or not voice.installed:
            self._status("Escolha uma voz na lista ao lado para começar a ler.", error=True)
        elif not audience_text(config):
            self._status("Nenhum grupo marcado: só as suas próprias mensagens serão lidas.", error=True)
        else:
            who = "" if config.tts_everyone else f" Só {audience_text(config)}."
            self._status(f"Lendo o chat com a voz {voice.name}.{who}")

    def _status(self, text: str, error: bool = False) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {self._p.error if error else self._p.muted};")

    def set_palette(self, palette: Palette) -> None:
        self._p = palette
        self.back.setIcon(qta.icon("mdi6.arrow-left", color=palette.accent))
        self.sounds.setIcon(qta.icon("mdi6.music-note", color=palette.accent))
        self.preview.setIcon(qta.icon("mdi6.play-circle-outline", color=palette.accent))
        self.download.setIcon(qta.icon("mdi6.download", color=palette.accent))
        self.remove.setIcon(qta.icon("mdi6.delete-outline", color=palette.error))
        self.test_button.setIcon(qta.icon("mdi6.account-voice", color=palette.accent))
        self.stop.setIcon(qta.icon("mdi6.stop", color=palette.error))
        if self._voices:
            self.reload()
