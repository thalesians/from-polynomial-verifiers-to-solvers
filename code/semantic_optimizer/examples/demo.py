from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from semantic_optimizer import (
    BooleanVerifier, SemanticOptimizer, TransitionSystem, GrammarSystem,
    ConservationSystem, Packing2System,
)

opt = SemanticOptimizer(separator_width_bound=4)


def show(title, program, *solve_args):
    compiled = opt.compile(program)
    result = compiled.solve(*solve_args)
    print(f"\n=== {title} ===")
    print("discovered:", "; ".join(compiled.report.discovered_properties))
    print("selected:", compiled.report.selected_backend)
    print(compiled.report.certificate.pretty())
    print("result:", result)


# 1) The DSL syntax below deliberately lowers everything to truth-table factors.
# The optimizer never sees the phrase "2-SAT" as a semantic tag.
v = BooleanVerifier("binary clauses")
x, y, z = v.bools("x", "y", "z")
v.clause((x, True), (y, True))
v.clause((x, False), (z, True))
v.clause((y, False), (z, False))
show("binary Boolean relation closure", v)

# 2) Horn forcing rules.
h = BooleanVerifier("forcing")
a, b, c = h.bools("a", "b", "c")
h.horn([], a)          # true -> a
h.horn([a], b)         # a -> b
h.horn([a, b], c)      # a & b -> c
show("meet-closed fixed point", h)

# 3) Affine constraints.
aff = BooleanVerifier("parity")
p, q, r = aff.bools("p", "q", "r")
aff.xor([p, q, r], 1)
aff.xor([p, q], 0)
show("affine basis", aff)

# 4) General local relations that are not in the algebraic library but have a
# small separator. This is exact bounded-width dynamic programming.
bw = BooleanVerifier("bounded separator")
vs = bw.bools("u0", "u1", "u2", "u3")
bw.predicate(vs[:3], lambda a,b,c: not (a and b and c), label="generic ternary")
bw.predicate(vs[1:], lambda a,b,c: (a+b+c) != 1, label="generic ternary")
show("separator DP", bw)

# 5) Additive finite-state search -> dominance/relaxation.
sp = TransitionSystem(
    states=("s", "a", "b", "t"),
    edges=(("s","a",2), ("s","b",5), ("a","b",1), ("a","t",5), ("b","t",1)),
    start="s", target="t",
)
show("continuation dominance", sp)

# 6) Context-free recursion -> memoized (A,i,j) states.
g = GrammarSystem(
    nonterminals=("S","NP","VP","V"), start="S",
    terminal_rules=(("NP","alice"),("NP","bob"),("V","sees")),
    binary_rules=(("S","NP","VP"),("VP","V","NP")),
)
show("continuation quotient", g, "alice sees bob")

# 7) Conservation + capacities -> residual improvements.
flow = ConservationSystem(
    vertices=("s","a","b","t"),
    edges=(("s","a",3),("s","b",2),("a","b",1),("a","t",2),("b","t",3)),
    source="s", sink="t",
)
show("residual flow", flow)

# 8) Pairwise packing with odd cycles -> blossom contraction.
match = Packing2System(
    vertices=(0,1,2,3,4),
    edges=((0,1),(1,2),(2,0),(2,3),(3,4)),
)
show("odd-cycle quotient", match)
