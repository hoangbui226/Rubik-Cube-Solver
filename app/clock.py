"""Solve clock above the cube, and the finish animation that brings it to the middle of the window."""
import math
import random
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from theme import T

MIN_MOVES = 10  # shorter solutions are not a real solve and must not become the best time
SMALL, BIG = 34, 132  # clock digits, px
ZOOM_IN, HOLD, ZOOM_OUT = 0.55, 2.8, 0.45  # seconds
GOLD = "#ffc83d"
CUBE = ("#ff4b55", "#ff8a2a", "#ffd60a", "#2fd07a", "#4d8dff", "#ffffff")  # confetti


def show_time(seconds):
    m, s = divmod(round(seconds * 100) / 100, 60)
    return f"{int(m)}:{s:05.2f}" if m else f"{s:.2f}"


def font(px, bold=True):
    f = QFont("Segoe UI")
    f.setPixelSize(max(1, round(px)))
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


class SolveClock(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings, self.started, self.seconds, self.lifted = settings, None, 0.0, False
        self.best = int(settings.value("solve/best_ms", 0)) / 1000  # 0: none yet
        self.setFixedHeight(SMALL + 16)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def start(self):
        self.started, self.seconds = time.perf_counter(), 0.0
        self.timer.start()

    def _tick(self):
        self.seconds = time.perf_counter() - self.started
        self.update()

    def stop(self):
        self._tick()
        self.started = None
        self.timer.stop()
        return self.seconds

    def reset(self):
        self.started, self.seconds = None, 0.0
        self.timer.stop()
        self.update()

    def record(self, moves):
        """Keep the time of a finished solve if it is the fastest. Returns True for a new best."""
        if moves < MIN_MOVES or (self.best and self.seconds >= self.best):
            return False
        self.best = self.seconds
        self.settings.setValue("solve/best_ms", round(self.best * 1000))
        return True

    def paintEvent(self, _):
        if self.lifted:  # the overlay is drawing it
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        text, f = show_time(self.seconds), font(SMALL)
        p.setFont(f)
        p.setPen(QColor(T["accent"] if self.started else T["text"] if self.seconds else T["muted"]))
        p.drawText(self.rect(), Qt.AlignCenter, text)
        if self.best:
            x = self.width() / 2 + QFontMetricsF(f).horizontalAdvance(text) / 2 + 16
            p.setFont(font(14, False))
            p.setPen(QColor(T["muted"]))
            p.drawText(QRectF(x, 0, 200, self.height()), Qt.AlignLeft | Qt.AlignVCenter, f"Best {show_time(self.best)} s")


class FinishOverlay(QWidget):
    """Covers the window: dims it, zooms the clock to the middle, holds, then puts everything back."""

    def __init__(self, parent, clock):
        super().__init__(parent)
        self.clock, self.new_best, self.t0, self.out = clock, False, 0.0, None
        self.timer = QTimer(self, interval=16, timeout=self._tick)
        self.hide()

    def play(self, new_best):
        self.new_best, self.t0, self.out = new_best, time.perf_counter(), None
        self.confetti = [(random.uniform(-math.pi, 0), random.uniform(0.15, 0.65), random.uniform(4, 8),
                          random.uniform(-500, 500), random.choice(CUBE)) for _ in range(45)]  # angle, speed, size, spin
        self.setGeometry(self.parentWidget().rect())
        self.clock.lifted = True
        self.clock.update()
        self.raise_()
        self.show()
        self.timer.start()

    def _progress(self):
        """0: clock at its place, 1: big in the middle."""
        now = time.perf_counter()
        if self.out is None and now - self.t0 > ZOOM_IN + HOLD:
            self.out = now
        if self.out is not None:
            t = max(0.0, 1 - (now - self.out) / ZOOM_OUT)
            return t * t * (3 - 2 * t)
        t = min(1.0, (now - self.t0) / ZOOM_IN)
        return 1 - (1 - t) ** 3

    def _tick(self):
        if self.out is not None and time.perf_counter() - self.out >= ZOOM_OUT:
            self.timer.stop()
            self.hide()
            self.clock.lifted = False
            self.clock.update()
            return
        self.setGeometry(self.parentWidget().rect())  # the window may be resized meanwhile
        self.update()

    def mousePressEvent(self, _):
        if self.out is None:
            self.out = time.perf_counter()  # a click ends it early

    def paintEvent(self, _):
        t, p = self._progress(), QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(5, 6, 9, round(225 * t)))
        start = QPointF(self.clock.mapTo(self.parentWidget(), QPoint(self.clock.width() // 2, self.clock.height() // 2)))
        middle = start + (QRectF(self.rect()).center() - start) * t
        text, f = show_time(self.clock.seconds), font(SMALL + (min(BIG, self.width() / 7) - SMALL) * t)
        width = QFontMetricsF(f).horizontalAdvance(text)
        self._paint_confetti(p, t)
        box = QRectF(middle.x() - width, middle.y() - f.pixelSize(), 2 * width, 2 * f.pixelSize())
        color = QColor(GOLD if self.new_best else "#6d93ff")
        p.setFont(f)
        glow = QColor(color)
        glow.setAlphaF(0.10 * t)
        m, path = QFontMetricsF(f), QPainterPath()
        path.addText(middle.x() - width / 2, middle.y() + (m.ascent() - m.descent()) / 2, f, text)
        for w in (6, 12, 20):  # soft glow around the digits
            p.strokePath(path, QPen(glow, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setPen(color)
        p.drawText(box, Qt.AlignCenter, text)

        p.setOpacity(max(0.0, 2 * t - 1))  # the words come in when the clock has almost arrived
        p.setFont(font(44))
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(0, middle.y() - 0.62 * f.pixelSize() - 72, self.width(), 60), Qt.AlignCenter, "SOLVED")
        if self.new_best:
            p.setFont(font(24))
            p.setPen(QColor(GOLD))
            p.drawText(QRectF(0, middle.y() + 0.62 * f.pixelSize(), self.width(), 36), Qt.AlignCenter, "NEW BEST TIME")
        if self.clock.best:
            x = middle.x() + width / 2 + 36
            p.setFont(font(15, False))
            p.setPen(QColor("#9aa1b2"))
            p.drawText(QRectF(x, middle.y() - 30, 200, 22), Qt.AlignLeft | Qt.AlignVCenter, "Best solve")
            p.setFont(font(30))
            p.setPen(QColor(GOLD))
            p.drawText(QRectF(x, middle.y() - 8, 260, 40), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{show_time(self.clock.best)} s")

    def _paint_confetti(self, p, t):
        """Thrown up from the middle, then falling; it fades with the rest."""
        s = time.perf_counter() - self.t0 - 0.35
        if s <= 0:
            return
        p.save()
        p.setPen(Qt.NoPen)
        p.setOpacity(t if self.out else 1)
        h = self.height()
        for angle, speed, size, spin, color in self.confetti:
            way = speed * h * (1 - math.exp(-1.6 * s))  # the air slows it down
            p.save()
            p.translate(self.width() / 2 + math.cos(angle) * way, h / 2 + math.sin(angle) * way + 0.16 * h * s * s)
            p.rotate(spin * s)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(-size / 2, -size / 2, size, size), 2, 2)
            p.restore()
        p.restore()
