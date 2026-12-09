"""Entry point for JingJing Desktop Pet (深海蓝鲸娘「鲸鲸」AI 桌面宠物)."""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

IS_FROZEN = getattr(sys, "frozen", False)
PROJECT_ROOT = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
if not IS_FROZEN and str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("PYTHONUTF8", "1")
if IS_FROZEN:
    _qt_plugins = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT)) / "PySide6" / "plugins"
    if _qt_plugins.exists():
        os.environ["QT_PLUGIN_PATH"] = str(_qt_plugins)
        os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(_qt_plugins / "platforms")

from src.config import ASSETS_DIR, DATA_DIR

if not IS_FROZEN:
    TMP_DIR = DATA_DIR / "tmp"
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TEMP", str(TMP_DIR))
    os.environ.setdefault("TMP", str(TMP_DIR))


def _log(msg: str) -> None:
    try:
        with open(DATA_DIR / "app.log", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def main() -> int:
    from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets
    from src.pet_window import JingJingPetWindow

    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(
        QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("JingJingPet")
    app.setApplicationDisplayName("鲸鲸 · 深海蓝鲸娘 AI 桌宠")
    ico_path = ASSETS_DIR / "jingjing.ico"
    if ico_path.exists():
        app.setWindowIcon(QtGui.QIcon(str(ico_path)))

    # Single-instance guard: double-clicking 鲸鲸桌宠.exe again summons & highlights existing pet
    server_name = os.environ.get("JINGJING_IPC_NAME", "JingJingDesktopPetSingleInstanceV1")
    probe = QtNetwork.QLocalSocket()
    probe.connectToServer(server_name)
    if probe.waitForConnected(250):
        probe.write(b"SUMMON")
        probe.flush()
        probe.waitForBytesWritten(250)
        probe.disconnectFromServer()
        _log("Single-instance handoff -> summoned existing 鲸鲸.")
        return 0

    QtNetwork.QLocalServer.removeServer(server_name)
    ipc_server = QtNetwork.QLocalServer()
    ipc_server.listen(server_name)

    _log("Starting 鲸鲸桌宠 GUI...")
    pet = JingJingPetWindow()
    pet.show()
    _log("鲸鲸桌宠 started cleanly.")

    def _on_second_instance() -> None:
        sock = ipc_server.nextPendingConnection()
        if sock:
            sock.waitForReadyRead(200)
            sock.disconnectFromServer()
        pet.recall_home()
        pet.open_radial_menu()

    ipc_server.newConnection.connect(_on_second_instance)
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        tb = traceback.format_exc()
        (DATA_DIR / "crash.log").write_text(tb, encoding="utf-8")
        _log("CRASH:\n" + tb)
        raise
