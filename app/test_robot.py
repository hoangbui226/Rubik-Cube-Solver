"""Self-check of the robot link against a fake board that owns its own cube. Run: python test_robot.py"""
import itertools
import os
import random
import re
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QSettings  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import cube  # noqa: E402
import main  # noqa: E402
from clock import SolveClock, show_time  # noqa: E402
import infer  # noqa: E402
from editor import EMPTY  # noqa: E402
from history import LIMIT, History, HistoryDialog, describe  # noqa: E402
from robot import RobotPage  # noqa: E402
from view3d import corner, turn_progress  # noqa: E402


class FakeBoard:
    """Stands in for the serial port; answer() turns the 'real' cube, then replies like firmware.ino."""

    def __init__(self, state=cube.SOLVED):
        self.cube, self.sent, self.lines, self.open = state, [], [], True

    def isOpen(self):
        return self.open

    def write(self, data):
        self.sent.append(data.decode())

    def canReadLine(self):
        return bool(self.lines)

    def readLine(self):
        return self.lines.pop(0)

    def close(self):
        self.open = False

    def answer(self, page, reply="OK 97"):
        if reply.startswith("OK"):
            moves = re.fullmatch(r"M ([URFDLB][2']?(?: [URFDLB][2']?)?) \d+ \d+\n", self.sent[-1])[1].split()
            assert len(moves) == 1 or {moves[0][0], moves[1][0]} in ({"U", "D"}, {"L", "R"}, {"F", "B"})
            self.cube = cube.apply_all(self.cube, moves)
        self.lines.append(f"{reply}\r\n".encode())
        page._read()


app = QApplication([])
main.solver.load = lambda: None  # tables are not needed here
chimes = []
main.sounds.play = chimes.append

