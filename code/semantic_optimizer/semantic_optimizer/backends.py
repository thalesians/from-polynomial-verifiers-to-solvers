from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import product
from math import inf
from typing import Any, Hashable

from .certificates import ComplexityCertificate
from .dsl import BooleanVerifier, ConservationSystem, GrammarSystem, Packing2System, TransitionSystem, Factor
from .gf2 import solve_augmented
from .boolean_semantics import affine_description, bijunctive_description, horn_description, dual_horn_description




class SeparatorOverflow(OverflowError):
    def __init__(self, variable: str, boundary: tuple[str, ...], bound: int):
        self.variable = variable
        self.boundary = boundary
        self.width = len(boundary)
        self.bound = bound
        super().__init__(
            f"separator width {self.width} at {variable} exceeds fixed bound {bound}; "
            f"boundary={boundary}"
        )


@dataclass
class SolveResult:
    feasible: bool
    witness: Any = None
    objective: Any = None


@dataclass
class CompiledSolver:
    backend: str
    solve_fn: Any
    certificate: ComplexityCertificate
    ir: Any = None

    def solve(self, *args, **kwargs) -> SolveResult:
        return self.solve_fn(*args, **kwargs)


# -------------------- Boolean backends --------------------

def _lit_index(lit: int) -> int:
    v = abs(lit) - 1
    return 2 * v + (0 if lit > 0 else 1)


def _neg_idx(i: int) -> int:
    return i ^ 1


def compile_bijunctive(v: BooleanVerifier) -> CompiledSolver:
    idx = {x: i for i, x in enumerate(v.variables)}
    clauses: list[tuple[int, int]] = []
    for f in v.factors:
        ok, local = bijunctive_description(f)
        if not ok:
            raise ValueError("non-bijunctive factor")
        for c in local:
            glits: list[int] = []
            for li, positive in c:
                gi = idx[f.scope[li]]
                glits.append((gi + 1) if positive else -(gi + 1))
            if len(glits) == 1:
                glits.append(glits[0])
            clauses.append((glits[0], glits[1]))

    def solve() -> SolveResult:
        n = len(v.variables)
        g = [[] for _ in range(2 * n)]
        rg = [[] for _ in range(2 * n)]
        for a, b in clauses:
            ia, ib = _lit_index(a), _lit_index(b)
            na, nb = _neg_idx(ia), _neg_idx(ib)
            g[na].append(ib); rg[ib].append(na)
            g[nb].append(ia); rg[ia].append(nb)

        seen = [False] * (2 * n)
        order: list[int] = []
        for s in range(2 * n):
            if seen[s]:
                continue
            stack = [(s, 0)]
            seen[s] = True
            while stack:
                u, j = stack[-1]
                if j < len(g[u]):
                    w = g[u][j]
                    stack[-1] = (u, j + 1)
                    if not seen[w]:
                        seen[w] = True
                        stack.append((w, 0))
                else:
                    order.append(u)
                    stack.pop()
        comp = [-1] * (2 * n)
        cid = 0
        for s in reversed(order):
            if comp[s] != -1:
                continue
            q = [s]; comp[s] = cid
            while q:
                u = q.pop()
                for w in rg[u]:
                    if comp[w] == -1:
                        comp[w] = cid; q.append(w)
            cid += 1
        for i in range(n):
            if comp[2*i] == comp[2*i+1]:
                return SolveResult(False)
        # For this Kosaraju numbering, earlier discovered SCC in reverse
        # finishing order is a source in the condensation graph. Assign the
        # literal with the larger component number true.
        assignment = {v.variables[i]: int(comp[2*i] > comp[2*i+1]) for i in range(n)}
        # Defensive exactness check. If orientation differs, complement choice.
        if not _check_assignment(v, assignment):
            assignment = {v.variables[i]: int(comp[2*i] < comp[2*i+1]) for i in range(n)}
        return SolveResult(True, assignment)

    cert = ComplexityCertificate(
        backend="implication-SCC",
        measure="N = dense relational input size; n variables; C synthesized unit/binary clauses",
        bound="classification/synthesis polynomial in N; solve O(n + C)",
        argument="Each local truth table is compiled to all valid unit/binary implicates and exactness is checked. C=O(sum k_j^2), and SCC is linear in the implication graph.",
        exactness="The synthesized 2-CNF is exhaustively checked against every local truth table before compilation; SCC decides that conjunction exactly.",
    )
    return CompiledSolver("implication-SCC", solve, cert, ir=clauses)


