from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import log2
import random
from typing import Iterable

from .dsl import BooleanVerifier, Factor
from .boolean_semantics import affine_description


@dataclass(frozen=True)
class RelationClasses:
    affine: bool
    bijunctive: bool
    horn: bool
    dual_horn: bool

    @property
    def recognized(self) -> bool:
        return self.affine or self.bijunctive or self.horn or self.dual_horn

    @property
    def names(self) -> tuple[str, ...]:
        out = []
        if self.affine:
            out.append("affine")
        if self.bijunctive:
            out.append("bijunctive")
        if self.horn:
            out.append("Horn")
        if self.dual_horn:
            out.append("dual-Horn")
        return tuple(out)


@dataclass(frozen=True)
class EliminationStep:
    step: int
    variable: str
    bucket_size: int
    boundary: tuple[str, ...]
    allowed_rows: int
    dense_rows: int
    classes: RelationClasses
    anf_monomials: int
    anf_degree: int

    @property
    def width(self) -> int:
        return len(self.boundary)

    @property
    def escaped_library(self) -> bool:
        return not self.classes.recognized


@dataclass(frozen=True)
class EliminationDiagnosis:
    steps: tuple[EliminationStep, ...]
    max_width: int
    first_escape_step: int | None
    escaped_steps: int
    stopped_at_width: int | None = None


# ---------- Fast exact truth-table class recognizers ----------

def _mask_set(f: Factor) -> set[int]:
    out: set[int] = set()
    for t in f.allowed:
        m = 0
        for i, b in enumerate(t):
            m |= (b & 1) << i
        out.add(m)
    return out


def _meet_closed_masks(R: set[int], k: int) -> bool:
    """Exact meet-closure test in O(k 2^k) arithmetic operations.

    Let g(Z)=#{A in R : A superset Z}.  Then g(Z)^2 counts ordered pairs
    whose intersection contains Z.  Superset Mobius inversion yields the
    number of pairs with intersection exactly Z.  Closure under AND/meet holds
    iff no Z outside R occurs as such an intersection.
    """
    N = 1 << k
    g = [0] * N
    for m in R:
        g[m] = 1
    for i in range(k):
        bit = 1 << i
        for m in range(N):
            if not (m & bit):
                g[m] += g[m | bit]
    exact = [x * x for x in g]
    for i in range(k):
        bit = 1 << i
        for m in range(N):
            if not (m & bit):
                exact[m] -= exact[m | bit]
    return all(exact[m] == 0 for m in range(N) if m not in R)


def meet_closed_fast(f: Factor) -> bool:
    return _meet_closed_masks(_mask_set(f), f.arity)


def join_closed_fast(f: Factor) -> bool:
    k = f.arity
    full = (1 << k) - 1
    # A union B = Z iff complement(A) intersection complement(B)=complement(Z).
    Rc = {full ^ m for m in _mask_set(f)}
    return _meet_closed_masks(Rc, k)


def bijunctive_fast(f: Factor) -> bool:
    """Exact 2-CNF definability test from unary/binary projections.

    The conjunction of every valid unit/binary clause excludes precisely the
    tuples having a unary or pair pattern absent from R.  Hence R is
    bijunctive iff every tuple outside R has such a missing projection.
    Runtime is O(k^2 2^k), polynomial in the explicit truth-table size.
    """
    k = f.arity
    N = 1 << k
    R = _mask_set(f)
    unary = [0] * k
    pair = {(i, j): 0 for i, j in combinations(range(k), 2)}
    for m in R:
        for i in range(k):
            unary[i] |= 1 << ((m >> i) & 1)
        for i, j in pair:
            pat = ((m >> i) & 1) | (((m >> j) & 1) << 1)
            pair[i, j] |= 1 << pat

    for m in range(N):
        if m in R:
            continue
        excluded = False
        for i in range(k):
            bit = (m >> i) & 1
            if not ((unary[i] >> bit) & 1):
                excluded = True
                break
        if excluded:
            continue
        for (i, j), patterns in pair.items():
            pat = ((m >> i) & 1) | (((m >> j) & 1) << 1)
            if not ((patterns >> pat) & 1):
                excluded = True
                break
        if not excluded:
            return False
    return True


def classify_relation(f: Factor) -> RelationClasses:
    affine, _ = affine_description(f)
    return RelationClasses(
        affine=affine,
        bijunctive=bijunctive_fast(f),
        horn=meet_closed_fast(f),
        dual_horn=join_closed_fast(f),
    )


def anf_complexity(f: Factor) -> tuple[int, int]:
    """Return exact ANF monomial count and degree of 1_R over GF(2)."""
    k = f.arity
    N = 1 << k
    coeff = [0] * N
    for m in _mask_set(f):
        coeff[m] = 1
    for i in range(k):
        bit = 1 << i
        for m in range(N):
            if m & bit:
                coeff[m] ^= coeff[m ^ bit]
    support = [m for m, c in enumerate(coeff) if c]
    return len(support), max((m.bit_count() for m in support), default=0)


# ---------- Exact elimination trace ----------

