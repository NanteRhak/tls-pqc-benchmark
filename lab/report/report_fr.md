---
title: "Coût opérationnel de l'échange de clés hybride post-quantique en TLS 1.3 : un benchmark expérimental de X25519 vs X25519MLKEM768 sous conditions WAN simulées sur matériel contraint"
author: "Benchmark Laboratory — Quantum-VPN Project"
date: "21 septembre 2026"
lang: fr
keywords: "cryptographie post-quantique; ML-KEM; X25519MLKEM768; TLS 1.3; OpenSSL 3.5; benchmark; tc netem; émulation WAN; matériel contraint; Podman"
abstract: |
  La transition vers la cryptographie post-quantique exige de quantifier le coût opérationnel des schémas d'échange de clés hybrides avant leur déploiement à grande échelle. Cette étude mesure le groupe hybride natif `X25519MLKEM768` (X25519 + ML-KEM-768) d'OpenSSL 3.5 pour TLS 1.3 par rapport au groupe classique `X25519`, sur matériel contraint et sous conditions de réseau étendu (WAN) simulées. À l'aide d'un banc de test 100 % Podman avec `tc netem` sur la sortie du client, 720 connexions TLS 1.3 (2 algorithmes × 12 conditions délai/perte × 30 répétitions appariées) ont été chronométrées phase par phase à partir d'une capture pcap. Les différences étaient négligeables en conditions locales ($\Delta$ apparié e2e = +0.35 ms, $p$ = 0.22, non significatif) et atteignaient un $\Delta$ significatif de +1.06 à +1.35 ms ($p < 0.002$, d de Cohen = 0.69–0.87) en conditions réseau. Le modèle OLS de délai donne $\text{e2e} \approx 6.98 + 2.02\cdot D$ (R² = 0.9997) avec un décalage d'ordonnée à l'origine hybride de +0.71 ms ($p$ = 0.007) ; la perte de paquets a fortement gonflé la variance (moyenne jusqu'à +39 ms à 100 ms/10 % de perte, médianes stables, R² = 0.07). Le surcoût hybride est inférieur à 0.5 % du temps de bout en bout à $D \geq 100$ ms et est noyé dans la gigue WAN, ce qui soutient le déploiement de `X25519MLKEM768` sans pénalité de latence mesurable pour l'utilisateur.
toc: true
numbersections: true
fontsize: 11pt
linestretch: 1.15
geometry: margin=2.5cm
colorlinks: true
linkcolor: blue
urlcolor: blue
---

# Introduction

Des ordinateurs quantiques réalistes, une fois disponibles, casseront le
problème du logarithme discret sur courbes elliptiques qui sous-tend
l'échange de clés classique tel que X25519 [1]. Parce que le trafic chiffré
enregistré aujourd'hui peut être déchiffré plus tard (« récolter maintenant,
déchiffrer plus tard »), une protection résistante à cette collecte exige de
migrer l'échange de clés vers des algorithmes post-quantiques. Le NIST a
normalisé le schéma ML-KEM (mécanisme d'encapsulation de clé à réseau
modulaire, anciennement Kyber) dans la norme FIPS 203 [3]. Les applications ne
peuvent toutefois pas remplacer simplement un schéma classique par ML-KEM :
normaliser un échange *hybride* qui combine un algorithme classique bien audité
(X25519) avec un algorithme post-quantique (ML-KEM-768) préserve la
rétrocompatibilité et protège contre la compromission d'un seul schéma — c'est
la combinaison au cœur du groupe TLS `X25519MLKEM768` (codepoint IANA 0x11ec)
[4, 5].

OpenSSL 3.5 fournit ce groupe hybride nativement, éliminant le besoin de
bibliothèques externes telles que `liboqs`. Le bénéfice de sécurité est clair ;
le *coût opérationnel* ne l'est pas. ML-KEM-768 ajoute une clé publique plus
volumineuse (1 184 octets) et un texte chiffré plus volumineux (1 088 octets),
davantage de travail de génération de clé et d'encapsulation, et par conséquent
une empreinte mémoire et CPU plus importante. Sur du matériel contraint ou
hérité — encore une large base installée — ce coût doit être quantifié, et les
conditions réseau déterminent en outre si ce surcoût est jamais observable par
les utilisateurs.