def compile_horn(v: BooleanVerifier, *, dual: bool = False) -> CompiledSolver:
    idx = {x: i for i, x in enumerate(v.variables)}
    rules: list[tuple[frozenset[int], int | None]] = []
    for f in v.factors:
        if dual:
            ok, local = dual_horn_description(f)
        else:
            ok, local = horn_description(f)
        if not ok:
            raise ValueError("factor not in requested Horn class")
        for body, head in local:
            gb = frozenset(idx[f.scope[i]] for i in body)
            gh = None if head is None else idx[f.scope[head]]
            rules.append((gb, gh))

    def horn_solve() -> SolveResult:
        n = len(v.variables)
        value = [0] * n
        # Repeated scanning is intentionally simple and has the transparent
        # polynomial bound O(n * total rule-body size).
        changed = True
        while changed:
            changed = False
            for body, head in rules:
                if all(value[i] for i in body):
                    if head is None:
                        return SolveResult(False)
                    if value[head] == 0:
                        value[head] = 1
                        changed = True
        a = {v.variables[i]: value[i] for i in range(n)}
        return SolveResult(True, a)

    def solve() -> SolveResult:
        r = horn_solve()
        if not dual or not r.feasible:
            return r
        # Rules were synthesized in y = ¬x coordinates.
        return SolveResult(True, {name: 1 - bit for name, bit in r.witness.items()})

    name = "dual-Horn fixed-point" if dual else "Horn fixed-point"
    cert = ComplexityCertificate(
        backend=name,
        measure="N = dense relational input size; n variables; R synthesized Horn rules",
        bound="synthesis O(sum 3^k_j |R_j| poly(k_j)); solve O(n * body_occurrences)",
        argument="For a dense k-ary table S=2^k, 3^k=S^(log2 3), so semantic rule synthesis is polynomial in S. During solving each variable flips at most once; the implementation uses at most n+1 scans.",
        exactness="For every local relation, the generated Horn basis is exhaustively re-evaluated on all 2^k tuples and accepted only if it reconstructs the relation exactly.",
    )
    return CompiledSolver(name, solve, cert, ir=rules)


def compile_affine(v: BooleanVerifier) -> CompiledSolver:
    idx = {x: i for i, x in enumerate(v.variables)}
    rows: list[int] = []
    n = len(v.variables)
    for f in v.factors:
        ok, eqs = affine_description(f)
        if not ok:
            raise ValueError("non-affine factor")
        for mask, rhs in eqs:
            row = 0
            for local_i, name in enumerate(f.scope):
                if mask & (1 << local_i):
                    row ^= 1 << idx[name]
            row |= (rhs & 1) << n
            rows.append(row)

    def solve() -> SolveResult:
        ok, x = solve_augmented(rows, n)
        if not ok:
            return SolveResult(False)
        return SolveResult(True, {v.variables[i]: x[i] for i in range(n)})

    cert = ComplexityCertificate(
        backend="GF(2) basis elimination",
        measure="N = dense relational input size; n variables; E synthesized linear equations",
        bound="classification/synthesis O(sum(S_j k_j^2 + k_j^3)); elimination O(E n^2 + n^3) bit operations",
        argument="Each affine relation is replaced by a basis for its orthogonal constraints. Basis dimension is at most arity, and Gaussian elimination has cubic polynomial complexity.",
        exactness="The affine equations are reconstructed from one satisfying tuple and the span of differences, then exhaustively checked against the original local truth table.",
    )
    return CompiledSolver("GF(2) basis elimination", solve, cert, ir=rows)


