# Cahier des charges — Version réduite (minimale crédible)

## Mesure de performance opérationnelle du handshake TLS 1.3 hybride X25519MLKEM768 comparé à X25519, sous conditions réseau dégradées, sur processeur ancien

| Champ | Valeur |
|---|---|
| **Cadre** | Projet de fin d'études — Licence Systèmes et Réseaux / Télécommunications |
| **Version** | 1.1-réduite |
| **Statut** | Document de référence contractuel — toute dérive est consignée au journal des écarts |
| **Date** | 14 décembre 2026 |
| **Origine** | Réduction du CDC v1.0 pour contrainte de temps majeure, en conservant la crédibilité scientifique et la défendabilité en licence |

---

## 1. Contexte et problématique

### 1.1 Contexte scientifique

La menace *Harvest Now, Decrypt Later* justifie l'adoption anticipée d'un échange de clés post-quantique. L'approche hybride (**X25519 + ML-KEM-768**) est recommandée par l'IETF pour conserver la sécurité classique tout en ajoutant la résistance quantique. OpenSSL 3.5 intègre nativement ML-KEM et les groupes hybrides.

### 1.2 Problématique (inchangée dans l'esprit)

> Sur un processeur x86_64 ancien dépourvu d'AVX2, quel surcoût de latence, de volume échangé et de fiabilité le handshake hybride **X25519MLKEM768** introduit-il par rapport à **X25519**, et comment ce surcoût évolue-t-il lorsque la latence et la perte de paquets augmentent ?

**Note méthodologique** : ML-KEM est calculable sur tout x86_64 ; l'absence d'AVX2/BMI2 impose seulement un chemin d'implémentation moins rapide. Le problème n'est pas une incompatibilité matérielle mais la **quantification du coût opérationnel** dans un contexte matériel et réseau contraint.

### 1.3 Origines du surcoût (conservées)

| Origine | Mécanisme | Scénarios isolants |
|---|---|---|
| **Coût CPU** | `keygen` / `encaps` / `decaps` ML-KEM, chemin sans AVX2 | S0 |
| **Coût réseau** | `key_share` plus volumineux → segmentation TCP → exposition à la perte | S3 |

Ordres de grandeur attendus (à mesurer) : ≈ 2,2 ko supplémentaires par handshake.

---

## 2. Objectifs

### 2.1 Objectif général

Produire un protocole de mesure reproductible et un jeu de données quantifiant le surcoût du handshake hybride sur matériel ancien, sous réseau stable et légèrement dégradé.

### 2.2 Objectifs spécifiques (réduits)

| ID | Objectif |
|---|---|
| **OBJ-1** | Isoler le coût CPU du handshake hybride en réseau idéal (S0) |
| **OBJ-2** | Quantifier l'évolution du surcoût lorsque le RTT augmente (S1) |
| **OBJ-3** | Quantifier l'impact d'une perte légère (1 %) sur la latence et le taux de réussite (S3) |
| **OBJ-4** | Attribuer les écarts observés au CPU ou au réseau (octets, paquets, retransmissions) |
| **OBJ-5** | Livrer une chaîne de mesure automatisée, versionnée et rejouable |

### 2.3 Questions de recherche (réduites)

| ID | Question |
|---|---|
| **RQ1** | En réseau stable (S0), quelle est la différence de durée de handshake TLS entre X25519MLKEM768 et X25519 ? |
| **RQ2** | Cette différence reste-t-elle additive lorsque le RTT augmente (S1) ? |
| **RQ3** | Sous perte de 1 % (S3), la différence de latence et de taux de réussite dépasse-t-elle un seuil opérationnellement pertinent (MID) ? |

### 2.4 Hypothèses et seuil de pertinence

| ID | H₀ (null) | H₁ (alternative) | Traitement statistique |
|---|---|---|---|
| **H1** | \|ΔD_hs\| ≤ MID en S0 | \|ΔD_hs\| > MID | IC bootstrap sur Δ apparié |
| **H2** | Δ invariant entre S0 et S1 | Δ croît avec le RTT | Comparaison des Δ |
| **H3** | Δ taux de réussite ≤ 2 pts et Δp95 ≤ MID sous perte 1 % | Dépassement | IC Wilson + IC bootstrap |

**MID** (fixée *a priori*) : **5 ms** ou **10 % de la médiane de référence X25519** (retenir le plus grand des deux).

