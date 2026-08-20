from __future__ import annotations

from dataclasses import dataclass

from .backends import (
    CompiledSolver,
    compile_affine,
    compile_bijunctive,
    compile_conservation,
    compile_grammar,
    compile_horn,
    compile_packing2,
    compile_separator,
    compile_transition,
    SeparatorOverflow,
)
from .boolean_semantics import (
    affine_description,
    bijunctive_description,
    horn_description,
    dual_horn_description,
    meet_closed,
    join_closed,
)
from .certificates import CompileReport
from .dsl import BooleanVerifier, ConservationSystem, GrammarSystem, Packing2System, TransitionSystem


class OptimizationFailure(ValueError):
    """Structured failure of the configured representation library."""

    def __init__(self, message: str, *, reasons: dict[str, str] | None = None):
        self.reasons = reasons or {}
        if self.reasons:
            details = "; ".join(f"{k}: {v}" for k, v in self.reasons.items())
            message = f"{message} ({details})"
        super().__init__(message)


@dataclass
class OptimizedProgram:
    solver: CompiledSolver
    report: CompileReport

    def solve(self, *args, **kwargs):
        return self.solver.solve(*args, **kwargs)


class SemanticOptimizer:
    """Restricted, semantics-directed optimizer.

    It deliberately implements a finite representation library, matching the
    paper's restricted optimizer model.  It is not a universal P extractor.
    For Boolean CSPs, backend selection is based on the denoted relations, not
    on source labels such as '2-SAT', 'Horn', or 'XOR'.
    """

    def __init__(self, *, separator_width_bound: int | None = 6):
        self.separator_width_bound = separator_width_bound

    def compile(self, program) -> OptimizedProgram:
        if isinstance(program, BooleanVerifier):
            return self._compile_boolean(program)
        if isinstance(program, TransitionSystem):
            s = compile_transition(program)
            return self._wrap(s, ("continuation-equivalence", "dominance"), (s.backend,))
        if isinstance(program, GrammarSystem):
            s = compile_grammar(program)
            return self._wrap(s, ("continuation-equivalence", "memoizable interval state"), (s.backend,))
        if isinstance(program, ConservationSystem):
            s = compile_conservation(program)
            return self._wrap(s, ("conservation", "capacity bounds", "residual moves"), (s.backend,))
        if isinstance(program, Packing2System):
            s = compile_packing2(program)
            return self._wrap(s, ("pairwise packing", "odd-cycle contraction"), (s.backend,))
        raise TypeError(f"unsupported program IR: {type(program).__name__}")

    def _wrap(self, s: CompiledSolver, props: tuple[str, ...], candidates: tuple[str, ...]):
        return OptimizedProgram(s, CompileReport(s.backend, props, candidates, s.certificate))

    def _compile_boolean(self, v: BooleanVerifier) -> OptimizedProgram:
        if not v.factors:
            s = compile_horn(v)
            return self._wrap(s, ("vacuously meet-closed",), (s.backend,))

        props = []
        all_affine = True
        all_bij = True
        all_horn = True
        all_dual = True
        for f in v.factors:
            a, _ = affine_description(f); all_affine &= a
            b, _ = bijunctive_description(f); all_bij &= b
            h, _ = horn_description(f); all_horn &= h
            d, _ = dual_horn_description(f); all_dual &= d
        if all_bij: props.append("all local relations bijunctive")
        if all_horn: props.append("all local relations meet-closed/Horn-definable")
        if all_dual: props.append("all local relations join-closed/dual-Horn-definable")
        if all_affine: props.append("all local relations affine over GF(2)")

        candidates: list[CompiledSolver] = []
        if all_bij: candidates.append(compile_bijunctive(v))
        if all_horn: candidates.append(compile_horn(v))
        if all_dual: candidates.append(compile_horn(v, dual=True))
        if all_affine: candidates.append(compile_affine(v))

        reasons: dict[str, str] = {}
        if not all_bij:
            reasons["bijunctive"] = "at least one local relation is not exactly 2-CNF-definable"
        if not all_horn:
            reasons["Horn"] = "the local relations do not share meet/Horn closure"
        if not all_dual:
            reasons["dual-Horn"] = "the local relations do not share join/dual-Horn closure"
        if not all_affine:
            reasons["affine"] = "at least one local relation is not an affine GF(2) relation"

        if self.separator_width_bound is not None:
            try:
                candidates.append(compile_separator(v, self.separator_width_bound))
                props.append(f"admits elimination with separator width <= {self.separator_width_bound}")
            except SeparatorOverflow as exc:
                reasons["separator"] = (
                    f"min-fill elimination needs boundary width {exc.width} at {exc.variable}, "
                    f"exceeding fixed K={exc.bound}"
                )
        if not candidates:
            raise OptimizationFailure(
                "No polynomial exact representation was found in the configured library. "
                "This is optimizer failure, not a hardness proof.",
                reasons=reasons,
            )

        # Prefer algebraic/closure backends over fixed-K separator DP, then use
        # a stable order reflecting compact generic state representations.
        priority = {
            "GF(2) basis elimination": 0,
            "implication-SCC": 1,
            "Horn fixed-point": 2,
            "dual-Horn fixed-point": 3,
        }
        chosen = min(candidates, key=lambda s: priority.get(s.backend, 10))
        return self._wrap(chosen, tuple(props), tuple(s.backend for s in candidates))
