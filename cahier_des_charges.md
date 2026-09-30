# Cahier des charges : Benchmark opérationnel de X25519MLKEM768 vs X25519 en TLS 1.3

**Projet :** Quantifier le coût latence du key exchange hybride post-quantique (X25519MLKEM768) sur hardware contraint  
**Date :** Septembre 2026  
**Destinataire :** Équipe de benchmark / Chercheur reprenenant le projet  

---

## 1. Contexte et Objectif

### 1.1 Contexte général

La transition vers la cryptographie post-quantique (PQC) est désormais standardisée :
- **NIST FIPS 203** (2024) : Module-Lattice Key Encapsulation Mechanism (ML-KEM) standardisé
- **IETF (draft-tls-hybrid-design)** : Hybridation classique + PQC recommandée pour réduire le risque single-scheme
- **IANA TLS Parameters** : Groupe supporté `X25519MLKEM768` (codepoint 0x11ec)
- **OpenSSL 3.5+** : Support natif du hybrid TLS 1.3 group sans librairies externes

### 1.2 Problématique

Le bénéfice sécurité de X25519MLKEM768 est établi. Cependant :
- ML-KEM-768 ajoute ~2.3 kB de données (clé publique 1184 B + ciphertext 1088 B) versus X25519 (~64 B total)
- Coût cryptographique (clé-generation + encapsulation) sur hardware contraint inconnu
- Impact sur la latence TLS 1.3 en conditions réelles (délai réseau, perte) non quantifié
- Adopter le hybrid par défaut sur une infrastructure legacy nécessite mesure fiable

### 1.3 Objectif principal

**Mesurer l'impact opérationnel (latence end-to-end) du key exchange hybride X25519MLKEM768**
**comparé au classique X25519 en TLS 1.3**, sur matériel contraint, sous conditions WAN émulées.

### 1.4 Question de recherche

> Sur du matériel contraint (processeur de 3e génération), quel est le surcoût latence du handshake TLS 1.3 
> avec X25519MLKEM768 versus X25519, en fonction de la latence réseau et de la perte de paquets ?

### 1.5 Hypothèse null

**H₀ :** Le hybrid group n'ajoute pas de latence significative (≤ 1 ms) comparé au classique X25519  
**H₁ :** Le hybrid group ajoute une latence mesurable

---

## 2. Spécifications du Testbed

### 2.1 Hardware cible

| Composant | Spécification | Justification |
|-----------|---------------|---------------|
| **CPU** | Intel Core i5, 3e génération (Ivy Bridge) | Représente le hardware legacy encore en production |
| **RAM** | 8 GiB | Minimum pour conteneurs + overhead |
| **Stockage** | Disque rotatif (spinning-disk) | Réaliste pour legacy infrastructure |
| **OS** | Fedora 44 (Linux 7.2.4+) | Support long terme, outils disponibles |
| **Podman** | Podman 5.8+, mode rootless | Pas de démon système, pas Docker dependency |

### 2.2 Architecture du testbed

```
┌─────────────────────────────────────────────────────────────┐
│ Host (Linux 7.2.4 + Podman 5.8 rootless)                   │
│                                                             │
│ ┌─────────────────────────────────────────────────────────┐│
│ │ Podman bridge network : bench_net (172.28.0.0/16)      ││
│ │                                                         ││
│ │  ┌──────────────────┐         ┌──────────────────────┐ ││
│ │  │ tls_server       │         │ tls_client           │ ││
│ │  │ 172.28.0.2       │         │ 172.28.0.3           │ ││
│ │  │                  │         │                      │ ││
│ │  │ openssl s_server │◄────────│ tc netem (egress)    │ ││
│ │  │ -tls1_3 -www     │         │ openssl s_client     │ ││
│ │  │ port 4433        │         │ tshark (pcap)        │ ││
│ │  │                  │         │                      │ ││
│ │  └──────────────────┘         └──────────────────────┘ ││
│ │                                                         ││
│ └─────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────┘
```

### 2.3 Conteneurs

#### tls_server (serveur TLS)
- **Image :** Alpine Linux (edge)
- **Outils requis :** OpenSSL 3.5+, tshark, tcpdump, GNU time, nc
- **Rôle :** Serveur TLS 1.3 statique
- **Configuration :**
  ```bash
  openssl s_server -tls1_3 -www -quiet \
    -cert server.crt -key server.key \
    -bind 172.28.0.2 -accept 4433
  ```
- **Certificat :** RSA-2048 auto-signé, SAN: DNS:tls-server, généré à runtime

