"""Camera scan dialog: capture 6 faces through a 3x3 grid, classify colors, let the user fix them."""
import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from cube import FACES
from editor import NetWidget

STEPS = [("F", "Red center (front, F) toward the camera, white center up."),
         ("R", "Turn the whole cube 90° left: blue center (R) toward the camera, white still up."),
         ("B", "Turn another 90° left: orange center (B) toward the camera, white still up."),
         ("L", "Turn another 90° left: green center (L) toward the camera, white still up."),
         ("U", "Return to red facing the camera, then tilt: white center (U) toward the camera, red pointing down."),
         ("D", "Return to red facing the camera, then tilt: yellow center (D) toward the camera, red pointing up.")]
# Standard sticker colors, used to pick display colors from the scanned centers
REFERENCE = {"white": (240, 240, 240), "yellow": (255, 213, 0), "red": (200, 25, 40),
             "orange": (255, 115, 0), "green": (0, 155, 75), "blue": (0, 75, 175)}
# center colors when the cube is held the way it sits in the robot
CENTERS = {"U": "white", "R": "blue", "F": "red", "D": "yellow", "L": "green", "B": "orange"}


def to_lab(rgb_list):
    arr = np.uint8([[[int(round(c)) for c in rgb] for rgb in rgb_list]])
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)[0].astype(float)
    lab[:, 0] *= 0.5  # brightness varies with lighting; weight it less than hue
    return lab


def classify(samples):
    """samples: face -> 9 RGB. Returns a 54-char state; each face letter used exactly 9 times."""
    labs = to_lab([samples[f][i] for f in FACES for i in range(9)])
    centers = {f: labs[j * 9 + 4] for j, f in enumerate(FACES)}
    out = [None] * 54
    count = dict.fromkeys(FACES, 0)
    for j, f in enumerate(FACES):
        out[j * 9 + 4], count[f] = f, 1
    pairs = sorted((float(np.linalg.norm(labs[k] - centers[f])), k, f) for k in range(54) for f in FACES)
    for _, k, f in pairs:
        if out[k] is None and count[f] < 9:
            out[k], count[f] = f, count[f] + 1
    return "".join(out)


def display_palette(samples):
    """Face letter -> display RGB (0..1), nearest standard color to that face's scanned center."""
    names = list(REFERENCE)
    ref = to_lab([REFERENCE[n] for n in names])
    centers = to_lab([samples[f][4] for f in FACES])
    return {f: tuple(c / 255 for c in REFERENCE[names[int(np.argmin(np.linalg.norm(ref - centers[j], axis=1)))]])
            for j, f in enumerate(FACES)}


def sample_cells(frame):
    """Mean RGB of the middle of each of the 9 grid cells, plus the grid geometry."""
    h, w = frame.shape[:2]
    side = int(min(h, w) * 0.6)
    x0, y0, cell = (w - side) // 2, (h - side) // 2, side // 3
    m = cell // 4
    rgb = []
    for r in range(3):
        for c in range(3):
            x, y = x0 + c * cell, y0 + r * cell
            b, g, rr = frame[y + m:y + cell - m, x + m:x + cell - m].reshape(-1, 3).mean(axis=0)
            rgb.append((rr, g, b))
    return rgb, (x0, y0, cell)


class ScanDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Scan cube")
        self.resize(1000, 600)
        self.samples, self.step, self.state, self.palette, self.frame = {}, 0, None, None, None

        self.video = QLabel("Opening camera…", alignment=Qt.AlignCenter)
        self.video.setMinimumSize(560, 420)
        self.video.setObjectName("video")
        self.title = QLabel(objectName="title")
        self.hint = QLabel(objectName="muted", wordWrap=True)
        self.net = NetWidget()
        self.net.clicked.connect(self._cycle)
        self.capture_btn = QPushButton("Capture face  (Space)", objectName="primary", clicked=self._capture)
        self.back_btn = QPushButton("← Rescan previous face", clicked=self._back)
        self.apply_btn = QPushButton("Apply", objectName="primary", clicked=self.accept)

        side = QVBoxLayout()
        side.addWidget(self.title)
        side.addWidget(self.hint)
        side.addSpacing(8)
        side.addWidget(self.net, 1)
        side.addWidget(QLabel("Click a sticker to fix its color if it was misread.", objectName="muted", wordWrap=True))
        side.addWidget(self.capture_btn)
        side.addWidget(self.back_btn)
        side.addWidget(self.apply_btn)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(18)
        lay.addWidget(self.video, 3)
        lay.addLayout(side, 2)
        for b in (self.capture_btn, self.back_btn, self.apply_btn):
            b.setFocusPolicy(Qt.NoFocus)  # keep Space for the capture shortcut
        QShortcut(QKeySequence(Qt.Key_Space), self, self._capture)

        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        self.timer = QTimer(self, interval=33, timeout=self._tick)
        if self.cap.isOpened():
            self.timer.start()
        else:
            self.video.setText("Could not open the camera.")
        self._refresh()

    def _tick(self):
        ok, frame = self.cap.read()
        if not ok:
            return
        self.frame = frame
        rgb, (x0, y0, cell) = sample_cells(frame)
        disp = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        for i, col in enumerate(rgb):
            r, c = divmod(i, 3)
            x, y = x0 + c * cell, y0 + r * cell
            cv2.rectangle(disp, (x + 4, y + 4), (x + cell - 4, y + cell - 4), (255, 255, 255), 2, cv2.LINE_AA)
            cx, cy, d = x + cell // 2, y + cell // 2, cell // 8
            cv2.rectangle(disp, (cx - d, cy - d), (cx + d, cy + d), [int(v) for v in col], -1)
        h, w = disp.shape[:2]
        img = QImage(disp.data, w, h, 3 * w, QImage.Format_RGB888)
        self.video.setPixmap(QPixmap.fromImage(img).scaled(self.video.size(), Qt.KeepAspectRatio,
                                                           Qt.SmoothTransformation))

    def _capture(self):
        if self.frame is None or self.step >= len(STEPS):
            return
        self.samples[STEPS[self.step][0]] = sample_cells(self.frame)[0]
        self.step += 1
        if self.step == len(STEPS):
            self.state, self.palette = classify(self.samples), display_palette(self.samples)
        self._refresh()

    def _back(self):
        if self.step == 0:
            return
        self.step -= 1
        self.samples.pop(STEPS[self.step][0], None)
        self.state = None
        self._refresh()

    def _cycle(self, k):
        if self.state is None or k % 9 == 4:
            return
        nxt = FACES[(FACES.index(self.state[k]) + 1) % 6]
        self.state = self.state[:k] + nxt + self.state[k + 1:]
        self._refresh()

    def _refresh(self):
        done = self.step == len(STEPS)
        self.title.setText("All 6 faces scanned" if done else f"Face {self.step + 1}/6 · {STEPS[self.step][0]}")
        hint = "Check the net, then press Apply." if done else STEPS[self.step][1]
        if done:
            wrong = [f for f in FACES if self.palette[f] != tuple(c / 255 for c in REFERENCE[CENTERS[f]])]
            if wrong:
                hint += (f"\n⚠ Unexpected center color on {', '.join(wrong)}. If the cube was not held with white on top "
                         "and red in front, scan again, or the robot will turn the wrong faces.")
        self.hint.setText(hint)
        colors = [None] * 54
        for f, rgb in self.samples.items():
            for i, c in enumerate(rgb):
                colors[FACES.index(f) * 9 + i] = QColor(*[int(v) for v in c])
        if done:
            colors = [QColor.fromRgbF(*self.palette[ch]) for ch in self.state]
        self.net.colors = colors
        self.net.update()
        self.capture_btn.setEnabled(not done)
        self.back_btn.setEnabled(self.step > 0)
        self.apply_btn.setEnabled(done)

    def done(self, r):
        self.timer.stop()
        self.cap.release()
        super().done(r)
