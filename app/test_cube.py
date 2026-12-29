"""Self-check: our facelet model must match twophase's cubie model. Run: python test_cube.py"""
import random

import twophase.cubie as cb

import cube


def reference(moves):
    cc = cb.CubieCube()
    for m in moves:
        for _ in range(cube.TURNS[m[1:]]):
            cc.multiply(cb.basicMoveCube[cube.FACES.index(m[0])])
    return cc.to_facelet_cube().to_string()


for _ in range(200):
    seq = cube.scramble(random.randint(1, 30))
    assert cube.apply_all(cube.SOLVED, seq) == reference(seq), seq
assert cube.apply_all(cube.SOLVED, ["R"] * 4) == cube.SOLVED
print("cube model OK")

# Scanner color classification: noisy standard colors must give back the exact state
import scanner  # noqa: E402

rgb = dict(zip(cube.FACES, scanner.REFERENCE.values()))
for _ in range(50):
    state = cube.apply_all(cube.SOLVED, cube.scramble())
    shade = [random.uniform(0.75, 1.0) for _ in range(54)]
    samples = {f: [tuple(min(255, max(0, c * shade[j * 9 + i] + random.uniform(-12, 12))) for c in rgb[state[j * 9 + i]])
                   for i in range(9)] for j, f in enumerate(cube.FACES)}
    assert scanner.classify(samples) == state
print("scan classify OK")

# Camera glide: matrix <-> quaternion round trip, slerp hits both ends
import numpy as np  # noqa: E402

import view3d as v3  # noqa: E402

for k in range(-4, 5):
    for n in range(-4, 5):
        m = v3.corner(k, n)
        assert np.allclose(v3._mat(v3._quat(m)), m, atol=1e-9)
        assert sum((m @ n_)[2] > 0.1 for n_ in cube.NORMAL.values()) == 3, (k, n)  # 3 faces in view
        a, b = v3._quat(v3.HOME), v3._quat(m)
        assert np.allclose(v3._mat(v3.slerp(a, b, 1.0)), m, atol=1e-6)
        assert np.allclose(v3._mat(v3.slerp(a, b, 0.0)), v3.HOME, atol=1e-6)
print("camera glide OK")

# Random-state scramble: <= 20 moves, and the scrambled cube is solvable back to solved
import solver  # noqa: E402

for _ in range(5):
    scr = solver.random_scramble()
    state = cube.apply_all(cube.SOLVED, scr)
    assert len(scr) <= 20 and state != cube.SOLVED, scr
    assert cube.apply_all(state, solver.solve(state)) == cube.SOLVED
print("random-state scramble OK")

# Motors that are off: scrambles and solutions never use them
import itertools  # noqa: E402

import limited  # noqa: E402

for n in range(7):
    for faces in itertools.combinations(cube.FACES, n):
        assert all(m[0] in faces for m in cube.scramble(20, faces))
assert len(cube.scramble(20, "R")) == 1 and len(cube.scramble(20, "RL")) == 2 and cube.scramble(20, "") == []
for faces in ["".join(f for f in cube.FACES if f != off) for off in cube.FACES] + ["RFLB", "UDFB", "RUF", "UD", "D"]:
    state = cube.apply_all(cube.SOLVED, solver.random_scramble() if len(faces) == 5 else cube.scramble(20, faces))
    moves = solver.solve(state, faces)
    assert all(m[0] in faces for m in moves) and cube.apply_all(state, moves) == cube.SOLVED, (faces, moves)
assert solver.solve(cube.SOLVED, "RF") == []
assert limited.solve(cube.apply(cube.SOLVED, "U"), "RL", give_up=1) is None  # impossible: gives up in time
print("limited solve OK")