#### tls_client (client TLS)
- **Image :** Alpine Linux (edge), mêmes outils que tls_server
- **Capabilities requises :** CAP_NET_ADMIN, CAP_NET_RAW (pour tc netem et tcpdump)
- **Rôle :** Client TLS, émulateur réseau, collecteur de traces
- **Processus par répétition :**
  1. Appliquer `tc qdisc` avec délai + perte sur egress eth0
  2. Lancer `tshark` pour capturer trafic en pcapng
  3. Exécuter `openssl s_client` avec l'algorithme testé (X25519 OU X25519MLKEM768)
  4. Récupérer la trace pcap avec SSLKEYLOGFILE pour déchiffrement

### 2.4 Réseau

- **Type :** Bridge Podman (pasta networking, rootless mode)
- **Plage :** 172.28.0.0/16
- **MTU :** Standard (1500 B)
- **Délai sans émulation :** Mesurer en baseline pour localiser le bruit instrumentale

### 2.5 Émulation réseau (tc netem)

L'émulation s'applique sur l'egress du client (`eth0`) uniquement.

```bash
tc qdisc add dev eth0 root netem delay <D>ms loss <L>%
```

**Interprétation :**
- Délai D appliqué = one-way delay
- Round-trip time observé ≈ 2D + serveur turnaround (~1 ms)
- Un seul Δ d'insertion réseau → regroupement requête-réponse sur single TCP connection

**À tester :** Valider calibration via graphiques sanity-check :
- `tls_to_app_ms` vs `D` doit avoir pente ≈ 1 (un insertage)
- `e2e_ms` vs `D` doit avoir pente ≈ 2 (deux insertages)

---

## 3. Plan expérimental

### 3.1 Conditions testées

| Condition ID | Délai (ms) | Perte (%) | Répétitions | Objectif |
|--------------|-----------|----------|-------------|----------|
| **C1** | 0 | 0 | 30 | Coût crypto pur (baseline local) |
| **C2** | 20 | 0 | 30 | Dégradation métropolitaine (fibre) |
| **C3** | 50 | 0 | 30 | Intercités (nominal) |
| **C4** | 100 | 0 | 30 | WAN typique (pas de perte) |
| **C5** | 100 | 2 | 30 | WAN avec perte faible |
| **C6** | 100 | 10 | 30 | WAN avec perte élevée |

**Total:** 2 algorithmes × 6 conditions × 30 répétitions = **360 connexions TLS 1.3**

### 3.2 Algorithmes comparés

1. **X25519** (groupe de clé échange classique ECC)
   - Flag OpenSSL : `-groups X25519`
   - Baseline de référence

2. **X25519MLKEM768** (hybrid classique + post-quantum)
   - Flag OpenSSL : `-groups X25519MLKEM768`
   - Traitement testé

### 3.3 Ordre d'exécution

**Structure :** 2 (algo) × 6 (conditions) × 30 (runs) en ordre **fixe** par condition
- Fixer l'ordre pour reproductibilité
- La tc netem reconfiguré entre conditions, **pas** entre runs d'une même condition
- Enregistrer le `run_id` et le `condition_id` pour appairage ultérieur

**Appairage :** Chaque run_1 du algo1 testé directement avant run_1 du algo2 sous les mêmes conditions réseau.

---

## 4. Mesure et Instrumentation

### 4.1 Phases mesurées (extraites de pcap)

Les cinq phases suivantes sont extraites directement de la capture pcap en déchiffrant les records TLS via SSLKEYLOGFILE.

| Phase | Définition | Extraction pcap |
|-------|-----------|-----------------|
| **tcp_handshake_ms** | SYN → SYN-ACK (half-handshake) | De SYN client à SYN-ACK serveur (one-way) |
| **tls_handshake_ms** | ClientHello → ServerFinished | De ClientHello client à Finished server (crypto) |
| **tls_to_app_ms** | ServerFinished → 1ère requête appli | De Finished à GET / client (session tickets) |
| **app_response_ms** | GET / → réponse serveur complète | De GET / à réponse HTTP 200 OK complète |
| **e2e_ms** | SYN → réponse complète | De SYN initial à dernier byte réponse (MÉTRIQUE PRINCIPALE) |

### 4.2 Collecte de données

**Outil :** `tshark` (terminal Wireshark) + pcapng

**Déchiffrement :** Via `SSLKEYLOGFILE` (NSS Key Log Format)

**Extraction :** Script Python dédié (`extract_metrics.py`) qui :
1. Lit le pcapng
2. Déchiffre les TLS records avec les clés de session
3. Extrait les timestamp des messages clés (ClientHello, ServerHello, Certificate, Finished, etc.)
4. Calcule les 5 phases ci-dessus
5. Produit CSV : `run_id, algo, condition_id, delay_ms, loss_pct, tcp_handshake_ms, tls_handshake_ms, tls_to_app_ms, app_response_ms, e2e_ms`

