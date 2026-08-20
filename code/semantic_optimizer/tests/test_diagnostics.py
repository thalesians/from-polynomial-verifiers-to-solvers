import itertools
import random
import unittest

from semantic_optimizer import SemanticOptimizer, OptimizationFailure, Factor
from semantic_optimizer.boolean_semantics import (
    affine_description, bijunctive_description, meet_closed, join_closed,
)
from semantic_optimizer.diagnostics import (
    classify_relation, exact_elimination_trace, planted_3sat, dense_mixed_3cnf,
)


class DiagnosticTests(unittest.TestCase):
    def test_fast_classification_matches_reference_small_relations(self):
        rng = random.Random(123)
        for k in range(0, 5):
            scope = tuple(f"x{i}" for i in range(k))
            universe = list(itertools.product((0, 1), repeat=k))
            for _ in range(20):
                allowed = frozenset(t for t in universe if rng.random() < 0.55)
                f = Factor(scope, allowed)
                c = classify_relation(f)
                a, _ = affine_description(f)
                b, _ = bijunctive_description(f)
                self.assertEqual(c.affine, a)
                self.assertEqual(c.bijunctive, b)
                self.assertEqual(c.horn, meet_closed(f))
                self.assertEqual(c.dual_horn, join_closed(f))


    def test_dense_mixed_family_provably_exceeds_fixed_separator_bound(self):
        v, witness = dense_mixed_3cnf(8)
        self.assertTrue(all(tuple(witness[x] for x in f.scope) in f.allowed for f in v.factors))
        with self.assertRaises(OptimizationFailure) as cm:
            SemanticOptimizer(separator_width_bound=6).compile(v)
        self.assertIn("width 7", cm.exception.reasons["separator"])

    def test_reproducible_3sat_failure_has_visible_obstruction(self):
        v, _ = planted_3sat(14, seed=0)
        with self.assertRaises(OptimizationFailure) as cm:
            SemanticOptimizer(separator_width_bound=6).compile(v)
        self.assertIn("separator", cm.exception.reasons)
        d = exact_elimination_trace(v, max_exact_width=16)
        self.assertEqual(d.first_escape_step, 0)
        self.assertGreater(d.max_width, 6)
        self.assertGreater(d.escaped_steps, 0)


if __name__ == "__main__":
    unittest.main()
