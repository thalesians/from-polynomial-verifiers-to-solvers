from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'; FIG=ROOT/'figures'; FIG.mkdir(exist_ok=True)

# 1 representation envelope
s=pd.read_csv(DATA/'eig_scaled_summary.csv')
plt.figure(figsize=(7.2,4.5))
for fam,g in s.groupby('family'):
    g=g.sort_values('n')
    plt.plot(g['n'],g['mean_max_log2_best_cost'],marker='o',label=fam)
plt.xlabel('Witness variables $n$')
plt.ylabel(r'Worst-cut $\log_2$ representation-cost proxy')
plt.title('Cheapest exact representation in the current algebra library')
plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig(FIG/'representation_envelope.png',dpi=220); plt.close()

# 2 algebra escape
s=pd.read_csv(DATA/'eig_scaled_algebra_escape.csv')
plt.figure(figsize=(7.2,4.5))
for fam,g in s.groupby('family'):
    g=g.sort_values('n')
    plt.plot(g['n'],g['mean_fraction_unclassified'],marker='o',label=fam)
plt.xlabel('Witness variables $n$')
plt.ylabel('Fraction of cuts outside current tractable algebras')
plt.title('Exact boundary relations escaping the representation library')
plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig(FIG/'algebra_escape.png',dpi=220); plt.close()

# 3 hard benchmark envelope
s=pd.read_csv(DATA/'eig_hard_benchmarks_summary.csv')
order=['threshold random SAT','threshold random UNSAT','Tseitin UNSAT 3-CNF','Pigeonhole UNSAT 3-CNF']
plt.figure(figsize=(7.2,4.5))
for fam in order:
    g=s[s.family==fam].sort_values('n')
    if len(g): plt.plot(g['n'],g['mean_max_log2_rep_cost'],marker='o',label=fam)
plt.xlabel('Variables $n$')
plt.ylabel(r'Worst-cut $\log_2$ current representation cost')
plt.title('Harder 3-CNF benchmarks')
plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig(FIG/'hard_benchmark_envelope.png',dpi=220); plt.close()

# 4 resolution width
plt.figure(figsize=(7.2,4.5))
for fam in order:
    g=s[s.family==fam].sort_values('n')
    if len(g): plt.plot(g['n'],g['mean_DP_width'],marker='o',label=fam)
plt.xlabel('Variables $n$')
plt.ylabel('Maximum Davis--Putnam clause width')
plt.title('Resolution/elimination width on harder benchmarks')
plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig(FIG/'resolution_width.png',dpi=220); plt.close()

# 5 refined branch information budget
s=pd.read_csv(DATA/'eig_refined_branch_budget_summary.csv')
plt.figure(figsize=(7.2,4.5))
for fam,g in s.groupby('family'):
    g=g.sort_values('n')
    plt.plot(g['n'],g['mean_exact_proxy_gain'],marker='o',label=fam)
plt.axhline(0,linewidth=1)
plt.xlabel('Variables $n$')
plt.ylabel(r'Baseline width $-\log_2\sum_\beta 2^{w_\beta}$')
plt.title('Refined branch/separator information tradeoff')
plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig(FIG/'branch_information_budget.png',dpi=220); plt.close()

# 6 ANF degree/density for scaled controls
s=pd.read_csv(DATA/'eig_anf_summary.csv')
plt.figure(figsize=(7.2,4.5))
for fam,g in s.groupby('family'):
    g=g.sort_values('n')
    plt.plot(g['n'],g['mean_log2_max_ANF_monomials'],marker='o',label=fam)
plt.xlabel('Witness variables $n$')
plt.ylabel(r'$\log_2$ maximum ANF monomial count')
plt.title('ANF complexity of exact boundary messages')
plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig(FIG/'anf_complexity.png',dpi=220); plt.close()

print('created',len(list(FIG.glob('*.png'))),'figures')
