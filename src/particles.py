"""60 FPS custom-painted ocean & anime particle system for JingJing Desktop Pet."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PySide6 import QtCore, QtGui


@dataclass
class Particle:
    kind: str  # 'bubble' | 'star' | 'heart' | 'drop' | 'zzz' | 'ripple' | 'fish' | 'sparkle'
    x: float
    y: float
    vx: float
    vy: float
    size: float
    life: float
    max_life: float
    rotation: float = 0.0
    vrot: float = 0.0
    color: QtGui.QColor = None  # type: ignore[assignment]
    wobble_phase: float = 0.0

    @property
    def progress(self) -> float:
        return 1.0 - max(0.0, self.life / max(0.001, self.max_life))


class ParticleSystem:
    """Manages translucent water bubbles, golden 4-point cross-stars, pink hearts, ripples & Zzz."""

    def __init__(self) -> None:
        self.particles: list[Particle] = []

    def emit_hearts(self, cx: float, cy: float, count: int = 6) -> None:
        colors = [
            QtGui.QColor(255, 134, 174),
            QtGui.QColor(255, 168, 200),
            QtGui.QColor(255, 110, 152),
        ]
        for _ in range(count):
            self.particles.append(Particle(
                kind="heart",
                x=cx + random.uniform(-34, 34),
                y=cy + random.uniform(-16, 10),
                vx=random.uniform(-22, 22),
                vy=random.uniform(-72, -38),
                size=random.uniform(9, 15),
                life=random.uniform(0.95, 1.45),
                max_life=1.45,
                color=random.choice(colors),
                wobble_phase=random.uniform(0, math.tau),
            ))

    def emit_bubbles(self, cx: float, cy: float, count: int = 5) -> None:
        for _ in range(count):
            self.particles.append(Particle(
                kind="bubble",
                x=cx + random.uniform(-38, 38),
                y=cy + random.uniform(-12, 22),
                vx=random.uniform(-14, 14),
                vy=random.uniform(-55, -25),
                size=random.uniform(6, 13),
                life=random.uniform(1.1, 1.8),
                max_life=1.8,
                color=QtGui.QColor(135, 215, 255),
                wobble_phase=random.uniform(0, math.tau),
            ))

    def emit_stars(self, cx: float, cy: float, count: int = 7) -> None:
        colors = [
            QtGui.QColor(246, 214, 128),  # Maid dress gold cross-star
            QtGui.QColor(132, 214, 255),  # Sea cyan sparkle
            QtGui.QColor(255, 250, 230),
        ]
        for _ in range(count):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(28, 78)
            self.particles.append(Particle(
                kind="star",
                x=cx + random.uniform(-24, 24),
                y=cy + random.uniform(-24, 24),
                vx=math.cos(ang) * spd,
                vy=math.sin(ang) * spd - 20,
                size=random.uniform(6, 12),
                life=random.uniform(0.65, 1.15),
                max_life=1.15,
                rotation=random.uniform(0, math.pi),
                vrot=random.uniform(-3.0, 3.0),
                color=random.choice(colors),
            ))

    def emit_splash(self, cx: float, cy: float, count: int = 8) -> None:
        for _ in range(count):
            ang = random.uniform(-math.pi * 0.9, -math.pi * 0.1)
            spd = random.uniform(55, 115)
            self.particles.append(Particle(
                kind="drop",
                x=cx + random.uniform(-14, 14),
                y=cy + random.uniform(-10, 10),
                vx=math.cos(ang) * spd,
                vy=math.sin(ang) * spd,
                size=random.uniform(5, 9),
                life=random.uniform(0.55, 0.9),
                max_life=0.9,
                color=QtGui.QColor(95, 188, 255),
            ))

    def emit_zzz(self, cx: float, cy: float) -> None:
        self.particles.append(Particle(
            kind="zzz",
            x=cx + random.uniform(-6, 10),
            y=cy,
            vx=random.uniform(10, 18),
            vy=-26,
            size=random.uniform(12, 18),
            life=1.9,
            max_life=1.9,
            color=QtGui.QColor(175, 220, 255),
            wobble_phase=random.uniform(0, math.tau),
        ))

    def emit_ripple(self, cx: float, cy: float) -> None:
        self.particles.append(Particle(
            kind="ripple",
            x=cx,
            y=cy,
            vx=0,
            vy=0,
            size=14,
            life=0.85,
            max_life=0.85,
            color=QtGui.QColor(115, 210, 255),
        ))

    def emit_snack_fish(self, cx: float, cy: float) -> None:
        self.emit_stars(cx, cy - 10, 9)
        self.emit_hearts(cx, cy - 22, 4)
        self.particles.append(Particle(
            kind="fish",
            x=cx,
            y=cy - 18,
            vx=0,
            vy=-42,
            size=20,
            life=1.15,
            max_life=1.15,
            color=QtGui.QColor(255, 212, 130),
        ))

    def emit_rice_bowl(self, cx: float, cy: float) -> None:
        """Steaming white rice bowls + golden cross-stars + blush hearts for 喂大肥鱼吃白饭!"""
        self.emit_stars(cx, cy - 12, 10)
        self.emit_hearts(cx, cy - 26, 4)
        for i in range(3):
            self.particles.append(Particle(
                kind="rice",
                x=cx + (i - 1) * 26 + random.uniform(-6, 6),
                y=cy - 16 + random.uniform(-6, 6),
                vx=random.uniform(-16, 16),
                vy=random.uniform(-54, -34),
                size=random.uniform(18, 22),
                life=1.35,
                max_life=1.35,
                color=QtGui.QColor(255, 255, 255),
                wobble_phase=random.uniform(0, math.tau),
            ))

    def emit_server_busy(self, cx: float, cy: float) -> None:
        """Comical CPU overheat steam puffs + warning sparks for 服务器繁忙!"""
        self.emit_splash(cx, cy, 6)
        for _ in range(4):
            self.particles.append(Particle(
                kind="warn",
                x=cx + random.uniform(-34, 34),
                y=cy - 22 + random.uniform(-12, 8),
                vx=random.uniform(-20, 20),
                vy=random.uniform(-52, -28),
                size=random.uniform(13, 17),
                life=1.25,
                max_life=1.25,
                color=QtGui.QColor(255, 210, 110),
                wobble_phase=random.uniform(0, math.tau),
            ))

    def update(self, dt: float) -> None:
        alive: list[Particle] = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0:
                continue
            p.wobble_phase += dt * 4.5
            if p.kind in ("bubble", "heart", "zzz"):
                p.x += (p.vx + math.sin(p.wobble_phase) * 16.0) * dt
                p.y += p.vy * dt
            elif p.kind == "drop":
                p.vy += 260.0 * dt
                p.x += p.vx * dt
                p.y += p.vy * dt
            elif p.kind == "ripple":
                p.size += 85.0 * dt
            else:
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.vx *= 0.96
                p.vy *= 0.96
                p.rotation += p.vrot * dt
            alive.append(p)
        self.particles = alive

    def paint(self, painter: QtGui.QPainter) -> None:
        if not self.particles:
            return
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        for p in self.particles:
            alpha = max(0.0, min(1.0, p.life / max(0.001, p.max_life)))
            # Smooth fade in & fade out
            fade = min(1.0, p.progress * 5.0) * min(1.0, alpha * 1.4)
            a_int = int(255 * max(0.0, min(1.0, fade)))

            if p.kind == "bubble":
                c = QtGui.QColor(p.color)
                c.setAlpha(int(a_int * 0.32))
                pen_c = QtGui.QColor(215, 244, 255, int(a_int * 0.88))
                painter.setBrush(c)
                painter.setPen(QtGui.QPen(pen_c, 1.4))
                r = p.size * 0.5
                painter.drawEllipse(QtCore.QPointF(p.x, p.y), r, r)
                # Specular highlight
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QColor(255, 255, 255, int(a_int * 0.9)))
                painter.drawEllipse(QtCore.QPointF(p.x - r * 0.32, p.y - r * 0.32), r * 0.25, r * 0.25)

            elif p.kind == "star":
                painter.save()
                painter.translate(p.x, p.y)
                painter.rotate(math.degrees(p.rotation))
                c = QtGui.QColor(p.color)
                c.setAlpha(a_int)
                painter.setBrush(c)
                painter.setPen(QtCore.Qt.NoPen)
                # Crisp 4-point anime sparkle star (matches JingJing's dress gold stars!)
                s = p.size * (0.65 + 0.35 * math.sin(p.progress * math.pi))
                inner = s * 0.24
                pts = [
                    QtCore.QPointF(0, -s),
                    QtCore.QPointF(inner, -inner),
                    QtCore.QPointF(s, 0),
                    QtCore.QPointF(inner, inner),
                    QtCore.QPointF(0, s),
                    QtCore.QPointF(-inner, inner),
                    QtCore.QPointF(-s, 0),
                    QtCore.QPointF(-inner, -inner),
                ]
                painter.drawPolygon(QtGui.QPolygonF(pts))
                painter.restore()

            elif p.kind == "heart":
                painter.save()
                painter.translate(p.x, p.y)
                s = p.size * 0.08 * (0.75 + 0.3 * math.sin(p.progress * math.pi))
                painter.scale(s, s)
                c = QtGui.QColor(p.color)
                c.setAlpha(a_int)
                painter.setBrush(c)
                painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, int(a_int * 0.85)), 1.5))
                path = QtGui.QPainterPath()
                path.moveTo(0, 4)
                path.cubicTo(-10, -4, -10, -14, 0, -7)
                path.cubicTo(10, -14, 10, -4, 0, 4)
                painter.drawPath(path)
                painter.restore()

            elif p.kind == "drop":
                c = QtGui.QColor(p.color)
                c.setAlpha(a_int)
                painter.setBrush(c)
                painter.setPen(QtGui.QPen(QtGui.QColor(230, 248, 255, a_int), 1.0))
                painter.drawEllipse(QtCore.QPointF(p.x, p.y), p.size * 0.45, p.size * 0.6)

            elif p.kind == "ripple":
                pen_c = QtGui.QColor(p.color)
                pen_c.setAlpha(int(a_int * 0.8))
                painter.setBrush(QtCore.Qt.NoBrush)
                painter.setPen(QtGui.QPen(pen_c, 2.2))
                painter.drawEllipse(QtCore.QPointF(p.x, p.y), p.size * 0.55, p.size * 0.25)

            elif p.kind == "zzz":
                font = QtGui.QFont("Segoe UI", max(8, int(p.size * 0.7)), QtGui.QFont.Bold)
                painter.setFont(font)
                # Subtle dark outline + soft sky blue text
                painter.setPen(QtGui.QColor(20, 42, 86, int(a_int * 0.75)))
                painter.drawText(QtCore.QPointF(p.x + 1, p.y + 1), "Z")
                c = QtGui.QColor(p.color)
                c.setAlpha(a_int)
                painter.setPen(c)
                painter.drawText(QtCore.QPointF(p.x, p.y), "Z")

            elif p.kind == "fish":
                font = QtGui.QFont("Segoe UI Emoji", int(p.size))
                painter.setFont(font)
                painter.setOpacity(fade)
                painter.drawText(QtCore.QPointF(p.x - 12, p.y), "🐟")
                painter.setOpacity(1.0)

            elif p.kind == "rice":
                font = QtGui.QFont("Segoe UI Emoji", int(p.size))
                painter.setFont(font)
                painter.setOpacity(fade)
                painter.drawText(QtCore.QPointF(p.x - 12, p.y), "🍚")
                painter.setOpacity(1.0)

            elif p.kind == "warn":
                font = QtGui.QFont("Segoe UI Emoji", int(p.size))
                painter.setFont(font)
                painter.setOpacity(fade)
                painter.drawText(QtCore.QPointF(p.x - 10, p.y), "⚠")
                painter.setOpacity(1.0)

        painter.restore()
