"""Rubik Solver: 3D cube, scramble, Kociemba two-phase solve, camera scan."""
import ctypes
import os
import sys
import threading

from PySide6.QtCore import QObject, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QSurfaceFormat
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

import cube
import solver
import sounds
import theme
from applog import LogPage, log
from clock import MIN_MOVES, FinishOverlay, SolveClock, show_time
from editor import CubeEditor
from history import History, HistoryDialog
from robot import FACE, MOTORS, RobotPage, robot_view
from theme import T, IconButton, nav_icon
from view3d import ViewControls


class Bridge(QObject):
    loaded = Signal(str)
    solved = Signal(object)
    failed = Signal(str)
    scrambled = Signal(object)


def run(fn):
    threading.Thread(target=fn, daemon=True).start()


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rubik Solver")
        self.resize(1180, 760)
        self.ready, self.solving, self.moves, self.hl, self.hl_count, self.theme = False, False, [], -1, 1, "dark"
        self.plan, self.start_solved = None, True  # (state, faces, moves) shown but not started; start the next solution
        self.plan_next = False  # a scramble is on the robot: show how to solve it when it ends
        self.running = False  # a scramble, solution or key move from this page is on the robot
        self.settings = QSettings("RubikSolver", "RubikSolver")
        self.history, self.record = History(self.settings), None  # record: the history entry of the run on the robot
        self.bridge = Bridge()
        self.bridge.loaded.connect(self._on_loaded)
        self.bridge.solved.connect(self._on_solved)
        self.bridge.failed.connect(self._on_failed)
        self.bridge.scrambled.connect(self._on_scrambled)

        self.view = robot_view()
        self.view.setMinimumSize(480, 420)
        self.view.setToolTip("")
        self.view.HOME_DIST = 23  # the robot must fit between the clock and the moves
        self.view_btn = IconButton("machine", "", size=48, clicked=lambda: self.show_machine(not self.view.machine, animate=True))

        # overlay on the 3D view: clock on top, below it the status when something is wrong, moves + glass buttons at the bottom
        self.status = QLabel(objectName="muted", alignment=Qt.AlignCenter)
        self.moves_title = QLabel(objectName="section", alignment=Qt.AlignCenter)
        self.moves_label = QLabel(objectName="moves", wordWrap=True, textFormat=Qt.RichText, alignment=Qt.AlignCenter)
        self.scramble_btn = IconButton("shuffle", "Scramble", clicked=self.scramble)
        self.solve_btn = IconButton("play", "Solve", primary=True, clicked=self.solve)
        self.stop_btn = IconButton("stop", "Stop after this move", clicked=lambda: self.robot.stop())
        self.history_btn = IconButton("history", "History: go back to any step", clicked=self.show_history)
        over = QVBoxLayout(self.view)
        over.setContentsMargins(24, 22, 24, 14)
        over.setSpacing(8)
        top = QHBoxLayout()
        controls = ViewControls(self.view)
        corner = QWidget()  # as wide as the controls on the right, so the status stays centered
        corner.setFixedWidth(controls.sizeHint().width())
        left = QHBoxLayout(corner)
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.view_btn, 0, Qt.AlignLeft | Qt.AlignTop)
        top.addWidget(corner)
        self.clock = SolveClock(self.settings)
        middle = QVBoxLayout()
        middle.addWidget(self.clock)
        middle.addWidget(self.status)
        middle.addStretch(1)
        top.addLayout(middle, 1)
        top.addWidget(controls)
        over.addLayout(top)
        over.addStretch(1)
        over.addWidget(self.moves_title)
        over.addWidget(self.moves_label)
        buttons = QHBoxLayout()
        buttons.setSpacing(18)
        buttons.addStretch(1)
        for b in (self.scramble_btn, self.solve_btn, self.stop_btn, self.history_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        over.addSpacing(6)
        over.addLayout(buttons)

        # slim icon sidebar
        self.navs = []
        side = QFrame(objectName="sidebar")
        side.setFixedWidth(78)
        s = QVBoxLayout(side)
        s.setContentsMargins(8, 14, 8, 14)
        s.setSpacing(6)
        self.solver_nav = self._nav("cube", "Solver", lambda: self._show_page(0), checkable=True)
        self.scan_nav = self._nav("camera", "Scan", lambda: self._show_page(3), checkable=True)
        s.addWidget(self.solver_nav)
        s.addWidget(self.scan_nav)
        self.settings_nav = self._nav("sliders", "Settings", lambda: self._show_page(1), checkable=True)
        s.addWidget(self.settings_nav)
        self.log_nav = self._nav("log", "Log", lambda: self._show_page(2), checkable=True)
        s.addWidget(self.log_nav)
        s.addStretch(1)
        self.theme_nav = self._nav("theme", "Theme", self.toggle_theme)
        s.addWidget(self.theme_nav)

        root = QWidget(objectName="root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(side)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.view)
        self.robot = RobotPage(self.settings)
        self.view.set_state(self.robot.view.state)
        self.view.off = self.robot.view.off  # one set for both pictures
        self.show_machine(bool(int(self.settings.value("view/machine", 0))))
        self.robot.turnStarted.connect(self._on_turn_started)
        self.robot.turnEnded.connect(self.view.end_turn)
        self.robot.turnEnded.connect(self._on_turn_ended)
        self.robot.sequenceEnded.connect(self._on_sequence_ended)
        self.pages.addWidget(self.robot)
        self.pages.addWidget(LogPage())
        self.editor = CubeEditor({FACE[side]: (name, side, color) for name, side, color in MOTORS.values()})
        self.editor.applied.connect(self._use_cube)
        self.editor.cameraRequested.connect(self.scan)
        self.pages.addWidget(self.editor)
        lay.addWidget(self.pages, 1)
        self._show_page(0)
        self.setCentralWidget(root)
        self.finish = FinishOverlay(root, self.clock)

        self._say("Loading Kociemba tables…" if solver.tables_present() else
                            "First run: building Kociemba tables, this can take a while…")
        saved = self.settings.value("theme", "dark")
        self.apply_theme(saved if saved in theme.THEMES else "dark")
        run(self._load)
        self._update_ui()

    def _nav(self, key, text, slot, checkable=False):
        b = QToolButton(objectName="nav", text=text, checkable=checkable)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setIconSize(QSize(22, 22))
        b.setFixedWidth(62)
        b.setFocusPolicy(Qt.NoFocus)  # keep letter keys for face turns
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(slot)
        self.navs.append((b, key))
        return b

    # ---------- theme ----------
    def apply_theme(self, name):
        self.theme = name
        QApplication.instance().setStyleSheet(theme.use(name))
        for b, key in self.navs:
            b.setIcon(nav_icon(("sun" if name == "dark" else "moon") if key == "theme" else key))
        for v in (self.view, self.robot.view, self.editor.cube):
            v.set_bg(QColor(T["bg"]).getRgbF()[:3])
        self._highlight(self.hl, self.hl_count)
        self.update()

    def toggle_theme(self):
        self.apply_theme("light" if self.theme == "dark" else "dark")
        self.settings.setValue("theme", self.theme)

    def show_machine(self, on, animate=False):
        """Solver page: the whole robot like in Settings, or only the cube."""
        self.view.show_machine(on, animate)
        self.view_btn.icon_name = "cube" if on else "machine"  # what a click shows
        self.view_btn.setToolTip("Show only the cube" if on else "Show the whole robot")
        self.view_btn.update()
        self.settings.setValue("view/machine", int(on))

    # ---------- solver thread ----------
    def _load(self):
        try:
            solver.load()
            self.bridge.loaded.emit("")
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.bridge.loaded.emit(str(e))

    def _on_loaded(self, err):
        self.ready = not err
        self._say(f"Failed to load tables: {err}" if err else "Ready.", "error" if err else "ok")
        self._update_ui()

    def _on_solved(self, moves):
        self.solving = False
        if not self.start_solved:
            if not self.robot.busy and self.view.state == self.asked:
                self.plan = (self.asked, self.asked_faces, moves)
                self._show_moves(moves)
                self.moves_title.setText(f"SOLVE IN {len(moves)} MOVES")
                log("CUBE", f"Solution: {' '.join(moves)}")
            self._update_ui()
            return
        if self.robot.busy or self.view.state != self.asked:
            self._say("The cube turned while solving. Press Solve again.", "error")
            self._update_ui()
            return
        self._say(f"Found a {len(moves)}-move solution." if moves else "The cube is already solved.", "ok")
        if moves:
            log("CUBE", f"Solution: {' '.join(moves)}")
        self._run_solution(moves)

    def _run_solution(self, moves):
        self._start(moves, f"SOLVE IN {len(moves)} MOVES", timed=bool(moves))

    def _on_failed(self, err):
        self.solving = False
        self._say(err, "error")
        self._update_ui()

    # ---------- actions ----------
    def scramble(self):
        if self.robot.busy or not self.ready or self.solving or not self._can_move():
            return
        self.solving = True
        self._say("Scrambling…")
        faces = self.robot.faces
        run(lambda: self.bridge.scrambled.emit(solver.random_scramble() if len(faces) == 6 else
                                               cube.scramble(20, faces)))
        self._update_ui()

    def _on_scrambled(self, moves):
        self.solving = False
        log("CUBE", f"Scramble: {' '.join(moves)}")
        self._start(moves, "SCRAMBLE")
        self.plan_next = self.running

    def show_history(self):
        dlg = HistoryDialog(self.history.runs, self.editor.faces, self)
        if dlg.exec():
            self._use_cube(dlg.state)

    def solve(self):
        if self.robot.busy or not self.ready or self.solving or not self._can_move():
            return
        if self.plan and self.plan[:2] == (self.view.state, self.robot.faces):
            self._run_solution(self.plan[2])
        else:
            self._find_solution(start=True)

    def _find_solution(self, start):
        """In the background; start: turn the robot when it is found, otherwise only show it."""
        self.solving, self.start_solved = True, start
        state, faces = self.view.state, self.robot.faces
        self.asked, self.asked_faces = state, faces
        self._say("Solving…" if len(faces) == 6 else f"Solving with only {' '.join(faces) or 'no motor'}…")

        def work():
            try:
                self.bridge.solved.emit(solver.solve(state, faces))
            except ValueError as e:
                self.bridge.failed.emit(str(e))
        run(work)
        self._update_ui()

    def scan(self):
        from scanner import ScanDialog  # opencv loads only when needed
        dlg = ScanDialog(self)
        if dlg.exec():
            self.editor.edit(dlg.state)  # the user checks it there, then applies

    def _use_cube(self, state):
        if self.robot.busy or self.solving:
            self.editor.message.setText("Wait until the robot has stopped.")
            return
        self._set_cube(state)
        self.editor.dirty = False
        self._show_page(0)
        self._say("Cube entered. Press Solve.")
        self._update_ui()

    def _show_page(self, i):
        if i == 3:
            self.editor.load(self.view.state)
        self.pages.setCurrentIndex(i)
        for j, nav in enumerate((self.solver_nav, self.settings_nav, self.log_nav, self.scan_nav)):
            nav.setChecked(i == j)

    def keyPressEvent(self, e):
        if self.pages.currentIndex() != 0 or self.robot.busy or self.solving or e.isAutoRepeat() \
                or self.finish.isVisible():
            return
        key = e.text().upper()
        if key and key in cube.FACES:
            self._start([key + ("'" if e.modifiers() & Qt.ShiftModifier else "")], "MOVE")

    # ---------- robot ----------
    def _can_move(self):
        """The robot is connected and the app knows how the real cube looks."""
        if not self.robot.port.isOpen():
            self._say("Connect the robot in Settings first.", "error")
            return False
        if self.robot.synced:
            return True
        box = QMessageBox(QMessageBox.Question, "Check the cube",
                          "The app is not sure how the real cube looks right now.\n"
                          "Is it solved, with white on top and red in front?", parent=self)
        solved = box.addButton("Yes, it is solved", QMessageBox.AcceptRole)
        scan = box.addButton("Enter or scan it", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() == scan:
            self._show_page(3)
        elif box.clickedButton() == solved:
            self._set_cube(cube.SOLVED)
        return self.robot.synced and box.clickedButton() == solved

    def _set_cube(self, state):
        self.robot.set_state(state)
        self.view.set_state(state)
        self._show_moves([])

    def _start(self, moves, title, timed=False):
        self.moves_title.setText(title)
        self._show_moves(moves)
        self.running = True
        self.clock.reset()
        if timed:
            self.clock.start()
        error = self.robot.play(moves) if moves else ""
        if error:
            self.clock.reset()
            self._say(error, "error")
        self.running = self.robot.busy
        if self.running and title != "MOVE":
            self.record = self.history.add("Solve" if timed else "Scramble", self.view.state, moves)
        self._update_ui()

    def _on_turn_started(self, move, rpm, accel):
        self.view.begin_turn(move, rpm, accel)
        if not self.running:  # turned from the Settings page
            self._show_moves([])
        self._highlight(self.hl + self.hl_count, len(move.split()))
        self._update_ui()

    def _on_turn_ended(self, done):
        if self.record and done:
            self.record["done"] += self.hl_count

    def _on_sequence_ended(self, reason):
        timed = self.clock.started is not None
        if timed:
            self.clock.stop()
        if self.record:
            self.record.update(ended=True, seconds=self.clock.seconds if timed and not reason else None)
            self.history.save()
            self.record = None
        if reason:
            self._say(reason, "info" if reason.startswith("Stopped") else "error")
        elif self.running and len(self.moves) > 1:
            if timed:  # only a solve gets the chime, not a scramble
                sounds.play(sounds.DONE)
            self._say("Done, every move confirmed by the robot.", "ok")
        if timed and not reason:
            new_best = self.clock.record(len(self.moves))
            note = ("new best" if new_best else f"fewer than {MIN_MOVES} moves, not counted for the best time"
                    if len(self.moves) < MIN_MOVES else f"best {show_time(self.clock.best)} s")
            log("CUBE", f"Solve time: {show_time(self.clock.seconds)} s, {len(self.moves)} moves ({note})", "ok")
            self._show_moves([])
            self.moves_title.setText("SOLVED")
            self.finish.play(new_best)
        elif not reason:
            self._highlight(len(self.moves))
        self.running = False
        plan, self.plan_next = self.plan_next and not reason, False
        if plan:
            self._find_solution(start=False)
        self._update_ui()

    # ---------- ui ----------
    def _say(self, text, kind="info"):
        """Everything goes to the log; the page shows only problems, and what goes on before it is ready."""
        self.status.setText(text)
        self.status.setVisible(kind == "error" or not self.ready)
        log("CUBE", text, kind)

    def _show_moves(self, moves):
        self.moves = moves
        if not moves:
            self.moves_title.setText("")
        self._highlight(-1)

    def _highlight(self, i, count=1):
        """Moves i .. i + count - 1 are turning now, those before are done."""
        self.hl, self.hl_count = i, count
        parts = []
        for j, m in enumerate(self.moves):
            color = T["muted"] if j < i else T["accent"] if j < i + count else T["text"]
            weight = "700" if i <= j < i + count else "500"
            parts.append(f'<span style="color:{color};font-weight:{weight}">{m}</span>')
        self.moves_label.setText("&nbsp; ".join(parts))

    def _update_ui(self):
        idle = not self.robot.busy and not self.solving
        self.scramble_btn.setEnabled(idle and self.ready)
        self.solve_btn.setEnabled(idle and self.ready)
        self.history_btn.setEnabled(idle and self.ready)
        self.stop_btn.setEnabled(self.running and bool(self.robot.queue))


if __name__ == "__main__":
    fmt = QSurfaceFormat()
    fmt.setSamples(8)
    fmt.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(fmt)
    if sys.platform == "win32":  # own taskbar button and icon, not those of python.exe
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RubikSolver")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")))
    w = Main()
    w.show()
    sys.exit(app.exec())
