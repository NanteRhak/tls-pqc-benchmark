# Laboratoire : Benchmark TLS 1.3 — X25519 vs X25519MLKEM768

Ce laboratoire mesure l'impact opérationnel de l'échange de clés **hybride post-quantique
`X25519MLKEM768`** (X25519 + ML-KEM-768, natif OpenSSL 3.5) par rapport au **`X25519`** classique,
pour des connexions **TLS 1.3**, dans différentes conditions de réseau WAN simulé
(latence et perte de paquets) à l'aide de `tc netem`.

Il est conçu pour être **100 % Podman** : aucune dépendance à Docker ou `docker-compose`.

---

## 1. Résultat attendu

Après exécution, `raw_data/benchmark_results.csv` contient **721 lignes** (1 en-tête + 720 mesures) :

- **2 algorithmes** : `X25519`, `X25519MLKEM768`
- **4 latences** : 0, 20, 50, 100 ms
- **6 scénarios de perte** : 0 % pour 0/20 ms ; 0, 1, 2, 5, 10 % pour 50/100 ms
- **30 répétitions** par combinaison

Soit : 2 × 12 combinaisons × 30 = **720 connexions** mesurées individuellement.

Chaque connexion produit aussi, dans `raw_data/` :
- `trace_<algo>_d<latence>_l<perte>_r<run>.pcapng` — capture réseau (tshark),
- `key_<algo>_d<latence>_l<perte>_r<run>.log` — secrets TLS (SSLKEYLOGFILE) pour décrypter le pcap,
- `client_<algo>_d<latence>_l<perte>_r<run>.err` — journal du client OpenSSL.

---

## 2. Architecture

```
                     Hôte (rootless Podman ok)
┌───────────────────────────────────────────────────────────────┐
│  Réseau Podman « bench_net »  (172.28.0.0/16, pont)           │
│                                                                │
│  ┌─────────────────────┐     ┌─────────────────────────────┐  │
│  │  tls_server         │     │  tls_client                 │  │
│  │  172.28.0.2         │     │  172.28.0.3                 │  │
│  │  openssl s_server   │◄────│  tshark + tc netem          │  │
│  │  TLS 1.3 :4433      │     │  openssl s_client           │  │
│  │  -www               │     │  CAP_NET_ADMIN + NET_RAW    │  │
│  └─────────────────────┘     └─────────────────────────────┘  │
└───────────────────────────────────────────────────────────────┘
```

- La **latence/la perte** sont appliquées sur `eth0` **du client** (`tc netem`, sens sortant).
- La **capture** est faite sur `eth0` du client : elle voit les deux sens.
- Le délai configuré est un délai dans un seul sens ; le RTT TCP observé est environ le double.

---

## 3. Fichiers

| Fichier | Rôle |
|---|---|
| `Dockerfile` | Image Alpine Edge (bash, OpenSSL 3.5, tshark, tcpdump, tc, python3, nc). Installe les paquets avec tentative réseau. |
| `Dockerfile.analysis` | Image Python 3.12-slim (numpy, scipy, matplotlib, pandas, statsmodels) pour l'analyse statistique. |
| `requirements-analysis.txt` | Versions épinglées de la pile d'analyse. |
| `podman-compose.yml` | Définit le réseau et les deux conteneurs (IPs fixes, capabilities, volumes). |
| `run.sh` | Point d'entrée : **build unique**, démarre la pile, attend le serveur, lance le benchmark, affiche le chemin du CSV. |
| `run_analysis.sh` | Point d'entrée de l'analyse : build image (si absente), `podman run` one-shot avec montages → `analysis_out/`. |
| `certs/setup_certs.sh` | Génère une CA et un certificat serveur (RSA 2048, SAN `tls-server`) si absents. |
| `scripts/run_benchmark.sh` | Boucle de mesure : netem → capture → `openssl s_client` → extraction des métriques. |
| `scripts/extract_metrics.py` | Extrait les chronométrages du pcap (avec clé TLS) et écrit une ligne CSV. |
| `scripts/analysis/*.py` | Pipeline d'analyse : `common.py` (chargement/helpers), `stats.py` (tests appariés, OLS), `plots.py` (8 figures), `analyse.py` (CLI). |

---

## 4. Prérequis (Podman uniquement)

```bash
sudo dnf install -y podman podman-compose iproute
```

Docker n'est **ni requis ni utilisé**. Le script refuse de passer par docker-compose.
Le lab fonctionne en **rootless** (testé avec podman 5.8 + pasta).

> Note : si `podman compose` est utilisé par erreur, Podman délègue à
> `/usr/libexec/docker/cli-plugins/docker-compose` ; `run.sh` détecte cette situation
> et exige `podman-compose` (fournisseur natif Podman).

---

## 5. Utilisation

```bash
./run.sh
```

Étapes effectuées automatiquement :