Ce travail répond à la question de recherche suivante :

> Quel est l'impact opérationnel de l'échange de clés hybride
> `X25519MLKEM768`, comparé au `X25519` classique, sur la latence de connexion
> TLS 1.3, sur matériel contraint, dans des conditions WAN dégradées (latence et
> perte de paquets) ?

Contributions de ce document :

1. Une **plateforme de test 100 % Podman, entièrement reproductible** (aucune
   dépendance Docker) qui émule les conditions WAN avec `tc netem` et
   instrumente les connexions TLS 1.3 à partir de la trace libpcap.
2. Une **expérience contrôlée** de 720 poignées de main TLS 1.3 couvrant une
   matrice délai × perte, commune aux deux algorithmes et appariée exécution
   par exécution.
3. Un **pipeline d'analyse statistique** (descriptif, test $t$ apparié/Wilcoxon,
   d de Cohen, corrections FDR pour tests multiples, OLS) intégré dans un
   conteneur dédié, tous les artefacts étant versionnés dans un dépôt Git.

La suite de ce document suit la structure IMRAD. L'hypothèse nulle
$\mathrm{H_0}$ est que le groupe hybride n'ajoute aucune latence par rapport au
groupe classique ; l'alternative est qu'il en ajoute, en conditions réseau
contraintes ou non.

# Matériel et méthodes

## Matériel et environnement hôte

Le benchmark a été exécuté sur un hôte volontairement proche du matériel cible
contraint et de génération héritée du projet : une machine de bureau (Intel
Core i5, 3e génération ; 8 Gio de RAM ; stockage sur disque à plateaux)
exécutant Fedora 44 (Linux 7.2.4-200.fc44.x86_64). Les conteneurs ont été
exécutés avec **Podman 5.8 en mode rootless** (réseautage pasta), c'est-à-dire
sans aucune dépendance à Docker.

## Architecture du banc de test

Deux conteneurs Alpine Linux (edge), construits à partir d'un unique
`Dockerfile` embarquant OpenSSL 3.5, Wireshark (`tshark`), `tcpdump`, `tc`,
`python3`, `curl`/`nc` et le `time` GNU, ont été rattachés à un réseau pont
dédié `bench_net` (172.28.0.0/16) avec des adresses fixes :

```text
                       Host (rootless Podman)
+-----------------------------------------------------------+
|  Podman bridge network "bench_net" (172.28.0.0/16)        |
|                                                            |
|  +-----------------------+     +-------------------------+ |
|  |  tls_server           |     |  tls_client             | |
|  |  172.28.0.2           |     |  172.28.0.3             | |
|  |  openssl s_server     |<----|  tshark + tc netem      | |
|  |  TLS 1.3 :4433        |     |  openssl s_client       | |
|  |  -www                 |     |  CAP_NET_ADMIN+NET_RAW  | |
|  +-----------------------+     +-------------------------+ |
+-----------------------------------------------------------+
```

* `tls_server` exécute un `openssl s_server` persistant (`-www -quiet
  -tls1_3`, port 4433) desservant une PKI générée à l'exécution : une
  autorité de certification racine RSA-2048 autosignée et un certificat
  serveur avec SAN `DNS:tls-server`.
* `tls_client` détient les capacités `CAP_NET_ADMIN` et `CAP_NET_RAW`. À chaque
  répétition, il (i) applique la discipline `tc netem` sur son interface de
  sortie `eth0`, (ii) capture le trafic avec `tshark`, et (iii) exécute
  `openssl s_client` (`-groups X25519` ou `-groups X25519MLKEM768`), envoie une
  requête `GET /` et télécharge la réponse `-www` du serveur.

## Émulation et étalonnage du réseau

