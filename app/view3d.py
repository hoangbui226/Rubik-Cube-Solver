"""3D cube view: drag to orbit, wheel to zoom, animated face turns."""
import math
import time

import numpy as np
from OpenGL.GL import *  # noqa: F403
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QGridLayout, QWidget

import cube
from theme import IconButton

BG = (0.067, 0.075, 0.094)
BODY = (0.06, 0.06, 0.07)
# how the cube sits in the robot: white on top, red in front
PALETTE = {"U": (0.95, 0.95, 0.95), "R": (0.00, 0.30, 0.70), "F": (0.80, 0.10, 0.15),
           "D": (1.00, 0.84, 0.00), "L": (0.00, 0.62, 0.32), "B": (1.00, 0.45, 0.00)}
DEGREES = {"": 90, "2": 180, "'": -90}  # move suffix -> degrees, + = clockwise
CUBIES = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)]
STICKERS_OF = {p: [k for k, (q, _) in enumerate(cube.FACELETS) if q == p] for p in CUBIES}
BASIS = {0: ((0, 1, 0), (0, 0, 1)), 1: ((1, 0, 0), (0, 0, 1)), 2: ((1, 0, 0), (0, 1, 0))}


def _rounded(half=0.42, r=0.1, seg=4):
    pts = []
    for cx, cy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx * (half - r) + r * math.cos(a), cy * (half - r) + r * math.sin(a)))
    return pts


OUTLINE = _rounded()


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


ISO = math.degrees(math.atan(1 / math.sqrt(2)))  # 35.26 deg: true isometric tilt


def _pitch(n):
    return ISO + 90 * n


def corner(k, n):
    """Corner view after k quarter turns around and n quarter tilts (any ints): always 3 faces visible."""
    return rot_x(math.radians(_pitch(n))) @ rot_y(math.radians(-45 + 90 * k))


HOME = corner(0, 0)  # U, F, R visible
AXES = (("X", (1, 0, 0), "#e5484d"), ("Y", (0, 1, 0), "#46a758"), ("Z", (0, 0, 1), "#3e8bff"))


def _quat(m):
    w = math.sqrt(max(0.0, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2
    x = math.copysign(math.sqrt(max(0.0, 1 + m[0, 0] - m[1, 1] - m[2, 2])) / 2, m[2, 1] - m[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1 - m[0, 0] + m[1, 1] - m[2, 2])) / 2, m[0, 2] - m[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1 - m[0, 0] - m[1, 1] + m[2, 2])) / 2, m[1, 0] - m[0, 1])
    q = np.array([w, x, y, z])
    return q / np.linalg.norm(q)


def _mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(a, b, t):
    d = float(np.dot(a, b))
    if d < 0:  # take the short way round
        b, d = -b, -d
    if d > 0.9995:
        q = a + (b - a) * t
    else:
        th = math.acos(d)
        q = (math.sin((1 - t) * th) * a + math.sin(t * th) * b) / math.sin(th)
    return q / np.linalg.norm(q)


def turn_progress(t, deg, rpm, accel):
    """Share (0..1) of a move done after t seconds: same ramp up, cruise, ramp down as firmware/stepper.cpp."""
    rev, v = abs(deg) / 360, rpm / 60
    ramp = min(v / accel, math.sqrt(rev / accel))
    v = ramp * accel  # short moves never reach full speed
    total = rev / v + ramp
    if t >= total:
        return 1.0
    if t < ramp:
        return accel * t * t / 2 / rev
    if t > total - ramp:
        return 1 - accel * (total - t) ** 2 / 2 / rev
    return v * (t - ramp / 2) / rev