1. vérifie `podman` et `podman-compose` (pas Docker) ;
2. nettoie les conteneurs/réseau d'un run précédent (`tls_server`, `tls_client`, `bench_net`, `lab_bench_net`) ;
3. génère les certificats si nécessaire ;
4. construit l'image **une seule fois** (`podman build`) ;
5. monte la pile (`podman-compose up -d`) ;
6. attend que `tls_server` réponde sur `172.28.0.2:4433` ;
7. lance les 720 mesures dans le conteneur client ;
8. affiche : `Résultats : .../lab/raw_data/benchmark_results.csv`.

La pile est arrêtée proprement à la fin (trap `cleanup`).

---

## 6. Analyse statistique (conteneurisé)

L'analyse (statistiques + figures Matplotlib) s'exécute dans son **propre conteneur**
(`localhost/lab-analysis`), indépendant de la pile de mesure. Aucune dépendance Python hôte.

```bash
./run_analysis.sh            # build image (si absente) + pipeline complet
./run_analysis.sh --build    # reconstruit l'image (dépendances épinglées)
./run_analysis.sh --check    # affiche les versions de la pile embarquée
./run_analysis.sh -- --subset 1     # développement : cellule 0/0 seulement
./run_analysis.sh -- --only-plots   # refait uniquement les figures
```

Montages : `raw_data:/data:ro,z`, `scripts/analysis:/analysis:ro,z`, `analysis_out:/out:z`.

Production (`analysis_out/`) :

| Livrable | Contenu |
|---|---|
| `resume_conditions.csv` | descriptif par condition (n, moyenne, médiane, sd, SE, IC95, IQR) |
| `tests_appariees.csv` | Δ hybride − classique apparié : t, Wilcoxon, FDR/Bonferroni, d de Cohen |
| `regressions.txt` | OLS : délai à perte=0 ; perte à délai=100 |
| `phases_decomp.csv` | moyennes par phase (TCP, TLS, requête, réponse) |
| `figures/fign_*.png|pdf` | 8 figures (300 dpi, palette déficients-couleurs, labels FR) |
| `analyse.md` | synthèse rédigée (méthodo, Δ clés, index des figures) |
| `environ.txt` | versions Python + `pip freeze` (reproductibilité) |

Données d'entrée figées : `raw_data/benchmark_results_verified.csv` (copie + SHA256 après chaque run).

---

## 7. Format du CSV

```text
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,
tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms
```

| Colonne | Signification |
|---|---|
| `timestamp` | millisecondes epoch (GNU date) du lancement de la connexion |
| `run_id` | numéro de répétition (1..30) |
| `algorithm` | groupe TLS forcé (`X25519` ou `X25519MLKEM768`) |
| `egress_delay_ms` / `egress_loss_pct` | latence/perte `netem` appliquées |
| `status` | `ok` si `openssl s_client` retourne 0, sinon `fail` |
| `client_exit` | code de sortie du client |
| `tcp_handshake_ms` | SYN → SYN-ACK |
| `tls_handshake_ms` | ClientHello → Finished serveur |
| `tls_to_app_ms` | Finished serveur → première requête applicative |
| `app_response_ms` | requête → réponse applicative |
| `e2e_ms` | SYN → réponse complète |

---

## 8. Reproducibilité et limites

- Les mesures sont extraites de la **capture réseau** côté client : elles reflètent le point de
  vue du client (les timestamps `netem` y sont inclus).
- `tcp_handshake_ms` couvre uniquement SYN → SYN-ACK (demi-poignée de main).
- `tls_to_app_ms` inclut le Finished client et les tickets de session.
- Une connexion peut être `fail` (timeout 15 s) sous forte perte ; la ligne reste écrite avec des
  champs temporels vides si le pcap est absent.
- Le lab est conçu pour un matériel contraint ; les premiers millisecondes des handshakes TLS 1.3
  (ServeurHello/ClientHello) dominent les chronométrages.

---

## 9. Dépannage

| Symptôme | Cause / correctif |
|---|---|
| `Groupe TLS indisponible` | OpenSSL < 3.5 dans l'image ; reconstruire avec `rm -f lab/tls-bench` ou reprendre `podman build`. |
| `RTNETLINK answers: Operation not permitted` | `CAP_NET_ADMIN` absent ; la capacité est déclarée dans `podman-compose.yml` (`cap_add`). |
| `dumpcap: Operation not permitted` | `CAP_NET_RAW` manquant ; ajouté dans `podman-compose.yml` (`cap_add`). |
| `subnet 172.28.0.0/16 already used` | Un réseau local porte déjà ce sous-réseau ; le retirer (`podman network ls`) puis relancer. |
| CSV vide / pcap vide de trames | La capture a été arrêtée trop tôt ; `run_benchmark.sh` laisse 1 s post-trafic avant l'arrêt. |

---

## 10. Nettoyage

Le script arrête la pile automatiquement. Pour tout effacer :

```bash
podman rm -f tls_server tls_client
podman network rm -f lab_bench_net
rm -rf raw_data
```

Les clés de `certs/` sont régénérées à la demande via `./certs/setup_certs.sh` ;
elles ne doivent pas être utilisées hors du laboratoire.