def exact_elimination_trace(
    v: BooleanVerifier,
    *,
    max_exact_width: int = 18,
) -> EliminationDiagnosis:
    """Run exact min-fill-like variable elimination and classify each message.

    This diagnostic intentionally permits widths larger than the optimizer's
    fixed-K separator backend so that it can explain *why* that backend was
    rejected.  `max_exact_width` is only a safety guard for the diagnostic.
    """
    factors = list(v.factors)
    remaining = set(v.variables)
    steps: list[EliminationStep] = []
    stopped: int | None = None

    while remaining:
        def score(x: str) -> tuple[int, str]:
            scope: set[str] = set()
            for f in factors:
                if x in f.scope:
                    scope.update(f.scope)
            scope.discard(x)
            return len(scope), x

        var = min(remaining, key=score)
        bucket = [f for f in factors if var in f.scope]
        rest = [f for f in factors if var not in f.scope]
        if not bucket:
            msg = Factor(tuple(), frozenset({()}), label="separator_message")
            classes = classify_relation(msg)
            mono, degree = anf_complexity(msg)
            steps.append(EliminationStep(
                len(steps), var, 0, tuple(), 1, 1, classes, mono, degree
            ))
            remaining.remove(var)
            factors = rest
            continue

        union: list[str] = []
        for f in bucket:
            for x in f.scope:
                if x not in union:
                    union.append(x)
        boundary = tuple(x for x in union if x != var)
        width = len(boundary)
        if width > max_exact_width:
            stopped = width
            break

        allowed: set[tuple[int, ...]] = set()
        for bm in range(1 << width):
            env = {boundary[i]: (bm >> i) & 1 for i in range(width)}
            exists = False
            for vv in (0, 1):
                env[var] = vv
                if all(tuple(env[x] for x in f.scope) in f.allowed for f in bucket):
                    exists = True
                    break
            if exists:
                allowed.add(tuple((bm >> i) & 1 for i in range(width)))

        msg = Factor(boundary, frozenset(allowed), label="separator_message")
        classes = classify_relation(msg)
        mono, degree = anf_complexity(msg)
        steps.append(EliminationStep(
            len(steps), var, len(bucket), boundary, len(allowed), 1 << width,
            classes, mono, degree,
        ))
        rest.append(msg)
        factors = rest
        remaining.remove(var)

    max_width = max((s.width for s in steps), default=0)
    first_escape = next((s.step for s in steps if s.escaped_library), None)
    escaped = sum(s.escaped_library for s in steps)
    return EliminationDiagnosis(tuple(steps), max_width, first_escape, escaped, stopped)


# ---------- Reproducible benchmark generators ----------

def planted_ksat(k: int, n: int, m: int, seed: int = 0) -> tuple[BooleanVerifier, dict[str, int]]:
    if k < 1 or k > n:
        raise ValueError("require 1 <= k <= n")
    rng = random.Random(seed)
    v = BooleanVerifier(f"planted-{k}-SAT(n={n},m={m},seed={seed})")
    xs = v.bools(*(f"x{i}" for i in range(n)))
    planted_bits = [rng.randrange(2) for _ in range(n)]
    seen: set[tuple[tuple[int, ...], tuple[bool, ...]]] = set()
    while len(seen) < m:
        inds = tuple(sorted(rng.sample(range(n), k)))
        signs = tuple(bool(rng.randrange(2)) for _ in range(k))
        # Reject the unique sign pattern that the planted assignment falsifies.
        if not any(bool(planted_bits[i]) == sign for i, sign in zip(inds, signs)):
            continue
        key = (inds, signs)
        if key in seen:
            continue
        seen.add(key)
        v.clause(*[(xs[i], sign) for i, sign in zip(inds, signs)])
    return v, dict(zip(xs, planted_bits))


def planted_3sat(n: int, m: int | None = None, seed: int = 0):
    return planted_ksat(3, n, 4 * n if m is None else m, seed)


def planted_2sat(n: int, m: int | None = None, seed: int = 0):
    return planted_ksat(2, n, 2 * n if m is None else m, seed)


def horn_3cnf(n: int, m: int | None = None, seed: int = 0) -> BooleanVerifier:
    rng = random.Random(seed)
    v = BooleanVerifier(f"Horn-3-CNF(n={n},seed={seed})")
    xs = v.bools(*(f"x{i}" for i in range(n)))
    target = int(2.5 * n) if m is None else m
    for _ in range(target):
        a, b, c = rng.sample(range(n), 3)
        # ¬a ∨ ¬b ∨ c  ==  a ∧ b -> c
        v.clause((xs[a], False), (xs[b], False), (xs[c], True))
    return v


def affine_3system(n: int, m: int | None = None, seed: int = 0) -> BooleanVerifier:
    rng = random.Random(seed)
    v = BooleanVerifier(f"affine-3(n={n},seed={seed})")
    xs = v.bools(*(f"x{i}" for i in range(n)))
    plant = [rng.randrange(2) for _ in range(n)]
    target = 2 * n if m is None else m
    for _ in range(target):
        inds = rng.sample(range(n), 3)
        rhs = plant[inds[0]] ^ plant[inds[1]] ^ plant[inds[2]]
        v.xor([xs[i] for i in inds], rhs)
    return v


def dense_mixed_3cnf(n: int) -> tuple[BooleanVerifier, dict[str, int]]:
    """A deterministic satisfiable 3-CNF family that defeats the current library for fixed K.

    For every triple i<j<k we add one Horn-only clause
        (not xi) or (not xj) or xk
    and one dual-Horn-only clause
        (not xi) or xj or xk.
    Every pair of variables co-occurs in a clause, so the primal graph is K_n;
    every elimination order therefore has first boundary width n-1.  The mixed
    polarities prevent a uniform Horn or dual-Horn backend, and genuine
    3-clauses are neither bijunctive nor affine.  The all-zero assignment is a
    witness, making clear that this is a library limitation, not hardness.
    """
    if n < 3:
        raise ValueError("n must be at least 3")
    v = BooleanVerifier(f"dense-mixed-3-CNF(n={n})")
    xs = v.bools(*(f"x{i}" for i in range(n)))
    for i, j, k in combinations(range(n), 3):
        v.clause((xs[i], False), (xs[j], False), (xs[k], True))
        v.clause((xs[i], False), (xs[j], True), (xs[k], True))
    return v, {x: 0 for x in xs}