### 4.3 Métadonnées à enregistrer

Pour chaque run :
- `timestamp` (ISO 8601)
- `algo` (X25519 | X25519MLKEM768)
- `condition_id` (C1–C6)
- `delay_ms` (0, 20, 50, 100)
- `loss_pct` (0, 2, 10)
- `run_id` (1–30 per condition)
- `pcap_file` (chemin vers .pcapng)
- `status` (ok | timeout | error)

**Timeout :** 15 secondes par connexion (absorption retransmissions TCP)

### 4.4 Validation de données

- Tous les 360 runs doivent avoir `status=ok` et un `e2e_ms > 0`
- Aucun timeout acceptable
- Vérifier que les phases s'empilent correctement (tls_to_app < e2e, etc.)

---

## 5. Analyse statistique

### 5.1 Statistiques descriptives par condition

Pour chaque condition (algo, délai, perte) :

```
n = nombre de runs
mean = moyenne e2e_ms
median = médiane e2e_ms
SD = écart-type
SE = erreur standard (SD / √n)
CI_95% = intervalle de confiance 95% (t-based, ASTM style)
IQR = interquartile range (Q3 - Q1)
```

**Sortie :** Tableau CSV `descriptive_stats.csv`

### 5.2 Test d'appairage (comparaison X25519 vs Hybrid)

**Pour chaque condition (6 total) :**

1. **Différence appairée :** Δ = e2e_ms(hybrid) − e2e_ms(classique) pour chaque run
2. **Test bilatéral :** Student paired t-test
   - H₀ : μ(Δ) = 0
   - Sortie : t-stat, dof=29, p-value bilatéral
3. **Taille d'effet :** Cohen's d = mean(Δ) / SD(Δ)
   - Interprétation : d < 0.2 = petit effet, 0.2–0.5 = petit-moyen, etc.
4. **Significativité :** Seuil α = 0.05, **avec correction FDR** (Benjamini-Hochberg 5%)
   - 6 conditions testées → appliquer FDR correction sur les 6 p-values
   - Rejet si p_adjusted < 0.05

**Sortie :** Tableau CSV `paired_tests.csv` avec colonnes :
```
condition_id, delta_mean, delta_SD, t_stat, p_value, p_value_FDR, cohens_d, significant
```

### 5.3 Visualisations requises

| Figure | Contenu | Outil |
|--------|---------|--------|
| **Fig. 1** | Violin plot : distribution e2e_ms par algo, panels délai, x-axis perte | matplotlib |
| **Fig. 2** | Paired difference Δ vs. condition avec IC 95% et FDR significance | matplotlib |
| **Fig. 3** | Deux subplots : mean et median e2e_ms vs. loss (delay=100ms) | matplotlib |
| **Fig. 4** | Stacked bar chart : décomposition temporelle par phase (TCP, TLS, app, resp) | matplotlib |
| **Fig. 5** | ECDF du tls_handshake_ms à condition C1 (local, 0/0) pour les deux algos | matplotlib |
| **Fig. 6** | Calibration sanity-check : tls_to_app_ms et e2e_ms vs. délai | matplotlib |
| **Fig. 7** | Dispersion (SD vs mean) e2e_ms par condition | matplotlib |

### 5.4 Correction statistique multiple

**Contexte :** 6 conditions × 1 test apparié = 6 p-values indépendantes

**Méthode :** Benjamini-Hochberg False Discovery Rate (5%)
- Contrôle du taux de faux positifs (FDP) à 5%
- Moins conservatrice que Bonferroni
- Acceptée en benchmark empirique

**Implémentation :** scipy.stats.multipletests(..., method='fdr_bh')

---

## 6. Méthodologie d'exécution

### 6.1 Préparation

- [ ] Build Dockerfile avec OpenSSL 3.5+, tshark, tcpdump, tc, python3, curl, GNU time
- [ ] Générer PKI (CA self-signed RSA-2048, server cert avec SAN)
- [ ] Préparer script `run_benchmark.sh` qui boucle sur 2 algo × 6 conditions × 30 runs
- [ ] Préparer script `extract_metrics.py` (pcap → CSV)
- [ ] Préparer script d'analyse stats (Python pandas/scipy)
- [ ] Versionner tout en Git avec Dockerfile, scripts, données brutes

### 6.2 Exécution

1. **Baseline calibration :** Mesurer e2e_ms sans netem pour localiser bruit instrumental
2. **Conditions C1–C6 :** Exécuter 360 runs en séquence
3. **Checkpoints :** Après chaque condition, vérifier que status=ok pour tous les runs
4. **Sauvegarde :** Tous les pcap compressés en tar.gz

### 6.3 Post-traitement

