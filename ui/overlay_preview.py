"""Prévia do overlay dentro do programa: a mesma página que vai para a live, com dados de exemplo.

Tem um servidor próprio, numa porta qualquer e só enquanto a tela está aberta. Assim a prévia funciona
com o overlay desligado e os exemplos nunca aparecem na live."""
from __future__ import annotations

import random
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from services.battle_series import BattleSeries
from services.gift_jar import GiftJar
from services.overlay import OverlayServer, example_alerts, example_battle, example_state
from services.paths import resource_path
from ui.webview2 import WebView2

FREE_AFTER = 20_000              # sem a tela aberta por esse tempo, fecha o navegador e libera a memória


def fit(size: QSize, area: QRect) -> QRect:
    """O maior retângulo com a proporção de `size`, no meio de `area`."""
    result = QRect(area.topLeft(), size.scaled(area.size(), Qt.KeepAspectRatio))
    result.moveCenter(area.center())
    return result


JAR_EXAMPLES = [("", 1), ("a", 1), ("b", 1), ("c", 5), ("d", 10), ("e", 30), ("f", 99), ("g", 199), ("h", 500), ("i", 1000)]


class OverlayPreview(QFrame):
    def __init__(self, config, data_folder: Path, on_log, parent=None):
        super().__init__(parent)
        self.setObjectName("preview")
        self.setStyleSheet("QFrame#preview { background: #05070d; border-radius: 10px; }")
        self.setMinimumSize(220, 160)
        self._config, self._data, self._log = config, data_folder, on_log
        self.server = OverlayServer()
        self.view, self.background, self.gift_image = "tudo", "live", ""
        self._size = QSize(1080, 1920)
        self._web: WebView2 | None = None
        self._host: QWidget | None = None
        self._unavailable = not (WebView2.supported() and QGuiApplication.platformName() == "windows")
        self._pages = 0                      # páginas que já se ligaram ao servidor
        self._jar_shape: tuple = ()
        self._next_alert, self._alert_index = 0.0, 0
        self.jar_samples: list[tuple[str, int]] = []      # (imagem, moedas) de presentes de verdade, para o pote
        self._jar, self._next_gift = GiftJar(), 0.0
        self._battle, self._next_point, self._points_left = example_battle(), 0.0, 14
        self._series = BattleSeries()
        self._series.mine = 1

        self.message = QLabel(alignment=Qt.AlignCenter)
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #C9D3E3;")
        self.browser = QPushButton("Ver no navegador")
        self.browser.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.url())))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addStretch(1)
        layout.addWidget(self.message)
        layout.addWidget(self.browser, 0, Qt.AlignHCenter)
        layout.addStretch(1)

        self._ticker = QTimer(self, interval=250)
        self._ticker.timeout.connect(self._tick)
        self._free_timer = QTimer(self, singleShot=True, interval=FREE_AFTER)
        self._free_timer.timeout.connect(self.release)
        self._say()

    # ---------------------------------------------------------------- conteúdo
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.port}/{self.view}"

    def show_view(self, view: str, width: int, height: int) -> None:
        changed, self.view, self._size = view != self.view, view, QSize(width, height)
        self._place()
        if changed and self._web is not None:
            self._web.navigate(self.url())

    def refresh(self) -> None:
        """Alguma opção mudou: a página já aberta se atualiza na hora."""
        if self.server.running:
            self.server.set_state({**example_state(self._config, self._battle, (self._series.mine, self._series.theirs)), "fundo": self.background})
            shape = (self._config.overlay_jar_size, self._config.overlay_jar_full)
            if shape != self._jar_shape:                 # o tamanho ou o jeito de encher mudou: refaz a pilha
                self._jar_shape = shape
                self._jar.fit(self._config)
                if shape[1] == "transbordar":            # já começa quase na borda, para ver transbordar logo
                    self._jar.almost_full(self.jar_samples or JAR_EXAMPLES, self._config)
                self.server.set_jar(self._jar.snapshot(self._config))

    def set_background(self, name: str) -> None:
        self.background = name
        self.refresh()

    def play_alert(self) -> str:
        """Mostra o próximo alerta de exemplo e devolve o tipo dele."""
        alerts = example_alerts(self._config, self.gift_image)
        chosen = alerts[self._alert_index % len(alerts)]
        self.server.alert(chosen)
        self._alert_index += 1
        self._next_alert = time.monotonic() + self._config.overlay_alert_seconds + 1.5
        return chosen["kind"]

    def show_jar_notice(self) -> None:
        """O "Pote cheio!" com o texto, a fonte e a cor de agora."""
        self.server.jar_notice()

    def react(self, data: dict) -> None:
        self.server.react(data)

    def end_battle(self) -> None:
        """O resultado da batalha de exemplo; depois começa outra."""
        if self._battle.my_score == self._battle.opponent_score:
            self._battle = replace(self._battle, my_score=self._battle.my_score + 10)
        self._battle = replace(self._battle, phase="end")
        self._series.follow(self._battle, self._config.overlay_battle_best_of)
        self._next_point = time.monotonic() + 5
        self.refresh()

    def _score(self) -> None:
        """A batalha de exemplo anda: ora um lado marca, ora o outro."""
        battle, now = self._battle, time.monotonic()
        if battle.phase == "end":
            self._points_left = 14
            self._battle = example_battle(0, 0, number=int(now))
            self._series.follow(replace(self._battle, phase="start"), self._config.overlay_battle_best_of)
        elif not self._points_left:
            self.end_battle()
            return
        else:
            self._points_left -= 1
            points = random.choice((1, 5, 10, 30, 99, 199))
            mine = random.random() < .5
            self._battle = replace(battle, phase="score", my_score=battle.my_score + points * mine,
                                   opponent_score=battle.opponent_score + points * (not mine))
        self._next_point = now + random.uniform(.7, 1.8)
        self.refresh()

    def _tick(self) -> None:
        if self.server.joined != self._pages:            # página recém-aberta: mostra um alerta logo
            self._pages = self.server.joined
            self._next_alert = time.monotonic() + .5
        elif self._pages and time.monotonic() >= self._next_alert:
            self.play_alert()
        if self.view == "batalha" and self._pages and time.monotonic() >= self._next_point:
            self._score()
        if self.view == "pote" and self._pages and time.monotonic() >= self._next_gift:
            image, coins = random.choice(self.jar_samples or JAR_EXAMPLES)
            messages = self._jar.add(image, coins, random.choice((1, 1, 2, 5)) if coins < 30 else 1, self._config)
            self.server.drop(messages, self._jar.snapshot(self._config))
            self._next_gift = time.monotonic() + (5 if any(m["full"] for m in messages) else .45)

    # --------------------------------------------------------------- navegador
    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._free_timer.stop()
        if not self.server.running:
            try:
                self.server.start(0)
            except OSError as ex:
                self._unavailable = True
                self._log("error", f"Prévia do overlay: {ex.strerror or ex}.")
                self._say()
                return
        self.refresh()
        self._ticker.start()
        if self._web is not None:
            self._web.show(True)
        elif not self._unavailable:
            QTimer.singleShot(0, self, self._open)       # depois que a tela já tem tamanho

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._ticker.stop()
        if self._web is not None:
            self._web.show(False)
        self._free_timer.start()

    def _open(self) -> None:
        if self._web is not None or not self.isVisible() or not self.server.running:
            return
        self._host = QWidget(self)
        self._host.setAttribute(Qt.WA_DontCreateNativeAncestors)
        self._host.setAttribute(Qt.WA_NativeWindow)
        self._place()
        self._say()
        size = self._pixels()
        self._web = WebView2(resource_path("assets/webview2/WebView2Loader.dll"), self._data, self._opened, self._failed)
        self._web.start(int(self._host.winId()), self.url(), size.width(), size.height())

    def _opened(self) -> None:
        self.message.hide()
        self._host.show()
        self._web.show(self.isVisible())
        self._place()

    def _failed(self, reason: str) -> None:
        self._unavailable = True
        self._web = None
        self._log("warning", f"A prévia do overlay não abriu dentro do programa ({reason}); use Ver no navegador.")
        self._say()

    def _say(self) -> None:
        self.message.show()
        self.browser.setVisible(self._unavailable)
        self.message.setText("A prévia aqui dentro precisa do Microsoft Edge WebView2, que não foi encontrado neste "
                             "computador. Você pode ver a mesma prévia no navegador." if self._unavailable
                             else "Abrindo a prévia…")

    def _pixels(self) -> QSize:
        return (self._host.size() * self.devicePixelRatioF()).expandedTo(QSize(1, 1))

    def _place(self) -> None:
        if self._host is None:
            return
        self._host.setGeometry(fit(self._size, self.rect().adjusted(8, 8, -8, -8)))
        if self._web is not None:
            size = self._pixels()
            self._web.resize(size.width(), size.height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place()

    def release(self) -> None:
        """Fecha o navegador e o servidor da prévia."""
        self._free_timer.stop()
        self._ticker.stop()
        if self._web is not None:
            self._web.close()
            self._web = None
        if self._host is not None:
            self._host.deleteLater()
            self._host = None
        self.server.stop()
