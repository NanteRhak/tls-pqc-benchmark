# Laboratoire : Benchmark TLS 1.3 — X25519 vs X25519MLKEM768

Ce laboratoire mesure l'impact operationnel de l'echange de cles **hybride post-quantique
`X25519MLKEM768`** (X25519 + ML-KEM-768, natif OpenSSL 3.5) par rapport au **`X25519`** classique,
pour des connexions **TLS 1.3**, dans differentes conditions de reseau WAN simule
(latence et perte de paquets) a l'aide de `tc netem`.

Il mesure egalement les **metriques de ressource** (consommation memoire et temps CPU)
de chaque algorithme, cote client.

Il est concu pour etre **100 % Podman** : aucune dependance a Docker ou `docker-compose`.

---

## 1. Resultat attendu

Apres execution, `raw_data/benchmark_results.csv` contient **721 lignes** (1 en-tete + 720 mesures) :

- **2 algorithmes** : `X25519`, `X25519MLKEM768`
- **4 latences** : 0, 20, 50, 100 ms
- **6 scenarios de perte** : 0 % pour 0/20 ms ; 0, 1, 2, 5, 10 % pour 50/100 ms
- **30 repetitions** par combinaison

Soit : 2 x 12 combinaisons x 30 = **720 connexions** mesurees individuellement.

Chaque connexion produit aussi, dans `raw_data/` :
- `trace_<algo>_d<latence>_l<perte>_r<run>.pcapng` — capture reseau (tshark),
- `key_<algo>_d<latence>_l<perte>_r<run>.log` — secrets TLS (SSLKEYLOGFILE) pour decrypter le pcap,
- `client_<algo>_d<latence>_l<perte>_r<run>.err` — journal du client OpenSSL,
- `mem_<algo>_d<latence>_l<perte>_r<run>.txt` — metriques ressource (GNU time : MaxRSS, CPU).

---

## 2. Architecture

```
                     Heote (rootless Podman ok)
+-----------------------------------------------------------+
|  Reseau Podman « bench_net »  (172.28.0.0/16, pont)       |
|                                                            |
|  +-----------------------+     +-------------------------+ |
|  |  tls_server           |     |  tls_client             | |
|  |  172.28.0.2           |     |  172.28.0.3             | |
|  |  openssl s_server     |<----|  tshark + tc netem      | |
|  |  TLS 1.3 :4433        |     |  openssl s_client       | |
|  |  -www                 |     |  GNU time (MaxRSS+CPU)  | |
|  +-----------------------+     |  CAP_NET_ADMIN+NET_RAW  | |
|                                +-------------------------+ |
+-----------------------------------------------------------+
```

- La **latence/la perte** sont appliquees sur `eth0` **du client** (`tc netem`, sens sortant).
- La **capture** est faite sur `eth0` du client : elle voit les deux sens.
- Le delai configure est un delai dans un seul sens ; le RTT TCP observe est environ le double.

### Justification de l'outil de mesure ressource : GNU time (`/usr/bin/time`)

Pour mesurer la consommation memoire et CPU du processus `openssl s_client`, nous utilisons
**GNU time** (`/usr/bin/time -f '%M|%U|%S'`), fourni par le paquet Alpine `time`.

**Pourquoi GNU time et non une alternative ?**

| Approche | Avantage | Inconvenient |
|---|---|
| **GNU time** (retenu) | Mesure le pic RSS (`%M`) et CPU (`%U`, `%S`) via `getrusage(RUSAGE_CHILDREN)` — fiable quelle que soit la duree du processus. Aucune instrumentation de code. | Ajoute le paquet `time` a l'image. |
| Polling `/proc/<pid>/status` (VmHWM) | Sans dependance. | Risque de manquer le pic sur les connexions courtes (< 5 ms). Necessite un script de polling externe. |
| `resource.getrusage()` Python | Pas de dependance externe. | Necessite de reecrire le lanceur en Python. Le `ru_maxrss` de Python est le max des enfants directs — pas fiable avec `timeout`. |
| `podman stats` | Sans instrumention. | Mesure la memoire du conteneur entier (openssl + tshark + shell), pas attribuable par run ni par algorithme. |

