"""High-precision sprite slicer, chroma-key alpha matter, spill suppressor & baseline aligner.

Processes:
1. Generated 2x2 chroma-green sprite sheets -> 12 razor-sharp transparent 512x512 PNGs
2. Official lossless character sheet -> canonical idle_happy, side_stand, back_view, and circular avatar.png
3. Outputs a visual QA contact sheet (checkerboard + dark backdrop) to inspect every sprite edge.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "assets" / "raw"
REF_DIR = PROJECT_ROOT / "assets" / "reference"
SPRITES_DIR = PROJECT_ROOT / "assets" / "sprites"
QA_DIR = PROJECT_ROOT / "data" / "qa"

CANVAS_SIZE = 512
TARGET_HEIGHT = 468   # Consistent character height inside 512x512
FOOT_BASELINE = 494   # Exact y-coordinate of feet across all grounded poses


def remove_chroma_green(bgr: np.ndarray) -> np.ndarray:
    """Closed-form chroma-green matting + edge despill returning crisp BGRA uint8."""
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    # Green excess: pure #00FF00 => ~1.0; blue/cyan hair, white lace, gold, skin => <= 0.02
    max_rb = np.maximum(r, b)
    g_ex = g - max_rb

    # Strict green background core mask (captures exterior & enclosed green holes between hair/legs)
    green_core = (g_ex > 0.24) & (g > 0.42)

    # Dilate slightly to identify the anti-aliased edge zone around green background
    kernel3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    edge_zone = cv2.dilate(green_core.astype(np.uint8), kernel3, iterations=1).astype(bool)

    # Compute continuous alpha in the edge zone
    lo, hi = 0.045, 0.34
    alpha = np.ones_like(g_ex, dtype=np.float32)
    alpha[green_core] = 0.0

    in_transition = edge_zone & (~green_core) & (g_ex > lo)
    t = np.clip((g_ex[in_transition] - lo) / (hi - lo), 0.0, 1.0)
    # Smoothstep for clean anti-aliased outline transition
    smooth_t = t * t * (3.0 - 2.0 * t)
    alpha[in_transition] = 1.0 - smooth_t

    # Remove tiny isolated transparent specks inside opaque character body (keep only real holes >= 20px)
    inv_mask = (alpha < 0.25).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(inv_mask, connectivity=8)
    for lbl in range(1, num_labels):
        if stats[lbl, cv2.CC_STAT_AREA] < 18:
            alpha[labels == lbl] = 1.0

    # Keep only main foreground connected component (removes stray compression specks in background)
    fg_mask = (alpha > 0.12).astype(np.uint8)
    num_fg, fg_labels, fg_stats, _ = cv2.connectedComponentsWithStats(fg_mask, connectivity=8)
    if num_fg > 1:
        # Keep components with area >= 120px (allows tiny detached ahoge tips if any, drops tiny noise)
        largest = 1 + int(np.argmax(fg_stats[1:, cv2.CC_STAT_AREA]))
        keep = np.zeros_like(fg_mask, dtype=bool)
        for lbl in range(1, num_fg):
            if lbl == largest or fg_stats[lbl, cv2.CC_STAT_AREA] >= 120:
                keep |= (fg_labels == lbl)
        alpha[~keep] = 0.0

    # Closed-form green spill removal & color unmixing in a 4px rim around transparency
    rim_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    near_trans = cv2.dilate((alpha < 0.95).astype(np.uint8), rim_kernel, iterations=1).astype(bool)

    r_out = r.copy()
    g_out = g.copy()
    b_out = b.copy()

    # Unmix premultiplied green on semi-transparent anti-aliased edge pixels
    semi = near_trans & (alpha > 0.04) & (alpha < 0.98)
    a_s = np.maximum(alpha[semi], 0.18)
    r_out[semi] = np.clip(r[semi] / a_s, 0.0, 1.0)
    b_out[semi] = np.clip(b[semi] / a_s, 0.0, 1.0)
    # Subtract (1 - alpha) * 1.0 green background and clamp against max(R, B)
    g_unmixed = (g[semi] - (1.0 - alpha[semi])) / a_s
    g_out[semi] = np.clip(np.minimum(g_unmixed, np.maximum(r_out[semi], b_out[semi]) * 1.02), 0.0, 1.0)

    # Despill residual green tint on opaque rim pixels (JPEG ringing around outlines)
    opaque_rim = near_trans & (alpha >= 0.98) & (g > max_rb)
    g_out[opaque_rim] = np.minimum(g_out[opaque_rim], np.maximum(r_out[opaque_rim], b_out[opaque_rim]) * 1.01)

    # Clean zero RGB where fully transparent
    zero_a = alpha < 0.02
    r_out[zero_a] = 0.0
    g_out[zero_a] = 0.0
    b_out[zero_a] = 0.0
    alpha[zero_a] = 0.0

    rgba = np.stack([
        (r_out * 255.0).round().astype(np.uint8),
        (g_out * 255.0).round().astype(np.uint8),
        (b_out * 255.0).round().astype(np.uint8),
        (alpha * 255.0).round().astype(np.uint8),
    ], axis=-1)
    return rgba


def remove_white_bg_floodfill(bgr: np.ndarray) -> np.ndarray:
    """Cleanly extract crisp character cutouts on pure white background (for official sheet)."""
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, w = rgb.shape[:2]

    # Build near-white mask
    is_bg_cand = (rgb[:, :, 0] >= 242) & (rgb[:, :, 1] >= 242) & (rgb[:, :, 2] >= 242)

    # Also treat the soft neutral gray floor shadow at the very bottom (below socks, sole level) as background
    bottom_band = np.zeros((h, w), dtype=bool)
    bottom_band[int(h * 0.945):, :] = True
    floor_shadow = bottom_band & (hsv[:, :, 1] < 40) & (hsv[:, :, 2] > 155)
    is_bg_cand = is_bg_cand | floor_shadow

    # Flood-fill from all 4 borders so interior white lace/apron/socks are 100% preserved!
    ff_mask = np.zeros((h + 2, w + 2), np.uint8)
    work = is_bg_cand.astype(np.uint8) * 255
    for x in range(w):
        if work[0, x] == 255:
            cv2.floodFill(work, ff_mask, (x, 0), 128)
        if work[h - 1, x] == 255:
            cv2.floodFill(work, ff_mask, (x, h - 1), 128)
    for y in range(h):
        if work[y, 0] == 255:
            cv2.floodFill(work, ff_mask, (0, y), 128)
        if work[y, w - 1] == 255:
            cv2.floodFill(work, ff_mask, (w - 1, y), 128)

    ext_bg = (work == 128)

    # Only clear the exterior-like pure-white cavity inside the curved ahoge loop at the very top (y < 8.5%)
    pure_white = (rgb[:, :, 0] >= 250) & (rgb[:, :, 1] >= 250) & (rgb[:, :, 2] >= 250) & (~ext_bg)
    num_w, w_labels, w_stats, w_cent = cv2.connectedComponentsWithStats(pure_white.astype(np.uint8), connectivity=4)
    for lbl in range(1, num_w):
        top_y = w_stats[lbl, cv2.CC_STAT_TOP]
        bot_y = top_y + w_stats[lbl, cv2.CC_STAT_HEIGHT]
        if bot_y < int(h * 0.095) and w_stats[lbl, cv2.CC_STAT_AREA] >= 30:
            ext_bg |= (w_labels == lbl)

    # Keep ONLY the single main character foreground component (eliminates stray border slivers & shadow specks!)
    fg = (~ext_bg).astype(np.uint8)
    num_fg, fg_labels, fg_stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if num_fg > 1:
        largest = 1 + int(np.argmax(fg_stats[1:, cv2.CC_STAT_AREA]))
        ext_bg = (fg_labels != largest)

    # Clean 1px anti-aliased edge feathering to remove any white outline halo on dark screens
    alpha = (~ext_bg).astype(np.float32)
    eroded = cv2.erode(alpha, np.ones((3, 3), np.uint8), iterations=1)
    rim = (alpha > 0.5) & (eroded < 0.5)
    lum = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]) / 255.0
    alpha[rim & (lum > 0.80)] = np.clip((1.0 - lum[rim & (lum > 0.80)]) / 0.22, 0.12, 1.0)

    rgba = np.dstack([rgb, (alpha * 255.0).round().astype(np.uint8)])
    return rgba


def place_on_canvas(
    rgba: np.ndarray,
    target_h: int = TARGET_HEIGHT,
    baseline_y: int = FOOT_BASELINE,
    center_mode: str = "grounded",
) -> Image.Image:
    """Tightly crop transparent RGBA sprite and place onto uniform 512x512 canvas."""
    alpha = rgba[:, :, 3]
    ys, xs = np.where(alpha > 15)
    if len(xs) == 0 or len(ys) == 0:
        raise ValueError("Empty sprite after matting!")

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    cropped = Image.fromarray(rgba[y0:y1, x0:x1], mode="RGBA")

    cw, ch = cropped.size
    # Scale to consistent height while never overflowing canvas width
    scale = min(target_h / ch, (CANVAS_SIZE - 18) / cw)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (0, 0, 0, 0))
    px = (CANVAS_SIZE - nw) // 2
    if center_mode == "center":
        py = (CANVAS_SIZE - nh) // 2
    else:
        py = baseline_y - nh
        if py < 6:
            py = 6
    canvas.alpha_composite(resized, (px, py))
    return canvas


def slice_2x2_sheet(sheet_path: Path, names: tuple[str, str, str, str], modes: dict[str, str]) -> None:
    bgr = cv2.imdecode(np.fromfile(str(sheet_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"Cannot read {sheet_path}")
    h, w = bgr.shape[:2]
    my, mx = h // 2, w // 2
    quads = [
        bgr[0:my, 0:mx],
        bgr[0:my, mx:w],
        bgr[my:h, 0:mx],
        bgr[my:h, mx:w],
    ]
    for q_bgr, name in zip(quads, names):
        rgba = remove_chroma_green(q_bgr)
        mode = modes.get(name, "grounded")
        # Slightly smaller target height for curled sleeping & sitting poses to preserve head size!
        th = TARGET_HEIGHT
        if name == "sleep":
            th = int(TARGET_HEIGHT * 0.80)
        elif name == "sit":
            th = int(TARGET_HEIGHT * 0.92)
        elif name == "drag":
            th = int(TARGET_HEIGHT * 0.98)
        elif name == "jump_cheer":
            th = int(TARGET_HEIGHT * 0.96)
        img = place_on_canvas(rgba, target_h=th, baseline_y=FOOT_BASELINE, center_mode=mode)
        out_path = SPRITES_DIR / f"{name}.png"
        img.save(out_path, "PNG")
        print(f"Saved {out_path.name} ({img.size})")


def extract_official_sheet() -> None:
    ref_path = REF_DIR / "official_chibi_sheet.png"
    bgr = cv2.imdecode(np.fromfile(str(ref_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    h, w = bgr.shape[:2]
    # Top row (0..57% height) holds Front (0..36%), Side (36..66%), Back (66..100%)
    top_h = int(h * 0.568)
    front_crop = bgr[0:top_h, 0:int(w * 0.375)]
    side_crop = bgr[0:top_h, int(w * 0.370):int(w * 0.665)]
    back_crop = bgr[0:top_h, int(w * 0.660):w]

    for name, crop in [("idle_happy", front_crop), ("side_stand", side_crop), ("back_view", back_crop)]:
        rgba = remove_white_bg_floodfill(crop)
        img = place_on_canvas(rgba, target_h=TARGET_HEIGHT, baseline_y=FOOT_BASELINE, center_mode="grounded")
        out_path = SPRITES_DIR / f"{name}.png"
        img.save(out_path, "PNG")
        print(f"Saved canonical {out_path.name}")

    # Extract crisp 4x supersampled circular avatar from bottom-left close-up face panel
    face_bgr = bgr[int(h * 0.595):int(h * 0.978), int(w * 0.022):int(w * 0.445)]
    face_rgb = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2RGB)
    fh, fw = face_rgb.shape[:2]
    side = min(fh, fw)
    cx = int(fw * 0.48)
    cy = int(fh * 0.48)
    x0 = max(0, min(fw - side, cx - side // 2))
    y0 = max(0, min(fh - side, cy - side // 2))
    hi = 1024
    sq = Image.fromarray(face_rgb[y0:y0 + side, x0:x0 + side]).resize((hi, hi), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", (hi, hi), 0)
    ImageDraw.Draw(mask).ellipse((16, 16, hi - 16, hi - 16), fill=255)
    avatar_hi = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    avatar_hi.paste(sq, (0, 0), mask)
    ring = ImageDraw.Draw(avatar_hi)
    ring.ellipse((16, 16, hi - 16, hi - 16), outline=(238, 248, 255, 255), width=26)
    ring.ellipse((8, 8, hi - 8, hi - 8), outline=(74, 154, 244, 235), width=12)
    avatar = avatar_hi.resize((256, 256), Image.Resampling.LANCZOS)
    avatar.save(SPRITES_DIR / "avatar.png", "PNG")
    print("Saved supersampled avatar.png")


def build_qa_sheet() -> Path:
    """Create a dark + checkerboard QA contact sheet to visually audit every sprite's edges."""
    QA_DIR.mkdir(parents=True, exist_ok=True)
    sprites = sorted(p for p in SPRITES_DIR.glob("*.png") if p.name != "avatar.png")
    cols = 5
    rows = (len(sprites) + cols - 1) // cols
    cell = 260
    sheet = Image.new("RGBA", (cols * cell, rows * cell), (22, 30, 48, 255))

    # Draw subtle checkerboard on left half of each cell, dark slate on right half to catch BOTH white & green fringes!
    draw = ImageDraw.Draw(sheet)
    for r in range(rows):
        for c in range(cols):
            ox, oy = c * cell, r * cell
            for y in range(oy, oy + cell, 16):
                for x in range(ox, ox + cell // 2, 16):
                    col = (210, 218, 228, 255) if ((x // 16 + y // 16) % 2 == 0) else (175, 185, 200, 255)
                    draw.rectangle([x, y, min(x + 16, ox + cell // 2), min(y + 16, oy + cell)], fill=col)
            draw.rectangle([ox + cell // 2, oy, ox + cell, oy + cell], fill=(18, 24, 38, 255))
            draw.rectangle([ox, oy, ox + cell - 1, oy + cell - 1], outline=(80, 120, 180, 180), width=1)

    for idx, sp in enumerate(sprites):
        r, c = divmod(idx, cols)
        im = Image.open(sp).convert("RGBA").resize((230, 230), Image.Resampling.LANCZOS)
        sheet.alpha_composite(im, (c * cell + 15, r * cell + 22))
        draw.text((c * cell + 8, r * cell + 4), sp.stem, fill=(255, 240, 170, 255))

    out = QA_DIR / "sprites_qa_contact.png"
    sheet.save(out, "PNG")
    print(f"QA sheet saved to {out}")
    return out


def main() -> None:
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    extract_official_sheet()

    slice_2x2_sheet(
        RAW_DIR / "sheet_walk_and_idle.jpg",
        ("idle_blink", "talk", "walk_1", "walk_2"),
        {},
    )
    slice_2x2_sheet(
        RAW_DIR / "sheet_emotions.jpg",
        ("pat_happy", "pout_angry", "think", "drag"),
        {"drag": "center"},
    )
    slice_2x2_sheet(
        RAW_DIR / "sheet_activities.jpg",
        ("sit", "sleep", "poke", "jump_cheer"),
        {"jump_cheer": "center"},
    )
    if (RAW_DIR / "sheet_gremlin_climb.jpg").exists():
        slice_2x2_sheet(
            RAW_DIR / "sheet_gremlin_climb.jpg",
            ("smug_gremlin", "pull_icon", "climb_1", "climb_2"),
            {"climb_1": "center", "climb_2": "center"},
        )
    if (RAW_DIR / "sheet_deepseek_memes.jpg").exists():
        slice_2x2_sheet(
            RAW_DIR / "sheet_deepseek_memes.jpg",
            ("eat_rice", "beg_rice", "absolute_cinema", "server_busy"),
            {},
        )

    build_qa_sheet()


if __name__ == "__main__":
    main()
