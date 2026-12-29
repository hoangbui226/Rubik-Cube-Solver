"""Rebuild robot_model.npz from the CAD assembly; run again after the CAD changes.
Needs: pip install cascadio trimesh scipy numpy   (only for this script, not for the app)"""
import os
import tempfile

import cascadio
import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
STEP = os.path.join(HERE, "..", "Cad", "Rubik Cube Solver.step")
CENTER = np.array([0, 24, 90])  # cube center in the CAD, mm


def rod_motor(center):
    """Motor whose rod sits at this offset from the cube center (CAD: X right, -Y front, Z up)."""
    axis = int(np.argmax(np.abs(center)))
    return {(0, 1): 2, (0, -1): 4, (1, 1): 1, (1, -1): 3, (2, 1): 6, (2, -1): 5}[(axis, int(np.sign(center[axis])))]


with tempfile.TemporaryDirectory() as d:
    glb = os.path.join(d, "robot.glb")
    cascadio.step_to_glb(STEP, glb, tol_linear=0.1, tol_angular=0.5)
    scene = trimesh.load(glb)

groups = {}
for node in scene.graph.nodes_geometry:
    if node.startswith("Rubiks"):
        continue  # one solid body in the CAD: the app draws its own cube there so that layers can turn
    transform, geometry = scene.graph[node]
    m = scene.geometry[geometry].copy()
    m.apply_transform(transform)
    v = m.vertices * 1000 - CENTER
    name = f"rod{rod_motor((v.min(0) + v.max(0)) / 2)}" if node.startswith("Cube Rod") else "body"
    color = np.maximum(np.asarray(m.visual.material.baseColorFactor)[:3], 52)  # black parts vanish on the dark theme
    f = m.faces.ravel()
    parts = groups.setdefault(name, ([], [], []))
    parts[0].append(np.round(v[f] * 100).astype(np.int16))  # 0.01 mm
    parts[1].append(np.round(m.vertex_normals[f] * 127).astype(np.int8))
    parts[2].append(np.tile(color, (len(f), 1)).astype(np.uint8))

assert sorted(groups) == ["body"] + [f"rod{i}" for i in range(1, 7)], sorted(groups)
out = {f"{name}_{kind}": np.concatenate(p) for name, parts in groups.items() for kind, p in zip("vnc", parts)}
path = os.path.join(HERE, "robot_model.npz")
np.savez_compressed(path, **out)
print(f"{sum(len(a) for k, a in out.items() if k.endswith('_v')) // 3} triangles, {os.path.getsize(path) / 1e6:.1f} MB")