Le pic RSS mesure par GNU time correspond au RSS maximal atteint par le processus
`openssl s_client` pendant toute sa duree de vie (y compris le fork de `timeout`).
C'est la metrique standard Linux pour la consommation maximale de memoire residente.

**Choix du cote client** : le processus `openssl s_client` est celui qui execute les operations
cryptographiques cote client (generation de cle X25519 ou ML-KEM-768). Le serveur
`openssl s_server` est un processus persistant qui traite toutes les connexions ;
isoler la memoire par run cote serveur est plus complexe (fautrait spawner un serveur
par connection sur un port dedie, ou instrumenter `/proc` du serveur depuis un autre conteneur).
Le delta memoire cote client (hybride - classique) est le signal pertinent pour comparer
les deux schemas.

**Limites de la metric** : le pic RSS inclut les pages de code et de donnees de `libcrypto`
(AES, SHA, TLS state machine) — pas uniquement l'allocation incrementale de ML-KEM.
Le **delta apparie** (hybride - classique) isole le surcout incremental du schema hybride,
car les composants communs s'annulent. C'est cette metric qui est presentee dans les resultats.

---

## 3. Fichiers

| Fichier | Role |
|---|---|
| `Dockerfile` | Image Alpine Edge (bash, OpenSSL 3.5, tshark, tcpdump, tc, python3, nc, GNU time). |
| `Dockerfile.analysis` | Image Python 3.12-slim (numpy, scipy, matplotlib, pandas, statsmodels) pour l'analyse statistique. |
| `requirements-analysis.txt` | Versions epinglees de la pile d'analyse. |
| `podman-compose.yml` | Definit le reseau et les deux conteneurs (IPs fixes, capabilities, volumes). |
| `run.sh` | Point d'entree : **build unique** (si absente), demarre la pile, attend le serveur, lance le benchmark, affiche le chemin du CSV. |
| `run_analysis.sh` | Point d'entree de l'analyse : build image (si absente), `podman run` one-shot avec montages -> `analysis_out/`. |
| `certs/setup_certs.sh` | Genere une CA et un certificat serveur (RSA 2048, SAN `tls-server`) si absents. |
| `scripts/run_benchmark.sh` | Boucle de mesure : netem -> capture -> `openssl s_client` (sous GNU time) -> extraction des metriques. |
| `scripts/extract_metrics.py` | Extrait les chronometrages du pcap (avec cle TLS) et ecrit une ligne CSV (15 colonnes). |
| `scripts/analysis/*.py` | Pipeline d'analyse : `common.py` (chargement/helpers), `stats.py` (tests apparies, OLS, resume ressources), `plots.py` (10 figures), `analyse.py` (CLI). |

---

## 4. Pre-requis (Podman uniquement)

```bash
sudo dnf install -y podman podman-compose iproute
```

Docker n'est **ni requis ni utilise**. Le script refuse de passer par docker-compose.
Le lab fonctionne en **rootless** (teste avec podman 5.8 + pasta).

> Note : si `podman compose` est utilise par erreur, Podman delegue a
> `/usr/libexec/docker/cli-plugins/docker-compose` ; `run.sh` detecte cette situation
> et exige `podman-compose` (fournisseur natif Podman).

---

## 5. Utilisation

```bash
./run.sh            # build unique + benchmark complet (720 runs)
./run_analysis.sh   # analyse statistique containerisee
```

### run.sh — etapes automatiques

1. verifie `podman` et `podman-compose` (pas Docker) ;
2. nettoie les conteneurs/reseau d'un run precedent (`tls_server`, `tls_client`, `bench_net`, `lab_bench_net`) ;
3. genere les certificats si necessaires ;
4. construit l'image **une seule fois** (`podman build` — si l'image `localhost/lab-tls-bench:latest` n'existe pas) ;
5. monte la pile (`podman-compose up -d`) ;
6. attend que `tls_server` reponde sur `172.28.0.2:4433` ;
7. lance les 720 mesures dans le conteneur client avec **barre de progression** en temps reel ;
8. affiche : `Resultats : .../lab/raw_data/benchmark_results.csv`.

