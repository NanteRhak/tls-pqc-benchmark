# Rapport — Mesure du surcoût du handshake TLS 1.3 hybride X25519MLKEM768 vs X25519

**Cadre :** Licence Systèmes et Réseaux / Télécommunications — Projet de fin d'études  
**Référence contractuelle :** `cdc_mini.md` (v1.1-réduite, 14/12/2026)  
**Matériel :** Intel Core i5-3230M (Ivy Bridge, 2 cœurs / 4 threads SMT), sans AVX2/BMI2/ADX, OpenSSL 3.5.9  
**Branche :** `cdc-mini-impl` (branche `less-stats` non modifiée)

## 1. Problématique

Sur un processeur x86_64 ancien dépourvu d'AVX2, quel surcoût de latence, de volume échangé et de fiabilité le handshake hybride **X25519MLKEM768** introduit-il par rapport à **X25519**, et comment évolue-t-il lorsque la latence et la perte de paquets augmentent ?

## 2. Méthode

### 2.1 Scénarios réseau

| Scénario | RTT cible | Perte | Rôle |
|----------|-----------|-------|------|
| S0 | 0 ms | 0 % | Isoler le coût CPU (OBJ-1) |
| S1 | 50 ms | 0 % | RTT modéré (OBJ-2) |
| S3 | 50 ms | 1 % | Perte légère (OBJ-3) |

Architecture CDC §7.1 (A) : deux `ip netns` (client / serveur), paire veth dédiée, `netem` symétrique (`delay = RTT/2` chaque sens). Affinité : serveur `cpu0` (cœur 0), client `cpu1` (cœur 1) — cœurs physiques distincts.

### 2.2 Harnais de mesure

- **Client C** (`harness/tls_client.c`) : `clock_gettime(CLOCK_MONOTONIC)` autour de `SSL_connect()` avec TCP déjà établie → `D_hs` (MET-01/MET-02). Démarrage processus et init OpenSSL exclus. `D_conn` et `D_total` également mesurés.
- **Serveur :** `openssl s_server` TLS 1.3 forcé, `TLS_AES_128_GCM_SHA256` unique, un seul groupe, tickets désactivés, certificat Ed25519 constant (TLS-01..TLS-05).
- **Orchestrateur Python** (`bench/orchestrate.py`) : scénarios, warmup (10 runs exclus), blocs appariés (1 run par algo, ordre randomisé, seed fixe 42), `n = 100` par (algo, scénario), timeout 10 s échecs journalisés, `tcpdump` par run, extraction pcap (`tshark`), CSV dictionnaire CDC, `metadata.json`, checksums SHA-256.
- **Gouverneur :** `performance` tenté ; état archivé dans `metadata.json`.

### 2.3 Mesurande primaire

`D_hs` : du début de `SSL_connect()` à son retour, hors connexion TCP et hors démarrage processus. Revue de code et justification dans le présent rapport (MET-01).

## 3. Résultats

À remplir après exécution de la campagne (`make campaign`) et de l'analyse (`make analysis`).

- RQ1 (S0) : Δ de durée de handshake X25519MLKEM768 − X25519.
- RQ2 (S0 vs S1) : évolution du Δ avec le RTT.
- RQ3 (S3) : Δ de latence et de taux de réussite sous perte 1 % vs MID (5 ms ou 10 % de la médiane X25519, le plus grand).

## 4. Critères d'acceptation (recette CDC §13)

- [ ] `D_hs` mesuré hors démarrage/TCP, justifié
- [ ] TLS 1.3, cipher unique, groupe unique sur 100 % des runs
- [ ] 0 reprise de session, 0 HelloRetryRequest sur échantillons pcap
- [ ] Cœurs physiques distincts, affinités archivées
- [ ] Gouverneur/turbo figés et documentés
- [ ] RTT mesuré ±10 % de la cible (S0, S1, S3)
- [ ] Perte mesurée et rapportée (S3)
- [ ] Warmup exclu, ordre randomisé, seed archivé
- [ ] `n ≥ 100` par (algo, scénario) en phase measure
- [ ] Échecs journalisés avec cause, taux de réussite avec IC
- [ ] Δ apparié + IC bootstrap + MID appliqués
- [ ] Octets/paquets/retrans ≥ 90 % des runs
- [ ] Métadonnées complètes, données brutes checksumées
- [ ] Rejeu complet par une commande
- [ ] Journal des écarts à jour
- [ ] PDF généré depuis Markdown versionné

## 5. Reproductibilité

Rejeu complet par une commande :

```bash
make campaign
make analysis
make report
```

Les données brutes sont dans `data/raw/`, `data/pcap/` ; les métadonnées et checksums dans `data/metadata/` ; le rapport dans `report/projet.md` → `report/projet.pdf`.

## 6. Journal des écarts

Voir `journal-des-ecarts.md` (écarts CDC v1.0 → v1.1-réduite et écarts de mise en œuvre).
