"""TikTok LIVE Monitor: ponto de entrada."""
from __future__ import annotations

import os
import sys
import threading

# Executável sem console: bibliotecas que escrevem em stdout/stderr não podem falhar.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from PySide6.QtCore import QTimer                       # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from services.app_log import logger, setup_file_log      # noqa: E402
from services.blacklist import Blacklist                # noqa: E402
from services.goals import GoalBoard                    # noqa: E402
from services.config_store import ConfigStore            # noqa: E402
from services.monitor import Monitor                     # noqa: E402
from services.paths import data_dir, resource_path       # noqa: E402
from services.secret_store import SecretStore
from services.updater import cleanup_previous            # noqa: E402
from ui.main_window import MainWindow, app_icon, show    # noqa: E402


def _preload() -> None:
    """Adianta o carregamento da TikTokLive para a primeira conexão ser rápida."""
    try:
        import TikTokLive  # noqa: F401
    except Exception:
        logger.exception("Falha ao carregar a TikTokLive")


def main() -> int:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TikTokLiveMonitor")
    app = QApplication(sys.argv)
    app.setApplicationName("TikTok LIVE Monitor")
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon(resource_path("assets/icon.ico")))
    try:
        folder = data_dir()
    except OSError as ex:
        QMessageBox.critical(None, "TikTok LIVE Monitor", f"Não foi possível criar a pasta de dados:\n{ex}")
        return 1
    setup_file_log(folder / "logs")
    cleanup_previous()                          # apaga o .exe antigo da última atualização
    sys.excepthook = lambda kind, value, trace: logger.error("Erro não tratado", exc_info=(kind, value, trace))

    history = folder / "historico_live"
    store = ConfigStore(folder / "config.json")
    monitor = Monitor(history)
    window = MainWindow(monitor, store, SecretStore(folder / "euler.key"), history,
                        Blacklist(folder / "blacklist.json"), GoalBoard(folder / "metas.json"))
    show(window)
    QTimer.singleShot(300, lambda: threading.Thread(target=_preload, daemon=True).start())
    code = app.exec()
    if window.restart_path:                     # atualização instalada: abre a versão nova
        from PySide6.QtCore import QProcess
        # Sem isto, o .exe novo herdaria a pasta temporária deste, que é apagada ao fechar.
        os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        QProcess.startDetached(window.restart_path, [])
    return code


if __name__ == "__main__":
    sys.exit(main())
