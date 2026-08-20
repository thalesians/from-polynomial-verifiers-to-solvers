# Verifier-to-Solver Compilation paper

Contents:

- `paper.tex` — manuscript source.
- `paper.bib` — BibTeX database.
- `figures/` — publication figures used by the manuscript.
- `data/` — exact CSV outputs from the experiments reported in the manuscript.
- `make_figures.py` — regenerates all manuscript figures from the CSV data.

## Compile

A standard TeX installation with `pdflatex`, `bibtex`, `natbib`, `amsmath`, `booktabs`, `graphicx`, and `microtype` is sufficient:

```bash
pdflatex paper
bibtex paper
pdflatex paper
pdflatex paper
```

The source passed a `pdflatex -draftmode` syntax check in the generation environment. The generation environment did not contain the `bibtex` executable, so bibliography compilation was not run there; all citation keys in `paper.tex` were checked against `paper.bib`.

## Empirical data

The CSV files include:

- scaled representation-envelope experiments for 2-SAT, Horn 3-CNF, affine/XOR 3-CNF, and unrestricted planted 3-SAT;
- exact cut-level boundary relations and algebra-class diagnostics;
- backdoor/separator and ANF diagnostics;
- Davis–Putnam elimination-width diagnostics;
- hard benchmark results for threshold-density random SAT/UNSAT 3-CNF, Tseitin contradictions, and pigeonhole contradictions;
- the refined branch/separator information-budget experiment.

All finite-instance truth-table and elimination calculations reported in the paper are exact for the stated small sizes. Min-fill elimination order and greedy branch-variable choice are heuristics, as stated in the manuscript.
