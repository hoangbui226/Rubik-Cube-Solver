"""Settings page and robot link: every turn of the cube goes through RobotPage.play().

The cube state lives here. It changes only when the board confirms a move with OK, and it is saved after every move
so that it survives a restart. synced is False when the app cannot know how the real cube looks."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

import cube
from applog import log
from robot_view import RobotView
from theme import T, IconButton, text_on

RP2040_VID = 0x2E8A
# motor: (color name, side of the robot, color); each motor drives one cube face
MOTORS = {
    1: ("Orange", "Back", "#ff7a1a"),
    2: ("Blue", "Right", "#1f5fd0"),
    3: ("Red", "Front", "#d02534"),
    4: ("Green", "Left", "#12a05a"),
    5: ("Yellow", "Bottom", "#ffd60a"),
    6: ("White", "Top", "#f2f2f2"),
}
# (min, max, default); ranges must match firmware.ino
RPM, ACCEL = (10, 600, 150), (5, 1000, 50)
CONFIG = ("config",)
REPLY_TIMEOUT_MS = 10000  # slowest allowed move (180 deg at 10 RPM) takes about 3 s
# side -> cube face letter; must match FACES in firmware.ino
FACE = {"Back": "B", "Right": "R", "Front": "F", "Left": "L", "Bottom": "D", "Top": "U"}
GREEN, RED = "#46a758", "#e5484d"


def robot_view():
    return RobotView({m: FACE[side] for m, (_, side, _c) in MOTORS.items()},
                     {m: (c, text_on(c)) for m, (_, _s, c) in MOTORS.items()})


class FaceView(QWidget):
    """The cube face of one motor as it looks now, seen from outside."""

    def __init__(self, motor, view):
        super().__init__()
        self.motor, self.view = motor, view
        self.setFixedSize(96, 96)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(0.25 if self.motor in self.view.off else 1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#15171c"))
        p.drawRoundedRect(self.rect(), 10, 10)
        face, cell = self.view.faces[self.motor], (self.width() - 6) / 3
        for i, letter in enumerate(self.view.state[cube.FACES.index(face) * 9:][:9]):
            box = QRectF(3 + i % 3 * cell, 3 + i // 3 * cell, cell, cell).adjusted(2, 2, -2, -2)
            p.setBrush(QColor.fromRgbF(*self.view.palette[letter]))
            p.drawRoundedRect(box, 5, 5)
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(text_on(MOTORS[self.motor][2])))
        p.drawText(self.rect(), Qt.AlignCenter, f"U{self.motor}")


class MotorCard(QFrame):
    def __init__(self, motor, view, turn, toggle):
        super().__init__(objectName="card")
        name, side, _ = MOTORS[motor]
        face = FACE[side]
        self.face = FaceView(motor, view)
        self.status = QLabel(textFormat=Qt.RichText)
        self.power = IconButton("power", "", size=34, clicked=lambda: toggle(motor))
        self.buttons = {}
        row = QHBoxLayout()
        row.setSpacing(4)
        for move, icon, tip in ((face + "'", "ccw", "90° counter-clockwise"), (face, "cw", "90° clockwise"),
                                (face + "2", "half", "180°")):
            self.buttons[move] = IconButton(icon, f"{move} · {tip}", size=42,
                                            clicked=lambda _=False, mv=move: turn([mv]))
            row.addWidget(self.buttons[move])
        row.addStretch(1)
        head = QHBoxLayout()
        head.addWidget(QLabel(f"<b>{side}</b> · {name}"), 1)
        head.addWidget(self.power)
        right = QVBoxLayout()
        right.setSpacing(2)
        right.addLayout(head)
        right.addWidget(self.status)
        right.addStretch(1)
        right.addLayout(row)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 10, 12)
        lay.setSpacing(14)
        lay.addWidget(self.face)
        lay.addLayout(right, 1)

    def set_status(self, text, color):
        self.status.setText(f'<span style="color:{color}">●</span> {text}')


class RobotPage(QWidget):
    turnStarted = Signal(str, int, int)  # step ("R" or "U D2"), rpm, accel
    turnEnded = Signal(bool)  # True: confirmed by the board
    sequenceEnded = Signal(str)  # "" when every move was confirmed, else the reason

    def __init__(self, settings):
        super().__init__()
        self.settings, self.waiting = settings, ()  # waiting for the reply to: motor numbers, or CONFIG
        self.queue, self.stop_reason, self.playing = [], "", False
        self.config_due = False  # the board does not know yet which motors are off
        self.synced = bool(int(settings.value("cube/synced", 0)))
        self.port = QSerialPort(self)
        self.port.readyRead.connect(self._read)
        self.port.errorOccurred.connect(self._on_error)
        self.timer = QTimer(self, singleShot=True, interval=REPLY_TIMEOUT_MS)
        self.timer.timeout.connect(self._timeout)

        self.ports = QComboBox()
        self.refresh_btn = QPushButton("Refresh", clicked=lambda: self._list_ports())
        self.connect_btn = QPushButton("Connect", clicked=lambda: self._toggle())
        self.note = QLabel(objectName="muted")
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(QLabel("Motors", objectName="title"))
        top.addSpacing(12)
        top.addWidget(self.note, 1)
        top.addWidget(self.ports)
        top.addWidget(self.refresh_btn)
        top.addWidget(self.connect_btn)

        self.rpm = self._shared("rpm", RPM, " RPM")
        self.accel = self._shared("accel", ACCEL, " rev/s²")
        self.save_btn = QPushButton("Save", objectName="primary", clicked=lambda: self._save())
        shared = QHBoxLayout()
        shared.setSpacing(10)
        shared.addWidget(QLabel("ALL MOTORS", objectName="section"))
        shared.addSpacing(8)
        for label, box in (("Speed", self.rpm), ("Acceleration", self.accel)):
            shared.addWidget(QLabel(label))
            shared.addWidget(box)
            shared.addSpacing(10)
        shared.addStretch(1)
        shared.addWidget(self.save_btn)

        self.view = robot_view()
        self.view.set_state(settings.value("cube/state", cube.SOLVED))
        saved = str(settings.value("motor/off", ""))
        self.view.off = {m for m, face in self.view.faces.items() if face in saved}
        grid = QGridLayout()
        grid.setSpacing(12)
        self.cards = {}
        for i, m in enumerate(MOTORS):
            self.cards[m] = MotorCard(m, self.view, self.play, self._toggle_motor)
            grid.addWidget(self.cards[m], i // 2, i % 2)
        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(self.view, 1)
        cards = QVBoxLayout()
        cards.addStretch(1)
        cards.addLayout(grid)
        cards.addStretch(1)
        body.addLayout(cards, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(18)
        lay.addLayout(top)
        lay.addLayout(shared)
        lay.addLayout(body, 1)
        self._all_status("Not connected", T["muted"])
        self._list_ports()

    def _shared(self, key, limits, unit):
        lo, hi, default = limits
        box = QSpinBox(minimum=lo, maximum=hi, suffix=unit)
        box.setValue(int(self.settings.value(f"motor/{key}", default)))
        box.setMinimumWidth(120)
        return box

    def showEvent(self, e):
        super().showEvent(e)
        if not self.port.isOpen():
            self._list_ports()

    # ---------- connection ----------
    def _list_ports(self):
        self.ports.clear()
        for p in sorted(QSerialPortInfo.availablePorts(), key=lambda p: p.vendorIdentifier() != RP2040_VID):
            self.ports.addItem(f"{p.portName()} · {p.description()}", p.portName())
        if not self.ports.count():
            self.ports.addItem("No board found")
        self._update_ui()

    def _toggle(self):
        if self.port.isOpen():
            self._close("")
            log("BOARD", "Disconnected")
            return
        self.port.setPortName(self.ports.currentData())
        self.port.setBaudRate(115200)
        if self.port.open(QSerialPort.ReadWrite):
            self.port.setDataTerminalReady(True)
            self.port.clear()  # a late reply from before must not confirm a new move
            self.note.setText("")
            log("BOARD", f"Connected to {self.port.portName()}", "ok")
            self._all_status("Ready", GREEN)
            self.config_due = True
            self._next()
        else:
            error = f"Cannot open port: {self.port.errorString()} Close the Arduino Serial Monitor."
            self.note.setText(error)
            log("BOARD", error, "error")
        self._update_ui()

    def _close(self, note):
        self.port.close()
        self.note.setText(note)
        if self.waiting == CONFIG:
            self.timer.stop()
            self.waiting, self.queue, self.stop_reason = (), [], note or "Disconnected."
            self._next()
        elif self.waiting:  # nobody knows how far the real layer got
            self.synced = False
            self._finish(False, "Not confirmed", RED, f"{note} The last move was not confirmed.".strip())
        self._all_status("Not connected", T["muted"])
        self._update_ui()

    def _on_error(self, err):
        if err == QSerialPort.ResourceError:  # unplugged
            self._close("Board disconnected.")
            log("BOARD", "Board disconnected (unplugged or reset)", "error")

    # ---------- moves ----------
    @property
    def busy(self):
        return bool(self.waiting)

    @property
    def faces(self):
        """Faces that may turn, e.g. "URFDL" when the back motor is off."""
        return "".join(f for f in cube.FACES if any(face == f and m not in self.view.off
                                                    for m, face in self.view.faces.items()))

    def play(self, moves):
        """Send moves step by step, each after the board confirmed the one before; opposite faces turn together.
        Returns "" or why it cannot."""
        off = {m[0] for m in moves} - set(self.faces)
        if self.busy:
            return "The robot is busy."
        if not self.port.isOpen():
            return "Connect the robot in Settings first."
        if off:
            return f"Motor {' '.join(sorted(off))} is off, turn it on in Settings."
        self.queue, self.stop_reason, self.playing = cube.pair(moves), "", True
        self._next()
        return ""

    def _toggle_motor(self, motor):
        """Works at any time: moves of a motor that goes off are never sent."""
        self.view.off ^= {motor}
        self.settings.setValue("motor/off", "".join(f for f in cube.FACES if f not in self.faces))
        log("APP", f"U{motor} ({self.view.faces[motor]}) turned {'off' if motor in self.view.off else 'on'}")
        if any(m[0] not in self.faces for step in self.queue for m in step.split()):
            self.queue, self.stop_reason = [], f"Stopped: {self.view.faces[motor]} was turned off."
        if self.port.isOpen():
            self.config_due = True
            if not self.busy:
                self._next()
        if motor not in self.waiting:
            self.cards[motor].set_status(*(("Ready", GREEN) if self.port.isOpen() else ("Not connected", T["muted"])))
        self.view.labels.update()
        self._update_ui()

    def _next(self):
        """Send what is due: motor settings first, then the next move; otherwise the sequence is over."""
        if self.config_due and self.port.isOpen():
            self.config_due, self.waiting = False, CONFIG
            self._send(f"E {self.faces or '-'}")
        elif self.queue:
            self._send_next()
        elif self.playing:
            self.playing = False
            self._update_ui()
            self.sequenceEnded.emit(self.stop_reason)
            return
        self._update_ui()

    def _send(self, command):
        self.port.write(f"{command}\n".encode())
        log("BOARD", f"→ {command}")
        self.timer.start()

    def stop(self):
        """Finish the current move, then stop: the app still knows the cube."""
        if self.queue:
            self.queue, self.stop_reason = [], "Stopped."

    def set_state(self, state):
        """The user or the camera says how the real cube looks."""
        self.view.set_state(state)
        self.synced = True
        self._save_cube(True)
        self._update_ui()

    def _save_cube(self, synced):
        self.settings.setValue("cube/state", self.view.state)
        self.settings.setValue("cube/synced", int(synced))

    def _send_next(self):
        move, rpm, accel = self.queue.pop(0), self.rpm.value(), self.accel.value()
        self.waiting = tuple(m for m, face in self.view.faces.items() if face in move)
        self._save_cube(False)  # stays so if the app dies during the move
        self._send(f"M {move} {rpm} {accel}")
        self.view.begin_turn(move, rpm, accel)
        self.turnStarted.emit(move, rpm, accel)
        for m in self.waiting:
            self.cards[m].set_status(f"Turning {move}…", T["accent"])

    def _read(self):
        while self.port.canReadLine():
            line = bytes(self.port.readLine()).decode(errors="replace").strip()
            word, *rest = line.split() or [""]
            if line:
                log("BOARD", f"← {line}", {"OK": "ok", "ERR": "error"}.get(word, "info"))
            if not self.waiting or word not in ("OK", "ERR"):
                continue
            if self.waiting == CONFIG:
                self.timer.stop()
                self.waiting = ()
                if word == "ERR":
                    self.note.setText("Old firmware, upload firmware.ino again.")
                self._next()
                continue
            if word == "OK" and len(rest) == 1:
                self._finish(True, f"Ready · {self.view.move} in {rest[0]} ms", GREEN)
            elif word == "ERR":  # the board did not turn anything
                self._finish(False, "Rejected, is the firmware up to date?", RED, "The board rejected the move.")

    def _timeout(self):
        log("BOARD", f"No reply after {REPLY_TIMEOUT_MS // 1000} s", "error")
        self._close("No reply from the board.")

    def _finish(self, done, text, color, reason=""):
        self.timer.stop()
        for m in self.waiting:
            self.cards[m].set_status(text, color)
        self.waiting = ()
        self.view.end_turn(done)
        self._save_cube(self.synced)
        self.turnEnded.emit(done)
        if not done:
            self.queue, self.stop_reason = [], reason
        self._next()

    # ---------- ui ----------
    def _all_status(self, text, color):
        for card in self.cards.values():
            card.set_status(text, color)

    def _save(self):
        self.settings.setValue("motor/rpm", self.rpm.value())
        self.settings.setValue("motor/accel", self.accel.value())
        self.settings.sync()
        self.note.setText("Settings saved.")
        log("APP", f"Settings saved: {self.rpm.value()} RPM, {self.accel.value()} rev/s²")

    def _update_ui(self):
        is_open = self.port.isOpen()
        self.connect_btn.setText("Disconnect" if is_open else "Connect")
        self.connect_btn.setEnabled(is_open or self.ports.currentData() is not None)
        self.ports.setEnabled(not is_open)
        self.refresh_btn.setEnabled(not is_open)
        for m, card in self.cards.items():  # the board does one command at a time
            on = m not in self.view.off
            for b in card.buttons.values():
                b.setEnabled(is_open and on and not self.busy)
            card.power.primary = on
            card.power.setToolTip("Turn this motor off" if on else "Turn this motor on")
            card.power.update()
            card.face.update()
            if not on and m not in self.waiting:
                card.set_status("Off", T["muted"])
