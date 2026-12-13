"""Multi-Monitor Topology, Mixed-DPI Coordinate Helper & Cross-Screen Walk/Climb/Fall Path Planner.

Reads live Windows monitor arrangement via QtGui.QGuiApplication.screens() so 鲸鲸 can:
- Be freely dragged and dropped onto ANY connected monitor (left/right/stacked top/bottom, mixed DPI)
- Automatically walk, climb bezel walls, or hop/fall across shared monitor seams between screens!
- Keep Speech Bubbles, Radial Action Wheels, Chat Panels, and Pomodoro Pills neatly inside her current monitor.
"""
from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass
from typing import Optional

from PySide6 import QtCore, QtGui, QtWidgets


@dataclass
class ScreenNode:
    index: int
    name: str
    is_primary: bool
    geom: QtCore.QRect      # Physical/Qt virtual desktop rect of this monitor
    avail: QtCore.QRect     # Work area above taskbar
    dpr: float

    def floor_y(self, pet_h: int) -> float:
        return float(self.avail.bottom() - pet_h + 8)

    def label(self) -> str:
        tag = "主屏" if self.is_primary else f"{self.index + 1}号副屏"
        short = self.name.replace("\\\\.\\", "")[:12]
        return f"{tag} ({short})" if short else tag


@dataclass
class ScreenSeam:
    a: int
    b: int
    direction: str  # 'right' | 'left' | 'up' | 'down' (from a -> b)
    overlap_lo: int
    overlap_hi: int
    seam_coord: int  # x if horizontal seam, y if vertical seam