with tempfile.TemporaryDirectory() as d:
    def settings(*_):
        return QSettings(os.path.join(d, "s.ini"), QSettings.IniFormat)

    main.QSettings = settings
    w = main.Main()
    page, logs = w.robot, w.pages.widget(2)

    def check():
        """Both pictures and the real cube are the same."""
        assert w.view.state == page.view.state == board.cube

    # Settings page: one move
    left, right = page.cards[4].buttons, page.cards[2].buttons
    assert list(left) == ["L'", "L", "L2"] and not left["L"].isEnabled()  # not connected
    assert page.play(["R"]) and w.view.state == cube.SOLVED
    assert not page.synced  # first start: the app cannot know the cube
    board = page.port = FakeBoard()
    page.set_state(cube.SOLVED)
    page.rpm.setValue(300)
    page.accel.setValue(100)
    page._update_ui()
    left["L'"].click()
    assert board.sent == ["M L' 300 100\n"] and "Turning L'" in page.cards[4].status.text()
    assert not right["R"].isEnabled() and page.view.active == {4} and page.play(["R"])
    check()  # nothing changes before OK
    board.lines = [b"\r\n", b"noise\r\n"]
    page._read()
    assert page.busy
    board.answer(page)
    assert right["R"].isEnabled() and "97 ms" in page.cards[4].status.text()
    check()

    # a long sequence: next command only after OK
    assert cube.pair("U D2 U R F' B L R L".split()) == ["U D2", "U", "R", "F' B", "L R", "L"]
    moves = cube.scramble(40) + ["R", "U", "D2"]
    steps = cube.pair(moves)
    w._start(moves, "SCRAMBLE")
    for i, step in enumerate(steps):
        assert len(board.sent) == 2 + i and board.sent[-1] == f"M {step} 300 100\n"
        assert w.moves[w.hl:w.hl + w.hl_count] == step.split() and w.stop_btn.isEnabled() == (i < len(steps) - 1)
        board.answer(page)
        check()
    assert "U D2 in 97 ms" in page.cards[5].status.text() and "U D2 in 97 ms" in page.cards[6].status.text()
    assert not page.busy and w.hl == len(moves) and not chimes  # a scramble ends silently

    # rejected move: the rest is dropped, still in sync
    w._start(["R", "U", "F"], "SCRAMBLE")
    board.answer(page)
    board.answer(page, "ERR")
    assert not page.busy and page.synced and board.sent[-1].startswith("M U ")
    check()

    # Stop: the current move ends, nothing more is sent
    w._start(["R2", "U", "F"], "SCRAMBLE")
    page.stop()
    board.answer(page)
    assert not page.busy and page.synced and board.sent[-1].startswith("M R2 ")
    check()

    # motor off: the board is told at once and the face is never turned
    page.cards[6].power.click()
    assert board.sent[-1] == "E RFDLB\n" and page.busy
    board.lines.append(b"OK 0\r\n")
    page._read()
    assert not page.busy and page.faces == "RFDLB"
    assert not page.cards[6].buttons["U"].isEnabled() and "Off" in page.cards[6].status.text()
    count = len(board.sent)
    assert page.play(["R", "U2"]) and len(board.sent) == count  # refused as a whole
    w._start(["F", "D2"], "SCRAMBLE")
    board.answer(page)
    board.answer(page)
    check()
    assert not page.busy

    # turned off in the middle of a sequence that still needs it
    w._start(["R", "F", "L", "B"], "SCRAMBLE")
    page.cards[4].power.click()
    assert board.sent[-1].startswith("M R ")  # the running move ends first
    board.answer(page)
    assert board.sent[-1] == "E RFDB\n"
    board.lines.append(b"OK 0\r\n")
    page._read()
    assert not page.busy and "was turned off" in w.status.text() and page.synced
    check()
    assert RobotPage(settings()).faces == "RFDB"  # remembered

    # unplugged while the board is being told: nothing more is sent, the cube is still known
    w._start(["R", "B"], "SCRAMBLE")
    page.cards[4].power.click()
    board.answer(page)
    assert board.sent[-1] == "E RFDLB\n"
    page._close("Board disconnected.")
    assert not page.busy and not page.queue and not w.running and page.synced
    check()
    board.open = True
    page.cards[6].power.click()
    board.lines.append(b"OK 0\r\n")
    page._read()
    assert page.faces == cube.FACES and not page.busy

    # after a scramble its solution is shown, Solve starts exactly that one; the status is only there for problems
    real_run, real_solve, answers = main.run, main.solver.solve, []
    main.run = lambda fn: fn()
    main.solver.solve = lambda state, faces: answers.append(state) or ["U'", "R'"]
    w.ready = True
    w._on_scrambled(["R", "U"])
    board.answer(page)
    assert w.moves == ["R", "U"] and not answers
    board.answer(page)
    assert answers == [board.cube] and w.moves == ["U'", "R'"] and w.moves_title.text() == "SOLVE IN 2 MOVES"
    assert not page.busy and not w.solving and w.hl == -1 and w.status.isHidden()
    w.solve()
    assert len(answers) == 1 and board.sent[-1].startswith("M U' ") and w.clock.started
    board.answer(page)
    board.answer(page)
    assert w.moves == [] and w.moves_title.text() == "SOLVED"
    w.finish.hide()
    chimes.clear()
    w._on_scrambled(["R", "U"])
    page.stop()
    board.answer(page)
    assert len(answers) == 1 and not w.solving  # stopped: nothing to show
    w._start(["R'"], "MOVE")
    board.answer(page)
    port, page.port = page.port, type("Closed", (), {"isOpen": lambda s: False})()
    w.solve()
    assert not w.status.isHidden() and "Connect" in w.status.text()
    page.port = port
    main.run, main.solver.solve = real_run, real_solve

    # history: every scramble and solve with its result, kept after a restart; any step can be restored
    count, start = len(w.history.runs), board.cube
    w._start(["U"], "MOVE")
    board.answer(page)
    assert len(w.history.runs) == count  # a single key move is not kept
    start = board.cube
    w._start(["U", "D2", "R", "F"], "SOLUTION", timed=True)
    assert "not finished" in describe(History(settings()).runs[0])  # there even if the app dies now
    board.answer(page)
    page.stop()
    board.answer(page)
    run = History(settings()).runs[0]
    assert run["start"] == start and run["moves"] == ["U", "D2", "R", "F"] and "stopped after 3 of 4" in describe(run)
    dlg = HistoryDialog(w.history.runs, w.editor.faces)
    assert dlg.state == dlg.cube.state == board.cube and dlg.use_btn.isEnabled()  # opens at the last confirmed step
    steps = dlg.tree.topLevelItem(0)
    assert steps.childCount() == 5 and "not confirmed" in steps.child(4).text(0) and "not" not in steps.child(3).text(0)
    dlg.tree.setCurrentItem(steps.child(0))
    assert dlg.state == start
    dlg.tree.setCurrentItem(steps.child(2))
    assert dlg.state == cube.apply_all(start, ["U", "D2"])
    count, page.synced = len(board.sent), False
    w._use_cube(dlg.state)
    assert w.view.state == page.view.state == dlg.state and page.synced and len(board.sent) == count  # nothing turns
    board.cube = dlg.state
    w._start(["R"], "MOVE")  # and it goes on from there
    board.answer(page)
    check()
    dlg = HistoryDialog([], w.editor.faces)
    assert not dlg.use_btn.isEnabled()
    for _ in range(LIMIT + 5):
        w.history.add("Solve", start, ["R"])
    assert len(History(settings()).runs) == LIMIT

    # solve clock: only complete, long enough solves count, the fastest is kept
    def timed_solve(n, seconds, fail=False):
        w._start(["R", "U"] * (n // 2), "SOLUTION", timed=True)
        for i in range(n):
            if i == n - 1:
                w.clock.started = time.perf_counter() - seconds
            board.answer(page, "ERR" if fail and i == n - 1 else "OK 97")
        assert w.clock.started is None and w.finish.isHidden() == fail
        w.finish.hide()

    timed_solve(20, 9)
    assert len(chimes) == 1
    assert abs(w.clock.best - 9) < 0.1
    timed_solve(20, 12)  # slower
    timed_solve(4, 1)  # too short
    timed_solve(20, 2, fail=True)
    assert abs(w.clock.best - 9) < 0.1
    timed_solve(20, 7.5)
    assert abs(SolveClock(settings()).best - 7.5) < 0.1  # remembered
    w._start(["R"], "SCRAMBLE")
    board.answer(page)
    assert w.clock.seconds == 0 and w.finish.isHidden()  # a scramble is not timed
    assert (show_time(3.4), show_time(59.999), show_time(63.2)) == ("3.40", "1:00.00", "1:03.20")
    check()

    # Solver page: cube or whole robot, remembered; both know which motors are off
    assert not w.view.machine and w.view.off is page.view.off
    w.view_btn.click()
    assert w.view.machine and w.view_btn.icon_name == "cube" and main.Main().view.machine
    page.cards[6].power.click()
    board.lines.append(b"OK 0\r\n")
    page._read()
    assert w.view.off is page.view.off and w.view.off == {6}
    page.cards[6].power.click()
    board.lines.append(b"OK 0\r\n")
    page._read()
    v = w.view
    v.change = (*v.change[:2], v.change[2] - 5)
    v._change_tick()
    assert v.shown == 1 and v.dist == v.HOME_DIST
    w.view_btn.click()
    assert not v.machine and v.change_timer.isActive()
    v.change = (*v.change[:2], v.change[2] - 0.4)
    v._change_tick()
    assert 0 < v.shown < 1 and v.HOME_DIST > v.dist > 10.5  # on the way
    v.change = (*v.change[:2], v.change[2] - 5)
    v._change_tick()
    assert v.shown == 0 and abs(v.dist - 10.5) < 1e-9 and not v.change_timer.isActive()

    # restart: the cube is remembered
    page.save_btn.click()
    again = RobotPage(settings())
    assert again.synced and again.view.state == board.cube
    assert (again.rpm.value(), again.accel.value()) == (300, 100)

    # no answer in the middle: the app admits it does not know, also after a restart
    w._start(["D", "B"], "SCRAMBLE")
    assert not RobotPage(settings()).synced  # app killed during a move
    page._timeout()
    assert not page.busy and not page.synced and not board.isOpen() and not RobotPage(settings()).synced
    text = logs.text.toPlainText()
    assert all(x in text for x in ("→ M L' 300 100", "← noise", "← OK 97", "← ERR", "No reply")), text

    # entering a cube by hand on the net
    ed = w.editor
    w._show_page(3)
    assert ed.state == w.view.state and ed.apply_btn.isEnabled()
    target = cube.apply_all(cube.SOLVED, cube.scramble(20))
    ed.edit(EMPTY)
    assert not ed.apply_btn.isEnabled() and not ed.message.text()

    def tap(k, color):
        ed.net.clicked.emit(k)
        assert ed.asked == k
        ed.net.picked.emit(ed.choices.index(color))

    for k, color in enumerate(target):
        if ed.state[k] == "-":
            tap(k, color)
    assert ed.state == target and ed.apply_btn.isEnabled()
    ed.net.clicked.emit(13)  # a center never changes
    assert ed.asked is None
    w._show_page(0)
    w._show_page(3)
    assert ed.state == target  # unfinished work is kept
    # colors that follow from the others: URF corner = stickers 8, 9, 20; UR edge = 5, 10
    ed.edit(EMPTY)
    ed.net.clicked.emit(8)
    assert ed.choices == list("UDFBRL") and ed.state == EMPTY  # nothing known yet; a click changes nothing
    ed.net.missed.emit()
    assert ed.asked is None
    tap(8, "R")
    assert ed.asked in (9, 20) and ed.choices == list("UDFB")  # the next sticker: not red again, never orange
    assert ed.net.ask[2] == ed.cube.ask[2] == ["1/9"] * 4
    tap(9, "F")
    assert ed.state[20] == "U" and ed.asked is None  # red, blue, white
    assert ed.cube.flying == {20: "U"} and ed.cube.state[20] == "-" and ed.net.colors[20] is None  # on its way
    ed.fly_start -= 5
    ed._fly_tick()
    assert not ed.cube.flying and ed.cube.state == ed.state and ed.net.colors[20] and not ed.fly_timer.isActive()
    tap(9, "B")  # changed my mind: the filled color follows
    assert ed.state[20] == "D"
    tap(20, "R")  # red twice on a corner: the newest wins, the others are asked again
    assert ed.state[8] == ed.state[9] == "-" and ed.asked in (8, 9)
    tap(5, "U")
    assert ed.asked == 10 and ed.choices == list("FBRL")
    ed.net.picked.emit(0)
    assert ed.state[10] == "F" and ed.asked is None
    ed.edit(EMPTY)
    clicks = 0
    for k, color in enumerate(target):
        if ed.state[k] == "-":
            tap(k, color)
            clicks += 1
        assert ed.state[k] == color
    assert ed.state == target and ed.apply_btn.isEnabled() and clicks < 40, clicks
    # 3D view: the middle of every visible sticker is picked right, from several angles
    ed.view_btn.click()
    ed.fly_start -= 5
    ed._fly_tick()  # the last filled-in colors have landed
    assert ed.views.currentIndex() == 1 and ed.cube.state == target
    ed.cube.resize(900, 560)
    seen = set()
    for k_, n_ in itertools.product(range(4), range(4)):
        ed.cube.set_rot(corner(k_, n_))
        for k, (pos, normal) in enumerate(cube.FACELETS):
            x, y, z = ed.cube.rot @ [p + 0.5 * n for p, n in zip(pos, normal)]
            if (ed.cube.rot @ normal)[2] > 0.3:
                scale = 560 / (ed.cube.dist - z)
                assert ed.cube.pick(QPointF(450 + x * scale, 280 - y * scale)) == k
                seen.add(k)
    assert len(seen) == 54 and ed.cube.pick(QPointF(5, 5)) is None
    ed.edit(target)
    ed.cube.clicked.emit(0)  # a complete cube can still be corrected, with any color
    assert ed.choices == list("UDFBRL")
    ed.cube.picked.emit(0 if target[0] != "U" else 1)
    assert ed.net.colors[0] == QColor(ed.faces["U" if target[0] != "U" else "D"][2])  # both views edit one cube
    assert not ed.apply_btn.isEnabled()
    ed.edit(target)
    ed.view_btn.click()
    ed.apply_btn.click()
    assert w.view.state == page.view.state == target and page.synced and w.pages.currentIndex() == 0
    for a, b, word in ((1, 46, "edge"), (7, 19, "edge"), (8, 9, "corner")):  # swap two stickers
        s = list(cube.SOLVED)
        s[a], s[b] = s[b], s[a]
        ed.edit("".join(s))
        assert not ed.apply_btn.isEnabled() and word in ed.message.text(), ed.message.text()

# suggestions agree with the solver's own check, also for cubes with a twist, a flip or a swap
for _ in range(60):
    s = list(cube.apply_all(cube.SOLVED, cube.scramble(20)))
    for _ in range(random.randint(0, 2)):
        a, b = random.choice(((infer.CORNERS[0], infer.CORNERS[0][1:] + infer.CORNERS[0][:1]), (infer.EDGES[3], infer.EDGES[3][::-1]),
                              (infer.EDGES[0] + infer.EDGES[1], infer.EDGES[1] + infer.EDGES[0]),
                              (infer.CORNERS[2] + infer.CORNERS[5], infer.CORNERS[5] + infer.CORNERS[2])))
        for k, c in zip(a, [s[k] for k in b]):
            s[k] = c
    s = "".join(s)
    assert (infer.possible(s) is None) == bool(main.solver.check(s)), s

# the firmware must turn the same motor for each face as the app shows
ino = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "firmware.ino"), encoding="utf-8").read()
assert f'FACES[] = "{"".join(page.view.faces[m] for m in range(1, 7))}"' in ino

# animation profile: starts at 0, ends at 1, never goes back
for _ in range(200):
    args = random.choice((90, 180, -90)), random.randint(10, 600), random.randint(5, 1000)
    p = [turn_progress(i / 1000, *args) for i in range(4000)]
    assert p[0] == 0 and p[-1] == 1 and all(a <= b + 1e-9 for a, b in zip(p, p[1:])), args
assert turn_progress(0.149, 90, 150, 50) < 1 == turn_progress(0.1501, 90, 150, 50)  # 100 ms + 50 ms ramp
print("robot link OK")
