"""Kociemba two-phase solver (RubikTwoPhase). Tables live in ./twophase/, in the exe they are packed inside."""
import os
import sys
import threading

from cube import FACES

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))  # _MEIPASS: where the exe unpacks itself
TABLE_DIR = os.path.join(BASE, "twophase")
_lock = threading.Lock()


def tables_present():
    return os.path.isdir(TABLE_DIR) and len(os.listdir(TABLE_DIR)) > 0


def load():
    """Import the solver: loads tables, or builds them on first run (slow)."""
    with _lock:
        os.chdir(BASE)  # twophase reads/writes its tables in ./twophase relative to cwd
        import twophase.solver
        return twophase.solver


def check(state):
    """"" if a cube can look like this, else what is wrong with it. Needs no tables."""
    import twophase.cubie as cubie
    import twophase.face as face
    cube = face.FaceCube()
    error = cube.from_string(state)
    if error == cubie.CUBE_OK:
        error = cube.to_cubie_cube().verify()
    if error == cubie.CUBE_OK:
        return ""
    for word, text in (("edges are undefined", "Some edge has a color pair that does not exist or is there twice."),
                       ("corners are undefined", "Some corner has colors that do not exist or is there twice."),
                       ("flip", "One edge is flipped: check the two colors of each edge."),
                       ("twist", "One corner is twisted: check the three colors of each corner."),
                       ("parity", "Two pieces are swapped: check the colors again.")):
        if word in error:
            return text
    return error


def solve(state, faces=FACES, max_len=20, timeout=3.0):
    """Return moves like ["R", "U2", "F'"] that turn only these faces; raise ValueError if there are none."""
    twophase_solver = load()
    if len(faces) < 6:
        import limited  # needs the loaded tables
        moves = limited.solve(state, faces)
        if moves is None:
            raise ValueError(f"No solution found with only {' '.join(faces) or 'no motor'} turning.")
        return moves
    out = twophase_solver.solve(state, max_len, timeout)
    if out.startswith("Error"):
        raise ValueError(f"Invalid cube state: {out}")
    return [t[0] + {"1": "", "2": "2", "3": "'"}[t[1]] for t in out.split("(")[0].split()]


def random_scramble():
    """WCA-style random-state scramble: pick a uniformly random cube, return the inverse of its solution."""
    load()
    import twophase.cubie as cb
    cc = cb.CubieCube()
    cc.randomize()
    moves = solve(cc.to_facelet_cube().to_string())
    return [m[0] + {"": "'", "'": "", "2": "2"}[m[1:]] for m in reversed(moves)]
