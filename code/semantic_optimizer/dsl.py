from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product
from typing import Callable, Hashable, Iterable, Sequence

BitTuple = tuple[int, ...]


def _bits(k: int) -> Iterable[BitTuple]:
    return product((0, 1), repeat=k)


@dataclass(frozen=True)
class Factor:
    """An explicitly represented local Boolean relation.

    `allowed` is interpreted as a dense truth-table relation: the encoded-size
    measure charges 2**arity truth bits, whether or not Python stores only the
    satisfying tuples.  This is important for the polynomiality claims made by
    the semantic classifier.
    """

    scope: tuple[str, ...]
    allowed: frozenset[BitTuple]
    label: str = "relation"

    def __post_init__(self) -> None:
        if len(set(self.scope)) != len(self.scope):
            raise ValueError("factor scope contains duplicate variables")
        k = len(self.scope)
        for t in self.allowed:
            if len(t) != k or any(b not in (0, 1) for b in t):
                raise ValueError(f"invalid tuple {t!r} for arity {k}")

    @property
    def arity(self) -> int:
        return len(self.scope)

    @property
    def dense_bits(self) -> int:
        return 1 << self.arity

    def accepts(self, values: Sequence[int]) -> bool:
        return tuple(values) in self.allowed

    @classmethod
    def from_predicate(
        cls,
        scope: Sequence[str],
        predicate: Callable[..., bool],
        *,
        label: str = "predicate",
    ) -> "Factor":
        s = tuple(scope)
        allowed = frozenset(t for t in _bits(len(s)) if predicate(*t))
        return cls(s, allowed, label)


@dataclass
class BooleanVerifier:
    """Embedded DSL for ∃ Boolean witnesses satisfying local relations."""

    name: str = "verifier"
    variables: list[str] = field(default_factory=list)
    factors: list[Factor] = field(default_factory=list)

    def bool(self, name: str) -> str:
        if name in self.variables:
            raise ValueError(f"duplicate variable {name}")
        self.variables.append(name)
        return name

    def bools(self, *names: str) -> tuple[str, ...]:
        return tuple(self.bool(n) for n in names)

    def require(self, factor: Factor) -> Factor:
        missing = set(factor.scope) - set(self.variables)
        if missing:
            raise ValueError(f"unknown variables in factor: {sorted(missing)}")
        self.factors.append(factor)
        return factor

    def relation(
        self,
        scope: Sequence[str],
        allowed: Iterable[Sequence[int]],
        *,
        label: str = "relation",
    ) -> Factor:
        f = Factor(tuple(scope), frozenset(tuple(int(x) for x in t) for t in allowed), label)
        return self.require(f)

    def predicate(
        self,
        scope: Sequence[str],
        fn: Callable[..., bool],
        *,
        label: str = "predicate",
    ) -> Factor:
        return self.require(Factor.from_predicate(scope, fn, label=label))

    # The following are convenience syntax only.  The optimizer does not inspect
    # these labels; all are lowered to ordinary truth-table factors.
    def clause(self, *literals: tuple[str, bool]) -> Factor:
        """Require a disjunction. Literal is (variable, positive?)."""
        scope: list[str] = []
        for v, _ in literals:
            if v not in scope:
                scope.append(v)
        pos = {v: i for i, v in enumerate(scope)}

        def pred(*xs: int) -> bool:
            return any(bool(xs[pos[v]]) == positive for v, positive in literals)

        return self.predicate(scope, pred, label="clause")

    def horn(self, body: Sequence[str], head: str | None) -> Factor:
        scope = list(dict.fromkeys([*body] + ([] if head is None else [head])))
        pos = {v: i for i, v in enumerate(scope)}

        def pred(*xs: int) -> bool:
            fired = all(xs[pos[v]] == 1 for v in body)
            if not fired:
                return True
            return False if head is None else xs[pos[head]] == 1

        return self.predicate(scope, pred, label="horn_sugar")

    def xor(self, variables: Sequence[str], rhs: int) -> Factor:
        rhs &= 1
        return self.predicate(
            variables,
            lambda *xs: (sum(xs) & 1) == rhs,
            label="xor_sugar",
        )

    @property
    def encoded_size(self) -> int:
        # Dense truth-table bits + variable references.  This is the measure
        # used by the compiler's polynomial-time certificates.
        return len(self.variables) + sum(f.dense_bits + f.arity for f in self.factors)


@dataclass(frozen=True)
class TransitionSystem:
    """Finite-state additive path-search IR.

    Histories with the same endpoint are continuation-equivalent; costs are
    ordered by dominance.  This is the semantic shape compiled to relaxation.
    """

    states: tuple[Hashable, ...]
    edges: tuple[tuple[Hashable, Hashable, float], ...]
    start: Hashable
    target: Hashable


@dataclass(frozen=True)
class GrammarSystem:
    """Binary/unary context-free derivation IR for CYK-style compilation."""

    nonterminals: tuple[str, ...]
    start: str
    terminal_rules: tuple[tuple[str, str], ...]  # A -> token
    binary_rules: tuple[tuple[str, str, str], ...]  # A -> B C


@dataclass(frozen=True)
class ConservationSystem:
    """Directed capacity system compiled through residual improvements."""

    vertices: tuple[Hashable, ...]
    edges: tuple[tuple[Hashable, Hashable, int], ...]
    source: Hashable
    sink: Hashable


@dataclass(frozen=True)
class Packing2System:
    """Pairwise packing constraints: choose disjoint graph edges."""

    vertices: tuple[Hashable, ...]
    edges: tuple[tuple[Hashable, Hashable], ...]
