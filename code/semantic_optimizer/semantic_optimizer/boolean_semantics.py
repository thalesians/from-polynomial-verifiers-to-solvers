from __future__ import annotations

from itertools import combinations, product
from math import log2
from typing import Iterable

from .dsl import Factor
from .gf2 import nullspace_basis, span_rank


def all_tuples(k: int):
    return product((0, 1), repeat=k)


def meet_closed(f: Factor) -> bool:
    r = f.allowed
    for a in r:
        for b in r:
            if tuple(x & y for x, y in zip(a, b)) not in r:
                return False
    return True


def join_closed(f: Factor) -> bool:
    r = f.allowed
    for a in r:
        for b in r:
            if tuple(x | y for x, y in zip(a, b)) not in r:
                return False
    return True


def majority_closed(f: Factor) -> bool:
    r = f.allowed
    for a in r:
        for b in r:
            for c in r:
                m = tuple((x + y + z) >= 2 for x, y, z in zip(a, b, c))
                if tuple(map(int, m)) not in r:
                    return False
    return True


def tuple_to_mask(t: tuple[int, ...]) -> int:
    return sum((b & 1) << i for i, b in enumerate(t))


def affine_description(f: Factor) -> tuple[bool, list[tuple[int, int]]]:
    """Return (is_affine, equations), local equation as (coefficient_mask, rhs)."""
    k = f.arity
    if not f.allowed:
        return True, [(0, 1)]  # contradiction 0 = 1
    base_t = next(iter(f.allowed))
    base = tuple_to_mask(base_t)
    diffs = [tuple_to_mask(t) ^ base for t in f.allowed]
    rank = span_rank(diffs, k)
    # A linear subspace of rank r has exactly 2**r elements. Since all observed
    # differences are in their span, equality of cardinalities proves closure.
    if len(f.allowed) != (1 << rank):
        return False, []
    orth = nullspace_basis(diffs, k)
    eqs = [(a, (a & base).bit_count() & 1) for a in orth]
    # Verify exactness, keeping implementation and certificate aligned.
    reconstructed = {
        t
        for t in all_tuples(k)
        if all(((a & tuple_to_mask(tuple(t))).bit_count() & 1) == rhs for a, rhs in eqs)
    }
    return reconstructed == set(f.allowed), eqs


def _eval_lit(t: tuple[int, ...], lit: tuple[int, bool]) -> bool:
    i, positive = lit
    return bool(t[i]) == positive


def bijunctive_description(f: Factor) -> tuple[bool, list[tuple[tuple[int, bool], ...]]]:
    """Synthesize all valid unit/binary implicates and verify they define R."""
    k = f.arity
    clauses: list[tuple[tuple[int, bool], ...]] = []
    for i in range(k):
        for sign in (False, True):
            c = ((i, sign),)
            if all(_eval_lit(t, c[0]) for t in f.allowed):
                clauses.append(c)
    for i, j in combinations(range(k), 2):
        for si in (False, True):
            for sj in (False, True):
                c = ((i, si), (j, sj))
                if all(_eval_lit(t, c[0]) or _eval_lit(t, c[1]) for t in f.allowed):
                    clauses.append(c)
    rec = {
        tuple(t)
        for t in all_tuples(k)
        if all(any(_eval_lit(tuple(t), lit) for lit in c) for c in clauses)
    }
    return rec == set(f.allowed), clauses


def horn_description(f: Factor) -> tuple[bool, list[tuple[frozenset[int], int | None]]]:
    """Synthesize a complete Horn implicate basis by subset enumeration.

    Rule (B, h) means ∧_{i∈B} x_i -> x_h; h=None means -> false.
    The enumeration is O(3^k |R|) and hence polynomial in the *dense* truth
    table size S=2^k: 3^k = S^log_2(3).
    """
    k = f.arity
    rules: list[tuple[frozenset[int], int | None]] = []
    for mask in range(1 << k):
        body = frozenset(i for i in range(k) if mask & (1 << i))
        matching = [t for t in f.allowed if all(t[i] for i in body)]
        if not matching:
            rules.append((body, None))
            continue
        for h in range(k):
            if h not in body and all(t[h] for t in matching):
                rules.append((body, h))
    rec = set()
    for t in all_tuples(k):
        ok = True
        for body, head in rules:
            if all(t[i] for i in body):
                if head is None or not t[head]:
                    ok = False
                    break
        if ok:
            rec.add(tuple(t))
    return rec == set(f.allowed), rules


def dual_horn_description(f: Factor):
    comp = Factor(
        f.scope,
        frozenset(tuple(1 - b for b in t) for t in f.allowed),
        label=f"complement({f.label})",
    )
    ok, rules = horn_description(comp)
    return ok, rules


def factor_profile(f: Factor) -> set[str]:
    props: set[str] = set()
    if meet_closed(f):
        props.add("meet-closed")
    if join_closed(f):
        props.add("join-closed")
    # majority check can be cubic in |R|; use exact 2-CNF synthesis as the
    # constructive recognizer, then optionally report majority closure.
    b, _ = bijunctive_description(f)
    if b:
        props.add("bijunctive")
    a, _ = affine_description(f)
    if a:
        props.add("affine")
    return props
