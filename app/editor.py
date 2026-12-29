"""Scan page: the cube unfolded in 2D or as a 3D model. Paint the stickers by hand or fill them from the camera, then apply."""
import math
import time

from OpenGL.GL import (GL_LIGHTING, GL_LINE_LOOP, GL_POLYGON, glBegin, glColor3f, glDisable, glEnable, glEnd, glLineWidth,
                       glNormal3f, glVertex3f)
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

import infer
import solver
from cube import FACELETS, FACES, NORMAL, SOLVED
from theme import T, text_on
from view3d import BASIS, HOME, OUTLINE, STICKERS_OF, CubeView, ViewControls

NET = {"U": (1, 0), "L": (0, 1), "F": (1, 1), "R": (2, 1), "B": (3, 1), "D": (1, 2)}
BLANK = infer.BLANK
EMPTY = "".join(BLANK * 4 + f + BLANK * 4 for f in FACES)  # only the centers, they never move
ORDER = "UDFBRL"  # colors in the choices: opposite sides next to each other
CHOICE = 62  # size of the big choices beside the 3D cube, px
FREE = [(x, y) for x in (0, 6, 9) for y in (0, 6)]  # empty 3 x 3 areas of the net


FLIGHT = 0.7  # seconds a filled-in color takes to appear over its sticker and press onto it


def flight(t):
    """t 0..1 -> (size, height): it grows over its sticker, then goes straight down (height 1..0)."""
    grow, way = min(1.0, t / 0.25), max(0.0, (t - 0.35) / 0.65)
    return 1 - (1 - grow) ** 3, 1 - way * way * (3 - 2 * way)


def draw_choices(p, boxes, colors, texts):
    """texts: how many stickers have each color, faint on it."""
    f = p.font()
    f.setPixelSize(max(9, round(boxes[0].width() * 0.26)))
    p.setFont(f)
    for box, color, text in zip(boxes, colors, texts):
        p.setOpacity(0.9)
        p.setPen(QPen(QColor("#ffffff"), 1.5))
        p.setBrush(color)
        p.drawRoundedRect(box, box.width() * 0.12, box.width() * 0.12)
        p.setOpacity(0.5)
        p.setPen(QColor(text_on(color)))
        p.drawText(box, Qt.AlignCenter, text)


def hit(boxes, pos):
    """Index of the box at this position, or None."""
    return next((i for i, box in enumerate(boxes) if box.contains(pos)), None)