1. Exécuter `extract_metrics.py` sur tous les pcap → `raw_data.csv`
2. Validation : vérifier n=360 lignes, aucun NaN dans e2e_ms
3. Exécuter analyse stats en Python (t-test apparié, FDR, stats descriptives)
4. Générer figures et rapports CSV

---

## 7. Deliverables

### 7.1 Données brutes

```
raw_data/
├── benchmark_results.csv       # Données extractes : run_id, algo, condition, phases
├── pcap/
│   ├── C1_X25519_run_01.pcapng
│   ├── C1_X25519_run_02.pcapng
│   └── ... (360 total)
└── environ.txt                 # Versions logiciel + hardware
```

### 7.2 Analyse statistique

```
analysis_out/
├── descriptive_stats.csv       # Stats descriptives par condition
├── paired_tests.csv            # t-test, p-values, Cohen's d, FDR
└── figures/
    ├── fig1_violin_e2e.png
    ├── fig2_delta_paired.png
    ├── fig3_loss_mean_median.png
    ├── fig4_phase_decomposition.png
    ├── fig5_ecdf_handshake.png
    ├── fig6_calibration_sanity.png
    └── fig7_sd_vs_mean.png
```

### 7.3 Code source

```
src/
├── Dockerfile                  # Image conteneur
├── run_benchmark.sh            # Orchestration 360 runs
├── extract_metrics.py          # Extraction pcap → CSV
├── analyze_stats.py            # Stats + figures
├── requirements.txt            # Python deps
└── README.md                   # Instructions reproduire
```

---

## 8. Limitations connues et scope

### 8.1 Limites intentionnelles (à documenter)

1. **Hardware unique :** i5 3e gen seulement. Pas de AVX2, pas de moderne CPU.
2. **Netem unidirectionnel :** Client egress seul. WAN réel est asymétrique.
3. **TLS brut :** Pas de VPN complet (OpenVPN/Quantum-VPN). Juste openssl s_client.
4. **30 runs par condition :** Suffit pour t-test, limite puissance sous forte perte.
5. **Pas de CPU/mémoire :** Instrumentation resource metrics non planifiée ce run.

### 8.2 Hors scope

- Analyse de sécurité cryptographique (pas le sujet)
- Comparaison avec autres PQC (ML-DSA, SLH-DSA)
- Real-world VPN overhead
- Asymétrie WAN, jitter corrélée

---

## 9. Critères d'acceptation

✅ **Le projet est complet si :**

- [ ] 360 connexions TLS capturées en pcap, status=ok pour 100%
- [ ] `raw_data.csv` valide : 360 lignes, pas de NaN dans e2e_ms
- [ ] Toutes 6 conditions avec stats descriptives (mean, median, SD, CI)
- [ ] Paired t-tests calculés pour 6 conditions avec p-values et FDR correction
- [ ] Cohen's d rapporté pour chaque condition
- [ ] 7 figures produites et interprétées
- [ ] Code source versionné en Git avec instructions reproduire
- [ ] Testbed 100% reproductible à partir de Dockerfile + scripts

---

## 10. Ressources et outils

| Ressource | Spécification |
|-----------|---------------|
| **Conteneurisation** | Podman 5.8+, Alpine Linux edge |
| **TLS/Crypto** | OpenSSL 3.5+ |
| **Capture réseau** | tshark (Wireshark), tcpdump |
| **Émulation réseau** | tc netem (iproute2) |
| **Analyse** | Python 3.12+, pandas, scipy, matplotlib |
| **VCS** | Git + GitHub/GitLab |
| **OS** | Fedora 44 (Linux 7.2.4+) |

---

## 11. Timeline recommandée

| Étape | Durée | Notes |
|-------|-------|-------|
| Setup testbed + Dockerfile | 1 semaine | Build images, tester manuellement |
| Calibration netem | 2–3 jours | Valider pentes sanity-check |
| Exécution 360 runs | 1–2 jours | ~5 sec par run → 30 min total exécution |
| Extraction pcap | 1 jour | Déchiffrer tous les TLS records |
| Analyse stats | 2–3 jours | T-tests appariés, FDR, figures |
| **TOTAL** | **2–3 semaines** | |

---

## 12. Points de contact pour ambiguïtés

Si clarifications nécessaires sur :

- **Phases mesurées :** Voir Section 4.1 (définitions pcap exactes)
- **Conditions testées :** Voir Table Section 3.1 (6 seulement pour ce run)
- **Statistiques :** Voir Section 5 (stats descriptives + t-test apparié + Cohen's d + FDR)
- **Testbed:** Voir Section 2 (Dockerfile, Podman, hardware)
- **Reproductibilité :** Tout doit être en Git

---

**Version :** 1.1  
**Date :** Septembre 2026  
**Auteur :** Benchmark Lab  
**Status :** FINAL
