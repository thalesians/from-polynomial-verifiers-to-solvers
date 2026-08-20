import itertools
import random
import unittest

from semantic_optimizer import (
    BooleanVerifier, SemanticOptimizer, TransitionSystem, GrammarSystem,
    ConservationSystem, Packing2System,
)


def brute(v):
    for bits in itertools.product((0,1), repeat=len(v.variables)):
        a = dict(zip(v.variables, bits))
        if all(tuple(a[x] for x in f.scope) in f.allowed for f in v.factors):
            return True, a
    return False, None


class SemanticOptimizerTests(unittest.TestCase):
    def setUp(self):
        self.opt = SemanticOptimizer(separator_width_bound=4)

    def check_boolean(self, v):
        expected, _ = brute(v)
        c = self.opt.compile(v)
        got = c.solve()
        self.assertEqual(got.feasible, expected)
        if got.feasible and got.witness is not None:
            self.assertTrue(all(tuple(got.witness[x] for x in f.scope) in f.allowed for f in v.factors))
        return c

    def test_bijunctive(self):
        v=BooleanVerifier(); x,y,z=v.bools('x','y','z')
        v.clause((x,True),(y,True)); v.clause((x,False),(z,True)); v.clause((y,False),(z,False))
        c=self.check_boolean(v)
        self.assertIn(c.report.selected_backend, {'implication-SCC','GF(2) basis elimination'})

    def test_horn(self):
        v=BooleanVerifier(); a,b,c=v.bools('a','b','c')
        v.horn([],a); v.horn([a],b); v.horn([a,b],c)
        self.check_boolean(v)

    def test_unsat_horn(self):
        v=BooleanVerifier(); a=v.bool('a')
        v.horn([],a); v.horn([a],None)
        self.check_boolean(v)

    def test_dual_horn(self):
        # (a or b or c) is dual-Horn but neither Horn nor bijunctive.
        v=BooleanVerifier(); a,b,c=v.bools('a','b','c')
        v.clause((a,True),(b,True),(c,True))
        cpl=self.check_boolean(v)
        self.assertEqual(cpl.report.selected_backend,'dual-Horn fixed-point')

    def test_affine(self):
        v=BooleanVerifier(); a,b,c=v.bools('a','b','c')
        v.xor([a,b,c],1); v.xor([a,b],0)
        cpl=self.check_boolean(v)
        self.assertEqual(cpl.report.selected_backend,'GF(2) basis elimination')

    def test_affine_unsat(self):
        v=BooleanVerifier(); a,b=v.bools('a','b')
        v.xor([a,b],0); v.xor([a,b],1)
        self.check_boolean(v)

    def test_separator(self):
        v=BooleanVerifier(); u=v.bools('u0','u1','u2','u3')
        v.predicate(u[:3],lambda a,b,c:not(a and b and c))
        v.predicate(u[1:],lambda a,b,c:(a+b+c)!=1)
        self.check_boolean(v)

    def test_random_small_factors_against_brute(self):
        rng=random.Random(7)
        for _ in range(30):
            v=BooleanVerifier(); xs=v.bools('a','b','c','d')
            for scope in ((xs[0],xs[1],xs[2]),(xs[1],xs[2],xs[3])):
                allowed=[]
                for t in itertools.product((0,1),repeat=3):
                    if rng.random()<0.65: allowed.append(t)
                v.relation(scope,allowed)
            self.check_boolean(v)

    def test_library_failure_is_not_hardness_claim(self):
        v=BooleanVerifier(); a,b,c=v.bools('a','b','c')
        # Exactly one true: not Horn, dual-Horn, bijunctive, or affine.
        v.predicate((a,b,c), lambda x,y,z: x+y+z == 1)
        opt=SemanticOptimizer(separator_width_bound=None)
        with self.assertRaises(ValueError): opt.compile(v)

    def test_shortest_path(self):
        p=TransitionSystem(('s','a','t'),(('s','a',2),('a','t',3),('s','t',9)),'s','t')
        r=self.opt.compile(p).solve(); self.assertEqual(r.objective,5)

    def test_cfg(self):
        g=GrammarSystem(('S','NP','VP','V'),'S',(('NP','alice'),('NP','bob'),('V','sees')),(('S','NP','VP'),('VP','V','NP')))
        self.assertTrue(self.opt.compile(g).solve('alice sees bob').feasible)
        self.assertFalse(self.opt.compile(g).solve('alice bob').feasible)

    def test_flow(self):
        f=ConservationSystem(('s','a','b','t'),(('s','a',3),('s','b',2),('a','b',1),('a','t',2),('b','t',3)),'s','t')
        self.assertEqual(self.opt.compile(f).solve().objective,5)

    def test_matching_triangle_tail(self):
        p=Packing2System((0,1,2,3,4),((0,1),(1,2),(2,0),(2,3),(3,4)))
        r=self.opt.compile(p).solve(); self.assertEqual(r.objective,2)

    def test_matching_random_against_brute(self):
        rng=random.Random(11)
        for n in range(2,9):
            for _ in range(10):
                edges=[]
                for i in range(n):
                    for j in range(i+1,n):
                        if rng.random()<0.35: edges.append((i,j))
                p=Packing2System(tuple(range(n)),tuple(edges))
                got=self.opt.compile(p).solve().objective
                best=0
                # brute subsets for small edge counts; recurse on vertices instead
                adj={i:set() for i in range(n)}
                for a,b in edges: adj[a].add(b); adj[b].add(a)
                def rec(rem):
                    if not rem:return 0
                    u=min(rem); ans=rec(rem-{u})
                    for w in adj[u] & rem:
                        ans=max(ans,1+rec(rem-{u,w}))
                    return ans
                best=rec(set(range(n)))
                self.assertEqual(got,best,(n,edges))

if __name__=='__main__': unittest.main()