La pile est arretee proprement a la fin (trap `cleanup`).

### run_analysis.sh — options

```bash
./run_analysis.sh               # pipeline complet
./run_analysis.sh --build       # reconstruit l'image d'analyse
./run_analysis.sh --check       # affiche les versions de la pile
./run_analysis.sh -- --subset 1 # developpement : cellule 0/0 seulement
./run_analysis.sh -- --only-plots # refait uniquement les figures
```

---

## 6. Analyse statistique (containerisee)

L'analyse (statistiques + figures Matplotlib) s'execute dans son **propre conteneur**
(`localhost/lab-analysis`), independant de la pile de mesure. Aucune dependance Python hote.

Montages : `raw_data:/data:ro,z`, `scripts/analysis:/analysis:ro,z`, `analysis_out:/out:z`.

### Livrables (analysis_out/)

| Livrable | Contenu |
|---|---|
| `resume_conditions.csv` | Descriptif par condition (n, moyenne, mediane, sd, SE, IC95, IQR) — e2e, tls_handshake, memoire, CPU. |
| `resume_ressources.csv` | **Resume agrege par algorithme** — metriques memoire (mean, median, std, IC95) et CPU. |
| `tests_appariees.csv` | Delta hybride - classique apparie : t, Wilcoxon, FDR/Bonferroni, d de Cohen — pour e2e, tls_handshake, memoire, CPU. |
| `regressions.txt` | OLS : delay a perte=0 ; perte a delay=100. |
| `phases_decomp.csv` | Moyennes par phase (TCP, TLS, requete, reponse). |
| `figures/fign_*.png\|pdf` | 10 figures (300 dpi, palette deficients-couleurs, labels FR). |
| `analyse.md` | Synthese redigee (methode, deltas, index des figures). |
| `environ.txt` | Versions Python + `pip freeze` (reproductibilite). |

Donnees d'entree figees : `raw_data/benchmark_results_verified.csv` (copie + SHA256 apres chaque run).

---

## 7. Format du CSV

```text
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,
tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms,
client_maxrss_kb,client_cpu_user_ms,client_cpu_sys_ms
```

| Colonne | Signification |
|---|---|
| `timestamp` | millisecondes epoch (GNU date) du lancement de la connexion |
| `run_id` | numero de repetition (1..30) |
| `algorithm` | groupe TLS force (`X25519` ou `X25519MLKEM768`) |
| `egress_delay_ms` / `egress_loss_pct` | latence/perte `netem` appliquees |
| `status` | `ok` si `openssl s_client` retourne 0, sinon `fail` |
| `client_exit` | code de sortie du client |
| `tcp_handshake_ms` | SYN -> SYN-ACK |
| `tls_handshake_ms` | ClientHello -> Finished serveur |
| `tls_to_app_ms` | Finished serveur -> premiere requete applicative |
| `app_response_ms` | requete -> reponse applicative |
| `e2e_ms` | SYN -> reponse complete |
| `client_maxrss_kb` | Pic RSS (MaxRSS) du processus `openssl s_client` en Ko — mesure par GNU time (`%M`) via `getrusage(RUSAGE_CHILDREN)`. Reflete la memoire maximale residente pendant la negociation TLS (keygen + handshake). |
| `client_cpu_user_ms` | Temps CPU utilisateur du client en ms — mesure par GNU time (`%U * 1000`). Inclut les operations cryptographiques pures (keygen X25519/ML-KEM, sign, verify). |
| `client_cpu_sys_ms` | Temps CPU systeme du client en ms — mesure par GNU time (`%S * 1000`). Inclut les appels systeme (read/write sur sockets, alloc memoire). |

