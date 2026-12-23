# Gera um único executável: pyinstaller --noconfirm TikTokLiveMonitor.spec
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

import re
text = re.search(r'VERSION = "([^"]+)"', open("version.py", encoding="utf-8").read()).group(1)
VERSION = tuple(int(n) for n in (text.split(".") + ["0"] * 4)[:4])
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=VERSION, prodvers=VERSION),
    kids=[StringFileInfo([StringTable("041604B0", [
        StringStruct("FileDescription", "TikTok LIVE Monitor"), StringStruct("ProductName", "TikTok LIVE Monitor"),
        StringStruct("OriginalFilename", "TikTokLiveMonitor.exe"),
        StringStruct("FileVersion", text), StringStruct("ProductVersion", text)])]),
        VarFileInfo([VarStruct("Translation", [0x0416, 1200])])])

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[("assets/webview2/WebView2Loader.dll", "assets/webview2")],
    datas=[("assets/icon.ico", "assets"), ("assets/webview2/LICENSE.txt", "assets/webview2"),
           ("assets/overlay", "assets/overlay"), ("assets/sons", "assets/sons")] + collect_data_files("qtawesome"),
    hiddenimports=collect_submodules("TikTokLive") + collect_submodules("TikTokLiveProto")
    + collect_submodules("EulerApiSdk.api.tik_tok_live") + ["websockets.legacy.client", "python_socks"]
    + collect_submodules("comtypes"),
    excludes=["tkinter", "pytest", "IPython", "numpy", "PIL", "setuptools", "pkg_resources", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtTest", "PySide6.QtSql", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets"],
)
DROP = ("opengl32sw", "qt6quick", "qt6qml", "qt6opengl", "qt6pdf", "qt6virtualkeyboard", "translations",
        # O Windows 10/11 já traz o Universal C Runtime; a cópia do sistema é a correta.
        "api-ms-win-", "ucrtbase")
a.binaries = [item for item in a.binaries if not any(word in item[0].lower() for word in DROP)]
a.datas = [item for item in a.datas if "pyside6" not in item[0].lower() or "translations" not in item[0].lower()]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="TikTokLiveMonitor", console=False, upx=False,
          icon="assets/icon.ico", version=version)
