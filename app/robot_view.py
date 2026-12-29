"""3D view of the whole robot (CAD model) with the cube; the layer and rod of a turning motor move with it."""
import os
import time

import numpy as np
from OpenGL.GL import *  # noqa: F403
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget

import cube
from view3d import PALETTE, CubeView

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_model.npz")
UNITS_PER_CAD = 1 / 2000  # 0.01 mm -> cubie size (20 mm)
CAD_TO_VIEW = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=np.float32)  # Z up -> Y up
CHANGE = 0.9  # seconds to change between the cube and the whole robot
MOTOR_AT = 5.0  # distance from the cube center to a motor label


class Labels(QWidget):
    """U1..U6 tags drawn over the 3D view."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        view.rotated.connect(self.update)

    def paintEvent(self, _):
        view, p = self.view, QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(p.font())
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        tags = [(view.rot @ (np.array(cube.NORMAL[face]) * MOTOR_AT), m) for m, face in view.faces.items()]
        for (x, y, z), m in sorted(tags, key=lambda t: t[0][2]):  # far motors first
            k = self.height() / (view.dist - z)
            color, text = ("#4a4f5c", "#a0a6b4") if m in view.off else view.colors[m]
            box = QRectF(self.width() / 2 + x * k - 16, self.height() / 2 - y * k - 12, 32, 24)
            p.setOpacity(view.shown * (1 if m in view.active else 0.25 if view.active else 1 if z > -1 else 0.55))
            p.setPen(QColor("#15171c"))
            p.setBrush(QColor(color))
            p.drawRoundedRect(box, 7, 7)
            p.setPen(QColor(text))
            p.drawText(box, Qt.AlignCenter, f"U{m}")


class RobotView(CubeView):
    MIN_DIST, MAX_DIST, HOME_DIST = 9.0, 36.0, 17.0

    def __init__(self, faces, colors):
        """faces: motor -> cube face letter, colors: motor -> (color, text color)."""
        super().__init__()
        self.faces, self.colors = faces, colors
        self.setMinimumSize(320, 320)
        self.setToolTip("Drag to rotate, scroll to zoom, double-click to reset")
        self.active, self.off = set(), set()  # motors that are turning, motors that are off
        self.labels = Labels(self)
        self.motor_palette = {faces[m]: QColor(c).getRgbF()[:3] for m, (c, _) in colors.items()}
        self.shown = 1.0  # how much of the machine can be seen, 0: only the cube
        self.change_timer = QTimer(self, interval=16, timeout=self._change_tick)
        self.show_machine(True)

    def show_machine(self, on, animate=False):
        """The whole robot, or only the cube like a plain CubeView."""
        self.machine = on
        limits = RobotView if on else CubeView
        self.MIN_DIST, self.MAX_DIST = limits.MIN_DIST, limits.MAX_DIST
        self.change = (self.shown, self.dist, time.perf_counter())
        if animate:
            self.change_timer.start()
        else:
            self._show_share(1.0)

    def _change_tick(self):
        t = min(1.0, (time.perf_counter() - self.change[2]) / CHANGE)
        self._show_share(t * t * (3 - 2 * t))
        if t >= 1:
            self.change_timer.stop()

    def _show_share(self, t):
        """t 0..1: share of the way from self.change to the picture that was asked for."""
        shown, dist, _ = self.change
        home = self.HOME_DIST if self.machine else CubeView.HOME_DIST
        self.shown = shown + (self.machine - shown) * t
        self.dist = 1 / (1 / dist + (1 / home - 1 / dist) * t)  # the size on screen changes evenly
        self.palette = {f: tuple(a + (b - a) * self.shown for a, b in zip(PALETTE[f], self.motor_palette[f]))
                        for f in cube.FACES}
        self.labels.setVisible(self.shown > 0)
        self.labels.update()
        self.update()

    def begin_turn(self, move, rpm, accel):
        super().begin_turn(move, rpm, accel)
        self.active = {m for m, face in self.faces.items() if face in move}
        self.labels.update()

    def end_turn(self, done):
        super().end_turn(done)
        self.active = set()
        self.labels.update()

    # ---------- view ----------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.labels.resize(self.size())

    def wheelEvent(self, e):
        super().wheelEvent(e)
        self.labels.update()

    def mouseDoubleClickEvent(self, e):
        if self.machine:
            self.dist = self.HOME_DIST
        super().mouseDoubleClickEvent(e)

    def initializeGL(self):
        super().initializeGL()
        self.lists = {}
        with np.load(MODEL) as data:
            for name in ["body"] + [f"rod{m}" for m in self.faces]:
                v, n, c = (np.ascontiguousarray(data[f"{name}_{k}"]) for k in "vnc")
                self.lists[name] = glGenLists(1)
                for s in (GL_VERTEX_ARRAY, GL_NORMAL_ARRAY, GL_COLOR_ARRAY):
                    glEnableClientState(s)
                glVertexPointer(3, GL_SHORT, 0, v)
                glNormalPointer(GL_BYTE, 0, n)
                glColorPointer(3, GL_UNSIGNED_BYTE, 0, c)
                glNewList(self.lists[name], GL_COMPILE)
                glDrawArrays(GL_TRIANGLES, 0, len(v))
                glEndList()
                for s in (GL_VERTEX_ARRAY, GL_NORMAL_ARRAY, GL_COLOR_ARRAY):
                    glDisableClientState(s)

    def _model(self, name):
        glPushMatrix()
        glMultMatrixf(CAD_TO_VIEW.T)
        glScalef(UNITS_PER_CAD, UNITS_PER_CAD, UNITS_PER_CAD)
        glCallList(self.lists[name])
        glPopMatrix()

    def paintGL(self):
        self._camera()
        layers = self._layers()
        self._cubies(layers)
        if self.shown >= 1:
            self._machine(layers)
        elif self.shown > 0:  # see-through: first only the depth, so that parts behind other parts stay hidden
            glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE)
            self._machine(layers)
            glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE)
            glDepthFunc(GL_LEQUAL)
            glEnable(GL_BLEND)
            glBlendColor(0, 0, 0, self.shown)
            glBlendFunc(GL_CONSTANT_ALPHA, GL_ONE_MINUS_CONSTANT_ALPHA)
            self._machine(layers)
            glDisable(GL_BLEND)
            glBlendFunc(GL_ONE, GL_ZERO)  # Qt turns blending on again: the cube must stay solid
            glDepthFunc(GL_LESS)

    def _machine(self, layers):
        self._model("body")
        for m, face in self.faces.items():
            glPushMatrix()
            if face in layers:
                glRotatef(layers[face], *cube.NORMAL[face])
            self._model(f"rod{m}")
            glPopMatrix()
