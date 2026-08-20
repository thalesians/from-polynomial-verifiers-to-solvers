# Semantic Optimizer prototype

This is a runnable Python prototype of the **restricted representation-library optimizer** described in *From Polynomial Verifiers to Solvers: Semantic Compilation, Existential Information, and Limits of Universal Optimization*.

It implements the paper's proposed typed representation DSL and a compiler that replaces exhaustive witness search by exact polynomial calculi when the denoted semantics fall into a recognized class. It does **not** claim a universal verifier-to-polynomial-solver compiler; the paper explicitly rules out such a universal extractor in its shortest-verifier model and notes that unrestricted 3-SAT at the unrestricted algorithmic endpoint is exactly the P-vs-NP frontier.

## What is implemented

The embedded DSL has five typed semantic IRs:

1. `BooleanVerifier`: existential Boolean witnesses with local, explicitly represented truth-table relations. Convenience forms (`clause`, `horn`, `xor`) are immediately lowered to truth tables, so backend discovery is semantic rather than based on problem names.
2. `TransitionSystem`: finite-state additive histories, compiled by continuation-equivalence plus dominance to Dijkstra or Bellman-Ford relaxation.
3. `GrammarSystem`: recursive interval derivations, compiled to memoized `(A,i,j)` continuation states (CYK).
4. `ConservationSystem`: conservation equations with capacities, compiled to residual improvements (Edmonds-Karp).
5. `Packing2System`: pairwise packing constraints, compiled to general-graph maximum matching with odd-cycle blossom contraction.

For `BooleanVerifier`, the compiler recognizes and exactly synthesizes:

- bijunctive relations -> unit/binary implicates -> implication graph -> SCC;
- meet-closed / Horn-definable relations -> Horn implicates -> least fixed point;
- join-closed / dual-Horn relations -> complemented Horn fixed point;
- affine relations -> a GF(2) basis -> Gaussian elimination;
- otherwise, exact separator variable elimination when a fixed configured width bound `K` is respected.

Every selected backend carries a `ComplexityCertificate` recording its input-size measure, asymptotic running-time bound, exactness argument, and why the bound is polynomial.

## Quick start

```bash
cd semantic_optimizer
python -m unittest discover -s tests -v
python examples/demo.py
```

A minimal example:

```python
from semantic_optimizer import BooleanVerifier, SemanticOptimizer

v = BooleanVerifier("example")
x, y, z = v.bools("x", "y", "z")
v.clause((x, True), (y, True))
v.clause((x, False), (z, True))

compiled = SemanticOptimizer().compile(v)
print(compiled.report.selected_backend)
print(compiled.report.certificate.pretty())
print(compiled.solve())
```

## Why the semantic discovery pass is polynomial

For the Boolean relational DSL, a k-ary local relation is charged its **complete truth-table size** `S = 2^k`, matching the exact-factor viewpoint in the paper. This matters: enumerating all Boolean subsets of a factor's coordinates is exponential in `k`, but polynomial in `S`.

The implemented recognizers therefore have polynomial bounds in the explicit relational input size:

- affine recognition builds a GF(2) span of satisfying-tuple differences and an orthogonal basis: `O(S k^2 + k^3)`;
- bijunctive synthesis enumerates `O(k^2)` candidate unit/binary clauses and checks them on the table: polynomial in `S,k`;
- Horn synthesis enumerates bodies and optional heads in `O(3^k S poly(k))`; because `S=2^k`, `3^k = S^(log_2 3)`, hence this is polynomial in dense table size;
- dual-Horn uses Boolean complementation followed by the same Horn procedure.

The compiler re-evaluates the synthesized representation on all `2^k` tuples. A backend is accepted only when that representation reconstructs the local relation exactly.

## Polynomial solver bounds

Let `n` be the number of Boolean variables, `C` the synthesized 2-CNF clause count, `R` the Horn rule representation size, `E` the number of affine equations, and `K` a fixed separator bound.

