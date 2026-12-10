"""Deep-sea glassmorphic floating Speech Bubble and Inner Thought Bubble for JingJing."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets


EMOTION_BADGES = {
    "happy": ("🫧 鲸鲸", "#8CE0FF"),
    "smug": ("😈 贱兮兮鲸鲸", "#FFD778"),
    "talk": ("🫧 鲸鲸", "#8CE0FF"),
    "playful": ("✨ 搞事大肥鱼", "#FFE08A"),
    "excited": ("🌟 活力爆棚", "#FFE08A"),
    "shy": ("💕 嘴硬脸红", "#FFA6C9"),
    "pout": ("💢 河豚炸毛", "#FF9A9E"),
    "think": ("💭 深度思考中", "#B6DAFF"),
    "sleepy": ("🌙 晕碳犯困", "#C2C8FF"),
    "eat_rice": ("🍚 狂炫白饭中", "#FFF2B2"),
    "beg_rice": ("🥺 大肥鱼讨饭", "#BFE8FF"),
    "cinema": ("🎬 绝对电影", "#FFE391"),
    "busy": ("⚠ 服务器繁忙", "#FFAA88"),
}


class SpeechBubbleWindow(QtWidgets.QWidget):
    """Translucent always-on-top speech & inner-thought bubble that tracks JingJing."""

    clicked = QtCore.Signal()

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

        self._full_text = ""
        self._shown_chars = 0
        self._is_thought = False
        self._emotion = "happy"
        self._pointer_side = "bottom"  # 'bottom' | 'left' | 'right'
        self._opacity = 1.0

        self._type_timer = QtCore.QTimer(self)
        self._type_timer.setInterval(26)
        self._type_timer.timeout.connect(self._advance_typewriter)

        self._hide_timer = QtCore.QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._start_fade_out)

        self._fade_anim = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(320)
        self._fade_anim.finished.connect(self._on_fade_done)
        self._fading_out = False

        self._font_title = QtGui.QFont("Microsoft YaHei UI", 9, QtGui.QFont.Bold)
        self._font_body = QtGui.QFont("Microsoft YaHei UI", 10)
        self._max_text_width = 258
        self._bubble_rect = QtCore.QRectF()

    def show_message(
        self,
        text: str,
        emotion: str = "happy",
        is_thought: bool = False,
        duration_ms: int = 7000,
    ) -> None:
        text = text.strip()
        if not text:
            return
        self._fading_out = False
        self._fade_anim.stop()
        self.setWindowOpacity(1.0)

        self._full_text = text
        self._shown_chars = min(len(text), 4) if len(text) > 8 else len(text)
        self._emotion = emotion
        self._is_thought = is_thought
        self._recompute_size()

        if not self.isVisible():
            self.show()
        self.update()

        if self._shown_chars < len(self._full_text):
            self._type_timer.start()
        else:
            self._type_timer.stop()

        # Scale hold time nicely with text length
        auto_ms = max(duration_ms, min(14500, 3200 + len(text) * 115))
        self._hide_timer.start(auto_ms)

    def update_streaming_text(self, text: str, emotion: str = "talk") -> None:
        """Live SSE typewriter update: grows text smoothly in real time without restarting animations."""
        text = text.strip()
        if not text:
            return
        self._fading_out = False
        self._fade_anim.stop()
        self.setWindowOpacity(1.0)
        self._type_timer.stop()
        self._is_thought = False
        self._emotion = emotion
        self._full_text = text + " ▌"
        self._shown_chars = len(self._full_text)
        self._recompute_size()
        if not self.isVisible():
            self.show()
        self.update()
        self._hide_timer.start(16000)

    def follow_anchor(self, pet_rect: QtCore.QRect, screen_geom: QtCore.QRect) -> None:
        """Keep the bubble neatly above JingJing without clipping off screen edges."""
        bw, bh = self.width(), self.height()
        # Preferred: centered above JingJing's head
        x = pet_rect.center().x() - bw // 2
        y = pet_rect.top() - bh + 8

        if y < screen_geom.top() + 8:
            # Place to the left or right if pet is near top of screen
            y = max(screen_geom.top() + 8, pet_rect.top() + 18)
            if pet_rect.center().x() > screen_geom.center().x():
                x = pet_rect.left() - bw + 10
                self._pointer_side = "right"
            else:
                x = pet_rect.right() - 10
                self._pointer_side = "left"
        else:
            self._pointer_side = "bottom"

        x = max(screen_geom.left() + 8, min(screen_geom.right() - bw - 8, x))
        y = max(screen_geom.top() + 8, min(screen_geom.bottom() - bh - 8, y))
        self.move(int(x), int(y))

    def _recompute_size(self) -> None:
        fm = QtGui.QFontMetrics(self._font_body)
        rect = fm.boundingRect(
            QtCore.QRect(0, 0, self._max_text_width, 600),
            QtCore.Qt.TextWordWrap,
            self._full_text,
        )
        pad_x = 18
        pad_top = 34
        pad_bot = 14
        tail_h = 16
        w = max(145, min(self._max_text_width + pad_x * 2 + 12, rect.width() + pad_x * 2 + 14))
        h = max(68, rect.height() + pad_top + pad_bot) + tail_h + 8
        self.resize(int(w), int(h))

    def _advance_typewriter(self) -> None:
        self._shown_chars = min(len(self._full_text), self._shown_chars + 2)
        self.update()
        if self._shown_chars >= len(self._full_text):
            self._type_timer.stop()

    def _start_fade_out(self) -> None:
        if not self.isVisible():
            return
        self._fading_out = True
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_done(self) -> None:
        if self._fading_out:
            self.hide()
            self._fading_out = False

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            self._hide_timer.stop()
            self.hide()
            self.clicked.emit()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)

        margin = 6
        tail_h = 14
        box = QtCore.QRectF(margin, margin, self.width() - margin * 2, self.height() - margin * 2 - tail_h)

        # Soft ocean glow shadow
        shadow_path = QtGui.QPainterPath()
        shadow_path.addRoundedRect(box.translated(0, 3), 16, 16)
        painter.fillPath(shadow_path, QtGui.QColor(8, 18, 42, 75))

        # Main card fill
        bg_path = QtGui.QPainterPath()
        bg_path.addRoundedRect(box, 16, 16)

        grad = QtGui.QLinearGradient(box.topLeft(), box.bottomRight())
        if self._is_thought:
            grad.setColorAt(0.0, QtGui.QColor(22, 46, 92, 212))
            grad.setColorAt(1.0, QtGui.QColor(34, 70, 128, 205))
        else:
            grad.setColorAt(0.0, QtGui.QColor(14, 28, 60, 236))
            grad.setColorAt(1.0, QtGui.QColor(24, 52, 104, 230))
        painter.fillPath(bg_path, grad)

        # Pearl lace inner border + subtle gold top highlight
        if self._is_thought:
            pen = QtGui.QPen(QtGui.QColor(168, 222, 255, 195), 1.6, QtCore.Qt.DashLine)
        else:
            pen = QtGui.QPen(QtGui.QColor(170, 224, 255, 220), 1.8)
        painter.setPen(pen)
        painter.drawPath(bg_path)

        # Inner subtle pearl rim
        inner = QtGui.QPainterPath()
        inner.addRoundedRect(box.adjusted(2.5, 2.5, -2.5, -2.5), 13.5, 13.5)
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 42), 1.0))
        painter.drawPath(inner)

        # Pointer tail / thought bubbles
        cx = box.center().x()
        if self._is_thought:
            painter.setBrush(QtGui.QColor(28, 60, 114, 215))
            painter.setPen(QtGui.QPen(QtGui.QColor(170, 224, 255, 200), 1.4))
            painter.drawEllipse(QtCore.QPointF(cx, box.bottom() + 5), 5.0, 4.2)
            painter.drawEllipse(QtCore.QPointF(cx - 5, box.bottom() + 12), 3.0, 2.6)
        elif self._pointer_side == "bottom":
            poly = QtGui.QPolygonF([
                QtCore.QPointF(cx - 8, box.bottom() - 1),
                QtCore.QPointF(cx + 8, box.bottom() - 1),
                QtCore.QPointF(cx, box.bottom() + 10),
            ])
            painter.setBrush(QtGui.QColor(22, 48, 96, 232))
            painter.setPen(QtCore.Qt.NoPen)
            painter.drawPolygon(poly)
            painter.setPen(QtGui.QPen(QtGui.QColor(170, 224, 255, 220), 1.6))
            painter.drawLine(QtCore.QPointF(cx - 8, box.bottom()), QtCore.QPointF(cx, box.bottom() + 10))
            painter.drawLine(QtCore.QPointF(cx + 8, box.bottom()), QtCore.QPointF(cx, box.bottom() + 10))

        # Header badge + gold cross-star accent
        if self._is_thought:
            label, col_hex = "💭 鲸鲸内心OS", "#B8E4FF"
        else:
            label, col_hex = EMOTION_BADGES.get(self._emotion, ("🫧 鲸鲸", "#8CE0FF"))

        painter.setFont(self._font_title)
        painter.setPen(QtGui.QColor(col_hex))
        painter.drawText(
            QtCore.QRectF(box.left() + 14, box.top() + 8, box.width() - 40, 20),
            QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter,
            label,
        )
        # Decorative gold cross-star on top right
        painter.setPen(QtGui.QColor(242, 208, 128, 220))
        painter.drawText(
            QtCore.QRectF(box.right() - 28, box.top() + 7, 18, 20),
            QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
            "✦",
        )

        # Body text
        shown = self._full_text[: self._shown_chars]
        painter.setFont(self._font_body)
        painter.setPen(QtGui.QColor(242, 248, 255) if not self._is_thought else QtGui.QColor(214, 236, 255))
        text_rect = QtCore.QRectF(
            box.left() + 14,
            box.top() + 30,
            box.width() - 28,
            box.height() - 38,
        )
        painter.drawText(text_rect, QtCore.Qt.TextWordWrap | QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop, shown)