**Règle d'interprétation** : un test non significatif ne conclut pas à l'équivalence. Toute conclusion d'équivalence exige un IC entièrement contenu dans ±MID.

---

## 3. Périmètre

### 3.1 Inclus

- Handshake TLS 1.3 complet, sans reprise de session, sur TCP
- Deux groupes de clé : `x25519` et `x25519mlkem768`
- Trois scénarios réseau : **S0, S1, S3**
- Une seule plateforme matérielle
- Mesure de latence (`D_hs`), volume, fiabilité
- Analyse appariée
- Chaîne automatisée et reproductible

### 3.2 Exclusions explicites (élargies par rapport à la v1.0)

| Exclusion | Justification |
|---|---|
| Scénarios S2, S4, S5, S6, S7 | Contrainte de temps ; S0/S1/S3 suffisent pour les 3 RQ |
| Transfert de données applicatives après handshake | Hors question de recherche |
| OpenVPN, QUIC/DTLS, PSK | Autres protocoles |
| ARM et autres architectures | Une seule plateforme |
| Variantes de certificat, OCSP, auth client | Variable confondante |
| Cryptanalyse de ML-KEM | Hors sujet |
| Métrologie fine (cycles, PMU) | Non requise pour la licence |
| Comparaison bare-metal vs conteneur | Should non critique |
| Tests statistiques avancés (TOST, modèles mixtes) | Could |
| Temps CPU user/sys, handshakes/s | Secondaire |
| 3 campagnes temporelles | Could |

---

## 4. Environnement technique

### 4.1 Matériel (inchangé)

| Élément | Valeur | Source de vérité |
|---|---|---|
| CPU | Intel Core i5-3230M (Ivy Bridge), 2 cœurs / 4 threads | `lscpu` |
| Flags CPU | `avx`, `aes`, `sse4_2` présents ; `avx2`, `bmi2`, `adx` absents (à confirmer) | `/proc/cpuinfo` |
| RAM | 8 Go DDR3 | `dmidecode` |

### 4.2 Logiciel

| Composant | Exigence |
|---|---|
| OS hôte | Fedora (noyau et microcode figés) |
| OpenSSL | 3.5.x identique client/serveur |
| Conteneur (optionnel) | Alpine + OpenSSL 3.5 (digest figé) ou bare-metal |
| Python | 3.12 pour orchestration et analyse |
| Outils | Bash, iproute2 (`tc`, `ip netns`), tcpdump/tshark, `taskset` |
| Analyse | Pandas, SciPy, NumPy, Seaborn (hors mesure uniquement) |

**Point de vigilance** : vérifier `python -c "import ssl; print(ssl.OPENSSL_VERSION)"`.

---

## 5. Exigences fonctionnelles (priorité Must uniquement)

| ID | Exigence | Critère de vérification |
|---|---|---|
| **EF-01** | Harnais client mesurant `D_conn`, `D_hs`, `D_total` sur horloge monotone (résolution ≤ 1 µs) | Un run produit les 3 champs ; `D_total ≈ D_conn + D_hs` |
| **EF-02** | Serveur TLS 1.3 : groupe unique, tickets désactivés, certificat constant | 0 `NewSessionTicket` en pcap |
| **EF-03** | Sélection du groupe par argument CLI | Même binaire pour les deux algos |
| **EF-04** | Journalisation du groupe négocié, version TLS, cipher, reprise, HRR | 100 % des lignes CSV renseignées |
| **EF-05** | Orchestrateur : scénarios, warmup, blocs appariés randomisés, seed, timeout, CSV | Rejeu complet par une commande |
| **EF-06** | Application et validation de `netem` par scénario | Rapport de validation archivé |
| **EF-07** | Capture pcap + extraction offline : octets, paquets, retransmissions | Colonnes renseignées pour ≥ 90 % des runs |
| **EF-08** | Affinité CPU configurable + journalisation | Affinités effectives archivées |
| **EF-09** | Métadonnées système par campagne | Fichier `metadata.json` complet |
| **EF-10** | Notebook d'analyse : p50/p90, IC bootstrap, ECDF, taux de réussite, Δ apparié | Notebook s'exécute de bout en bout |


---

## 6. Exigences métrologiques (Must critiques)

