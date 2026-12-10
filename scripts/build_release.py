"""Build standalone, zero-Python-required Windows release artifacts for Big-feiyu (鲸鲸桌宠).

Outputs (into --out-dir, default ./dist_release):
  1. Big-feiyu-v1.0.0-Windows-Portable.zip  (instant-start --onedir folder bundle)
  2. Big-feiyu-v1.0.0-Windows-SingleApp.exe (single-file standalone desktop app)
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

VERSION = "1.1.0"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAIN_PY = PROJECT_ROOT / "main.py"
ICON_ICO = PROJECT_ROOT / "assets" / "jingjing.ico"
SPRITES_DIR = PROJECT_ROOT / "assets" / "sprites"

EXCLUDES = [
    # Heavy unused Qt modules
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2",
    "PySide6.QtSql", "PySide6.QtPrintSupport", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtDBus", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtSvg",
    "PySide6.QtSvgWidgets", "PySide6.QtTest", "PySide6.QtUiTools", "PySide6.QtXml",
    "PySide6.QtConcurrent", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.Qt3DCore",
    # Heavy scientific / unrelated libs
    "tkinter", "_tkinter", "unittest", "pydoc", "doctest", "test",
    "numpy", "scipy", "cv2", "matplotlib", "pandas", "torch", "IPython", "pytest",
]

VERSION_INFO_TEMPLATE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=(1, 1, 0, 0),
    prodvers=(1, 1, 0, 0),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '080404B0',
        [
          StringStruct('CompanyName', 'Big-feiyu Open Source'),
          StringStruct('FileDescription', '鲸鲸 · DeepSeek 蓝色大肥鱼 AI 桌面宠物'),
          StringStruct('FileVersion', '1.1.0.0'),
          StringStruct('InternalName', 'JingJingPet'),
          StringStruct('LegalCopyright', 'MIT License'),
          StringStruct('OriginalFilename', '鲸鲸桌宠.exe'),
          StringStruct('ProductName', 'Big-feiyu 鲸鲸桌宠'),
          StringStruct('ProductVersion', '1.1.0')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""


def _essential_qt_plugins() -> list[tuple[Path, str]]:
    """Explicitly collect minimal required Qt6 Windows plugins (works reliably with PySide6-Essentials)."""
    import PySide6

    plugins_root = Path(PySide6.__file__).resolve().parent / "plugins"
    wanted = [
        ("platforms/qwindows.dll", "PySide6/plugins/platforms"),
        ("styles/qmodernwindowsstyle.dll", "PySide6/plugins/styles"),
        ("imageformats/qico.dll", "PySide6/plugins/imageformats"),
        ("imageformats/qjpeg.dll", "PySide6/plugins/imageformats"),
        ("imageformats/qgif.dll", "PySide6/plugins/imageformats"),
        ("imageformats/qwebp.dll", "PySide6/plugins/imageformats"),
        ("tls/qschannelbackend.dll", "PySide6/plugins/tls"),
        ("tls/qcertonlybackend.dll", "PySide6/plugins/tls"),
    ]
    found: list[tuple[Path, str]] = []
    for rel, dest in wanted:
        src = plugins_root / rel
        if src.exists():
            found.append((src, dest))
    return found


def run_pyinstaller(mode: str, work_dir: Path, dist_dir: Path, ver_file: Path) -> Path:
    """Run PyInstaller in 'onedir' or 'onefile' mode cleanly."""
    app_name = "鲸鲸桌宠" if mode == "onedir" else f"Big-feiyu-v{VERSION}-Windows-SingleApp"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        f"--{mode}",
        "--name", app_name,
        "--icon", str(ICON_ICO),
        "--version-file", str(ver_file),
        "--distpath", str(dist_dir),
        "--workpath", str(work_dir / f"build_{mode}"),
        "--specpath", str(work_dir),
        "--add-data", f"{SPRITES_DIR}{os.pathsep}assets/sprites",
        "--add-data", f"{ICON_ICO}{os.pathsep}assets",
    ]
    for src, dest in _essential_qt_plugins():
        cmd.extend(["--add-binary", f"{src}{os.pathsep}{dest}"])
    for mod in EXCLUDES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(MAIN_PY))

    print(f"\n=== Building {mode} bundle ({app_name}) ===", flush=True)
    subprocess.run(cmd, check=True)
    return (dist_dir / app_name) if mode == "onedir" else (dist_dir / f"{app_name}.exe")


def zip_portable_dir(folder: Path, zip_out: Path) -> None:
    """Package the --onedir folder cleanly into a ready-to-unzip Windows portable archive."""
    readme_txt = (
        f"🐳 鲸鲸 · DeepSeek 蓝色大肥鱼 AI 桌面宠物 (Big-feiyu v{VERSION} 绿色免安装版)\r\n"
        "=====================================================================\r\n\r\n"
        "1. 无需安装 Python！解压后直接双击「鲸鲸桌宠.exe」即可在桌面领养鲸鲸。\r\n"
        "2. 单击鲸鲸：展开深海星环（喂白饭 / 偷拖图标 / 偷看屏幕 / 问剪贴板 / 25分番茄钟 / 今日日报）。\r\n"
        "3. 双击鲸鲸 或 按 Alt+J：呼出流式打字机聊天框，点「⚙」可配置 DeepSeek / Anthropic / Ollama。\r\n"
        "4. 真人原声语音包：将 .wav/.mp3 语音切片放入同目录 voice_clips/<pat|rice|pout|smug|cinema>/ 即可自动触发！\r\n"
        "5. 如 Windows Defender 首次弹出未知发布者提示，点击「更多信息」→「仍要运行」即可。\r\n\r\n"
        "开源主页与源码：https://github.com/WenNinghan/Big-feiyu\r\n"
    )
    (folder / "使用说明.txt").write_text(readme_txt, encoding="utf-8")

    # Strip unneeded Qt translation files to keep ZIP super lean (keep only zh_CN & en if present)
    trans_dir = folder / "_internal" / "PySide6" / "translations"
    if trans_dir.exists():
        for qm in trans_dir.glob("*.qm"):
            if not any(k in qm.name.lower() for k in ("zh_cn", "_en")):
                qm.unlink(missing_ok=True)

    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        root_name = f"Big-feiyu-v{VERSION}"
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                arc = f"{root_name}/{p.relative_to(folder).as_posix()}"
                zf.write(p, arc)
    mb = zip_out.stat().st_size / (1024 * 1024)
    print(f"Packaged portable ZIP: {zip_out} ({mb:.2f} MB)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, default=PROJECT_ROOT / "data" / "release_work")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "data" / "release_dist")
    args = parser.parse_args()

    work_dir = args.work_dir.resolve()
    out_dir = args.out_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    ver_file = work_dir / "version_info.txt"
    ver_file.write_text(VERSION_INFO_TEMPLATE.strip() + "\n", encoding="utf-8")

    # 1. Instant-start --onedir portable bundle -> ZIP
    onedir_path = run_pyinstaller("onedir", work_dir, out_dir, ver_file)
    zip_out = out_dir / f"Big-feiyu-v{VERSION}-Windows-Portable.zip"
    zip_portable_dir(onedir_path, zip_out)

    # 2. Single-file standalone desktop APP (.exe)
    onefile_exe = run_pyinstaller("onefile", work_dir, out_dir, ver_file)
    mb_single = onefile_exe.stat().st_size / (1024 * 1024)
    print(f"Built single-file APP: {onefile_exe} ({mb_single:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
