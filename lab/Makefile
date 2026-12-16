# Makefile for the TLS 1.3 benchmark (Podman).
#
#   make bench      run the benchmark (60 connections)
#   make analysis   delta (hybrid - classical) CSV + Markdown report
#   make report     alias for analysis (report is emitted with the analysis)
#   make all        bench + analysis
#   make clean      remove containers and outputs
#   make help       show this help

RUNS_PER_CASE ?= 10
TLSGROUPS ?= X25519 X25519MLKEM768
JITTER ?= 0
DELAY ?=
LOSS ?=

.PHONY: bench analysis report all clean help

bench:
	RUNS_PER_CASE="$(RUNS_PER_CASE)" TLSGROUPS="$(TLSGROUPS)" JITTER="$(JITTER)" \
	DELAY="$(DELAY)" LOSS="$(LOSS)" ./run.sh

analysis:
	./run_analysis.sh

report: analysis

all: bench analysis

clean:
	podman rm -f tls_server tls_client 2>/dev/null || true
	podman network rm -f bench_net lab_bench_net 2>/dev/null || true
	rm -rf raw_data analysis_out

help:
	@echo "TLS 1.3 benchmark (Podman)"
	@echo ""
	@echo "  make bench      run the benchmark (60 connections)"
	@echo "  make analysis   delta (hybrid - classical) CSV + Markdown report"
	@echo "  make report     alias for analysis"
	@echo "  make all        bench + analysis"
	@echo "  make clean      remove containers and outputs"
	@echo "  make help       show this help"