class NetWidget(QWidget):
    """54 stickers in Kociemba order, unfolded; colors[k] is a QColor or None."""
    clicked = Signal(int)
    missed = Signal()  # clicked beside the net
    picked = Signal(int)  # one of the choices for the asked sticker

    def __init__(self, labels=None):
        super().__init__()
        self.flying, self.fly_t = {}, 0.0  # sticker -> QColor on its way, share of the flight done
        self.ask = None  # (sticker, QColors to choose from, their counts)
        self.colors, self.labels = [None] * 54, labels or {}  # labels: face -> text on its center
        self.setMinimumSize(280, 210)

    def _geom(self):
        s = min(self.width() / 12, self.height() / 9)
        return s, (self.width() - 12 * s) / 2, (self.height() - 9 * s) / 2

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, ox, oy = self._geom()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#15171c"))
        for fx, fy in NET.values():
            p.drawRoundedRect(QRectF(ox + fx * 3 * s, oy + fy * 3 * s, 3 * s, 3 * s).adjusted(0.5, 0.5, -0.5, -0.5),
                              s * 0.14, s * 0.14)
        f = p.font()
        f.setPixelSize(max(8, round(s * 0.24)))
        f.setBold(True)
        p.setFont(f)
        gap = max(1.5, s * 0.04)
        for k in range(54):
            face = FACES[k // 9]
            r, c = divmod(k % 9, 3)
            rect = QRectF(ox + (NET[face][0] * 3 + c) * s, oy + (NET[face][1] * 3 + r) * s, s, s).adjusted(
                gap, gap, -gap, -gap)
            color = self.colors[k] or QColor(T["border"])
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(rect, s * 0.1, s * 0.1)
            if k % 9 == 4 and face in self.labels:
                p.setPen(QColor(text_on(color)))
                p.drawText(rect, Qt.AlignCenter, self.labels[face])

        if self.ask:
            face, (r, c) = FACES[self.ask[0] // 9], divmod(self.ask[0] % 9, 3)
            p.setOpacity(1)
            p.setPen(QPen(QColor(T["accent"]), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(ox + (NET[face][0] * 3 + c) * s, oy + (NET[face][1] * 3 + r) * s, s, s).adjusted(
                gap, gap, -gap, -gap), s * 0.1, s * 0.1)
            draw_choices(p, self.choices(), *self.ask[1:])
        size, height = flight(self.fly_t)
        size *= 1 + 0.7 * height  # nearer to the user: bigger
        p.setOpacity(1)
        p.setPen(QPen(QColor("#ffffff"), 1.5))
        for k, color in self.flying.items():
            (fx, fy), (r, c) = NET[FACES[k // 9]], divmod(k % 9, 3)
            x, y, half = fx * 3 + c + 0.5, fy * 3 + r + 0.5, size / 2
            p.setBrush(color)
            p.drawRoundedRect(QRectF(ox + (x - half) * s, oy + (y - half) * s, size * s, size * s), s * 0.1, s * 0.1)

    @staticmethod
    def _free(x, y):
        """Middle cell of the empty area of the net that is nearest to this cell."""
        return min(((a + 1, b + 1) for a, b in FREE), key=lambda m: math.dist(m, (x, y)))

    def choices(self):
        """Boxes of the choices, in the empty area of the net that is nearest to the asked sticker."""
        if not self.ask:
            return []
        s, ox, oy = self._geom()
        (fx, fy), (r, c) = NET[FACES[self.ask[0] // 9]], divmod(self.ask[0] % 9, 3)
        x, y = self._free(fx * 3 + c, fy * 3 + r)
        n = len(self.ask[1])
        cols = 2 if n <= 4 else 3
        return [QRectF(ox + (x + 0.55 - cols / 2 + i % cols) * s, oy + (y - 0.45 + i // cols) * s, 0.9 * s, 0.9 * s)
                for i in range(n)]

    def _at(self, pos):
        s, ox, oy = self._geom()
        gx, gy = int((pos.x() - ox) // s), int((pos.y() - oy) // s)
        return self._index(gx, gy)

    def _index(self, gx, gy):
        """Sticker in this cell of the net, or None."""
        for f, (fx, fy) in NET.items():
            if fx * 3 <= gx < fx * 3 + 3 and fy * 3 <= gy < fy * 3 + 3:
                return FACES.index(f) * 9 + (gy - fy * 3) * 3 + (gx - fx * 3)
        return None

    def mousePressEvent(self, e):
        choice, k = hit(self.choices(), e.position()), self._at(e.position())
        if choice is not None:
            self.picked.emit(choice)
        elif k is not None:
            self.clicked.emit(k)
        else:
            self.missed.emit()


class FaceNames(QWidget):
    """Name of each face over the 3D cube: on its center if visible, beside the cube if it is on the far side."""

    def __init__(self, view, faces):
        super().__init__(view)
        self.view, self.faces = view, faces
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        view.rotated.connect(self.update)

    def paintEvent(self, _):
        view, p = self.view, QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = p.font()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        boxes = view.choices()
        for face, (_, side, color) in self.faces.items():
            center = view.rot @ NORMAL[face] * 1.5
            seen = (-center[2] + view.dist) * center[2] > center[0] ** 2 + center[1] ** 2  # it looks at the camera
            asked = boxes and face == FACES[view.ask[0] // 9]
            if boxes and not seen and not asked:
                continue  # the choices need the place beside the cube
            x, y, z = center if seen else center * 3.2
            if not seen and not asked and math.hypot(x, y) / (view.dist - z) < 2.2 / view.dist:
                continue  # straight behind the cube: it would cover the front
            k = self.height() / (view.dist - z)
            text = f"{side} · {face}"
            w = p.fontMetrics().horizontalAdvance(text) + 18
            box = QRectF(self.width() / 2 + x * k - w / 2, self.height() / 2 - y * k - 12, w, 24)
            if asked and not seen:  # the asked sticker is out of sight: say above the choices where it is
                box.moveTopLeft(QPointF(boxes[0].x(), boxes[0].y() - 32))
            p.setOpacity(1 if seen or asked else 0.6)
            p.setPen(QColor("#15171c"))
            p.setBrush(QColor(color))
            p.drawRoundedRect(box, 7, 7)
            p.setPen(QColor(text_on(color)))
            p.drawText(box, Qt.AlignCenter, text)
        if boxes:
            draw_choices(p, boxes, [QColor(self.faces[f][2]) for f in view.ask[1]], view.ask[2])


class PaintCube(CubeView):
    """3D cube: a click reports the sticker under the mouse, a drag rotates."""
    clicked = Signal(int)
    missed = Signal()  # clicked beside the cube
    picked = Signal(int)  # one of the choices for the asked sticker

    def __init__(self, faces):
        super().__init__()
        self.palette = {f: QColor(c).getRgbF()[:3] for f, (_, _s, c) in faces.items()} | {BLANK: (0.32, 0.34, 0.40)}
        self.dist = 8.0  # closer than on the main page: easier to click
        self.pressed = None  # where a possible click started
        self.ask = None  # (sticker, colors to choose from, their counts)
        self.flying, self.fly_t = {}, 0.0  # sticker -> color on its way, share of the flight done
        self.names = FaceNames(self, faces)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.controls = ViewControls(self)
        lay.addWidget(self.controls, 0, Qt.AlignRight | Qt.AlignTop)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.names.resize(self.size())

    def wheelEvent(self, e):
        super().wheelEvent(e)
        self.names.update()

    def home(self):
        self.fly_timer.stop()
        self.corner = (0, 0)
        self.set_rot(HOME)

    def paintGL(self):
        super().paintGL()
        for k, letter in self.flying.items():
            self._fly_sticker(k, letter)
        if not self.ask:
            return
        (pos, n), (r, g, b, _) = FACELETS[self.ask[0]], QColor(T["accent"]).getRgbF()
        u, v = BASIS[[abs(x) for x in n].index(1)]
        glDisable(GL_LIGHTING)
        glLineWidth(3)
        glColor3f(r, g, b)
        glBegin(GL_LINE_LOOP)  # frame around the asked sticker
        for x, y in OUTLINE:
            glVertex3f(*[pos[i] + n[i] * 0.52 + u[i] * x + v[i] * y for i in range(3)])
        glEnd()
        glEnable(GL_LIGHTING)

    def _fly_sticker(self, k, letter):
        """One color on its way: parallel to its face, straight above its sticker."""
        size, height = flight(self.fly_t)
        pos, n = FACELETS[k]
        u, v = BASIS[[abs(x) for x in n].index(1)]
        away = 0.51 + height * (1.6 if (self.rot @ n)[2] > 0 else 3.0)  # a hidden face: far enough to show beside the cube
        glColor3f(*self.palette[letter])
        glNormal3f(*n)
        glBegin(GL_POLYGON)
        for x, y in OUTLINE:
            glVertex3f(*[pos[i] + n[i] * away + (u[i] * x + v[i] * y) * size for i in range(3)])
        glEnd()

    def _screen(self, point):
        x, y, z = self.rot @ point
        k = self.height() / (self.dist - z)
        return self.width() / 2 + x * k, self.height() / 2 - y * k

    def choices(self):
        """Boxes of the choices: flat, left or right of the whole cube, at the height of the asked sticker."""
        if not self.ask:
            return []
        pos, n = FACELETS[self.ask[0]]
        x, y = self._screen([p + 0.5 * a for p, a in zip(pos, n)])
        xs = [self._screen((a, b, c))[0] for a in (-1.5, 1.5) for b in (-1.5, 1.5) for c in (-1.5, 1.5)]
        left, gap = x < self.width() / 2, 10
        room = min(xs) if left else self.width() - max(xs)
        n = len(self.ask[1])
        rows = (n + 1) // 2
        top = 40 if left else self.controls.geometry().bottom() + 40  # room for the name of a hidden face
        size = max(24, min(CHOICE, (room - 4 * gap) / 2, (self.height() - top) / rows - gap))
        x0 = min(xs) - 3 * gap - 2 * size if left else max(xs) + 2 * gap
        tall = rows * (size + gap)
        y0 = max(top, min(y - tall / 2, self.height() - tall))
        return [QRectF(x0 + i % 2 * (size + gap), y0 + i // 2 * (size + gap), size, size) for i in range(n)]

    def _ray(self, pos):
        """Direction and start of the line of sight through this widget position, in cube coordinates."""
        h = self.height()
        return (self.rot.T @ ((pos.x() - self.width() / 2) / h, (h / 2 - pos.y()) / h, -1),
                self.rot.T @ (0, 0, self.dist))

    def pick(self, pos):
        """Index of the sticker at this widget position, or None. Follows the camera in CubeView._camera()."""
        ray, eye = self._ray(pos)
        for normal in NORMAL.values():
            toward = ray @ normal
            if toward < 0:  # this face looks at the camera
                hit = eye + ray * ((1.5 - eye @ normal) / toward)
                if max(abs(hit)) < 1.5001:
                    cubie = tuple(min(1, max(-1, round(x))) for x in hit)
                    return FACELETS.index((cubie, normal))
        return None

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        self.pressed = e.position()

    def mouseMoveEvent(self, e):
        if self.pressed is not None:
            if (e.position() - self.pressed).manhattanLength() < QApplication.startDragDistance():
                return
            self.pressed = None
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        pressed, self.pressed = self.pressed, None
        if pressed is None:
            return
        choice, k = hit(self.choices(), pressed), self.pick(pressed)
        if choice is not None:
            self.picked.emit(choice)
        elif k is not None:
            self.clicked.emit(k)
        else:
            self.missed.emit()

    def mouseDoubleClickEvent(self, e):
        self.mousePressEvent(e)  # two quick clicks are two clicks, they do not reset the view


class CubeEditor(QWidget):
    applied = Signal(str)  # a complete, possible cube state
    cameraRequested = Signal()

    def __init__(self, faces):
        """faces: cube face letter -> (color name, side of the robot, color)."""
        super().__init__()
        self.faces, self.dirty = faces, False  # dirty: edited but not applied yet
        self.entered = self.state = SOLVED  # what the user entered; the same plus the colors that follow from it
        self.fly_start, self.fly_timer = 0.0, QTimer(self, interval=16, timeout=self._fly_tick)
        self.net = NetWidget({f: side for f, (_, side, _c) in faces.items()})
        self.net.setMinimumSize(480, 360)
        self.net.setCursor(Qt.PointingHandCursor)
        self.cube = PaintCube(faces)
        for view in (self.net, self.cube):
            view.clicked.connect(self._ask)
            view.missed.connect(lambda: self._ask(None))
            view.picked.connect(self._pick)
        self.views = QStackedWidget()
        self.views.addWidget(self.net)
        self.views.addWidget(self.cube)
        self.hint = QLabel(objectName="muted")
        self.view_btn = QPushButton(clicked=lambda: self.show_view(1 - self.views.currentIndex()))
        self.message = QLabel(objectName="muted", alignment=Qt.AlignCenter, wordWrap=True)
        self.apply_btn = QPushButton("Use this cube", objectName="primary", clicked=self._apply)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(QLabel("Cube", objectName="title"))
        top.addSpacing(12)
        top.addWidget(self.hint, 1)
        top.addWidget(self.view_btn)
        for text, slot in (("Camera…", self.cameraRequested.emit), ("Clear", lambda: self.edit(EMPTY)),
                           ("Solved", lambda: self.edit(SOLVED))):
            top.addWidget(QPushButton(text, clicked=lambda _=False, s=slot: s()))
        top.addWidget(self.apply_btn)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(18)
        lay.addLayout(top)
        lay.addWidget(self.views, 1)
        lay.addWidget(self.message)
        self.show_view(0)
        self.load(SOLVED)

    def show_view(self, i):
        """0: unfolded, 1: 3D. Both show and edit the same cube."""
        self.views.setCurrentIndex(i)
        self.view_btn.setText("2D view" if i else "3D view")
        self.hint.setText("Click a sticker, then choose its color. Drag to rotate." if i else
                          "White on top, red in front. Click a sticker, then choose its color.")
        self.cube.home()

    def load(self, state):
        """Show the cube the app knows, unless the user is in the middle of editing."""
        if not self.dirty:
            self.edit(state)
            self.dirty = False

    def edit(self, state, animate=False):
        """animate: colors that are filled in now fly to their stickers. The state has them at once."""
        before, self.entered, self.dirty = self.state, state, True
        could = infer.possible(state)
        if could:  # fill in what can only be one color
            state = "".join(next(iter(could[k])) if c == BLANK and len(could[k]) == 1 else c for k, c in enumerate(state))
        self.state, self.valid = state, could is not None
        self._fly({k: c for k, c in enumerate(state) if animate and self.entered[k] == BLANK and c not in (BLANK, before[k])})
        self._ask(None)
        missing = state.count(BLANK)
        wrong = [self.faces[f][0].lower() for f in FACES if state.count(f) > 9]
        if wrong:
            text = f"Too many {' and '.join(wrong)} stickers: every color must be there 9 times."
        elif missing and not could:
            text = "No real cube looks like this: a color is wrong. Correct it to get suggestions again."
        else:
            text = "" if missing else solver.check(state)
        self.apply_btn.setEnabled(not missing and not text)
        self.message.setText(text)  # only problems

    def _fly(self, fresh):
        """Send these colors on their way; those that still were are put down at once."""
        self.fly_start = time.perf_counter()
        self.net.flying, self.cube.flying = {k: QColor(self.faces[c][2]) for k, c in fresh.items()}, fresh
        self.net.fly_t = self.cube.fly_t = 0.0
        shown = "".join(BLANK if k in fresh else c for k, c in enumerate(self.state))
        self.net.colors = [None if c == BLANK else QColor(self.faces[c][2]) for c in shown]
        self.net.update()
        self.cube.set_state(shown)
        self.fly_timer.start() if fresh else self.fly_timer.stop()

    def _fly_tick(self):
        t = (time.perf_counter() - self.fly_start) / FLIGHT
        if t >= 1:
            self._fly({})
            return
        self.net.fly_t = self.cube.fly_t = t
        self.net.update()
        self.cube.update()

    def _choices(self, k):
        """Colors to offer for this sticker. A known one may change: the rest of its piece does not count then."""
        state = self.entered
        if self.state[k] != BLANK:
            state = "".join(BLANK if j in infer.PIECE_OF[k] else c for j, c in enumerate(state))
        found = (infer.possible(state) or {}).get(k, ())
        return [f for f in ORDER if len(found) < 2 or f in found]  # nothing to choose: let the user correct anything

    def _ask(self, k):
        """Show the colors that this sticker can have, None or a center: close them."""
        if k is not None and k % 9 == 4:
            k = None
        self.asked, self.choices = k, [] if k is None else self._choices(k)
        counts = [f"{self.state.count(f)}/9" for f in self.choices]
        self.net.ask = k if k is None else (k, [QColor(self.faces[f][2]) for f in self.choices], counts)
        self.cube.ask = k if k is None else (k, self.choices, counts)
        self.net.update()
        self.cube.update()
        self.cube.names.update()

    def _pick(self, i):
        self._enter(self.asked, self.choices[i])

    def _enter(self, k, color):
        """Set the color, then ask for the next blank sticker of the same piece."""
        self._paint(k, color)
        rest = [j for j in infer.PIECE_OF[k] if self.state[j] == BLANK]
        if self.views.currentIndex():  # 3D: the one that faces the user most
            rest.sort(key=lambda j: -(self.cube.rot @ FACELETS[j][1])[2])
        self._ask(rest[0] if rest else None)

    def _paint(self, k, color):
        if self.state[k] == color:
            return
        state = self.entered[:k] + color + self.entered[k + 1:]
        if self.valid and infer.possible(state) is None:  # the newest color wins over the others of its piece
            alone = "".join(BLANK if j != k and j in infer.PIECE_OF[k] else c for j, c in enumerate(state))
            if infer.possible(alone):
                state = alone
        self.edit(state, animate=True)

    def _apply(self):
        self.applied.emit(self.state)