| ID         | Exigence                                                                                   | Critère de vérification                   |
| ---------- | ------------------------------------------------------------------------------------------ | ----------------------------------------- |
| **MET-01** | Mesurande primaire `D_hs` : de `SSL_connect()` (TCP déjà établi) à son retour              | Revue de code + justification écrite      |
| **MET-02** | Exclusion du démarrage processus et de l'init OpenSSL                                      | Aucun run issu de `time openssl s_client` |
| **MET-03** | Warmup : 8–10 runs par (algo, scénario), exclus de l'analyse                               | Champ `phase=warmup\|measure`             |
| **MET-04** | Blocs appariés : 1 run par algo, ordre randomisé intra-bloc, seed fixe                     | Table des blocs archivée                  |
| **MET-05** | Pilote → estimation de variance → `n` définitif. Cible **n ≥ 80–100** par (algo, scénario) | Note de calcul de `n` dans le rapport     |
| **MET-06** | Timeout 10 s ; échecs journalisés avec cause                                               | Colonne `status` + `failure_reason`       |
| **MET-08** | Gouverneur `performance` ; turbo figé et documenté                                         | Présent dans `metadata`                   |
| **MET-10** | Client et serveur sur deux cœurs physiques distincts ; HT désactivé ou siblings offline    | Topologie + affinités archivées           |
| **MET-11** | Environnement strictement identique entre les deux algorithmes                             | Diff des configs vide hors `group`        |
| **MET-14** | Aucune analyse pendant une campagne de mesure                                              | Procédure écrite                          |

---

## 7. Exigences réseau

### 7.1 Architecture

**A (par défaut)** : deux network namespaces + paire veth dédiée + `netem` + processus non privilégiés via `ip netns exec` + `taskset`.

### 7.2 Exigences réseau (Must)

| ID | Exigence | Critère de vérification |
|---|---|---|
| **NET-01** | Namespaces + veth dédiés | `ip netns list` archivé |
| **NET-02** | `netem` symétrique : `delay = RTT_cible / 2` | `ping` : RTT mesuré dans ±10 % |
| **NET-03** | Validation RTT avant chaque scénario (`ping -c 100`) | Rapport archivé |
| **NET-05** | Règles `tc` versionnées ; `tc -s qdisc show` archivé | Fichiers texte |
| **NET-06** | MTU et MSS identiques entre algos | `ip link show` archivé |

### 7.3 Matrice des scénarios (réduite)

| ID | RTT cible | Perte | MTU | Rôle |
|---|---|---|---|---|
| **S0** | 0 ms | 0 % | 1500 | Isoler le coût CPU |
| **S1** | 50 ms | 0 % | 1500 | Latence modérée |
| **S3** | 50 ms | 1 % | 1500 | Perte légère |

**Règle d'arbitrage** : ne jamais réduire `n` ni les contrôles MET/TLS avant de couper un scénario.

---

## 8. Exigences TLS et cryptographiques (Must)

| ID | Exigence | Critère de vérification |
|---|---|---|
| **TLS-01** | TLS 1.3 forcé | Version négociée == TLS 1.3 sur 100 % des runs |
| **TLS-02** | Cipher suite unique : `TLS_AES_128_GCM_SHA256` | Colonne `cipher` constante |
| **TLS-03** | Un seul groupe proposé et accepté | Groupe négocié == groupe demandé |
| **TLS-04** | Aucune reprise : cache off, `SSL_OP_NO_TICKET`, `num_tickets = 0` | 0 `NewSessionTicket` sur échantillon pcap |
| **TLS-05** | Certificat constant (Ed25519 ou ECDSA P-256, auto-signé, sans chaîne) | Empreinte identique |
| **TLS-06** | Absence de HelloRetryRequest | Contrôle pcap |
| **TLS-07** | OpenSSL 3.5 identique client/serveur | `openssl version -a` archivé |
| **TLS-10** | Liste de groupes par défaut neutralisée | Configuration explicite |

---

## 9. Métriques et modèle de données (simplifié)

### 9.1 Métriques collectées (Must)

- Temporelles : `D_hs` (primaire), `D_conn`, `D_total`, p50/p90, IC bootstrap
- Fiabilité : taux de réussite, timeouts, causes d’échec, IC Wilson
- Réseau : octets émis/reçus, paquets, retransmissions, tailles ClientHello/ServerHello
- Négociation : groupe, version, cipher, reprise, HRR
- Contexte : affinité, gouverneur, turbo, versions