### Justification des formats de metrique

- **MaxRSS (Ko)** : la metrique standard Linux pour la consommation maximale de memoire.
  Contrairement a `VmSize` (memoire virtuelle, inclut les mappings partages), `VmRSS`
  reflete la memoire reellement residente. `VmHWM` (watermark) donne le meme resultat
  mais est moins fiable a capturer (necessite un polling continu pendant le processus).
- **CPU (ms)** : la resolution de `getrusage` est de 1 ms sur Linux, suffisante pour
  des handshakes TLS de 2-20 ms. Le temps utilisateur isole les operations cryptographiques
  du temps systeme (I/O reseau). Ensemble, ils donnent un profil CPU complet du handshake.

---

## 8. Reproductibilite et limites

- Les mesures temporelles sont extraites de la **capture reseau** cote client : elles refletent le point de
  vue du client (les timestamps `netem` y sont inclus).
- `tcp_handshake_ms` couvre uniquement SYN -> SYN-ACK (demi-poignee de main).
- `tls_to_app_ms` inclut le Finished client et les tickets de session.
- Une connexion peut etre `fail` (timeout 15 s) sous forte perte ; la ligne reste ecrite avec des
  champs temporels vides si le pcap est absent.
- Le lab est concu pour un materiel contraint ; les premieres millisecondes des handshakes TLS 1.3
  (ServeurHello/ClientHello) dominent les chronometrages.

### Limites specifiques aux metriques ressource

- **Memoire** : le pic RSS mesure par GNU time inclut l'ensemble du processus `openssl s_client`
  (libcrypto, libssl, libc, pages de code). Le delta (hybride - classique) isole le surcout
  incremental du schema hybride, car les composants communs s'annulent dans la soustraction.
- **CPU** : les temps utilisateur et systeme sont mesures au pas de 1 ms. Pour des handshakes
  tres courts (2-3 ms a delay=0), la resolution peut etre grossiere. C'est pourquoi les figures
  presentent aussi les distributions (boxplots) plutot que des moyennes simples.
- **Cote serveur** : la memoire cote serveur n'est pas mesuree car `openssl s_server` est un
  processus persistant (pas de separation par run). Le delta memoire cote client est le signal
  pertinent pour comparer les deux schemas.
- **Variabilite inter-run** : les metriques memoire peuvent varier en fonction de l'etat du
  systeme (cache, fragmentations memoire). Le design apparie (30 runs par condition) et les
  tests statistiques (Wilcoxon, FDR) controlent cette variabilite.

---

## 9. Depannage

| Symptome | Cause / correctif |
|---|---|
| `Groupe TLS indisponible` | OpenSSL < 3.5 dans l'image ; reconstruire avec `rm -f lab/tls-bench` ou reprendre `podman build`. |
| `RTNETLINK answers: Operation not permitted` | `CAP_NET_ADMIN` absent ; la capacite est declaree dans `podman-compose.yml` (`cap_add`). |
| `dumpcap: Operation not permitted` | `CAP_RAW` manquant ; ajoute dans `podman-compose.yml` (`cap_add`). |
| `subnet 172.28.0.0/16 already used` | Un reseau local porte deja ce sous-reseau ; le retirer (`podman network ls`) puis relancer. |
| CSV vide / pcap vide de trames | La capture a ete arretee trop tot ; `run_benchmark.sh` laisse 1 s post-trafic avant l'arret. |
| `MaxRSS vide` / CPU a 0 | Le paquet `time` n'est pas installe. Verifier que `Dockerfile` contient `time` dans `apk_add_retry`. |

---

## 10. Nettoyage

Le script arrete la pile automatiquement. Pour tout effacer :

```bash
podman rm -f tls_server tls_client
podman network rm -f bench_net lab_bench_net
rm -rf raw_data
```

Les cles de `certs/` sont regenerees a la demande via `./certs/setup_certs.sh` ;
elles ne doivent pas etre utilisees hors du laboratoire.
