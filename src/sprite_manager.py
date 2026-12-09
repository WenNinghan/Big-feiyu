"""HiDPI sprite loader, mirror cache, blink/walk/climb/pull/smug director, and spring physics."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PySide6 import QtCore, QtGui

from .config import SPRITES_DIR


@dataclass
class SpringValue:
    value: float = 0.0
    target: float = 0.0
    velocity: float = 0.0
    stiffness: float = 180.0
    damping: float = 16.0

    def step(self, dt: float) -> float:
        force = (self.target - self.value) * self.stiffness
        self.velocity += (force - self.velocity * self.damping) * dt
        self.value += self.velocity * dt
        return self.value

    def impulse(self, dv: float) -> None:
        self.velocity += dv


class SpriteDirector:
    """Manages 鲸鲸's 19 high-res sprites + procedural Live2D-style deformation."""

    SPRITE_NAMES = (
        "idle_happy",
        "idle_blink",
        "talk",
        "walk_1",
        "walk_2",
        "side_stand",
        "back_view",
        "pat_happy",
        "pout_angry",
        "think",
        "drag",
        "sit",
        "sleep",
        "poke",
        "jump_cheer",
        "smug_gremlin",
        "pull_icon",
        "climb_1",
        "climb_2",
        "eat_rice",
        "beg_rice",
        "absolute_cinema",
        "server_busy",
    )

    def __init__(self) -> None:
        self.pixmaps: dict[str, QtGui.QPixmap] = {}
        self.flipped: dict[str, QtGui.QPixmap] = {}
        self.avatar: QtGui.QPixmap = QtGui.QPixmap()
        self.load_all()

        self.time = 0.0
        self.walk_phase = 0.0
        self.climb_phase = 0.0
        self.talk_phase = 0.0
        self.blink_countdown = random.uniform(2.6, 5.0)
        self.blink_remaining = 0.0
        self.facing_right = True
        self.lean_dir = 0  # -1 leaning left against icon, +1 leaning right, 0 upright

        self.scale_x = SpringValue(1.0, 1.0, stiffness=210.0, damping=15.0)
        self.scale_y = SpringValue(1.0, 1.0, stiffness=210.0, damping=15.0)
        self.tilt_deg = SpringValue(0.0, 0.0, stiffness=145.0, damping=12.5)
        self.offset_y = SpringValue(0.0, 0.0, stiffness=180.0, damping=14.0)

    def load_all(self) -> None:
        for name in self.SPRITE_NAMES:
            p = SPRITES_DIR / f"{name}.png"
            if p.exists():
                pm = QtGui.QPixmap(str(p))
                self.pixmaps[name] = pm
                self.flipped[name] = pm.transformed(QtGui.QTransform().scale(-1.0, 1.0))
        av = SPRITES_DIR / "avatar.png"
        if av.exists():
            self.avatar = QtGui.QPixmap(str(av))

    def trigger_squash(self, sx: float = 1.16, sy: float = 0.85) -> None:
        self.scale_x.value = sx
        self.scale_y.value = sy

    def trigger_bounce(self, impulse: float = -3.8) -> None:
        self.scale_y.impulse(1.6)
        self.scale_x.impulse(-1.1)
        self.offset_y.impulse(impulse * 45.0)

    def update(self, dt: float, state: str, is_speaking: bool, drag_vx: float = 0.0) -> None:
        dt = min(dt, 0.05)
        self.time += dt

        if self.blink_remaining > 0:
            self.blink_remaining -= dt
        else:
            self.blink_countdown -= dt
            if self.blink_countdown <= 0:
                self.blink_remaining = 0.145
                self.blink_countdown = 0.28 if random.random() < 0.18 else random.uniform(2.6, 5.2)

        if state == "WALK":
            self.walk_phase += dt * 7.6
            self.tilt_deg.target = 3.6 if self.facing_right else -3.6
            self.offset_y.target = -abs(math.sin(self.walk_phase)) * 8.0
        elif state == "CLIMB":
            self.climb_phase += dt * 6.8
            self.tilt_deg.target = math.sin(self.climb_phase) * 4.2
            self.offset_y.target = -abs(math.sin(self.climb_phase)) * 3.5
        elif state == "PULL_ICON":
            # Rhythmic tug-of-war effort lean!
            tug = math.sin(self.time * 10.5)
            base_lean = -9.5 if self.facing_right else 9.5
            self.tilt_deg.target = base_lean + tug * 4.0
            self.offset_y.target = abs(tug) * 2.5
        elif state == "LEAN_ICON":
            self.tilt_deg.target = (7.5 * self.lean_dir) + math.sin(self.time * 2.0) * 1.4
            self.offset_y.target = 0.0
        elif state == "HOP_ICONS":
            self.tilt_deg.target = 6.0 if self.facing_right else -6.0
            self.offset_y.target = 0.0
        elif state == "SMUG":
            self.tilt_deg.target = math.sin(self.time * 6.5) * 4.5
            self.offset_y.target = -abs(math.sin(self.time * 5.2)) * 5.0
        elif state == "EAT_RICE":
            # Adorable happy chewing bob!
            self.tilt_deg.target = math.sin(self.time * 7.5) * 3.8
            self.offset_y.target = -abs(math.sin(self.time * 9.0)) * 4.0
        elif state == "BEG_RICE":
            # Subtle puppy-eyes shiver begging for white rice!
            self.tilt_deg.target = math.sin(self.time * 4.5) * 2.5
            self.offset_y.target = 0.0
        elif state == "CINEMA":
            # Majestic Absolute Cinema slight dramatic hover!
            self.tilt_deg.target = 0.0
            self.offset_y.target = -3.0 + math.sin(self.time * 2.2) * 2.0
        elif state == "SERVER_BUSY":
            # Rapid dizzy CPU-overheat wobble!
            self.tilt_deg.target = math.sin(self.time * 18.0) * 5.5
            self.offset_y.target = math.sin(self.time * 22.0) * 2.0
        elif state == "DRAG":
            self.tilt_deg.target = max(-24.0, min(24.0, -drag_vx * 0.045))
            self.offset_y.target = math.sin(self.time * 9.0) * 3.0
        elif state == "FALL":
            self.tilt_deg.target = math.sin(self.time * 12.0) * 6.0
            self.offset_y.target = 0.0
        elif state == "JUMP":
            self.tilt_deg.target = math.sin(self.time * 8.0) * 4.8
            self.offset_y.target = -abs(math.sin(self.time * 7.8)) * 19.0
        elif state == "SLEEP":
            self.tilt_deg.target = math.sin(self.time * 1.4) * 1.2
            self.offset_y.target = 0.0
        elif state == "PAT":
            self.tilt_deg.target = math.sin(self.time * 8.5) * 3.8
            self.offset_y.target = 0.0
        elif state == "POUT":
            self.tilt_deg.target = math.sin(self.time * 13.5) * 2.6
            self.offset_y.target = 0.0
        elif state == "POKE":
            self.tilt_deg.target = (4.8 if self.facing_right else -4.8) * (0.5 + 0.5 * math.sin(self.time * 9.5))
            self.offset_y.target = 0.0
        else:
            self.tilt_deg.target = math.sin(self.time * 1.8) * 1.1
            self.offset_y.target = 0.0

        if is_speaking or state == "TALK":
            self.talk_phase += dt * 8.8
            self.offset_y.target += -abs(math.sin(self.talk_phase * 0.7)) * 3.8

        self.scale_x.step(dt)
        self.scale_y.step(dt)
        self.tilt_deg.step(dt)
        self.offset_y.step(dt)

    def current_pixmap(self, state: str, is_speaking: bool, emotion: str = "happy") -> QtGui.QPixmap:
        name = "idle_happy"
        flip = False

        if state in ("DRAG", "FALL"):
            name = "drag"
        elif state == "SLEEP":
            name = "sleep"
            flip = not self.facing_right
        elif state in ("SIT", "LEAN_ICON"):
            name = "sit"
            flip = not self.facing_right
        elif state == "PAT":
            name = "pat_happy"
        elif state == "POUT":
            name = "pout_angry"
        elif state == "SMUG":
            name = "smug_gremlin" if "smug_gremlin" in self.pixmaps else "talk"
        elif state == "EAT_RICE":
            name = "eat_rice" if "eat_rice" in self.pixmaps else "pat_happy"
        elif state == "BEG_RICE":
            name = "beg_rice" if "beg_rice" in self.pixmaps else "think"
        elif state == "CINEMA":
            name = "absolute_cinema" if "absolute_cinema" in self.pixmaps else "jump_cheer"
        elif state == "SERVER_BUSY":
            name = "server_busy" if "server_busy" in self.pixmaps else "drag"
        elif state == "PULL_ICON":
            # pull_icon faces RIGHT natively (grabbing right, pulling left)
            name = "pull_icon" if "pull_icon" in self.pixmaps else "poke"
            flip = not self.facing_right
        elif state == "CLIMB":
            # climb_1 / climb_2 face RIGHT wall natively
            c1 = "climb_1" if "climb_1" in self.pixmaps else "jump_cheer"
            c2 = "climb_2" if "climb_2" in self.pixmaps else "poke"
            name = c1 if int(self.climb_phase / math.pi) % 2 == 0 else c2
            flip = not self.facing_right
        elif state == "HOP_ICONS":
            name = "jump_cheer"
            flip = not self.facing_right
        elif state == "THINK":
            name = "think"
        elif state == "JUMP":
            name = "jump_cheer"
        elif state == "POKE":
            name = "poke"
            flip = not self.facing_right
        elif state == "WALK":
            step_idx = int(self.walk_phase / (math.pi * 0.5)) % 4
            if step_idx == 0:
                name = "walk_1"
                flip = not self.facing_right
            elif step_idx == 2:
                name = "walk_2"
                flip = not self.facing_right
            else:
                name = "side_stand"
                flip = self.facing_right
        elif is_speaking or state == "TALK":
            if emotion == "smug":
                smug = "smug_gremlin" if "smug_gremlin" in self.pixmaps else "talk"
                name = smug if int(self.talk_phase) % 2 == 0 else "talk"
            elif emotion == "pout":
                name = "pout_angry" if int(self.talk_phase) % 2 == 0 else "talk"
            elif emotion == "shy":
                name = "pat_happy" if int(self.talk_phase) % 2 == 0 else "talk"
            elif emotion == "excited":
                name = "jump_cheer" if int(self.talk_phase) % 3 == 0 else "talk"
            elif emotion == "think":
                name = "think"
            else:
                name = "talk" if int(self.talk_phase) % 2 == 0 else "idle_happy"
        else:
            if self.blink_remaining > 0:
                name = "idle_blink"
            elif emotion == "smug" and "smug_gremlin" in self.pixmaps:
                name = "smug_gremlin"
            elif emotion == "pout":
                name = "pout_angry"
            elif emotion == "shy":
                name = "pat_happy"
            elif emotion == "think":
                name = "think"
            else:
                name = "idle_happy"

        table = self.flipped if flip else self.pixmaps
        return table.get(name) or self.pixmaps.get("idle_happy") or QtGui.QPixmap()

    def breathing_factors(self, state: str) -> tuple[float, float]:
        freq = 1.6 if state == "SLEEP" else (3.6 if state == "SMUG" else 2.6)
        amp = 0.022 if state == "SLEEP" else 0.016
        s = math.sin(self.time * freq)
        return (1.0 - s * amp * 0.55, 1.0 + s * amp)
