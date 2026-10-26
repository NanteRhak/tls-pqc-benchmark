# Graph Report - minimal  (2026-10-16)

## Corpus Check
- 25 files · ~27,838 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: (none) 5, .analysis 1)

## Summary
- 136 nodes · 129 edges · 27 communities (9 shown, 18 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 7 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `83e88df6`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- matplotlib
- argparse
- io
- bench_net (172.28.0.0/16)
- `scripts/extract_metrics.py` — reference
- datetime
- run_benchmark.sh
- graphify
- setup_certs.sh script
- graphify.js
- opencode.json
- matplotlib_pyplot
- numpy
- pandas
- pathlib
- platform
- scipy
- statsmodels_formula_api
- statsmodels_stats_multitest
- Customising the lab harness
- Artifacts and CSV — the data contract
- `scripts/run_benchmark.sh` — reference
- Lab harness scripts — documentation

## God Nodes (most connected - your core abstractions)
1. `Customising the lab harness` - 13 edges
2. ``scripts/extract_metrics.py` — reference` - 11 edges
3. ``scripts/run_benchmark.sh` — reference` - 9 edges
4. `graphify` - 9 edges
5. `Lab harness scripts — documentation` - 6 edges
6. `Artifacts and CSV — the data contract` - 6 edges
7. `1. Per-run artifacts` - 5 edges
8. `2. `benchmark_results.csv`` - 5 edges
9. `1. Ground rules` - 4 edges
10. `4. Change the measurement matrix and the impairment` - 4 edges

## Surprising Connections (you probably didn't know these)
- `3.1 Who is the client?` --references--> `truthy()`  [INFERRED]
  lab/docs/scripts/extract-metrics.md → lab/scripts/extract_metrics.py
- `2. The `tshark` invocation` --references--> `time_of()`  [INFERRED]
  lab/docs/scripts/extract-metrics.md → lab/scripts/extract_metrics.py
- `4. Event detection and metrics` --references--> `time_of()`  [INFERRED]
  lab/docs/scripts/extract-metrics.md → lab/scripts/extract_metrics.py
- `6. Worked walkthrough: `X25519`, 20 ms, 1 % loss, run 1` --references--> `ms()`  [INFERRED]
  lab/docs/scripts/extract-metrics.md → lab/scripts/extract_metrics.py
- `graphify add and watch` --semantically_similar_to--> `graphify update`  [INFERRED] [semantically similar]
  .claude/skills/graphify/references/add-watch.md → .claude/skills/graphify/references/update.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **graphify interaction modes** — _claude_skills_graphify_references_query_query, _claude_skills_graphify_references_add_watch_add_watch, _claude_skills_graphify_references_hooks_hooks [INFERRED 0.75]
- **graphify extraction pipeline** — _claude_skills_graphify_skill, _claude_skills_graphify_references_extraction_spec_extraction_spec, _claude_skills_graphify_references_update_update, _claude_skills_graphify_references_transcribe_transcribe [INFERRED 0.85]

## Communities (27 total, 18 thin omitted)

### Community 3 - "bench_net (172.28.0.0/16)"
Cohesion: 0.67
Nodes (3): bench_net (172.28.0.0/16), tls_client container, tls_server container

### Community 4 - "`scripts/extract_metrics.py` — reference"
Cohesion: 0.09
Nodes (23): csv, 10. Extending this script, 1. Interface, 2.1 Errors are swallowed on purpose, 2. The `tshark` invocation, 3.1 Who is the client?, 3. Row parsing (`:31-39`), 4.1 Three predicate subtleties that are load-bearing (+15 more)

### Community 6 - "run_benchmark.sh"
Cohesion: 0.60
Nodes (5): apply_qdisc(), CELLS, clear_qdisc(), execute_case(), run_benchmark.sh script

### Community 7 - "graphify"
Cohesion: 0.27
Nodes (9): graphify add and watch, graphify exports, extraction subagent prompt, graphify github clone and merge, graphify hooks, graphify query path explain, graphify transcribe, graphify update (+1 more)

### Community 9 - "graphify.js"
Cohesion: 0.40
Nodes (3): IMPORTANT: keep the reminder string free of backticks and $(...) constructs., ref_fs, ref_path

### Community 23 - "Customising the lab harness"
Cohesion: 0.09
Nodes (22): 10. Run outside the default topology, 11. Verification checklist after every change, 12. Traps, 1.1 What needs an image rebuild, 1.2 Invariants that must survive any edit, 1.3 Iterating quickly, 1. Ground rules, 2. Pick a scenario without editing anything (+14 more)

### Community 24 - "Artifacts and CSV — the data contract"
Cohesion: 0.14
Nodes (14): 1.1 Naming scheme, 1.2 `trace_*.pcapng`, 1.3 `key_*.log`, 1.4 `client_*.err`, 1. Per-run artifacts, 2.1 Schema, 2.2 Empty-cell conventions, 2.3 The two row producers (+6 more)

### Community 25 - "`scripts/run_benchmark.sh` — reference"
Cohesion: 0.14
Nodes (14): 1.1 Exit codes, 1. Constants and overridables, 2.1 Loop order and cost, 2. Matrix resolution (`:15-37`), 3. Preflight (`:42-52`), 4. Impairment (`:57-66`), 5.1 Per-run wall-clock cost, 5.2 Output discipline (+6 more)

### Community 26 - "Lab harness scripts — documentation"
Cohesion: 0.29
Nodes (7): 1. The two scripts, 2.1 Where the impairment sits, 2. Data flow, 3. Runtime contract, 4. Knobs at a glance, 5. Conventions used in these documents, Lab harness scripts — documentation

## Knowledge Gaps
- **61 isolated node(s):** `$schema`, `plugin`, `CELLS`, `1. The two scripts`, `2.1 Where the impairment sits` (+56 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 90 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **18 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does ``scripts/extract_metrics.py` — reference` connect ``scripts/extract_metrics.py` — reference` to `scripts/README.md`?**
  _High betweenness centrality (0.186) - this node is a cross-community bridge._
- **Why does `Customising the lab harness` connect `Customising the lab harness` to `scripts/README.md`?**
  _High betweenness centrality (0.174) - this node is a cross-community bridge._
- **Why does ``scripts/run_benchmark.sh` — reference` connect ``scripts/run_benchmark.sh` — reference` to `scripts/README.md`?**
  _High betweenness centrality (0.114) - this node is a cross-community bridge._
- **What connects `$schema`, `plugin`, `CELLS` to the rest of the system?**
  _61 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should ``scripts/extract_metrics.py` — reference` be split into smaller, more focused modules?**
  _Cohesion score 0.09 - nodes in this community are weakly interconnected._
- **Should `Customising the lab harness` be split into smaller, more focused modules?**
  _Cohesion score 0.09090909090909091 - nodes in this community are weakly interconnected._
- **Should `Artifacts and CSV — the data contract` be split into smaller, more focused modules?**
  _Cohesion score 0.14285714285714285 - nodes in this community are weakly interconnected._