# Graph Report - quantum-vpn  (2026-09-23)

## Corpus Check
- Corpus is ~32,445 words - fits in a single context window. You may not need a graph.

## Summary
- 186 nodes · 313 edges · 17 communities (9 shown, 8 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 9 edges (avg confidence: 0.81)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Analysis Scripts
- Analysis Pipeline
- Statistical Methods
- Post-Quantum Cryptography
- Benchmark Metrics
- Statistical Analysis
- Performance Metrics
- Graphify Infrastructure
- Lab Scripts
- OpenCode Plugins
- OpenCode Config
- Lab Analysis
- OS Reference

## God Nodes (most connected - your core abstractions)
1. `valid()` - 22 edges
2. `run()` - 14 edges
3. `_save()` - 13 edges
4. `X25519MLKEM768` - 11 edges
5. `build_paired_tests()` - 9 edges
6. `run()` - 9 edges
7. `graphify` - 9 edges
8. `build_resume()` - 8 edges
9. `build_resource_resume()` - 8 edges
10. `write_report()` - 7 edges

## Surprising Connections (you probably didn't know these)
- `graphify add and watch` --semantically_similar_to--> `graphify update`  [INFERRED] [semantically similar]
  .claude/skills/graphify/references/add-watch.md → .claude/skills/graphify/references/update.md
- `graphify exports` --semantically_similar_to--> `graphify github clone and merge`  [INFERRED] [semantically similar]
  .claude/skills/graphify/references/exports.md → .claude/skills/graphify/references/github-and-merge.md
- `write_report()` --calls--> `valid()`  [EXTRACTED]
  lab/scripts/analysis/analyse.py → lab/scripts/analysis/common.py
- `main()` --calls--> `run()`  [EXTRACTED]
  lab/scripts/analysis/analyse.py → lab/scripts/analysis/plots.py
- `main()` --calls--> `run()`  [EXTRACTED]
  lab/scripts/analysis/analyse.py → lab/scripts/analysis/stats.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **graphify extraction pipeline** — _claude_skills_graphify_skill, _claude_skills_graphify_references_extraction_spec_extraction_spec, _claude_skills_graphify_references_update_update, _claude_skills_graphify_references_transcribe_transcribe [INFERRED 0.85]
- **graphify interaction modes** — _claude_skills_graphify_references_query_query, _claude_skills_graphify_references_add_watch_add_watch, _claude_skills_graphify_references_hooks_hooks [INFERRED 0.75]
- **Benchmark Pipeline: Podman + tc netem + OpenSSL 3.5 + GNU time** — lab_report_report_Podman, lab_report_report_tc_netem, lab_report_report_OpenSSL35, lab_report_report_gnu_time, lab_report_report_tshark, lab_scripts_run_benchmark [EXTRACTED 0.90]
- **Statistical Analysis Pipeline: paired tests + Cohen's d + FDR + OLS** — lab_report_report_paired_t_test, lab_report_report_Wilcoxon, lab_report_report_Cohens_d, lab_report_report_FDR, lab_report_report_OLS, lab_scripts_analysis_stats [EXTRACTED 0.90]
- **Post-Quantum Migration: Harvest Now Decrypt Later motivates ML-KEM-768 hybrid with X25519** — lab_report_report_harvest_now_decrypt_later, lab_report_report_X25519, lab_report_report_MLKEM768, lab_report_report_X25519MLKEM768, lab_report_report_FIPS203 [EXTRACTED 0.90]

## Communities (17 total, 8 thin omitted)

### Community 0 - "Analysis Scripts"
Cohesion: 0.18
Nodes (29): Figure, valid(), fig10_delta_memoire(), fig1_violin(), fig2_delta(), fig3_delai(), fig4_perte(), fig5_phases() (+21 more)

### Community 1 - "Analysis Pipeline"
Cohesion: 0.10
Nodes (23): argparse, datetime, check(), main(), DataFrame, Path, Point d'entree du pipeline d'analyse (stats puis figures) en conteneur., write_environ() (+15 more)

### Community 2 - "Statistical Methods"
Cohesion: 0.11
Nodes (21): io, Bonferroni Correction, Cohen's d, Benjamini-Hochberg FDR, OLS Regression, Wilcoxon Signed-Rank Test, Benjamini & Hochberg (1995), Cohen (1988) Statistical Power Analysis (+13 more)

### Community 3 - "Post-Quantum Cryptography"
Cohesion: 0.09
Nodes (22): Intel Core i5 3rd gen (Ivy Bridge), FIPS 203, ML-KEM-768, ML-KEM-768 (Kyber), OpenSSL 3.5, Podman, RFC 7748, RFC 8446 (+14 more)

### Community 4 - "Benchmark Metrics"
Cohesion: 0.12
Nodes (12): csv, benchmark_results.csv, client_maxrss_kb, e2e_ms, Phase Decomposition, SSLKEYLOGFILE, tcp_handshake_ms, tls_handshake_ms (+4 more)

### Community 5 - "Statistical Analysis"
Cohesion: 0.21
Nodes (17): Statistiques descriptives d'une série (NaN-safe)., summary(), build_paired_tests(), build_regressions(), build_resource_resume(), build_resume(), _has_resource(), phase_decomposition() (+9 more)

### Community 6 - "Performance Metrics"
Cohesion: 0.22
Nodes (12): client_cpu_sys_ms, client_cpu_user_ms, egress_delay_ms, egress_loss_pct, GNU time, tc netem, WAN Emulation, apply_qdisc() (+4 more)

### Community 7 - "Graphify Infrastructure"
Cohesion: 0.27
Nodes (9): graphify add and watch, graphify exports, extraction subagent prompt, graphify github clone and merge, graphify hooks, graphify query path explain, graphify transcribe, graphify update (+1 more)

### Community 9 - "OpenCode Plugins"
Cohesion: 0.40
Nodes (3): IMPORTANT: keep the reminder string free of backticks and $(...) constructs., ref_fs, ref_path

## Knowledge Gaps
- **24 isolated node(s):** `$schema`, `plugin`, `run_analysis.sh script`, `extraction subagent prompt`, `graphify hooks` (+19 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 86 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `X25519MLKEM768` connect `Post-Quantum Cryptography` to `Statistical Methods`?**
  _High betweenness centrality (0.197) - this node is a cross-community bridge._
- **Why does `Hybrid Overhead (+0.71 ms intercept)` connect `Statistical Methods` to `Post-Quantum Cryptography`?**
  _High betweenness centrality (0.189) - this node is a cross-community bridge._
- **What connects `$schema`, `plugin`, `run_analysis.sh script` to the rest of the system?**
  _24 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Analysis Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.10256410256410256 - nodes in this community are weakly interconnected._
- **Should `Statistical Methods` be split into smaller, more focused modules?**
  _Cohesion score 0.10666666666666667 - nodes in this community are weakly interconnected._
- **Should `Post-Quantum Cryptography` be split into smaller, more focused modules?**
  _Cohesion score 0.08666666666666667 - nodes in this community are weakly interconnected._
- **Should `Benchmark Metrics` be split into smaller, more focused modules?**
  _Cohesion score 0.12418300653594772 - nodes in this community are weakly interconnected._