### 9.2 Dictionnaire de données (une ligne = un run)

Colonnes essentielles conservées :  
`run_id`, `campaign_id`, `block_id`, `phase`, `algo`, `scenario`,  
`rtt_target_ms`, `loss_pct`, `rtt_measured_ms`, `loss_measured_pct`,  
`status`, `failure_reason`,  
`d_conn_ms`, `d_hs_ms`, `d_total_ms`,  
`bytes_sent`, `bytes_recv`, `pkts_sent`, `pkts_recv`, `retrans`,  
`ch_len`, `sh_len`,  
`negotiated_group`, `tls_version`, `cipher`, `resumed`, `hrr`,  
`aff_client`, `aff_server`, `governor`, `turbo`,  
`openssl_version`, `kernel`, `seed`, `pcap_file`.

Formats : CSV (source de vérité) + `metadata.json`. Données brutes immuables + empreintes SHA-256.

---

## 10. Exigences d'analyse statistique (Must)

| ID | Exigence |
|---|---|
| **STA-01** | Statistiques descriptives + ECDF + p50/p90 avec IC bootstrap (seed fixe) |
| **STA-02** | Δ apparié intra-bloc (`hybride − classique`), médiane et IC 95 % |
| **STA-03** | Taux de réussite avec IC binomial de Wilson |
| **STA-04** | MID fixée *a priori* et appliquée à l’interprétation |
| **STA-05** | Aucune conclusion d’équivalence sur un test non significatif |
| **STA-08** | Analyse séparée des échecs (latence conditionnelle aux succès **et** taux d’échec) |

**Figures minimales** :  
- ECDF superposées par scénario  
- Boîtes ou violons des Δ appariés  
- p50 (avec IC) en fonction du scénario  
- Taux de réussite vs perte  

---

## 11. Exigences non fonctionnelles (critiques)

| ID | Exigence |
|---|---|
| **ENF-01** | Overhead d’instrumentation documenté (idéalement ≤ 2 % en S0) |
| **ENF-03** | Rejeu complet par une commande, seed fixe |
| **ENF-04** | Traçabilité : run → pcap → config → versions |
| **ENF-05** | SELinux mode constant ; root limité à la configuration réseau |
| **ENF-09** | Documentation Markdown versionné + PDF via Pandoc |

---

## 12. Livrables (réduits)

| ID | Livrable | Prio |
|---|---|---|
| **L1** | Dépôt Git (harnais, orchestrateur, scripts net, Makefile, README) | M |
| **L2** | Jeu de données (CSV + metadata.json + pcap échantillon + checksums) | M |
| **L3** | Notebook d’analyse | M |
| **L4** | Rapport de projet (Markdown → PDF) | M |
| **L5** | Fiche de reproductibilité | M |
| **L6** | Journal des écarts (par rapport au CDC v1.0 et à cette version) | M |
| **L7** | Rapport de validation réseau (RTT/perte) | M |
| **L8** | Support de soutenance (10–12 slides) | M |

---

## 13. Critères d’acceptation (recette finale)

Le projet est déclaré conforme si **tous** les points suivants sont satisfaits :

- [ ] `D_hs` mesuré hors démarrage processus et hors connexion TCP, justifié dans le rapport
- [ ] TLS 1.3, cipher unique, groupe unique vérifiés sur 100 % des runs
- [ ] 0 reprise de session, 0 HelloRetryRequest sur les échantillons pcap
- [ ] Client et serveur sur cœurs physiques distincts, affinités archivées
- [ ] HT désactivé ou siblings offline, topologie archivée
- [ ] Gouverneur et état turbo figés et documentés
- [ ] RTT mesuré dans ±10 % de la cible pour S0, S1 et S3
- [ ] Perte mesurée et rapportée pour S3
- [ ] Warmup exclu, ordre randomisé intra-bloc, seed archivé
- [ ] `n ≥ 80` (idéalement ≥ 100) par (algo, scénario) en phase measure
- [ ] Timeouts et échecs journalisés, taux de réussite rapporté avec IC
- [ ] Δ apparié + IC bootstrap + MID appliqués à l’interprétation
- [ ] Octets, paquets, retransmissions renseignés pour ≥ 90 % des runs
- [ ] Métadonnées complètes
- [ ] Rejeu complet par une commande, données brutes checksumées
- [ ] Journal des écarts tenu à jour
- [ ] PDF généré depuis Markdown versionné

