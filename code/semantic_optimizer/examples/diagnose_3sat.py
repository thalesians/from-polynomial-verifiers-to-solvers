"""Reproduce an exact, representation-relative failure diagnosis on 3-SAT.

Run from the project root:
    python examples/diagnose_3sat.py
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from semantic_optimizer import SemanticOptimizer, OptimizationFailure
from semantic_optimizer.diagnostics import (
    affine_3system,
    dense_mixed_3cnf,
    exact_elimination_trace,
    horn_3cnf,
    planted_2sat,
    planted_3sat,
)


def compile_status(name, verifier, K=6):
    try:
        c = SemanticOptimizer(separator_width_bound=K).compile(verifier)
        return f"{name:22} -> {c.report.selected_backend}"
    except OptimizationFailure as e:
        return f"{name:22} -> FAIL: {e}"


def main():
    K = 6
    p2, _ = planted_2sat(14, seed=0)
    horn = horn_3cnf(14, seed=0)
    affine = affine_3system(14, seed=0)
    sat3, planted = planted_3sat(14, seed=0)
    dense, dense_witness = dense_mixed_3cnf(8)

    print("CONTROL BACKENDS")
    print(compile_status("planted 2-SAT", p2, K))
    print(compile_status("Horn 3-CNF", horn, K))
    print(compile_status("affine 3-system", affine, K))
    print(compile_status("unrestricted 3-SAT", sat3, K))
    print(compile_status("dense mixed 3-CNF", dense, K))
    print("  dense-family known witness: all variables = 0")

    print("\nEXACT 3-SAT ELIMINATION TRACE")
    d = exact_elimination_trace(sat3, max_exact_width=16)
    print("step var   width rows       classes                 ANF(monomials,degree)")
    for s in d.steps:
        names = ",".join(s.classes.names) or "NONE"
        print(
            f"{s.step:>4} {s.variable:<5} {s.width:>5} "
            f"{s.allowed_rows:>5}/{s.dense_rows:<5} {names:<23} "
            f"({s.anf_monomials},{s.anf_degree})"
        )
    print()
    print(f"max separator width: {d.max_width}")
    print(f"first algebra-library escape: {d.first_escape_step}")
    print(f"escaped cuts: {d.escaped_steps}/{len(d.steps)}")
    print(f"configured polynomial separator bound K: {K}")
    print(
        "Interpretation: the instance first loses every affine/bijunctive/Horn/dual-Horn "
        "exact message representation, and exact elimination later needs a boundary wider "
        "than the fixed K. The optimizer therefore has no certified polynomial backend."
    )

    print("\nSCALING SNAPSHOT (same generator/seed, m=4n)")
    print(" n  compile(K=6)  max-width  first-escape  escaped-cuts")
    for n in (8, 10, 12, 14, 16):
        v, _ = planted_3sat(n, seed=0)
        try:
            SemanticOptimizer(separator_width_bound=K).compile(v)
            status = "OK"
        except OptimizationFailure:
            status = "FAIL"
        t = exact_elimination_trace(v, max_exact_width=16)
        first = "-" if t.first_escape_step is None else str(t.first_escape_step)
        print(f"{n:>2}  {status:^12}  {t.max_width:>9}  {first:>12}  {t.escaped_steps:>12}")


if __name__ == "__main__":
    main()