def _check_assignment(v: BooleanVerifier, a: dict[str, int]) -> bool:
    return all(tuple(a[x] for x in f.scope) in f.allowed for f in v.factors)


def compile_separator(v: BooleanVerifier, width_bound: int) -> CompiledSolver:
    """Exact variable elimination, admitted only if each generated scope <= K+1.

    The optimizer first performs a dry run; exceeding K rejects this backend.
    This makes the polynomial certificate conditional on a fixed K, exactly as
    bounded-treewidth/separator dynamic programming should be.
    """
    vars_left = list(v.variables)
    factors = list(v.factors)
    trace: list[tuple[str, tuple[str, ...]]] = []

    def eliminate_once(factors: list[Factor], var: str, dry: bool = False) -> list[Factor]:
        bucket = [f for f in factors if var in f.scope]
        rest = [f for f in factors if var not in f.scope]
        if not bucket:
            trace.append((var, tuple()))
            return rest
        union: list[str] = []
        for f in bucket:
            for x in f.scope:
                if x not in union:
                    union.append(x)
        boundary = [x for x in union if x != var]
        if len(boundary) > width_bound:
            raise SeparatorOverflow(var, tuple(boundary), width_bound)
        trace.append((var, tuple(boundary)))
        pos = {x: i for i, x in enumerate(union)}
        allowed = set()
        for bt in product((0, 1), repeat=len(boundary)):
            env = dict(zip(boundary, bt))
            exists = False
            for vv in (0, 1):
                env[var] = vv
                ok = True
                for f in bucket:
                    if tuple(env[x] for x in f.scope) not in f.allowed:
                        ok = False; break
                if ok:
                    exists = True; break
            if exists:
                allowed.add(tuple(bt))
        rest.append(Factor(tuple(boundary), frozenset(allowed), label="separator_message"))
        return rest

    # Min-fill-like greedy choice based on current bucket boundary size.
    order: list[str] = []
    working = factors[:]
    remaining = set(vars_left)
    while remaining:
        def score(x: str):
            scope = set()
            for f in working:
                if x in f.scope:
                    scope.update(f.scope)
            scope.discard(x)
            return (len(scope), x)
        x = min(remaining, key=score)
        working = eliminate_once(working, x, dry=True)
        order.append(x); remaining.remove(x)
    # `working` is now a set of zero-arity factors; satisfiable iff all allow ().
    final_feasible = all(() in f.allowed for f in working)

    def solve() -> SolveResult:
        return SolveResult(final_feasible, None)

    cert = ComplexityCertificate(
        backend=f"separator-DP(K={width_bound})",
        measure="N = dense relational input size; fixed separator bound K",
        bound="O(poly(N) * 2^(K+1)); for fixed K this is polynomial in N",
        argument="Every elimination message has at most K boundary variables, hence at most 2^K rows. Join/project operations enumerate only a constant-factor 2^(K+1) Boolean assignments per message when K is fixed.",
        exactness="Each message is formed by exact conjunction of the eliminated bucket followed by existential projection of the eliminated variable.",
    )
    return CompiledSolver(f"separator-DP(K={width_bound})", solve, cert, ir={"order": order, "trace": trace})


