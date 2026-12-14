# Rapport qualité - exécution ETL n° 1

- Période chargée : du 2024-01-01 au 2025-06-30
- Généré le : 04/12/2026 à 12:20
- Mesures lues en source : 12 453 685
- Lignes de faits chargées : 12 544 608
- Contrôles en alerte : 0 sur 11

| Contrôle | Valeur | Seuil | Résultat | Commentaire |
|---|---|---|---|---|
| Volume source -> staging (lignes) | 12453685.0 | égalité | OK | source : 12 453 685 ; staging : 12 453 685 |
| Volume staging propre -> faits (lignes) | 12544608.0 | égalité | OK | mesures propres : 12 544 608 ; faits : 12 544 608 ; rejets : 0 |
| Somme de contrôle kWh (propres vs faits) | 0.0 | < 0,01 % | OK | staging : 8 557 132,8 kWh ; entrepôt : 8 557 132,8 kWh |
| Somme de contrôle kWh des mesures d'origine | 0.0 | < 0,01 % | OK | les mesures non modifiées doivent arriver intactes dans l'entrepôt |
| Taux de valeurs manquantes (%) | 0.725 | < 2 % | OK | 90 923 demi-heures manquantes sur 12 544 608 attendues |
| Valeurs interpolées (trous de 2 h au plus) | 77699.0 | - | INFO | interpolation linéaire |
| Valeurs imputées (trous de plus de 2 h) | 13229.0 | - | INFO | médiane du compteur pour la même demi-heure du mois |
| Taux de valeurs aberrantes (%) | 0.0198 | < 0,1 % | OK | 844 négatives, 1619 au-dessus du plafond physique |
| Doublons (compteur, horodatage) en source | 0.0 | 0 | OK | Cassandra écrase les doublons à l'écriture (même clé primaire) |
| Faits sans rattachement météo | 0.0 | 0 | OK | jointure région x date x heure |
| Incidents chargés / coupures en source | 1238.0 | = 1238 | OK | toutes les coupures de la période doivent être chargées |
| Compteurs actifs sans aucune mesure sur la période | 0.0 | 0 | OK | compteur muet : panne de communication possible |
| Fraîcheur : dernière date chargée | 20250630.0 | 20250630 | OK | la dernière date de l'entrepôt doit être la fin de la période |
