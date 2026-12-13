"""Drag-and-Drop Anything Feeder for 鲸鲸 ("万物皆可投喂大肥鱼"!).

Drop any image, code file, error log, markdown/txt/json/csv, Word .docx, or raw text
straight onto 鲸鲸 on the desktop -> she chomps it happily and summarizes / debugs / roasts it!
Zero extra third-party dependencies (uses Pillow + stdlib zipfile/xml).
"""
from __future__ import annotations

import base64
import io
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
TEXT_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".log", ".csv", ".tsv", ".html", ".htm", ".css",
    ".sql", ".c", ".cpp", ".h", ".hpp", ".cs", ".java", ".go", ".rs", ".sh",
    ".bat", ".ps1", ".xml", ".env",
}


@dataclass
class DroppedSnack:
    kind: str           # 'image' | 'text_file' | 'docx' | 'raw_text' | 'unsupported'
    title: str          # Friendly display name (filename or snippet)
    text_content: str = ""
    image_b64: str = ""
    note: str = ""


def _read_text_smart(path: Path, max_chars: int = 4500) -> str:
    raw = path.read_bytes()[:120_000]
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)[:max_chars]
        except Exception:
            continue
    return ""


def _read_docx_text(path: Path, max_chars: int = 4500) -> str:
    """Zero-dependency pure stdlib Word .docx paragraph extractor."""
    try:
        with zipfile.ZipFile(path, "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paras: list[str] = []
        for p in root.findall(".//w:p", ns):
            runs = [t.text for t in p.findall(".//w:t", ns) if t.text]
            if runs:
                paras.append("".join(runs))
            if sum(len(x) for x in paras) >= max_chars:
                break
        return "\n".join(paras)[:max_chars]
    except Exception:
        return ""


def _read_pdf_text(path: Path, max_chars: int = 4500) -> str:
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(str(path))
            chunks = []
            for page in reader.pages[:6]:
                chunks.append(page.extract_text() or "")
                if sum(len(c) for c in chunks) >= max_chars:
                    break
            return "\n".join(chunks).strip()[:max_chars]
        except Exception:
            continue
    try:
        import fitz  # PyMuPDF

        with fitz.open(str(path)) as doc:
            chunks = [doc[i].get_text() for i in range(min(6, len(doc)))]
        return "\n".join(chunks).strip()[:max_chars]
    except Exception:
        return ""


def _encode_image_b64(path: Path, max_side: int = 1024, quality: int = 78) -> str:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if max(w, h) > max_side:
        sc = max_side / float(max(w, h))
        im = im.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def parse_dropped_file(path: Path) -> DroppedSnack:
    if not path.exists() or not path.is_file():
        return DroppedSnack("unsupported", path.name, note="这不是一个可读取的文件哦~")
    ext = path.suffix.lower()

    if ext in IMAGE_EXTS:
        try:
            b64 = _encode_image_b64(path)
            return DroppedSnack("image", path.name, image_b64=b64)
        except Exception as exc:
            return DroppedSnack("unsupported", path.name, note=f"这张图片啃不动啦：{exc}")

    if ext == ".docx":
        txt = _read_docx_text(path)
        if txt.strip():
            return DroppedSnack("docx", path.name, text_content=txt)
        return DroppedSnack("unsupported", path.name, note="这个 Word 文档里好像没读出文字内容~")

    if ext == ".pdf":
        txt = _read_pdf_text(path)
        if txt.strip():
            return DroppedSnack("text_file", path.name, text_content=txt)
        return DroppedSnack("unsupported", path.name, note="这份 PDF 好像是纯扫描图片，截图或拖图片给本鲸看更准哦！")

    if ext in TEXT_EXTS or path.stat().st_size <= 256 * 1024:
        txt = _read_text_smart(path)
        if txt.strip() and "\x00" not in txt[:500]:
            return DroppedSnack("text_file", path.name, text_content=txt)

    return DroppedSnack(
        "unsupported",
        path.name,
        note=f"呜哇，{path.name} 是二进制硬骨头本鲸咬不动！拖图片、代码、日志、Markdown、TXT 或 Word 给我就行~",
    )


def parse_dropped_text(raw_text: str) -> Optional[DroppedSnack]:
    t = (raw_text or "").strip()
    if not t:
        return None
    title = t.replace("\n", " ")[:36] + ("…" if len(t) > 36 else "")
    return DroppedSnack("raw_text", title, text_content=t[:4500])