# -------------------- Continuation/dominance backend --------------------
def compile_transition(s: TransitionSystem) -> CompiledSolver:
    states = list(s.states)
    pos = {u: i for i, u in enumerate(states)}
    nonnegative = all(w >= 0 for _, _, w in s.edges)

    if nonnegative:
        def solve() -> SolveResult:
            adj = defaultdict(list)
            for u, v, w in s.edges:
                adj[u].append((v, w))
            d = {u: inf for u in states}; prev = {}
            d[s.start] = 0.0
            pq = [(0.0, s.start)]
            while pq:
                du, u = heappop(pq)
                if du != d[u]: continue
                if u == s.target: break
                for v2, w in adj[u]:
                    nd = du + w
                    if nd < d[v2]:
                        d[v2] = nd; prev[v2] = u; heappush(pq, (nd, v2))
            if d[s.target] == inf: return SolveResult(False)
            path = [s.target]
            while path[-1] != s.start: path.append(prev[path[-1]])
            path.reverse()
            return SolveResult(True, path, d[s.target])
        bound = "O((|V|+|E|) log |V|) with a binary heap"
        backend = "dominance relaxation / label-setting"
    else:
        def solve() -> SolveResult:
            d = {u: inf for u in states}; prev = {}
            d[s.start] = 0.0
            for _ in range(max(0, len(states)-1)):
                changed = False
                for u, v2, w in s.edges:
                    if d[u] != inf and d[u] + w < d[v2]:
                        d[v2] = d[u] + w; prev[v2] = u; changed = True
                if not changed: break
            for u, v2, w in s.edges:
                if d[u] != inf and d[u] + w < d[v2]:
                    raise ValueError("negative cycle reachable from start: shortest path undefined")
            if d[s.target] == inf: return SolveResult(False)
            path = [s.target]
            while path[-1] != s.start: path.append(prev[path[-1]])
            path.reverse()
            return SolveResult(True, path, d[s.target])
        bound = "O(|V||E|)"
        backend = "dominance relaxation / Bellman-Ford"
    cert = ComplexityCertificate(
        backend, "explicit finite transition graph", bound,
        "All histories ending at the same state are continuation-equivalent; dominance retains one best cost per state.",
        "Relaxation preserves the minimum cost of every represented endpoint; standard optimal-substructure invariant.")
    return CompiledSolver(backend, solve, cert)


# -------------------- CFG continuation-state backend --------------------
def compile_grammar(g: GrammarSystem) -> CompiledSolver:
    term = defaultdict(set)
    for A, tok in g.terminal_rules: term[tok].add(A)
    by_pair = defaultdict(set)
    for A, B, C in g.binary_rules: by_pair[(B, C)].add(A)

    def solve(tokens: list[str] | tuple[str, ...] | str) -> SolveResult:
        if isinstance(tokens, str):
            tokens = tokens.split()
        n = len(tokens)
        if n == 0:
            return SolveResult(False)  # epsilon rules intentionally outside this small DSL
        table = [[set() for _ in range(n+1)] for __ in range(n)]
        for i, tok in enumerate(tokens): table[i][i+1].update(term.get(tok, ()))
        for length in range(2, n+1):
            for i in range(n-length+1):
                j = i + length
                cell = table[i][j]
                for k in range(i+1, j):
                    for B in table[i][k]:
                        for C in table[k][j]:
                            cell.update(by_pair.get((B, C), ()))
        ok = g.start in table[0][n]
        return SolveResult(ok, table if ok else None)

    cert = ComplexityCertificate(
        "continuation quotient / CYK", "grammar size |G| and token length n",
        "O(n^3 |G|) in the straightforward implementation",
        "Recursive derivations with the same (A,i,j) continuation state are memoized once; there are O(|N| n^2) such states and O(n) split points.",
        "The table contains exactly the nonterminals deriving each token interval by induction on interval length.")
    return CompiledSolver("continuation quotient / CYK", solve, cert)


