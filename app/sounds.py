"""Soft "done" chime, synthesized once per launch into a temp WAV file (nothing to ship)."""
import os
import tempfile
import wave
import winsound

import numpy as np

RATE = 44100


def _done():
    """Two gentle chime notes (C6, G6)."""
    notes = []
    for f in (1046.5, 1568.0):
        t = np.arange(int(RATE * 0.17)) / RATE
        notes.append(0.15 * np.sin(2 * np.pi * f * t) * np.exp(-t / 0.06) * np.minimum(1, t / 0.004))
    return np.concatenate(notes)


def _write(name, x):
    try:
        folder = os.path.join(tempfile.gettempdir(), "rubik_solver_sounds")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        return path
    except OSError:
        return None  # no sound rather than no app


DONE = _write("done.wav", _done())


def play(path):
    if path:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
