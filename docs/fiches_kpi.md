# Fiches des indicateurs clés de performance (KPI)

Valeurs mesurées sur l'entrepôt (données simulées, 500 compteurs). Les objectifs et seuils sont
des propositions de la cellule Data, à valider par la direction. Les seuils annuels se divisent
par 12 pour un suivi mensuel lorsqu'il s'agit de cumuls (SAIDI, SAIFI).

## KPI 1 - Consommation totale (MWh)
| Rubrique | Contenu |
|---|---|
| Définition | Énergie consommée par l'ensemble des compteurs sur la période |
| Formule | SUM(kwh) / 1000 |
| Source | dw.fait_consommation (mesure kwh), DAX `[Conso MWh]` |
| Fréquence | Mensuelle (suivi), annuelle (objectif) |
| Décideur | Directeur général |
| Valeur 2025 | 6 137,6 MWh (5 491,4 MWh en 2024) |
| Objectif | 6 000 MWh en 2025 (prévision de la demande) |
| Seuils | Vert : 95 à 110 % de l'objectif ; orange : 90-95 % ou 110-115 % ; rouge : au-delà |

## KPI 2 - Variation N / N-1 (%)
| Rubrique | Contenu |
|---|---|
| Définition | Évolution de la consommation par rapport à la même période de l'année précédente |
| Formule | (Conso N - Conso N-1) / Conso N-1 |
| Source | dw.fait_consommation + dw.dim_date, DAX `[Variation %]` (SAMEPERIODLASTYEAR) |
| Fréquence | Mensuelle |
| Valeur 2025 | + 11,8 % (+ 3,8 % à parc de compteurs constant) |
| Objectif | Croissance de + 3 à + 8 %, compatible avec la capacité des postes de transformation |
| Seuils | Vert : + 3 à + 8 % ; orange : 0 à + 3 % ou + 8 à + 12 % ; rouge : < 0 ou > + 12 % |
| Limite | Mélange l'effet « nouveaux raccordements » et l'effet « usage » : à lire avec la variation à parc constant |

## KPI 3 - Facteur de pointe
| Rubrique | Contenu |
|---|---|
| Définition | Rapport entre la consommation moyenne de la demi-heure la plus chargée et la consommation moyenne d'une demi-heure |
| Formule | max(kWh moyens par demi-heure) / moyenne(kWh moyens par demi-heure) ; l'énoncé propose « conso tranche pointe / conso moyenne » |
| Source | dm.mv_profil_horaire, DAX `[Facteur de pointe]` |
| Fréquence | Mensuelle |
| Valeur 2025 | 1,51 pour le réseau (pointe à 14 h, tirée par les commerces et administrations) ; 1,81 pour les ménages (pointe à 20 h 30) |
| Objectif | ≤ 1,6 pour le réseau |
| Seuils | Vert : ≤ 1,6 ; orange : 1,6 à 1,8 ; rouge : > 1,8 |
| Usage | Dimensionnement des transformateurs : plus le facteur est élevé, plus il faut de capacité pour une même énergie vendue |

## KPI 4 - Part des heures creuses (%)
| Rubrique | Contenu |
|---|---|
| Définition | Part de la consommation réalisée en heures creuses (22 h - 6 h) |
| Formule | Conso HC / Conso totale |
| Source | dw.fait_consommation (est_heure_pleine), DAX `[Part HC %]` |
| Fréquence | Mensuelle, par segment |
| Valeur 2025 | 17,5 % (ménages 21,3 %, industrie 21,4 %, administrations 9,9 %, commerces 7,8 %) |
| Objectif | 25 % |
| Seuils | Vert : ≥ 25 % ; orange : 20 à 25 % ; rouge : < 20 % |

## KPI 5 - SAIDI (minutes de coupure par client et par an)
| Rubrique | Contenu |
|---|---|
| Définition | Durée moyenne d'interruption subie par un client sur la période |
| Formule | Σ (durée coupure x clients impactés) / nombre de clients desservis |
| Source | dw.fait_incidents (minutes_clients) et clients distincts de dw.fait_consommation, DAX `[SAIDI]` |
| Fréquence | Mensuelle (cumul annuel) |
| Valeur | 1 838 min en 2025 (2 972 min en 2024, année marquée par les délestages) |
| Objectif | ≤ 1 500 min par an |
| Seuils | Vert : ≤ 1 500 ; orange : 1 500 à 2 500 ; rouge : > 2 500 |

## KPI 6 - SAIFI (coupures par client et par an)
| Rubrique | Contenu |
|---|---|
| Définition | Nombre moyen d'interruptions subies par un client |
| Formule | Σ clients impactés / nombre de clients desservis |
| Source | dw.fait_incidents, DAX `[SAIFI]` |
| Fréquence | Mensuelle (cumul annuel) |
| Valeur | 22,5 en 2025 (29,5 en 2024) |
| Objectif | ≤ 15 par an |
| Seuils | Vert : ≤ 15 ; orange : 15 à 25 ; rouge : > 25 |

## KPI 7 - Taux de compteurs suspects (%)
| Rubrique | Contenu |
|---|---|
| Définition | Part des compteurs actifs ayant au moins une semaine de consommation inférieure à 30 % de leur moyenne des 4 semaines précédentes |
| Formule | Compteurs en anomalie / compteurs actifs |
| Source | dm.mv_compteurs_suspects (requête R5), DAX `[Taux compteurs suspects %]` |
| Fréquence | Hebdomadaire |
| Valeur | 4,8 % (24 compteurs sur 500 sur les deux années) |
| Objectif | ≤ 2 % |
| Seuils | Vert : ≤ 2 % ; orange : 2 à 4 % ; rouge : > 4 % |
| Limite | Une chute peut venir d'une fraude, d'une panne, d'un logement inoccupé ou d'un commerce fermé : l'indicateur cible des contrôles, il ne prouve pas une fraude |

## KPI 8 - Chiffre d'affaires estimé (M FCFA)
| Rubrique | Contenu |
|---|---|
| Définition | Valeur de l'énergie consommée au tarif en vigueur |
| Formule | Σ kwh x prix_kwh (HP ou HC selon la demi-heure, version du tarif valable à la date) |
| Source | dw.fait_consommation (montant_estime, calculé par l'ETL avec dw.dim_tarif en SCD 2), DAX `[CA estimé M FCFA]` |
| Fréquence | Mensuelle |
| Valeur 2025 | 693,5 M FCFA (+ 14,6 % ; hausse tarifaire du 1er juillet 2025 incluse) |
| Objectif | 700 M FCFA |
| Seuils | Vert : ≥ 100 % de l'objectif ; orange : 95 à 100 % ; rouge : < 95 % |
| Limite | Montant estimé hors taxes, redevances et primes fixes ; ce n'est pas le montant facturé ni encaissé |