class AxisGizmo(QWidget):
    """Fusion-style X/Y/Z triad (x -> R, y -> U, z -> F) that follows the view rotation."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedSize(84, 84)
        view.rotated.connect(self.update)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c, L = QPointF(42, 42), 24
        f = p.font()
        f.setPointSizeF(8.5)
        f.setBold(True)
        p.setFont(f)
        ends = [(self.view.rot @ e, name, QColor(color)) for name, e, color in AXES]
        for v, name, color in sorted(ends, key=lambda t: t[0][2]):  # far axes first
            p.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c, QPointF(c.x() + v[0] * L, c.y() - v[1] * L))
            t = QPointF(c.x() + v[0] * (L + 10), c.y() - v[1] * (L + 10))
            p.drawText(QRectF(t.x() - 8, t.y() - 8, 16, 16), Qt.AlignCenter, name)


class ViewControls(QWidget):
    """Axis triad with arrows around it: each press (or hold) turns the view 90 deg, endlessly."""

    def __init__(self, view):
        super().__init__()
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(AxisGizmo(view), 1, 1)
        for icon, tip, pos, step in (("up", "Tilt up", (0, 1), dict(dn=-1)),
                                     ("down", "Tilt down", (2, 1), dict(dn=1)),
                                     ("left", "Turn left", (1, 0), dict(dk=-1)),
                                     ("right", "Turn right", (1, 2), dict(dk=1))):
            b = IconButton(icon, tip, size=36, clicked=lambda _=False, s=step: view.step_corner(**s))
            b.setAutoRepeat(True)  # hold to keep turning
            b.setAutoRepeatDelay(350)
            b.setAutoRepeatInterval(460)
            lay.addWidget(b, *pos, Qt.AlignCenter)


class CubeView(QOpenGLWidget):
    rotated = Signal()
    MIN_DIST, MAX_DIST, HOME_DIST = 6.0, 20.0, 10.5

    def __init__(self):
        super().__init__()
        self.state = cube.SOLVED
        self.palette = dict(PALETTE)
        self.rot = HOME.copy()
        self.dist = self.HOME_DIST
        self.bg = BG
        self.move, self.move_args, self.t0 = "", None, 0.0  # step the robot is doing right now, e.g. "R" or "U D2"
        self.last = None
        self.timer = QTimer(self, interval=16, timeout=self.update)
        self.corner = (0, 0)
        self.fly = None  # (q_from, q_to, t0) while the camera glides to a corner
        self.fly_timer = QTimer(self, interval=16, timeout=self._fly_tick)
        self.setMinimumSize(480, 420)

    # ---------- camera ----------
    def step_corner(self, dk=0, dn=0):
        """Unbounded quarter steps; dk>0 turns the cube right on screen, dn>0 tilts it down."""
        k, n = self.corner
        if math.cos(math.radians(_pitch(n))) < 0:
            dk = -dk  # cube is upside down: flip so left/right stay screen-relative
        self.corner = (k + dk, n + dn)
        self.fly_to(corner(*self.corner))

    def fly_to(self, rot, ms=450):
        self.fly = (_quat(self.rot), _quat(rot), time.perf_counter(), ms / 1000)
        self.fly_timer.start()

    def _fly_tick(self):
        a, b, t0, dur = self.fly
        t = min(1.0, (time.perf_counter() - t0) / dur)
        self.set_rot(_mat(slerp(a, b, t * t * (3 - 2 * t))))
        if t >= 1:
            self.fly_timer.stop()

    # ---------- turns (driven by the robot, see robot.py) ----------
    def begin_turn(self, move, rpm, accel):
        longest = max(abs(DEGREES[m[1:]]) for m in move.split())  # a shorter turn ends at the same time
        self.move, self.move_args, self.t0 = move, (longest, rpm, accel), time.perf_counter()
        self.timer.start()

    def end_turn(self, done):
        """done: the board confirmed the move; otherwise the picture goes back."""
        if done:
            self.state = cube.apply_all(self.state, self.move.split())
        self.move = ""
        self.timer.stop()
        self.update()

    def _layers(self):
        """Face -> GL angle of the layers that are turning."""
        if not self.move:
            return {}
        done = turn_progress(time.perf_counter() - self.t0, *self.move_args)
        return {m[0]: -DEGREES[m[1:]] * done for m in self.move.split()}  # GL angles are counter-clockwise

    def set_state(self, state):
        self.state = state
        self.update()

    def set_bg(self, rgb):
        self.bg = rgb
        self.update()

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        self.fly_timer.stop()  # dragging takes over from a glide
        self.last = e.position()

    def mouseMoveEvent(self, e):
        if self.last is None:
            return
        d = e.position() - self.last
        self.last = e.position()
        self.set_rot(rot_x(math.radians(d.y() * 0.5)) @ rot_y(math.radians(d.x() * 0.5)) @ self.rot)

    def set_rot(self, rot):
        self.rot = np.array(rot, dtype=float)
        self.update()
        self.rotated.emit()

    def mouseReleaseEvent(self, e):
        self.last = None

    def mouseDoubleClickEvent(self, e):
        self.corner = (0, 0)
        self.fly_to(HOME)

    def wheelEvent(self, e):
        self.dist = min(self.MAX_DIST, max(self.MIN_DIST, self.dist - e.angleDelta().y() / 240))
        self.update()

    # ---------- GL ----------
    def initializeGL(self):
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_MULTISAMPLE)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_COLOR_MATERIAL)
        glEnable(GL_NORMALIZE)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glLightModelfv(GL_LIGHT_MODEL_AMBIENT, (0.62, 0.62, 0.62, 1))
        glLightModeli(GL_LIGHT_MODEL_TWO_SIDE, GL_TRUE)
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.45, 0.45, 0.45, 1))

    def _camera(self):
        glClearColor(*self.bg, 1)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        w, h = max(1, self.width()), max(1, self.height())
        a, s = w / h, 0.5
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glFrustum(-a * s, a * s, -s, s, 1.0, 50.0)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        glLightfv(GL_LIGHT0, GL_POSITION, (0.2, 1.0, 0.8, 0.0))
        glTranslatef(0, 0, -self.dist)
        m = np.eye(4, dtype=np.float32)
        m[:3, :3] = self.rot
        glMultMatrixf(np.ascontiguousarray(m.T))

    def paintGL(self):
        self._camera()
        self._cubies(self._layers())

    def _cubies(self, layers):
        for p in CUBIES:
            glPushMatrix()
            for face, angle in layers.items():
                if cube.dot(p, cube.NORMAL[face]) == 1:
                    glRotatef(angle, *cube.NORMAL[face])
            self._cubie(p)
            glPopMatrix()

    def _cubie(self, p):
        glColor3f(*BODY)
        h = 0.49
        for ax in range(3):
            for sgn in (-1, 1):
                n = [0, 0, 0]
                n[ax] = sgn
                u, v = BASIS[ax]
                c = [p[i] + n[i] * h for i in range(3)]
                glNormal3f(*n)
                glBegin(GL_QUADS)
                for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    glVertex3f(*[c[i] + (u[i] * x + v[i] * y) * h for i in range(3)])
                glEnd()
        for k in STICKERS_OF[p]:
            n = cube.FACELETS[k][1]
            u, v = BASIS[[abs(x) for x in n].index(1)]
            c = [p[i] + n[i] * 0.495 for i in range(3)]
            glColor3f(*self.palette[self.state[k]])
            glNormal3f(*n)
            glBegin(GL_POLYGON)
            for x, y in OUTLINE:
                glVertex3f(*[c[i] + u[i] * x + v[i] * y for i in range(3)])
            glEnd()