- implication/SCC: `O(n + C)` after polynomial synthesis;
- Horn/dual-Horn fixed point: at most `n` variable flips; the simple implementation uses `O(n * R)` work (a queue implementation can be linear in rule occurrences);
- affine: `O(E n^2 + n^3)` bit operations for Gaussian elimination;
- fixed-width separator DP: `O(poly(N) 2^(K+1))`, polynomial for fixed `K`;
- nonnegative shortest path: `O((V+E) log V)`; otherwise Bellman-Ford `O(VE)`;
- CYK: `O(n^3 |G|)`;
- Edmonds-Karp flow: `O(V E^2)`;
- Edmonds blossom matching: coarse `O(V^3)` for the included implementation.

These are *family-level* bounds arising from the representation calculus, not timings fitted to sample instances.

## Relation to the manuscript

The implementation directly realizes the manuscript's central front end

`∃ w ∈ {0,1}^n  ∧_j R_j(w_{S_j})`

and the Table 1 mechanisms: implication relations, least-model fixed points, linear bases, continuation-state memoization, dominance relaxation, residual improvement, odd-cycle quotient/contraction, and small-separator tables.

The fallback behavior is equally important: when no configured exact polynomial representation applies, `SemanticOptimizer.compile` raises an optimizer-failure exception. It does **not** infer that the instance is intrinsically hard. This follows the manuscript's explicit warning that growth or failure in one representation library is not a lower bound against arbitrary algorithms.

## Files

- `semantic_optimizer/dsl.py` — typed DSL / semantic IR.
- `semantic_optimizer/boolean_semantics.py` — polymorphism/representation discovery and exact synthesis.
- `semantic_optimizer/backends.py` — generated polynomial solver mechanisms.
- `semantic_optimizer/optimizer.py` — representation search and backend selection.
- `semantic_optimizer/certificates.py` — machine-readable complexity certificates.
- `tests/test_semantic_optimizer.py` — exact cross-checks, including random Boolean CSPs against brute force and random matchings against brute force.
- `examples/demo.py` — end-to-end examples of all implemented mechanisms.

## Showing where the optimizer fails on unrestricted 3-SAT

Run:

```bash
python examples/diagnose_3sat.py
```

The diagnostic makes two distinct points.

**1. A rigorous failure family for this optimizer.** `dense_mixed_3cnf(n)` adds, for every variable triple, both a Horn-only 3-clause and a dual-Horn-only 3-clause, all satisfied by the all-zero assignment. Thus the family is deliberately *not* a hardness construction. Nevertheless:

- genuine 3-clauses are not bijunctive or affine;
- the mixed signs mean the whole factor set has neither a uniform Horn nor a uniform dual-Horn backend;
- every pair of variables co-occurs, so the primal graph is complete and every first elimination boundary has width `n-1`.

Consequently, for a fixed separator certificate `K`, the current optimizer provably rejects every member with `n > K+1`. This is an exact theorem about the configured representation library, not a theorem about the intrinsic complexity of the represented 3-CNF.

**2. An exact semantic trace on planted unrestricted 3-SAT.** The script performs exact existential variable elimination and classifies every generated boundary relation as affine, bijunctive, Horn, dual-Horn, or none. For the reproducible `n=14, m=56, seed=0` instance, the very first exact message has width 8, contains 133 of its 256 possible rows, and lies in **none** of the four tractable algebras. The maximum exact separator width is 10, so a compiler configured with `K=6` has neither an algebraic backend nor a fixed-width DP backend.

A small scaling snapshot using the same planted generator and seed is also printed. It is evidence about this representation calculus, not an asymptotic lower bound for arbitrary 3-SAT algorithms.

The failure exception is structured: `OptimizationFailure.reasons` records why bijunctive, Horn, dual-Horn, affine, and separator backends were rejected. `semantic_optimizer.diagnostics.exact_elimination_trace` exposes the exact boundary width, row count, algebraic classification, and ANF monomial count/degree at each elimination step.
