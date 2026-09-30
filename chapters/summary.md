# Evaluation de performance de X25519MLKEM768 sur du matériel ancien fàce à des réseaux WAN à latence simulé

## Objectifs

Réaliser un benchmark du handshake X25519MLKEM768 en prenant X25519 comme baseline.

## Plan

- Introductions
- Menaces quantiques et cadre théoriques
- Etat de l'art
- Méthodologie
- Résultats
- Discussions
- Limites et Perspectives

## A propos du projet

- Ce projet est un benchmark du handshake X25519MLKEM768 sur OpenSSL 3.5 en WAN simulé via tc netem
- Le projet sera conteneurisé en Podman rootless pour permettre la portabilité et reproductibilité du projet tout en minimisant les dépendances.
- tc netem est une utilitaire GNU qui permet de manipuler et maîtriser la latence réseau
- Les conditions réseaux sont: 0, 20 , 50, 100 (en ms)
- Pour 
- Evaluation de la performance côté client
- Méthode statistiques: moyenne, mediane, écart-type, Student t-test, Cohen's d, FDR (False Discovery Rate)
- Stack technique: Bash, Python, OpenSSL, Podman

## Architecture

- 
