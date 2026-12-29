"""What the unknown stickers of a half-entered cube can still be. Exact: a color stays possible only if a real,
solvable cube has it there (every piece exists once, no lone twisted corner, flipped edge or swapped pair)."""
from functools import lru_cache

from cube import FACELETS, FACES, dot

BLANK = "-"


def _slots(size):
    """Facelet indices of each corner (3, clockwise) or edge (2)."""
    by_pos = {}
    for k, (pos, _) in enumerate(FACELETS):
        by_pos.setdefault(pos, []).append(k)
    slots = [s for s in by_pos.values() if len(s) == size]
    for s in slots:
        if size == 3:
            a, b, c = (FACELETS[k][1] for k in s)
            cross = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
            if dot(cross, c) < 0:
                s[1], s[2] = s[2], s[1]
    return slots


CORNERS, EDGES = _slots(3), _slots(2)
PIECE_OF = {k: s for s in CORNERS + EDGES for k in s}  # sticker -> all stickers of its piece


def _shift_table(n):
    """table[twist][swap][bits]: a set of (twist sum, parity) states, bit twist * 2 + parity, after one more piece."""
    return [[[sum(1 << (s // 2 + o) % n * 2 + (s % 2 ^ odd) for s in range(2 * n) if bits >> s & 1)
              for bits in range(1 << 2 * n)] for odd in (0, 1)] for o in range(n)]


SHIFT = {n: _shift_table(n) for n in (2, 3)}


@lru_cache(256)
def _solve(n, known, parities):
    """known: the entered colors of each slot. parities: bit set of allowed permutation parities.
    Returns (parities that work, possible colors of each sticker slot by slot)."""
    slots, shift = {2: EDGES, 3: CORNERS}[n], SHIFT[n]
    pieces = ["".join(FACES[k // 9] for k in s) for s in slots]
    choices = []  # per slot: (piece, twist, colors as they would be seen)
    for seen in known:
        fits = [(p, o, colors[-o:] + colors[:-o]) for p, colors in enumerate(pieces) for o in range(n)]
        choices.append([c for c in fits if all(a in (BLANK, b) for a, b in zip(seen, c[2]))])
    # forward[i]: used pieces -> reachable states after i slots
    forward = [{0: 1}]
    for options in choices:
        after = {}
        for used, bits in forward[-1].items():
            for p, o, _ in options:
                if not used >> p & 1:
                    new = used | 1 << p
                    after[new] = after.get(new, 0) | shift[o][(used >> p).bit_count() & 1][bits]
        forward.append(after)
    full = (1 << len(slots)) - 1
    works = forward[-1].get(full, 0) & parities  # twist sum 0
    colors = [[set() for _ in range(n)] for _ in slots]
    back = {full: works}  # used pieces -> states from which the rest can be completed
    for i in reversed(range(len(slots))):
        before = {}
        for used, bits in forward[i].items():
            good = 0
            for p, o, look in choices[i]:
                if not used >> p & 1:
                    ok = shift[-o % n][(used >> p).bit_count() & 1][back.get(used | 1 << p, 0)] & bits
                    if ok:
                        good |= ok
                        for j in range(n):
                            colors[i][j].add(look[j])
            if good:
                before[used] = good
        back = before
    return works, colors


def possible(state):
    """Sticker -> set of possible colors (centers left out), or None if no real cube looks like this."""
    known = {n: tuple("".join(state[k] for k in s) for s in slots) for n, slots in ((3, CORNERS), (2, EDGES))}
    both = _solve(3, known[3], 3)[0] & _solve(2, known[2], 3)[0]  # corners and edges have the same parity
    if not both:
        return None
    return {k: c for n, slots in ((3, CORNERS), (2, EDGES))
            for s, cs in zip(slots, _solve(n, known[n], both)[1]) for k, c in zip(s, cs)}
