from __future__ import annotations

from typing import Iterable


def rref(rows: list[int], ncols: int) -> tuple[list[int], list[int]]:
    """GF(2) RREF for bit-packed rows with columns 0..ncols-1."""
    a = [r for r in rows if r]
    pivots: list[int] = []
    rank = 0
    for col in range(ncols):
        bit = 1 << col
        pivot = next((i for i in range(rank, len(a)) if a[i] & bit), None)
        if pivot is None:
            continue
        a[rank], a[pivot] = a[pivot], a[rank]
        pr = a[rank]
        for i in range(len(a)):
            if i != rank and (a[i] & bit):
                a[i] ^= pr
        pivots.append(col)
        rank += 1
        if rank == len(a):
            break
    return a[:rank], pivots


def span_rank(vectors: Iterable[int], ncols: int) -> int:
    return len(rref(list(vectors), ncols)[1])


def nullspace_basis(rows: list[int], ncols: int) -> list[int]:
    rr, pivots = rref(rows, ncols)
    pivot_set = set(pivots)
    free = [c for c in range(ncols) if c not in pivot_set]
    out: list[int] = []
    # RREF row i has pivot pivots[i]. For each free variable f=1,
    # solve pivot variable = coefficient at f.
    for f in free:
        v = 1 << f
        for row, p in zip(rr, pivots):
            if row & (1 << f):
                v |= 1 << p
        out.append(v)
    return out


def solve_augmented(rows: list[int], nvars: int) -> tuple[bool, list[int]]:
    """Solve GF(2) equations packed as nvars coefficient bits + rhs at bit nvars."""
    a = rows[:]
    rank = 0
    pivots: list[int] = []
    for col in range(nvars):
        bit = 1 << col
        pivot = next((i for i in range(rank, len(a)) if a[i] & bit), None)
        if pivot is None:
            continue
        a[rank], a[pivot] = a[pivot], a[rank]
        pr = a[rank]
        for i in range(len(a)):
            if i != rank and (a[i] & bit):
                a[i] ^= pr
        pivots.append(col)
        rank += 1
    coeff_mask = (1 << nvars) - 1
    for row in a:
        if (row & coeff_mask) == 0 and ((row >> nvars) & 1):
            return False, []
    x = [0] * nvars
    # Free variables zero; in RREF pivot equals rhs.
    for row, p in zip(a[:rank], pivots):
        x[p] = (row >> nvars) & 1
    return True, x
