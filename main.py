"""Entry point for JingJing Desktop Pet (深海蓝鲸娘「鲸鲸」AI 桌面宠物)."""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
TMP_DIR = DATA_DIR / "tmp"
DATA_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

# Keep temp files neatly inside the app's local data/tmp directory
os.environ.setdefault("TEMP", str(TMP_DIR))
os.environ.setdefault("TMP", str(TMP_DIR))
os.environ.setdefault("PYTHONUTF8", "1")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _log(msg: str) -> None:
    try:
        with open(DATA_DIR / "app.log", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def main() -> int:
    from PySide6 import QtCore, QtNetwork, QtWidgets
    from src.pet_window import JingJingPetWindow

    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(
        QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("JingJingPet")
    app.setApplicationDisplayName("鲸鲸 · 深海蓝鲸娘 AI 桌宠")

    # Single-instance guard: double-clicking 鲸鲸桌宠.exe again summons & highlights existing pet
    server_name = "JingJingDesktopPetSingleInstanceV1"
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
