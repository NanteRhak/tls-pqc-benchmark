# Graph Report - minimal  (2026-10-14)

## Corpus Check
- 20 files · ~14,496 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: (none) 5, .analysis 1)

## Summary
- 58 nodes · 43 edges · 23 communities (5 shown, 18 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 3 edges (avg confidence: 0.82)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `96d5af9c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- matplotlib
- argparse
- io
- bench_net (172.28.0.0/16)
- extract_metrics.py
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

## God Nodes (most connected - your core abstractions)
1. `graphify` - 9 edges
2. `execute_case()` - 4 edges
3. `run_benchmark.sh script` - 3 edges
4. `clear_qdisc()` - 3 edges
5. `apply_qdisc()` - 3 edges
6. `graphify update` - 3 edges
7. `setup_certs.sh script` - 2 edges
8. `run.sh script` - 2 edges
9. `read_mem_file()` - 2 edges
10. `bench_net (172.28.0.0/16)` - 2 edges

## Surprising Connections (you probably didn't know these)
- `graphify add and watch` --semantically_similar_to--> `graphify update`  [INFERRED] [semantically similar]
  .claude/skills/graphify/references/add-watch.md → .claude/skills/graphify/references/update.md
- `graphify exports` --semantically_similar_to--> `graphify github clone and merge`  [INFERRED] [semantically similar]
  .claude/skills/graphify/references/exports.md → .claude/skills/graphify/references/github-and-merge.md
- `graphify` --references--> `graphify add and watch`  [EXTRACTED]
  .claude/skills/graphify/SKILL.md → .claude/skills/graphify/references/add-watch.md
- `graphify` --references--> `graphify exports`  [EXTRACTED]
  .claude/skills/graphify/SKILL.md → .claude/skills/graphify/references/exports.md
- `graphify` --references--> `extraction subagent prompt`  [EXTRACTED]
  .claude/skills/graphify/SKILL.md → .claude/skills/graphify/references/extraction-spec.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **graphify interaction modes** — _claude_skills_graphify_references_query_query, _claude_skills_graphify_references_add_watch_add_watch, _claude_skills_graphify_references_hooks_hooks [INFERRED 0.75]
- **graphify extraction pipeline** — _claude_skills_graphify_skill, _claude_skills_graphify_references_extraction_spec_extraction_spec, _claude_skills_graphify_references_update_update, _claude_skills_graphify_references_transcribe_transcribe [INFERRED 0.85]

## Communities (23 total, 18 thin omitted)

### Community 3 - "bench_net (172.28.0.0/16)"
Cohesion: 0.67
Nodes (3): bench_net (172.28.0.0/16), tls_client container, tls_server container

### Community 4 - "extract_metrics.py"
Cohesion: 0.22
Nodes (4): csv, os, subprocess, sys

### Community 6 - "run_benchmark.sh"
Cohesion: 0.67
Nodes (5): apply_qdisc(), clear_qdisc(), execute_case(), read_mem_file(), run_benchmark.sh script

### Community 7 - "graphify"
Cohesion: 0.27
Nodes (9): graphify add and watch, graphify exports, extraction subagent prompt, graphify github clone and merge, graphify hooks, graphify query path explain, graphify transcribe, graphify update (+1 more)

### Community 9 - "graphify.js"
Cohesion: 0.40
Nodes (3): IMPORTANT: keep the reminder string free of backticks and $(...) constructs., ref_fs, ref_path

## Knowledge Gaps
- **7 isolated node(s):** `$schema`, `plugin`, `tls_client container`, `tls_server container`, `extraction subagent prompt` (+2 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 39 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **18 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What connects `$schema`, `plugin`, `tls_client container` to the rest of the system?**
  _7 weakly-connected nodes found - possible documentation gaps or missing edges._