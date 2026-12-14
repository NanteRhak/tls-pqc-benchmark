# Journal des ecarts — campagne CDC v1.1-réduite

## Ecarts CDC v1.0 → v1.1-réduite (déjà consignés dans cdc_mini.md §16)

| Date | Ecart | Justification |
|------|-------|---------------|
| 14/12/2026 | Scénarios réduits à S0, S1, S3 uniquement | Contrainte de temps ; suffisants pour RQ1-RQ3 |
| 14/12/2026 | Exigences « Could » et majorité des « Should » abandonnées | Priorisation MoSCoW stricte |
| 14/12/2026 | n cible assoupli à ≥ 80–100 (ici 100) | Réalisme temporel, reste défendable en licence |
| 14/12/2026 | Suppression comparaison bare-metal/conteneur, PMU, TOST, modèles mixtes | Non critiques pour la démonstration principale |

## Ecarts de mise en œuvre (branche cdc-mini-impl)

| ID | Ecart | Justification / Ceiling | Upgrade path |
|----|-------|------------------------|--------------|
| IM-01 | `negotiated_group` = groupe demandé, non lu via `SSL_get_selected_group` (fonction absente de cet OpenSSL) | TLS-03 garantit groupe accepté == groupe demandé; vérifié a posteriori par pcap si besoin | Remplacer par lecture réelle du groupe négocié |
| IM-02 | `ch_len` / `sh_len` extraits du pcap par tshark, non mesurés côté client | Pas d'API OpenSSL simple pour la longueur TLS brute | Conserver pcap comme source de vérité (déjà le cas) |
| IM-03 | `hrr` forcé à 0 côté client | Détecté par pcap (TLS-06) plutôt qu'en temps réel | Ajouter détection HRR côté client si HRR observé |
| IM-04 | `rtt_measured_ms` / `loss_measured_pct` = valeurs cibles du scénario | Rapport de validation séparé (`net/validate.sh`) atteste le réel | Lire le RTT réel depuis `ping` dans l'orchestrateur |
| IM-05 | Gouverneur `performance` tenté via `sudo cpufreq-set`, état lu depuis sysfs ; silencieux si indisponible | Nécessite sudoers configuré par l'utilisateur | Documenter l'état réel dans `metadata.json` |
| IM-06 | Turbo non figé (lecture seulement, écriture tentée si `intel_pstate` présent) | Pilote absent sur cet Ivy Bridge | Documenter l'état dans `metadata.json` |
| IM-07 | Serveur et client tournent en root dans les netns (lancement via `sudo ip netns exec`) | `ip netns exec` requiert root | Lancer les processus non-root après setup si sudoers le permet |

## Aucune modification de la branche `less-stats`.
