"""Cube model in Kociemba facelet order: U R F D L B, 9 stickers each.
Axes: x -> R, y -> U, z -> F. Each sticker = (cubie position in {-1,0,1}^3, outward normal)."""
import random

FACES = "URFDLB"
NORMAL = {"U": (0, 1, 0), "R": (1, 0, 0), "F": (0, 0, 1), "D": (0, -1, 0), "L": (-1, 0, 0), "B": (0, 0, -1)}
SOLVED = "".join(f * 9 for f in FACES)


def _pos(face, i):
    r, c = divmod(i, 3)
    return {"U": (c - 1, 1, r - 1), "R": (1, 1 - r, 1 - c), "F": (c - 1, 1 - r, 1),
            "D": (c - 1, -1, 1 - r), "L": (-1, 1 - r, c - 1), "B": (1 - c, 1 - r, -1)}[face]


FACELETS = [(_pos(f, i), NORMAL[f]) for f in FACES for i in range(9)]
_INDEX = {fl: k for k, fl in enumerate(FACELETS)}


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _turn(v, n):
    """Rotate v 90 deg clockwise, as seen looking at the face whose normal is n."""
    c = (n[1] * v[2] - n[2] * v[1], n[2] * v[0] - n[0] * v[2], n[0] * v[1] - n[1] * v[0])
    d = dot(n, v)
    return tuple(n[i] * d - c[i] for i in range(3))


def _perm(face):
    n = NORMAL[face]
    src = list(range(54))
    for k, (p, s) in enumerate(FACELETS):
        if dot(p, n) == 1:
            src[_INDEX[(_turn(p, n), _turn(s, n))]] = k
    return src


_PERM = {f: _perm(f) for f in FACES}
TURNS = {"": 1, "2": 2, "'": 3}


def apply(state, move):
    for _ in range(TURNS[move[1:]]):
        state = "".join(state[i] for i in _PERM[move[0]])
    return state


def apply_all(state, moves):
    for m in moves:
        state = apply(state, m)
    return state


def pair(moves):
    """Group moves into steps for the robot: opposite faces next to each other turn together, e.g. "U D2"."""
    steps = []
    for m in moves:
        if steps and " " not in steps[-1] and abs(FACES.index(steps[-1][0]) - FACES.index(m[0])) == 3:
            steps[-1] += " " + m
        else:
            steps.append(m)
    return steps


def scramble(n=25, faces=FACES):
    """Random moves of these faces; shorter than n if the faces allow no longer sequence (e.g. only one face)."""
    moves = []
    while len(moves) < n:
        used = moves[-1][0] if moves else ""
        if len(moves) > 1 and abs(FACES.index(moves[-2][0]) - FACES.index(used)) == 3:
            used += moves[-2][0]  # U D U is the same as U2 D
        choices = [f for f in faces if f not in used]
        if not choices:
            break
        moves.append(random.choice(choices) + random.choice(("", "2", "'")))
    return moves
