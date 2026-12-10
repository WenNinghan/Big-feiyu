"""Floating Ocean Hourglass Pomodoro Widget that accompanies 鲸鲸 during focus sessions."""
from __future__ import annotations

import math

from PySide6 import QtCore, QtGui, QtWidgets


class OceanPomodoroPill(QtWidgets.QWidget):
    """Sleek translucent floating countdown capsule rendered cleanly above/beside 鲸鲸."""

    finished = QtCore.Signal(int)   # minutes completed
    cancelled = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__(
            None,
            QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowStaysOnTopHint
            | QtCore.Qt.Tool
            | QtCore.Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(206, 62)

        self._total_sec = 25 * 60
        self._left_sec = 25 * 60
        self._minutes = 25
        self._paused = False
        self._wave_phase = 0.0

        self._sec_timer = QtCore.QTimer(self)
        self._sec_timer.setInterval(1000)
        self._sec_timer.timeout.connect(self._on_second)

        self._anim_timer = QtCore.QTimer(self)
        self._anim_timer.setInterval(80)
        self._anim_timer.timeout.connect(self._on_anim)

        # Compact translucent pause & stop buttons on the right
        self.btn_pause = QtWidgets.QPushButton("⏸", self)
        self.btn_pause.setGeometry(144, 17, 26, 28)
        self.btn_pause.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_pause.setToolTip("暂停 / 继续番茄钟")
        self.btn_pause.clicked.connect(self.toggle_pause)

        self.btn_stop = QtWidgets.QPushButton("✕", self)
        self.btn_stop.setGeometry(173, 17, 24, 28)
        self.btn_stop.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_stop.setToolTip("结束本次番茄钟")
        self.btn_stop.clicked.connect(self.cancel)

        btn_css = (
            "QPushButton { background:rgba(255,255,255,0.10); color:#E4F4FF;"
            " border:1px solid rgba(154,218,255,0.45); border-radius:8px; font-size:11px; font-weight:bold; }"
            "QPushButton:hover { background:rgba(72,158,255,0.55); border-color:#FFE59A; color:#FFFFFF; }"
        )
        self.btn_pause.setStyleSheet(btn_css)
        self.btn_stop.setStyleSheet(btn_css)

    @property
    def is_running(self) -> bool:
        return self.isVisible() and self._left_sec > 0

    def start_focus(self, minutes: int = 25) -> None:
        self._minutes = max(1, min(180, int(minutes)))
        self._total_sec = self._minutes * 60
        self._left_sec = self._total_sec
        self._paused = False
        self.btn_pause.setText("⏸")
        self._sec_timer.start()
        self._anim_timer.start()
        self.show()
        self.update()

    def toggle_pause(self) -> None:
        self._paused = not self._paused
        self.btn_pause.setText("▶" if self._paused else "⏸")
        self.update()

    def cancel(self) -> None:
        self._sec_timer.stop()
        self._anim_timer.stop()
        self.hide()
        self.cancelled.emit()

    def follow_anchor(self, pet_rect: QtCore.QRect, screen_geom: QtCore.QRect) -> None:
        if not self.isVisible():
            return
        w, h = self.width(), self.height()
        x = pet_rect.center().x() - w // 2
        y = pet_rect.top() - h + 6
        if y < screen_geom.top() + 8:
            y = pet_rect.bottom() - h - 8
        x = max(screen_geom.left() + 8, min(screen_geom.right() - w - 8, x))
        y = max(screen_geom.top() + 8, min(screen_geom.bottom() - h - 8, y))
        self.move(int(x), int(y))

    def _on_anim(self) -> None:
        if not self._paused:
            self._wave_phase += 0.25
            self.update()

    def _on_second(self) -> None:
        if self._paused:
            return
        self._left_sec -= 1
        self.update()
        if self._left_sec <= 0:
            self._sec_timer.stop()
            self._anim_timer.stop()
            self.hide()
            self.finished.emit(self._minutes)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        box = QtCore.QRectF(4, 4, self.width() - 8, self.height() - 8)

        # Deep-sea glass pill
        path = QtGui.QPainterPath()
        path.addRoundedRect(box, 18, 18)
        grad = QtGui.QLinearGradient(box.topLeft(), box.bottomRight())
        grad.setColorAt(0.0, QtGui.QColor(12, 28, 62, 238))
        grad.setColorAt(1.0, QtGui.QColor(22, 50, 102, 234))
        p.fillPath(path, grad)
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 224, 134, 215) if not self._paused else QtGui.QColor(150, 210, 255, 175), 1.8))
        p.drawPath(path)

        # Circular ocean progress ring on left
        ring = QtCore.QRectF(14, 13, 36, 36)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 42), 3.4))
        p.drawEllipse(ring)
        progress = 1.0 - (self._left_sec / max(1, self._total_sec))
        span_angle = int(-round(progress * 360 * 16))
        p.setPen(QtGui.QPen(QtGui.QColor(110, 224, 255), 3.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        p.drawArc(ring, 90 * 16, span_angle)

        # Cute hourglass symbol bobbing gently inside ring
        bob = math.sin(self._wave_phase) * 1.3 if not self._paused else 0.0
        p.setFont(QtGui.QFont("Segoe UI Emoji", 12))
        p.setPen(QtGui.QColor(255, 235, 165))
        p.drawText(ring.translated(0, bob), QtCore.Qt.AlignCenter, "⏳")

        # Countdown text + status sublabel
        mm, ss = divmod(max(0, self._left_sec), 60)
        p.setFont(QtGui.QFont("Consolas", 16, QtGui.QFont.Bold))
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(QtCore.QRectF(58, 10, 82, 26), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, f"{mm:02d}:{ss:02d}")

        p.setFont(QtGui.QFont("Microsoft YaHei UI", 8.5, QtGui.QFont.Bold))
        p.setPen(QtGui.QColor(168, 226, 255) if not self._paused else QtGui.QColor(255, 210, 135))
        sub = "已暂停" if self._paused else "专注监工中"
        p.drawText(QtCore.QRectF(58, 34, 84, 18), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, sub)
