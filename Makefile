.PHONY: all build bench campaign validate clean archive analysis report

ROOT := $(CURDIR)

all: build

build: harness/tls_client

harness/tls_client: harness/tls_client.c
	cc -O2 -o $@ $< -lssl -lcrypto

# Sanity rapide: S0, 10 blocs, 2 warmup.
bench: build
	python3 bench/orchestrate.py --scenario S0 --n 10 --warmup 2 --seed 1

# Campagne complete CDC: S0/S1/S3, n=100, warmup 10, seed fixe.
campaign: build
	python3 bench/orchestrate.py --all --n 100 --warmup 10 --seed 42

# Validation RTT/perte des 3 scenarios (root requis).
validate:
	sudo net/validate.sh S0
	sudo net/validate.sh S1
	sudo net/validate.sh S3

# Archive immuable des donnees brutes + checksums (copie, ne supprime rien).
archive: data/raw/results.csv
	@out=data/metadata/archive_$$(date +%Y%m%dT%H%M%S); \
	 mkdir -p "$$out"; \
	 cp data/raw/results.csv "$$out"/; \
	 cp data/pcap/*.pcap "$$out"/ 2>/dev/null || true; \
	 cp data/metadata/checksums.sha256 data/metadata/*.json "$$out"/ 2>/dev/null || true; \
	 echo "archive: $$out"

analysis:
	python3 analysis/analyze.py

report: report/projet.md
	pandoc report/projet.md -o report/projet.pdf --toc

clean:
	-sudo net/teardown.sh >/dev/null 2>&1 || true
	rm -rf data/raw data/pcap
	rm -rf /tmp/quantum-vpn