class MultiMonitorTopology:
    """Live snapshot of all connected monitors and their physical shared seams."""

    def __init__(self) -> None:
        self.nodes: list[ScreenNode] = []
        self.seams: list[ScreenSeam] = []
        self.refresh()

    def refresh(self) -> None:
        app = QtWidgets.QApplication.instance()
        screens = QtGui.QGuiApplication.screens() if app is not None else []
        primary = QtGui.QGuiApplication.primaryScreen() if app is not None else None
        self.nodes = []
        for idx, sc in enumerate(screens):
            self.nodes.append(
                ScreenNode(
                    index=idx,
                    name=sc.name() or f"Screen{idx + 1}",
                    is_primary=(sc == primary),
                    geom=sc.geometry(),
                    avail=sc.availableGeometry(),
                    dpr=float(sc.devicePixelRatio() or 1.0),
                )
            )
        if not self.nodes:
            fallback = QtCore.QRect(0, 0, 1920, 1032)
            self.nodes.append(ScreenNode(0, "Primary", True, QtCore.QRect(0, 0, 1920, 1080), fallback, 1.0))

        # Discover physical adjacency seams (tolerance 24px for DPI rounding)
        self.seams = []
        tol = 24
        n = len(self.nodes)
        for i in range(n):
            ga = self.nodes[i].geom
            for j in range(n):
                if i == j:
                    continue
                gb = self.nodes[j].geom
                # a -> right -> b
                if abs((ga.right() + 1) - gb.left()) <= tol:
                    lo = max(ga.top(), gb.top())
                    hi = min(ga.bottom(), gb.bottom())
                    if hi - lo >= 80:
                        self.seams.append(ScreenSeam(i, j, "right", lo, hi, gb.left()))
                # a -> left -> b
                elif abs((gb.right() + 1) - ga.left()) <= tol:
                    lo = max(ga.top(), gb.top())
                    hi = min(ga.bottom(), gb.bottom())
                    if hi - lo >= 80:
                        self.seams.append(ScreenSeam(i, j, "left", lo, hi, ga.left()))
                # a -> up -> b (b is stacked above a!)
                if abs((gb.bottom() + 1) - ga.top()) <= tol:
                    lo = max(ga.left(), gb.left())
                    hi = min(ga.right(), gb.right())
                    if hi - lo >= 80:
                        self.seams.append(ScreenSeam(i, j, "up", lo, hi, ga.top()))
                # a -> down -> b (b is stacked below a!)
                elif abs((ga.bottom() + 1) - gb.top()) <= tol:
                    lo = max(ga.left(), gb.left())
                    hi = min(ga.right(), gb.right())
                    if hi - lo >= 80:
                        self.seams.append(ScreenSeam(i, j, "down", lo, hi, gb.top()))

    @property
    def count(self) -> int:
        return len(self.nodes)

    def primary_node(self) -> ScreenNode:
        for nd in self.nodes:
            if nd.is_primary:
                return nd
        return self.nodes[0]

    def screen_at_point(self, cx: float, cy: float) -> ScreenNode:
        """Return monitor containing (cx, cy), or nearest monitor if in dead void of L-shaped layout."""
        self.refresh()
        pt = QtCore.QPoint(int(round(cx)), int(round(cy)))
        for nd in self.nodes:
            if nd.geom.contains(pt):
                return nd
        best = self.nodes[0]
        best_d = 1e18
        for nd in self.nodes:
            g = nd.geom
            nx = max(g.left(), min(g.right(), cx))
            ny = max(g.top(), min(g.bottom(), cy))
            d = math.hypot(cx - nx, cy - ny)
            if d < best_d:
                best_d = d
                best = nd
        return best

    def clamp_pet_to_virtual_screens(self, x: float, y: float, pet_w: int, pet_h: int) -> tuple[float, float, ScreenNode]:
        """Clamp pet smoothly onto whichever monitor her center belongs to (allows free multi-monitor drag!)."""
        nd = self.screen_at_point(x + pet_w * 0.5, y + pet_h * 0.5)
        ag = nd.avail
        # Allow a generous 45% overhang across shared seams so crossing monitors never snaps abruptly!
        pad_x = int(pet_w * 0.45) if self.count > 1 else 0
        min_x = ag.left() - pad_x if self._has_seam(nd.index, "left") else ag.left() - 6
        max_x = (ag.right() - pet_w + pad_x) if self._has_seam(nd.index, "right") else (ag.right() - pet_w + 6)
        min_y = ag.top() - int(pet_h * 0.45) if self._has_seam(nd.index, "up") else ag.top() - 6
        max_y = nd.floor_y(pet_h)
        cx = max(float(min_x), min(float(max_x), x))
        cy = max(float(min_y), min(float(max_y), y))
        return cx, cy, nd

    def _has_seam(self, idx: int, direction: str) -> bool:
        return any(s.a == idx and s.direction == direction for s in self.seams)

    def _find_seam(self, a: int, b: int) -> Optional[ScreenSeam]:
        for s in self.seams:
            if s.a == a and s.b == b:
                return s
        return None

    def find_path_indices(self, start_idx: int, target_idx: int) -> list[int]:
        """BFS shortest monitor hop chain from start_idx -> target_idx."""
        if start_idx == target_idx:
            return [start_idx]
        q: deque[list[int]] = deque([[start_idx]])
        seen = {start_idx}
        while q:
            path = q.popleft()
            cur = path[-1]
            for s in self.seams:
                if s.a == cur and s.b not in seen:
                    if s.b == target_idx:
                        return path + [s.b]
                    seen.add(s.b)
                    q.append(path + [s.b])
        return [start_idx, target_idx]

    def plan_cross_screen_route(
        self,
        start_x: float,
        start_y: float,
        pet_w: int,
        pet_h: int,
        target_idx: Optional[int] = None,
    ) -> tuple[Optional[ScreenNode], list[tuple[str, float, float]]]:
        """Build an animated (mode, x, y) multi-monitor route using WALK, CLIMB & FALL transitions!

        Returns: (target_ScreenNode, waypoints)
        """
        self.refresh()
        if len(self.nodes) < 2:
            return None, []
        cur_node = self.screen_at_point(start_x + pet_w * 0.5, start_y + pet_h * 0.5)
        if target_idx is None or target_idx == cur_node.index or not (0 <= target_idx < len(self.nodes)):
            others = [nd.index for nd in self.nodes if nd.index != cur_node.index]
            target_idx = random.choice(others)

        chain = self.find_path_indices(cur_node.index, target_idx)
        waypoints: list[tuple[str, float, float]] = []
        cx, cy = start_x, start_y

        for step_i in range(len(chain) - 1):
            a_idx, b_idx = chain[step_i], chain[step_i + 1]
            na, nb = self.nodes[a_idx], self.nodes[b_idx]
            seam = self._find_seam(a_idx, b_idx)
            fa_y = na.floor_y(pet_h)
            fb_y = nb.floor_y(pet_h)

            if seam is None:
                # Non-adjacent fallback: gentle glide
                tx = float(nb.avail.left() + nb.avail.width() * 0.5 - pet_w * 0.5)
                waypoints.append(("WALK", tx, fb_y))
                cx, cy = tx, fb_y
                continue

            if seam.direction in ("right", "left"):
                # 1. Walk to edge of monitor A
                edge_ax = float(na.avail.right() - pet_w + 10) if seam.direction == "right" else float(na.avail.left() - 10)
                if abs(cx - edge_ax) > 18:
                    waypoints.append(("WALK", edge_ax, cy))
                # 2. Compute safe crossing Y inside the physical vertical overlap of the two monitors
                cross_y_lo = float(seam.overlap_lo + 16)
                cross_y_hi = float(seam.overlap_hi - pet_h + 8)
                if cross_y_hi < cross_y_lo:
                    cross_y = cross_y_lo
                else:
                    # Prefer monitor B's floor if inside overlap, else clamp into overlap
                    cross_y = max(cross_y_lo, min(cross_y_hi, fb_y))
                # Climb up or slide down the vertical bezel wall to reach the seam portal!
                if abs(cy - cross_y) > 28:
                    mode_v = "CLIMB" if cross_y < cy else "FALL"
                    waypoints.append((mode_v, edge_ax, cross_y))
                # 3. Cross smoothly into monitor B!
                enter_bx = (
                    float(nb.avail.left() + min(180, max(48, nb.avail.width() * 0.14)))
                    if seam.direction == "right"
                    else float(nb.avail.right() - pet_w - min(180, max(48, nb.avail.width() * 0.14)))
                )
                waypoints.append(("WALK", enter_bx, cross_y))
                # 4. Settle onto monitor B's taskbar floor (climb up or drop smoothly!)
                if abs(cross_y - fb_y) > 24:
                    mode_settle = "CLIMB" if fb_y < cross_y else "FALL"
                    waypoints.append((mode_settle, enter_bx, fb_y))
                cx, cy = enter_bx, fb_y

            elif seam.direction == "up":
                # Monitor B is stacked ABOVE monitor A! Climb straight up the vertical wall into B!
                x_lo = float(seam.overlap_lo + 28)
                x_hi = float(seam.overlap_hi - pet_w - 28)
                climb_x = max(x_lo, min(x_hi, cx)) if x_hi >= x_lo else float(seam.overlap_lo + 12)
                if abs(cx - climb_x) > 18:
                    waypoints.append(("WALK", climb_x, cy))
                # Climb straight up across y = seam_coord onto Monitor B's taskbar floor!
                waypoints.append(("CLIMB", climb_x, fb_y))
                cx, cy = climb_x, fb_y

            elif seam.direction == "down":
                # Monitor B is stacked BELOW monitor A! Hop/glide smoothly down onto Monitor B's floor!
                x_lo = float(seam.overlap_lo + 28)
                x_hi = float(seam.overlap_hi - pet_w - 28)
                drop_x = max(x_lo, min(x_hi, cx)) if x_hi >= x_lo else float(seam.overlap_lo + 12)
                if abs(cx - drop_x) > 18:
                    waypoints.append(("WALK", drop_x, cy))
                waypoints.append(("FALL", drop_x, fb_y))
                cx, cy = drop_x, fb_y

        # Final cozy landing spot on target monitor
        tgt = self.nodes[target_idx]
        final_x = random.uniform(
            float(tgt.avail.left() + 80),
            max(float(tgt.avail.left() + 100), float(tgt.avail.right() - pet_w - 80)),
        )
        final_y = tgt.floor_y(pet_h)
        if abs(cx - final_x) > 36:
            waypoints.append(("WALK", final_x, final_y))
        return tgt, waypoints
