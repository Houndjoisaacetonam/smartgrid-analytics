# Rapport qualité - exécution ETL n° 2

- Période chargée : du 2025-07-01 au 2025-12-31
- Généré le : 04/12/2026 à 12:23
- Mesures lues en source : 4 350 890
- Lignes de faits chargées : 4 382 544
- Contrôles en alerte : 0 sur 11

| Contrôle | Valeur | Seuil | Résultat | Commentaire |
|---|---|---|---|---|
| Volume source -> staging (lignes) | 4350890.0 | égalité | OK | source : 4 350 890 ; staging : 4 350 890 |
| Volume staging propre -> faits (lignes) | 4382544.0 | égalité | OK | mesures propres : 4 382 544 ; faits : 4 382 544 ; rejets : 0 |
| Somme de contrôle kWh (propres vs faits) | 0.0 | < 0,01 % | OK | staging : 3 071 906,2 kWh ; entrepôt : 3 071 906,2 kWh |
| Somme de contrôle kWh des mesures d'origine | 0.0 | < 0,01 % | OK | les mesures non modifiées doivent arriver intactes dans l'entrepôt |
| Taux de valeurs manquantes (%) | 0.722 | < 2 % | OK | 31 654 demi-heures manquantes sur 4 382 544 attendues |
| Valeurs interpolées (trous de 2 h au plus) | 27315.0 | - | INFO | interpolation linéaire |
| Valeurs imputées (trous de plus de 2 h) | 4341.0 | - | INFO | médiane du compteur pour la même demi-heure du mois |
| Taux de valeurs aberrantes (%) | 0.02 | < 0,1 % | OK | 294 négatives, 575 au-dessus du plafond physique |
| Doublons (compteur, horodatage) en source | 0.0 | 0 | OK | Cassandra écrase les doublons à l'écriture (même clé primaire) |
| Faits sans rattachement météo | 0.0 | 0 | OK | jointure région x date x heure |
| Incidents chargés / coupures en source | 374.0 | = 374 | OK | toutes les coupures de la période doivent être chargées |
| Compteurs actifs sans aucune mesure sur la période | 0.0 | 0 | OK | compteur muet : panne de communication possible |
| Fraîcheur : dernière date chargée | 20251231.0 | 20251231 | OK | la dernière date de l'entrepôt doit être la fin de la période |