# -------------------- Residual-improvement backend --------------------
def compile_conservation(net: ConservationSystem) -> CompiledSolver:
    def solve() -> SolveResult:
        V = list(net.vertices)
        cap = defaultdict(int)
        adj = defaultdict(set)
        for u, v, c in net.edges:
            if c < 0: raise ValueError("negative capacity")
            cap[(u, v)] += c; adj[u].add(v); adj[v].add(u)
        flow = 0
        residual = defaultdict(int, cap)
        for u, v, _ in net.edges:
            residual[(v, u)] += 0
        while True:
            parent = {net.source: None}
            q = deque([net.source])
            while q and net.sink not in parent:
                u = q.popleft()
                for v in adj[u]:
                    if v not in parent and residual[(u, v)] > 0:
                        parent[v] = u; q.append(v)
            if net.sink not in parent: break
            aug = inf; x = net.sink
            while x != net.source:
                u = parent[x]; aug = min(aug, residual[(u, x)]); x = u
            x = net.sink
            while x != net.source:
                u = parent[x]
                residual[(u, x)] -= int(aug); residual[(x, u)] += int(aug)
                adj[u].add(x); adj[x].add(u); x = u
            flow += int(aug)
        return SolveResult(True, residual, flow)

    cert = ComplexityCertificate(
        "residual improvement / Edmonds-Karp", "|V| vertices, |E| directed capacity edges",
        "O(|V| |E|^2)",
        "Each augmentation uses BFS in the residual graph; the number of shortest augmenting-path augmentations is O(|V||E|).",
        "Residual updates preserve feasibility and increase flow; absence of an s-t residual path certifies optimality by the induced cut.")
    return CompiledSolver("residual improvement / Edmonds-Karp", solve, cert)


# -------------------- Quotient/contraction backend: Edmonds blossom --------------------
def compile_packing2(p: Packing2System) -> CompiledSolver:
    verts = list(p.vertices); n = len(verts); ix = {v:i for i,v in enumerate(verts)}
    graph = [[] for _ in range(n)]
    for a,b in p.edges:
        u,v = ix[a], ix[b]
        if u == v: continue
        graph[u].append(v); graph[v].append(u)

    def solve() -> SolveResult:
        match = [-1]*n
        parent = [-1]*n
        base = list(range(n))
        used = [False]*n
        blossom = [False]*n

        def lca(a:int,b:int)->int:
            seen=[False]*n
            while True:
                a=base[a]; seen[a]=True
                if match[a] == -1: break
                a=parent[match[a]]
            while True:
                b=base[b]
                if seen[b]: return b
                if match[b] == -1: break
                b=parent[match[b]]
            return -1

        def mark_path(v:int,b:int,child:int)->None:
            while base[v] != b:
                blossom[base[v]] = blossom[base[match[v]]] = True
                parent[v] = child
                child = match[v]
                v = parent[match[v]]

        def find_path(root:int)->bool:
            nonlocal parent, base, used, blossom
            used=[False]*n; parent=[-1]*n; base=list(range(n))
            q=deque([root]); used[root]=True
            while q:
                v=q.popleft()
                for u in graph[v]:
                    if base[v] == base[u] or match[v] == u: continue
                    if u == root or (match[u] != -1 and parent[match[u]] != -1):
                        cur=lca(v,u); blossom=[False]*n
                        mark_path(v,cur,u); mark_path(u,cur,v)
                        for i in range(n):
                            if blossom[base[i]]:
                                base[i]=cur
                                if not used[i]: used[i]=True; q.append(i)
                    elif parent[u] == -1:
                        parent[u]=v
                        if match[u] == -1:
                            # augment
                            cur=u
                            while cur != -1:
                                pv=parent[cur]
                                nv=-1 if pv == -1 else match[pv]
                                match[cur]=pv
                                if pv != -1: match[pv]=cur
                                cur=nv
                            return True
                        u2=match[u]
                        used[u2]=True; q.append(u2)
            return False

        for i in range(n):
            if match[i] == -1:
                find_path(i)
        edges=[]
        for i,j in enumerate(match):
            if j != -1 and i < j: edges.append((verts[i],verts[j]))
        return SolveResult(True, edges, len(edges))

    cert = ComplexityCertificate(
        "odd-cycle quotient / blossom contraction", "|V| vertices, |E| pairwise packing edges",
        "O(|V|^3) for this adjacency-list Edmonds implementation (coarse bound)",
        "Each augmenting-search phase is polynomial; odd alternating cycles are contracted through base representatives, and at most O(|V|) augmentations occur.",
        "Edmonds' alternating-path/blossom invariant preserves existence of augmenting paths under contraction and lifting; termination gives a maximum-cardinality matching.")
    return CompiledSolver("odd-cycle quotient / blossom contraction", solve, cert)