---

## 14. Risques et plan de mitigation (priorisés)

| ID | Risque | Mitigation / Repli |
|---|---|---|
| **R1** | OpenSSL 3.5 difficile à obtenir | Construire depuis les sources ou image Debian/Fedora figée |
| **R2** | `netem` problématique | Architecture A (netns root) en priorité |
| **R3** | Python ne force pas correctement le groupe | Harnais C de référence si nécessaire |
| **R5** | Throttling thermique | Gouverneur performance + turbo off + pauses |
| **R6** | Bruit SMT / scheduler | HT off + pinning physique |
| **R8** | Différence noyée dans le bruit | S0 sans netem + IC sur Δ apparié |
| **R10** | Temps insuffisant | Périmètre déjà réduit à S0/S1/S3 ; ne plus couper |

---

## 15. Planning compressé (indicatif)

| Session | Objectif                                            | Sortie attendue                  |
| ------- | --------------------------------------------------- | -------------------------------- |
| **1**   | Socle matériel + OpenSSL 3.5 + certificat + groupes | Versions et capacités archivées  |
| **2**   | Harnais de mesure (`D_hs` correct)                  | 10 runs valides + CSV            |
| **3**   | Réseau (netns + netem) + validation S0/S1/S3        | Rapports de validation           |
| **4**   | Pilote (20–30 runs) → fixer n + vérifier timeout    | Note de calcul de n              |
| **5**   | Campagne de mesure complète                         | Jeu de données + metadata + pcap |
| **6**   | Analyse + rédaction + journal des écarts            | Notebook + PDF + L5/L6           |
| **7**   | Soutenance                                          | 10–12 slides                     |

---

## 16. Journal des écarts

| Date | Écart par rapport au CDC v1.0 | Justification |
|---|---|---|
| 14/12/2026 | Réduction des scénarios à S0, S1, S3 uniquement | Contrainte de temps majeure ; conservation de la capacité à répondre aux 3 RQ principales |
| 14/12/2026 | Abandon des exigences Could et de la majorité des Should | Priorisation MoSCoW stricte |
| 14/12/2026 | n cible assoupli à ≥ 80–100 | Réalisme temporel tout en restant statistiquement défendable pour une licence |
| 14/12/2026 | Suppression de la comparaison bare-metal/conteneur, PMU, TOST, modèles mixtes | Non critiques pour la démonstration principale |

---

## Annexes

### A. Point de mesure de référence

```c
/* TCP déjà connecté, hors démarrage processus */
clock_gettime(CLOCK_MONOTONIC, &t0);
int rc = SSL_connect(ssl);
clock_gettime(CLOCK_MONOTONIC, &t1);
/* D_hs = t1 - t0 ; aucun envoi applicatif avant t1 */
```
Réglages imposés:

```C
SSL_CTX_set_min_proto_version(ctx, TLS1_3_VERSION);
SSL_CTX_set_max_proto_version(ctx, TLS1_3_VERSION);
SSL_CTX_set_ciphersuites(ctx, "TLS_AES_128_GCM_SHA256");
SSL_CTX_set1_groups_list(ctx, group);          /* un seul groupe */
SSL_CTX_set_session_cache_mode(ctx, SSL_SESS_CACHE_OFF);
SSL_CTX_set_options(ctx, SSL_OP_NO_TICKET);
SSL_CTX_set_num_tickets(ctx, 0);
```

### B. **Arborescence minimale du dépot**

```text
.
├── cahier-des-charges-reduit.md
├── journal-des-ecarts.md
├── Makefile
├── harness/          # client / serveur
├── net/              # scripts netns + tc
├── bench/            # orchestrateur + seeds
├── data/
│   ├── raw/
│   ├── pcap/
│   └── metadata/
├── analysis/         # notebook
└── report/           # Markdown → PDF
```

### C. **Glossaire**

| Terme     | Définition                              |
| --------- | --------------------------------------- |
| D_hs      | Durée du handshake TLS seule            |
| MID       | Différence minimale importante          |
| Δ apparié | Différence intra-bloc entre algorithmes |
| HRR       | HelloRetryRequest                       |
