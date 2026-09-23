# Graph Report - quantum-vpn  (2026-09-23)

## Corpus Check
- 40 files · ~40,492 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 7 file(s) not represented in the graph (top: (none) 4, .tex 2, .analysis 1)

## Summary
- 291 nodes · 431 edges · 24 communities (16 shown, 8 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 24 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `fed5d457`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- plots.py
- analyse.py
- stats.py
- X25519MLKEM768
- extract_metrics.py
- Statistics Cheatsheet
- run_benchmark.sh
- graphify
- setup_certs.sh script
- graphify.js
- opencode.json
- run_analysis.sh
- Fedora 44
- 00-INDEX.md
- Other Tools Cheatsheet
- Python Cheatsheet — The Analysis Codebase
- Podman Cheatsheet
- Bash Cheatsheet
- tc / netem Cheatsheet
- Work Summary

## God Nodes (most connected - your core abstractions)
1. `valid()` - 22 edges
2. `_save()` - 14 edges
3. `run()` - 14 edges
4. `Bash Cheatsheet` - 13 edges
5. `Other Tools Cheatsheet` - 11 edges
6. `Statistics Cheatsheet` - 11 edges
7. `X25519MLKEM768` - 11 edges
8. `build_paired_tests()` - 10 edges
9. `Python Cheatsheet — The Analysis Codebase` - 10 edges
10. `main()` - 9 edges

## Surprising Connections (you probably didn't know these)
- `1. Module map` --references--> `main()`  [INFERRED]
  docs/cheatsheets/06-python.md → lab/scripts/analysis/analyse.py
- `7. IO conventions` --references--> `_save()`  [INFERRED]
  docs/cheatsheets/06-python.md → lab/scripts/analysis/plots.py
- `6. Phase decomposition (`stats.py:phase_decomposition`)` --references--> `fig5_phases()`  [INFERRED]
  docs/cheatsheets/08-statistics.md → lab/scripts/analysis/plots.py
- `6. Why netem for this benchmark` --references--> `fig7_sanity()`  [INFERRED]
  docs/cheatsheets/04-tc.md → lab/scripts/analysis/plots.py
- `7. The sanity bench (fig7 + fig3, `plots.py`)` --references--> `fig7_sanity()`  [INFERRED]
  docs/cheatsheets/08-statistics.md → lab/scripts/analysis/plots.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Benchmark Pipeline: Podman + tc netem + OpenSSL 3.5 + GNU time** — lab_report_report_Podman, lab_report_report_tc_netem, lab_report_report_OpenSSL35, lab_report_report_gnu_time, lab_report_report_tshark, lab_scripts_run_benchmark [EXTRACTED 0.90]
- **Post-Quantum Migration: Harvest Now Decrypt Later motivates ML-KEM-768 hybrid with X25519** — lab_report_report_harvest_now_decrypt_later, lab_report_report_X25519, lab_report_report_MLKEM768, lab_report_report_X25519MLKEM768, lab_report_report_FIPS203 [EXTRACTED 0.90]
- **Statistical Analysis Pipeline: paired tests + Cohen's d + FDR + OLS** — lab_report_report_paired_t_test, lab_report_report_Wilcoxon, lab_report_report_Cohens_d, lab_report_report_FDR, lab_report_report_OLS, lab_scripts_analysis_stats [EXTRACTED 0.90]
- **graphify interaction modes** — _claude_skills_graphify_references_query_query, _claude_skills_graphify_references_add_watch_add_watch, _claude_skills_graphify_references_hooks_hooks [INFERRED 0.75]
- **graphify extraction pipeline** — _claude_skills_graphify_skill, _claude_skills_graphify_references_extraction_spec_extraction_spec, _claude_skills_graphify_references_update_update, _claude_skills_graphify_references_transcribe_transcribe [INFERRED 0.85]

## Communities (24 total, 8 thin omitted)

### Community 0 - "plots.py"
Cohesion: 0.18
Nodes (30): 6. matplotlib — figures, Figure, valid(), fig10_delta_memoire(), fig1_violin(), fig2_delta(), fig3_delai(), fig4_perte() (+22 more)

### Community 1 - "analyse.py"
Cohesion: 0.15
Nodes (15): argparse, datetime, 3. Key paths, localhost/lab-analysis, check(), main(), DataFrame, Path (+7 more)

### Community 2 - "stats.py"
Cohesion: 0.06
Nodes (49): 10. Implementation notes (`stats.py`), 2. Descriptives (`common.py:summary`, stats.py `build_resume`), io, Bonferroni Correction, Cohen's d, Benjamini-Hochberg FDR, OLS Regression, Wilcoxon Signed-Rank Test (+41 more)

### Community 3 - "X25519MLKEM768"
Cohesion: 0.09
Nodes (22): Intel Core i5 3rd gen (Ivy Bridge), FIPS 203, ML-KEM-768, ML-KEM-768 (Kyber), OpenSSL 3.5, Podman, RFC 7748, RFC 8446 (+14 more)

### Community 4 - "extract_metrics.py"
Cohesion: 0.12
Nodes (12): csv, benchmark_results.csv, client_maxrss_kb, e2e_ms, Phase Decomposition, SSLKEYLOGFILE, tcp_handshake_ms, tls_handshake_ms (+4 more)

### Community 5 - "Statistics Cheatsheet"
Cohesion: 0.22
Nodes (9): 1. Notation and the data model, 3. Paired comparison ($\mathrm{X25519}$ vs $\mathrm{X25519MLKEM768}$), 4. Multiple-testing correction (`statsmodels.stats.multitest.multipletests`), 5. Regression models (`stats.py:build_regressions`), 6. Phase decomposition (`stats.py:phase_decomposition`), 7. The sanity bench (fig7 + fig3, `plots.py`), 8. Resource metrics (dormant path), 9. Decision rules (the "if in doubt" table) (+1 more)

### Community 6 - "run_benchmark.sh"
Cohesion: 0.22
Nodes (12): client_cpu_sys_ms, client_cpu_user_ms, egress_delay_ms, egress_loss_pct, GNU time, tc netem, WAN Emulation, apply_qdisc() (+4 more)

### Community 7 - "graphify"
Cohesion: 0.27
Nodes (9): graphify add and watch, graphify exports, extraction subagent prompt, graphify github clone and merge, graphify hooks, graphify query path explain, graphify transcribe, graphify update (+1 more)

### Community 9 - "graphify.js"
Cohesion: 0.40
Nodes (3): IMPORTANT: keep the reminder string free of backticks and $(...) constructs., ref_fs, ref_path

### Community 17 - "00-INDEX.md"
Cohesion: 0.07
Nodes (21): 1. End-to-end flow, 2. Environment matrix, 4. Common tasks — quickstart, 5. Cross-reference to the dedicated cheatsheets, 6. Command inventory, 7. Facts worth remembering, Project Cheatsheet — quantum-vpn TLS 1.3 Benchmark, 1. Quick reference (+13 more)

### Community 18 - "Other Tools Cheatsheet"
Cohesion: 0.15
Nodes (13): 10. pip freeze — environment snapshot, 1. tshark (Wireshark CLI) — packet capture + metrics extraction, 2. GNU time `/usr/bin/time`, 3. nc (netcat-openbsd) — TCP port probe, 4. ss (iproute2) — listening-socket check, 5. awk — inline math (the pipeline's calculator), 6. grep — pattern filtering, 7. tr / seq / date / timeout / stat (+5 more)

### Community 19 - "Python Cheatsheet — The Analysis Codebase"
Cohesion: 0.17
Nodes (12): 1. Module map, 2. CLI surface, 3. Data contract (benchmark_results.csv), 4. Loading (`common.py`), 5. Supporting helpers (`common.py`), 6. Report assembly (`analyse.py`), 7. IO conventions, 8. Idioms to mimic (and to avoid) (+4 more)

### Community 20 - "Podman Cheatsheet"
Cohesion: 0.20
Nodes (9): 1. Quick reference, 2. Builds, 3. Running containers, 4. Volume flags (SELinux is everywhere on Fedora), 5. `podman-compose.yml` reference, 6. Capabilities, 7. Rootless specifics, 8. Images: what they contain (+1 more)

### Community 21 - "Bash Cheatsheet"
Cohesion: 0.12
Nodes (16): 10. grep/tr/seq/date/timeout/stat — the everyday tools, 11. Security hygiene in cert generation, 12. Function-style guards, 1. Boilerplate and strict mode, 2. Command existence guards, 3. Cleanup traps (the crucial pattern), 4. Provider selection (explicitly rejecting a fallback), 5. Silent cleanup of previous run resources (+8 more)

### Community 22 - "tc / netem Cheatsheet"
Cohesion: 0.25
Nodes (7): 1. Quick reference, 2. Usage in the harness, 3. Parameters actually benchmarked, 4. Interface and placement, 5. What is deliberately NOT used, 6. Why netem for this benchmark, tc / netem Cheatsheet

### Community 23 - "Work Summary"
Cohesion: 0.40
Nodes (4): Coverage of the set, Highlights established during this session, What this project is, Work Summary

## Knowledge Gaps
- **95 isolated node(s):** `$schema`, `plugin`, `run_analysis.sh script`, `What this project is`, `Coverage of the set` (+90 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 158 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Project Cheatsheet — quantum-vpn TLS 1.3 Benchmark` connect `00-INDEX.md` to `analyse.py`?**
  _High betweenness centrality (0.175) - this node is a cross-community bridge._
- **Why does `X25519MLKEM768` connect `X25519MLKEM768` to `stats.py`?**
  _High betweenness centrality (0.137) - this node is a cross-community bridge._
- **What connects `$schema`, `plugin`, `run_analysis.sh script` to the rest of the system?**
  _95 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `stats.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0649895178197065 - nodes in this community are weakly interconnected._
- **Should `X25519MLKEM768` be split into smaller, more focused modules?**
  _Cohesion score 0.08666666666666667 - nodes in this community are weakly interconnected._
- **Should `extract_metrics.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12418300653594772 - nodes in this community are weakly interconnected._
- **Should `00-INDEX.md` be split into smaller, more focused modules?**
  _Cohesion score 0.07142857142857142 - nodes in this community are weakly interconnected._