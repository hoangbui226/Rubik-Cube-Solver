"""Every scramble and solve that ran on the robot, kept after a restart, and the window to go back to any step."""
import json

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout

import cube
from clock import show_time
from editor import PaintCube
from theme import T

LIMIT = 100  # shortcut: kept in QSettings and rewritten as a whole, use a file if thousands must be kept


class History:
    def __init__(self, settings):
        self.settings = settings
        self.runs = json.loads(settings.value("history/runs", "[]"))  # newest first

    def add(self, kind, start, moves):
        """Saved when the run starts, so it is there even if the app dies. start: cube state before the first move."""
        run = dict(time=QDateTime.currentDateTime().toString("yyyy-MM-dd HH:mm:ss"), kind=kind, start=start,
                   moves=list(moves), done=0, ended=False, seconds=None)
        self.runs = [run, *self.runs[:LIMIT - 1]]
        self.save()
        return run

    def save(self):
        self.settings.setValue("history/runs", json.dumps(self.runs))


def describe(run):
    total = len(run["moves"])
    if not run["ended"]:
        result = "not finished"
    elif run["done"] < total:
        result = f"stopped after {run['done']} of {total}"
    else:
        result = f"{show_time(run['seconds'])} s" if run["seconds"] else "done"
    return f"{run['time']}   {run['kind']}   {total} moves   {result}"


class HistoryDialog(QDialog):
    """Pick any step of any run: self.state is the cube after that step."""

    def __init__(self, runs, faces, parent=None):
        """faces: cube face letter -> (color name, side of the robot, color)."""
        super().__init__(parent)
        self.setWindowTitle("History")
        self.resize(1040, 640)
        self.state = None
        self.tree = QTreeWidget(headerHidden=True, rootIsDecorated=False, indentation=18)
        self.cube = PaintCube(faces)
        self.cube.set_bg(QColor(T["bg"]).getRgbF()[:3])
        self.hint = QLabel("No scramble or solve yet.", objectName="muted", wordWrap=True)
        self.use_btn = QPushButton("Use this cube", objectName="primary", enabled=False, autoDefault=False,
                                   clicked=self.accept)
        side = QVBoxLayout()
        side.setSpacing(12)
        side.addWidget(self.hint)
        side.addWidget(self.cube, 1)
        side.addWidget(self.use_btn)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(18)
        lay.addWidget(self.tree, 1)
        lay.addLayout(side, 1)
        self.tree.itemSelectionChanged.connect(self._show)
        for signal, sign in ((self.tree.itemExpanded, "▾"), (self.tree.itemCollapsed, "▸")):
            signal.connect(lambda item, s=sign: item.setText(0, s + item.text(0)[1:]))
        self.tree.itemClicked.connect(lambda item: item.parent() or item.setExpanded(not item.isExpanded()))
        for run in runs:
            head = QTreeWidgetItem(self.tree, [f"▸  {describe(run)}"])
            head.setFlags(Qt.ItemIsEnabled)  # only opens and closes
            state = run["start"]
            for i, move in enumerate(["Start", *run["moves"]]):
                state = cube.apply(state, move) if i else state
                step = QTreeWidgetItem(head, [f"{i}.  {move}" if i else move])
                step.setData(0, Qt.UserRole, state)
                if i > run["done"]:
                    step.setText(0, f"{i}.  {move}   not confirmed")
                    step.setForeground(0, QColor(T["muted"]))
        if runs:  # where the robot is now
            self.tree.setCurrentItem(self.tree.topLevelItem(0).child(runs[0]["done"]))

    def _show(self):
        picked = self.tree.selectedItems()
        self.use_btn.setEnabled(bool(picked))
        if picked:
            self.state = picked[0].data(0, Qt.UserRole)
            self.cube.set_state(self.state)
            self.hint.setText("Pick the step where the picture looks like the real cube. The robot does not move.")
