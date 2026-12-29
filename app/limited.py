"""Two-phase search that never uses some faces. Reuses the coordinate and pruning tables of the twophase package.

Five faces still reach every cube state. With two or more faces missing only some states can be solved."""
import time

import numpy as np
import twophase.coord as coord
import twophase.cubie as cubie
import twophase.face as face
import twophase.moves as mv
import twophase.pruning as pr
import twophase.symmetries as sy

FACES = "URFDLB"  # move index = 3 * face + (0: 90, 1: 180, 2: -90 deg)
SUFFIX = ("", "2", "'")
FAR = 99  # phase 2 table value of states that cannot be solved without the missing faces
_tables = {}


def _phase2_table(perm_move, moves):
    """Moves needed to solve (8-piece permutation, slice permutation) with these moves only, by breadth-first search."""
    perm = np.array(perm_move, dtype=np.int64).reshape(-1, 18)
    slc = np.array(mv.slice_sorted_move[:24 * 18], dtype=np.int64).reshape(-1, 18)
    depth = np.full(len(perm) * 24, FAR, dtype=np.uint8)
    depth[0], front, d = 0, np.array([0]), 0
    while len(front):
        d += 1
        for m in moves:
            new = perm[front // 24, m] * 24 + slc[front % 24, m]
            depth[new[depth[new] == FAR]] = d
        front = np.flatnonzero(depth == d)
    return depth.tobytes()  # bytes: the fastest thing to index in a Python loop


def _moves(faces):
    """Allowed moves in phase 1 and in phase 2 (R F L B only by 180 deg)."""
    one = [3 * f + k for f in faces for k in range(3)]
    return one, [m for m in one if m // 3 in (0, 3) or m % 3 == 1]


class _Search:
    """One orientation of the cube (rot: 120 deg turns around the long diagonal, inv: solve the inverse)."""

    def __init__(self, cube, rot, inv, faces, best, end):
        a, b = ((0, 0), (32, 16), (16, 32))[rot]
        c = cubie.CubieCube(*(list(x) for x in (sy.symCube[a].cp, sy.symCube[a].co, sy.symCube[a].ep, sy.symCube[a].eo)))
        c.multiply(cube)
        c.multiply(sy.symCube[b])
        if inv:
            c, src = cubie.CubieCube(), c
            src.inv_cubie_cube(c)
        self.back = [sy.conj_move[18 * 16 * rot + m] for m in range(18)]  # our move -> move on the real cube
        self.moves1, self.moves2 = _moves([f for f in range(6) if self.back[3 * f] // 3 in faces])
        key = tuple(self.moves2)
        if key not in _tables:
            _tables[key] = _phase2_table(mv.corners_move, key), _phase2_table(mv.ud_edges_move, key)
        self.corner_depth, self.edge_depth = _tables[key]
        self.cube, self.inv, self.best, self.end = coord.CoordCube(c), inv, best, end
        self.dist, self.path = self.cube.get_depth_phase1(), []

    def run(self, togo, limit2):
        self.limit2 = limit2
        c = self.cube
        self._phase1(c.flip, c.twist, c.slice_sorted, self.dist, togo, -9)

    def _phase1(self, flip, twist, slc, dist, togo, last):
        if togo == 0:
            self._middle(slc, last)
            return
        if togo > 5 and time.monotonic() > self.end[0]:
            raise TimeoutError
        for m in self.moves1:
            if last - m // 3 in (0, 3):  # same face again, or same axis in the other order
                continue
            f, t, s = mv.flip_move[18 * flip + m], mv.twist_move[18 * twist + m], mv.slice_sorted_move[18 * slc + m]
            fs = 2048 * (s // 24) + f
            d = pr.distance[3 * dist + pr.get_flipslice_twist_depth3(
                2187 * sy.flipslice_classidx[fs] + sy.twist_conj[(t << 4) + sy.flipslice_sym[fs]])]
            if d < togo:
                self.path.append(m)
                self._phase1(f, t, s, d, togo - 1, m // 3)
                self.path.pop()

    def _middle(self, slc, last):
        if time.monotonic() > self.end[0]:
            raise TimeoutError
        corners, u, d = self.cube.corners, self.cube.u_edges, self.cube.d_edges
        for m in self.path:
            corners = mv.corners_move[18 * corners + m]
        first = self.corner_depth[24 * corners + slc]
        limit = min(self.limit2, len(self.best[0]) - len(self.path) - 1 if self.best else 99)
        if first > limit:
            return
        for m in self.path:
            u, d = mv.u_edges_move[18 * u + m], mv.d_edges_move[18 * d + m]
        edges = coord.u_edges_plus_d_edges_to_ud_edges[24 * u + d % 24]
        for togo in range(max(first, self.edge_depth[24 * edges + slc]), limit + 1):
            if self._phase2(corners, edges, slc, togo, last):
                break

    def _phase2(self, corners, edges, slc, togo, last):
        if togo == 0:
            path = [m // 3 * 3 + 2 - m % 3 for m in reversed(self.path)] if self.inv else self.path
            self.best[:] = [[self.back[m] for m in path]]
            return True
        for m in self.moves2:
            if last - m // 3 in (0, 3):
                continue
            c, s = mv.corners_move[18 * corners + m], mv.slice_sorted_move[18 * slc + m]
            if self.corner_depth[24 * c + s] >= togo:
                continue
            e = mv.ud_edges_move[18 * edges + m]
            if self.edge_depth[24 * e + s] >= togo:
                continue
            self.path.append(m)
            found = self._phase2(c, e, s, togo - 1, m // 3)
            self.path.pop()
            if found:
                return True
        return False


def solve(state, faces, good=24, improve=2.0, give_up=20.0):
    """Moves that solve state with these face letters only, or None if none was found.

    Stops at good moves or fewer, or improve seconds after the start once there is a solution."""
    cube = face.FaceCube()
    error = cube.from_string(state)
    if error == cubie.CUBE_OK:
        cube = cube.to_cubie_cube()
        error = cube.verify()
    if error != cubie.CUBE_OK:
        raise ValueError(f"Invalid cube state: {error}")
    start = time.monotonic()
    best, end = [], [start + give_up]
    faces = {FACES.index(f) for f in faces}
    searches = [_Search(cube, rot, inv, faces, best, end) for inv in (0, 1) for rot in range(3)]
    try:
        for extra in range(12):  # deeper and deeper in both phases, shallow combinations first
            for s in searches:
                for more in range(extra + 1):
                    s.run(s.dist + more, 11 + 2 * (extra - more))
                    if best:
                        end[0] = start + improve
                        if len(best[0]) <= good:
                            raise TimeoutError
    except TimeoutError:
        pass
    return [FACES[m // 3] + SUFFIX[m % 3] for m in best[0]] if best else None