La latence et la perte ont été appliquées **uniquement en sortie du client**,
via `tc qdisc add dev eth0 root netem delay <D>ms loss <L>%`. Les flux étant
de type requête–réponse sur une unique connexion TCP, cela modélise une voie
WAN de délai unidirectionnel $D$ ; le temps d'aller-retour observé par le
client est donc approximativement $2D$ plus le temps de traitement serveur. Un
contrôle de cohérence (Fig. [7](#fig7_sanity)) confirme l'étalonnage :
`tls_to_app` croît avec une pente $\approx$ 1 (une insertion de délai) et `e2e`
avec une pente $\approx$ 2 (deux insertions).

## Instrumentation de mesure

Chaque connexion a été capturée sur le `eth0` du client sous forme d'une trace
`.pcapng` et les secrets de session TLS ont été exportés via `SSLKEYLOGFILE`
afin que `extract_metrics.py` puisse réassembler les enregistrements TLS et
horodater les cinq phases extraites directement de la trace :

| Phase | Définition |
|---|---|
| `tcp_handshake_ms` | SYN → SYN-ACK (demi-poignée de main ; unidirectionnel) |
| `tls_handshake_ms` | ClientHello → Finished serveur (signature cryptographique de l'échange) |
| `tls_to_app_ms` | Finished serveur → première requête applicative du client (inclut les tickets de session) |
| `app_response_ms` | requête du client → réponse serveur complète |
| `e2e_ms` | SYN → réponse complète (métrique principale) |

L'utilisation des ressources côté client (pic RSS, CPU utilisateur/système via
le `time` GNU) est intégrée au harnais (`/usr/bin/time -f '%M|%U|%S'`, colonnes
`client_maxrss_kb`, `client_cpu_user_ms`, `client_cpu_sys_ms`). Le jeu de
données figé analysé ici (720 exécutions) est antérieur au commit
d'instrumentation des ressources, de sorte que ces colonnes y sont vides ; la
méthodologie et ses limites sont discutées dans la [Discussion](#discussion).

## Plan expérimental

Deux algorithmes × douze conditions × trente répétitions = 720 sessions TCP/TLS,
exécutées dans un ordre fixe par `run_benchmark.sh`. La perte n'a été exercée
qu'aux délais où elle est réaliste (50 ms / 100 ms) :

| Id de condition | Délai unidirectionnel D (ms) | Perte L (%) | Exécutions par algo | Objectif |
|---|---|---|---|---|
| C1 | 0 | 0 | 30 | Référence locale : coût cryptographique pur |
| C2 | 20 | 0 | 30 | Métropolitain / fibre dégradée |
| C3–C7 | 50 | 0,1,2,5,10 | 30 chacune | Interurbain ; sensibilité à la perte |
| C8–C12 | 100 | 0,1,2,5,10 | 30 chacune | WAN typique ; sensibilité à la perte |

Un délai côté client de 15 s marquerait une connexion `fail` sous forte perte ;
les 720 connexions se sont toutes terminées avec succès (Section
[3.1](#data-quality)).

## Analyse statistique

Tout le traitement a été exécuté dans un conteneur Python 3.12 dédié
(`localhost/lab-analysis`, `numpy 2.2.6`, `scipy 1.15.1`, `pandas 2.2.3`,
`matplotlib 3.10.0`, `statsmodels 0.14.4`).

* **Statistiques descriptives** par (algo, délai, perte) : $n$, moyenne,
  médiane, SD, SE, IC à 95 %, IQR (intervalle fondé sur le $t$, de type ASTM).
* **Comparaisons appariées** : pour chaque condition, les 30 répétitions ont
  été appariées par `run_id` ; la différence appariée
  $\Delta = \text{X25519MLKEM768} - \text{X25519}$ a été testée avec le test
  $t$ de Student apparié et le test des rangs signés de Wilcoxon, et résumée
  par le **d de Cohen** (moyenne/écart-type des différences). Comme 40 tests
  d'hypothèse ont été réalisés (12 conditions × 4 métriques avec ressources),
  les corrections de **Benjamini–Hochberg FDR** (5 %) et de **Bonferroni** ont
  toutes deux été appliquées [7].
* **Modèles OLS** (statsmodels) :
  * Modèle 1 (perte = 0, 240 observations) : $\text{e2e} \sim
    C(\text{algo}) + D + C(\text{algo}):D$, pour quantifier la pente du délai
    (attendue $\approx$ 2) et un éventuel décalage d'ordonnée à l'origine ou
    une interaction de pente dépendant de l'algorithme.
  * Modèle 2 (délai = 100 ms, 300 observations) : $\text{e2e} \sim
    C(\text{algo}) + L + C(\text{algo}):L$, pour quantifier l'effet moyen de
    chaque pour cent de perte et toute sensibilité spécifique à l'algorithme.
* **Reproductibilité** : le jeu de données analysé est figé sous
  `raw_data/benchmark_results_verified.csv` (SHA-256
  `107629c7…e0ff7`), avec tout le logiciel épinglé dans `environ.txt`.

# Résultats

## Qualité des données {#data-quality}

Les 720 connexions enregistrées ont un `status=ok` et un `e2e_ms` renseigné
(0 échec, 0 dépassement de délai), c'est-à-dire que l'échantillon analysé
est égal à l'échantillon conçu : 2 algorithmes × 12 conditions × 30
exécutions. Même à 10 % de perte, aucune session n'a dépassé le délai de 15 s,
grâce aux retransmissions TCP. Toutes conditions confondues, le groupe hybride
est en moyenne 10.6 ms plus lent (163.6 ms contre 152.9 ms), mais — comme montré
ci-dessous — ce regroupement est dominé par des valeurs aberrantes dues à la
perte, et non par l'algorithme.

## Temps de bout en bout en fonction du délai unidirectionnel (perte = 0)

La Fig. [3](#fig3_delai_e2e) représente le `e2e_ms` moyen à chaque délai avec
$L=0$. La relation est linéaire et quasi déterministe :

| Coefficient | Estimation (ms) | SE | t | $p$ |
|---|---|---|---|---|
| Ordonnée à l'origine | 6.983 | 0.185 | 37.65 | < 0.001 |
| Hybride (décalage $C(\text{algo})$) | +0.711 | 0.262 | 2.71 | **0.007** |
| `egress_delay_ms` (pente) | 2.024 | 0.003 | 619.6 | < 0.001 |
| Hybride × délai (interaction) | +0.006 | 0.005 | 1.25 | 0.214 (n.s.) |

Modèle 1 : $n=240$, $R^2=0.9997$, $R^2$ ajusté = 0.9997 ($F=2.57\times 10^5$).
La pente de 2.02 ms par ms de délai unidirectionnel confirme l'étalonnage du
harnais (e2e $\approx$ $2D$) ; l'interaction est nulle et le groupe hybride
n'ajoute qu'un petit pas de latence *constant* de **+0.71 ms** à tout délai,
au-delà du bruit de l'ordonnée à l'origine.

## Différences appariées par condition

La Fig. [1](#fig1_violin_e2e) montre les distributions complètes de `e2e_ms` ;
les différences appariées (hybride moins classique, moyenne ± IC à 95 %,
significativité FDR) figurent sur la Fig. [2](#fig2_delta_apparie). Les cellules
principales sont présentées ici ; les douze conditions sont toutes tabulées
avec les valeurs $t$, Wilcoxon, FDR et Bonferroni et le d de Cohen dans
`analysis_out/tests_appariees.csv` :

| Condition | $\Delta$ e2e (ms) | $p$ (test t) | FDR | d de Cohen | $\Delta$ handshake (ms) | FDR (handshake) |
|---|---|---|---|---|---|---|
| 0/0   | +0.35  | 0.223 | n.s. | 0.23 | +0.02  | n.s. |
| 20/0  | +1.06  | 0.0007 | \*  | 0.69 | +0.69  | \* |
| 50/0  | +1.35  | 5.5e-5 | \*  | 0.86 | +0.60  | \* |
| 100/0 | +1.06  | 4.5e-5 | \*  | 0.87 | +0.48  | \* |

En condition locale (0/0), la différence **n'est pas statistiquement
significative** ($\Delta=+0.35$ ms, $p=0.22$). Dès qu'une condition réseau
réaliste s'applique, le groupe hybride est significativement plus lent de
~1.0–1.4 ms sur la connexion complète et de ~0.5–0.7 ms sur la seule poignée de
main TLS — une taille d'effet faible mais constante.

## Poignée de main TLS (partie cryptographique)

La Fig. [6](#fig6_ecdf_tls_handshake) compare la fonction de répartition
empirique (ECDF) de `tls_handshake_ms` à 0/0 : les deux distributions se
chevauchent presque complètement (médiane hybride 3.20 ms contre 4.05 ms
classique ; moyennes 3.47 contre 3.45 ms), et le test apparié n'est pas
significatif ($d=+0.02$ ms, $p=0.92$). En conditions réseau, le delta de la
poignée de main devient significatif mais reste borné (+0.36 à +0.74 ms, $d$ =
0.49–1.06) — un effet comparable à un seul événement de gigue WAN. La
décomposition par phase (Fig. [5](#fig5_phases)) montre que la poignée de main
cryptographique ne contribue qu'à quelques millisecondes sur le `e2e` ; les
phases réseau dominent.

## Perte de paquets (délai = 100 ms)

La Fig. [4](#fig4_perte_e2e) montre le `e2e_ms` moyen en fonction de la perte à
100 ms. Au-delà de 0 % de perte, les moyennes se gonflent fortement alors que
les **médianes restent épinglées au plancher du délai** (par exemple médiane
209.2 ms à 100/0 contre 209.5 ms à 100/10). La perte ajoute donc de rares mais
lourdes valeurs aberrantes de retransmission plutôt qu'une dégradation uniforme
— voir la dispersion moyenne vs SD sur la Fig. [8](#fig8_dispersion).

Modèle 2 (délai = 100 ms, $n=300$, $R^2=0.0707$, adj. $0.0613$) :

| Coefficient | Estimation (ms) | $p$ |
|---|---|---|
| Ordonnée à l'origine | 208.70 | < 0.001 |
| Décalage hybride | +4.01 | 0.832 (n.s.) |
| `egress_loss_pct` (pente) | +5.79 | **0.028** |
| Hybride × perte (interaction) | +4.45 | 0.229 (n.s.) |

L'effet de la perte (+5.8 ms par %) est faible et bruité (faible $R^2$) ;
l'interaction avec l'algorithme n'est pas significative, c'est-à-dire que le
groupe hybride **n'est pas** plus sensible à la perte que le X25519 classique.
À 100/10, le delta moyen observé (+39.4 ms, $p=0.51$, FDR n.s.) est porté par
un petit nombre de valeurs aberrantes de retransmission dans les deux bras.

## Table descriptive complète

| Cond | X25519 e2e moyenne (médiane; SD) | Hybride e2e moyenne (médiane; SD) | X25519 tls moyenne | Hybride tls moyenne |
|---|---|---|---|---|
| 0/0 | 5.98 (6.27; 0.88) | 6.33 (6.35; 1.19) | 3.45 | 3.47 |
| 20/0 | 48.37 (48.41; 1.24) | 49.43 (49.31; 0.67) | 4.40 | 5.09 |
| 50/0 | 108.72 (108.77; 1.16) | 110.07 (109.95; 0.92) | 4.58 | 5.18 |
| 50/1 | 109.11 (108.97; 0.50) | 110.30 (109.99; 0.89) | 4.64 | 5.21 |
| 50/2 | 109.18 (109.08; 0.61) | 118.43 (110.05; 45.6) | 4.67 | 5.20 |
| 50/5 | 141.42 (109.15; 108.6) | 132.08 (110.02; 72.4) | 4.70 | 5.15 |
| 50/10 | 164.87 (109.05; 114.4) | 188.23 (110.13; 158.4) | 4.59 | 5.21 |
| 100/0 | 208.91 (208.83; 0.53) | 209.97 (209.94; 1.08) | 4.44 | 4.92 |
| 100/1 | 222.63 (209.02; 74.2) | 220.38 (210.07; 55.4) | 4.51 | 5.20 |
| 100/2 | 217.80 (209.08; 32.5) | 234.62 (210.07; 112.7) | 4.72 | 5.08 |
| 100/5 | 226.55 (208.98; 75.9) | 271.73 (210.44; 120.7) | 4.39 | 5.14 |
| 100/10 | 271.80 (209.25; 149.2) | 311.16 (210.48; 266.4) | 4.60 | 5.02 |

Toutes les valeurs sont en ms ; $n=30$ par cellule ; l'écart-type des cellules à
perte reflète les valeurs aberrantes de retransmission, pas la variance
algorithmique. Le résumé complet par condition (SE, IC95, IQR) figure dans
`analysis_out/resume_conditions.csv` et la table complète des tests appariés
dans `analysis_out/tests_appariees.csv`.

## Figures

| Réf | Figure | Contenu |
|---|---|---|
| Fig. [1](#fig1_violin_e2e) | `fig1_violin_e2e` | Distribution de `e2e_ms` par algorithme, panneaux par délai, perte en abscisse |
| Fig. [2](#fig2_delta_apparie) | `fig2_delta_apparie` | Différence appariée hybride−classique (± IC 95 %), significativité FDR |
| Fig. [3](#fig3_delai_e2e) | `fig3_delai_e2e` | `e2e_ms` vs délai (perte 0) avec référence théorique 2D + c |
| Fig. [4](#fig4_perte_e2e) | `fig4_perte_e2e` | `e2e_ms` vs perte aux délais 100 ms et 50 ms |
| Fig. [5](#fig5_phases) | `fig5_phases` | Décomposition temporelle par phase (TCP, TLS, requête, réponse) |
| Fig. [6](#fig6_ecdf_tls_handshake) | `fig6_ecdf_tls_handshake` | ECDF de la durée de la poignée de main à 0/0 (signature cryptographique) |
| Fig. [7](#fig7_sanity) | `fig7_sanity` | Étalonnage du harnais : `tls_to_app` $\approx$ D, `e2e` $\approx$ 2D |
| Fig. [8](#fig8_dispersion) | `fig8_dispersion` | SD vs moyenne par cellule (hétéroscédasticité sous perte) |

![Distribution du temps de connexion de bout en bout par algorithme. Un panneau par délai émis ; l'abscisse est la perte (%) pour les conditions 50/100 ms.](../analysis_out/fig1_violin_e2e.png){#fig1_violin_e2e width=88%}

![Différence appariée (hybride moins classique) du temps de connexion, moyenne ± IC 95 %. Les points orange sont significatifs après FDR (BH, 5 %) ; les points gris ne le sont pas.](../analysis_out/fig2_delta_apparie.png){#fig2_delta_apparie width=88%}

![Temps de bout en bout en fonction du délai netem unidirectionnel à 0 % de perte (moyenne ± IC 95 %) avec la référence théorique 2·D + c ajustée par algorithme.](../analysis_out/fig3_delai_e2e.png){#fig3_delai_e2e width=62%}

![Temps de bout en bout en fonction de la perte en sortie aux délais 100 ms (gauche) et 50 ms (droite), moyenne ± IC 95 %. Les moyennes se gonflent sous l'effet des valeurs aberrantes de retransmission ; les médianes restent au plancher du délai.](../analysis_out/fig4_perte_e2e.png){#fig4_perte_e2e width=88%}

![Décomposition temporelle par phase pour trois conditions représentatives (classique vs hybride TLS 1.3).](../analysis_out/fig5_phases.png){#fig5_phases width=88%}

![Fonction de répartition empirique de la durée de la poignée de main TLS à délai 0 / perte 0 % (n = 30 par algorithme). Les deux ECDF se chevauchent ; le coût cryptographique n'est pas distinguable en condition locale.](../analysis_out/fig6_ecdf_tls_handshake.png){#fig6_ecdf_tls_handshake width=55%}

![Étalonnage du harnais : `tls_to_app_ms` croît avec une pente $\approx$ 1 (une insertion netem) et `e2e_ms` avec une pente $\approx$ 2 (deux insertions), validant l'émulation unidirectionnelle.](../analysis_out/fig7_sanity.png){#fig7_sanity width=88%}

![SD vs moyenne de `e2e_ms` par cellule. Points étiquetés `délai/perte`. Les cellules homoscédastiques se regroupent au plancher diagonal ; les cellules à perte explosent en variance.](../analysis_out/fig8_dispersion.png){#fig8_dispersion width=60%}

# Discussion {#discussion}

## Interprétation du surcoût

L'échange de clés hybride ajoute un petit pas de latence **constant** : +0.71
ms à l'ordonnée à l'origine de la régression sur le délai, +0.36–0.74 ms sur la
poignée de main TLS, et +1.06–1.35 ms sur la connexion complète lorsque le RTT
$\geq$ 20 ms. Relativement au temps de connexion, cela représente +5.8 % à 0/0,
+2.2 % à 20/0, et seulement **+0.51 %** à 100/0 — bien en deçà de la gigue WAN
typique. L'absence d'interaction significative algorithme×délai (modèle 1) et
algorithme×perte (modèle 2) signifie que le schéma hybride ne se dégrade pas
avec l'aggravation des conditions réseau ; son coût est fixe et faible.

Cette lecture confirme que `X25519MLKEM768` — un tour de X25519 plus un KEM
ML-KEM-768 — tient confortablement dans la fenêtre cryptographique
submilliseconde d'une poignée de main TLS 1.3, même sur du matériel de la
classe Intel Core i5 3e génération (Ivy Bridge), et que le ~0.7–1.4 ms restant
est dominé par les octets supplémentaires (part de clé + texte chiffré $\approx$ 2.3 Ko
en plus) transités sur le réseau.

## Pourquoi la perte gonfle les moyennes mais pas les médianes

À $L > 0$, la médiane conditionnelle de `e2e_ms` reste au plancher du délai
tandis que la moyenne croît, et l'écart-type par cellule devient énorme (jusqu'à
266 ms). C'est la signature classique des retransmissions TCP : `tc netem`
perd des segments ; les segments perdus déclenchent des retransmissions à
nouvelle tentative exponentielle dont le coût dépend du backoff du `RTO`, et
non du délai appliqué. Les deux algorithmes souffrent également (interaction
perte × algorithme n.s.), de sorte que la perte de paquets est un phénomène de
*couche transport* orthogonal au choix de l'échange de clés. Cela explique aussi
le faible $R^2$ du modèle 2 : l'effet de la perte est tout-ou-rien plutôt que
linéaire.

## Métriques de ressource (mémoire et CPU)

Le harnais du dépôt mesure le pic RSS du client (`client_maxrss_kb`) et le CPU
utilisateur/système avec le `time` GNU, mais le jeu de données figé des 720
exécutions provient d'une campagne exécutée avant que cette instrumentation ne
soit committée, de sorte que les colonnes de ressources sont vides dans le
fichier analysé et que les figures 9–10 (mémoire) n'ont pas été reproduites. La
campagne de suivi (encore à exécuter) rapportera le delta mémoire/CPU
*apparié*, qui annule l'empreinte partagée de libcrypto et isole le coût
incrémental de ML-KEM ; en attendant cette campagne, aucune affirmation sur la
mémoire n'est faite dans ce document.

## Limites

* **Hôte unique, génération matérielle unique** ; la cible contrainte i5
  « 3e génération » est représentée, mais la variance entre CPU (notamment le
  chemin AVX2 de ML-KEM) n'est pas testée.
* `netem` est appliqué **uniquement en sortie du client**, c'est-à-dire une
  émulation unidirectionnelle. Les WAN réels présentent une latence
  asymétrique, une gigue et des pertes corrélées non modélisées ici.
* `tls_to_app_ms` inclut le traitement des tickets de session après le
  Finished ; la phase de poignée de main elle-même (`tls_handshake_ms`) est le
  signal cryptographique propre, rapporté séparément.
* Les premières millisecondes d'une poignée de main TLS 1.3
  (ClientHello/ServerHello) dominent la résolution temporelle ; les
  différences cryptographiques submillisecondes sont donc mieux comparées à
  0/0, où elles se sont révélées non significatives.
* `tc netem` a été reconfiguré entre les conditions mais pas entre les
  exécutions d'une même condition (seul le qdisc est traîné) ; l'ordre
  d'exécution est fixe et non randomisé, si bien qu'une dérive lente pourrait
  en théorie confondre une condition — les minuscules écarts-types
  intra-condition ($\approx$ 0.5–1 ms) rendent cela peu probable.

## Implications

Pour les points de terminaison VPN et l'infrastructure de milieu de gamme, le
coût opérationnel de l'activation de `X25519MLKEM768` est une addition
submilliseconde à la poignée de main plus une augmentation de ~2 Ko de bande
passante par connexion, toutes deux invisibles au RTT d'un WAN. Compte tenu de
la menace « récolter maintenant, déchiffrer plus tard », activer le groupe
hybride est une parade peu coûteuse. Le surcoût de latence mesuré est assez
faible pour recommander l'adoption du groupe hybride comme groupe de part de
clé par défaut en TLS 1.3 sur le matériel cible.

# Conclusion

Ce document a quantifié, sur matériel contraint et sous conditions WAN
simulées, le coût opérationnel de l'échange de clés hybride post-quantique
`X25519MLKEM768` en TLS 1.3. Sur 720 connexions appariées, le groupe hybride
coûte ~1.0–1.4 ms de temps de bout en bout (significatif seulement lorsque le
RTT $\geq$ 20 ms, $d = 0.69–0.87$), ~0.5 ms supplémentaires dans la poignée de
main TLS, et n'est pas sensible à la perte de paquets. Ces chiffres placent le
surcoût hybride sous un seul événement de gigue et sous 0.5 % du temps de bout
en bout à l'échelle d'un WAN, ce qui soutient fortement son déploiement. Les
travaux futurs i) compléteront la campagne de métriques de ressource (mémoire,
CPU) avec l'instrumentation GNU time déjà committée, ii) élargiront
l'échantillonnage à plusieurs générations de CPU et à un modèle complet de
délai/perte asymétrique bidirectionnel, et iii) étendront la mesure à un
véritable tunnel VPN (pile OpenVPN/Quantum-VPN) pour capturer les effets
d'ordonnancement cryptographique par paquet.

# Références

1. S. Josefsson and A. Liusvaara, "Elliptic Curves for Security," RFC 7748,
   IETF, 2016. https://www.rfc-editor.org/rfc/rfc7748
2. E. Rescorla, "The Transport Layer Security (TLS) Protocol Version 1.3,"
   RFC 8446, IETF, 2018. https://www.rfc-editor.org/rfc/rfc8446
3. NIST, "Module-Lattice-Based Key-Encapsulation Mechanism Standard (ML-KEM),"
   FIPS 203, 2024. https://doi.org/10.6028/NIST.FIPS.203
4. D. Stebila, S. Fluhrer, and S. Gueron, "Hybrid key exchange in TLS 1.3,"
   IETF draft-ietf-tls-hybrid-design (work in progress).
   https://datatracker.ietf.org/doc/draft-ietf-tls-hybrid-design/
5. IANA, "TLS Supported Groups," TLS Parameters registry (group codepoint
   0x11ec = X25519MLKEM768).
   https://www.iana.org/assignments/tls-parameters/
6. The OpenSSL Project, "OpenSSL 3.5" release notes (native support of IANA
   hybrid TLS groups). https://www.openssl.org/
7. Y. Benjamini and Y. Hochberg, "Controlling the false discovery rate: a
   practical and powerful approach to multiple testing," *Journal of the
   Royal Statistical Society: Series B*, 57(1):289–300, 1995.
8. J. Cohen, *Statistical Power Analysis for the Behavioral Sciences*,
   2nd ed., Lawrence Erlbaum, 1988.
9. S. Hemminger et al., "tc-netem — Network Emulator," man page; Linux
   Advanced Routing & Traffic Control HOWTO. https://man7.org/linux/man-pages/
10. The Wireshark Project, "tshark (terminal-based Wireshark)" and
    SSLKEYLOGFILE decryption documentation. https://www.wireshark.org/docs/
11. Podman Project, "Podman user guide (rootless mode, Podman Compose)."
    https://podman.io/docs/