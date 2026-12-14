# Construire le rapport Power BI (SmartGrid.pbix)

Durée : environ 2 heures. Prérequis : Power BI Desktop (version française) et l'archive
`powerbi_smartgrid.zip` téléchargée à la fin du notebook Colab.

## 1. Importer les données

1. Décompresser l'archive dans un dossier, par exemple `C:\SmartGrid\powerbi_smartgrid`.
2. Accueil > Obtenir les données > Plus... > Parquet. Importer chacun des 13 fichiers
   (ou : Obtenir les données > Dossier, puis « Combiner » n'est pas adapté ici, car les tables
   ont des structures différentes ; importer fichier par fichier).
3. Dans Power Query (Transformer les données), renommer les requêtes :

| Fichier | Nom de table |
|---|---|
| fait_consommation | Fait_Consommation |
| fait_incidents | Fait_Incidents |
| dim_date | Dim_Date |
| dim_temps | Dim_Temps |
| dim_compteur | Dim_Compteur |
| dim_client | Dim_Client |
| dim_type_client | Dim_TypeClient |
| dim_zone | Dim_Zone |
| dim_region | Dim_Region |
| dim_tarif | Dim_Tarif |
| dim_meteo | Dim_Meteo |
| mv_compteurs_suspects | Compteurs_Suspects |
| mv_conso_hebdo_compteur | Conso_Hebdo |

4. Vérifier les types : `Dim_Date[date]` en Date, `kwh` et `montant_estime` en Nombre décimal,
   `est_heure_pleine`, `jour_ouvre`, `jour_ferie` en Vrai/Faux. `Dim_Temps[heure_debut]` en Heure.
5. Fermer et appliquer. Le chargement de Fait_Consommation (environ 16,8 millions de lignes)
   prend quelques minutes.

## 2. Relations (vue Modèle)

Supprimer les relations détectées automatiquement, puis créer celles-ci (cardinalité plusieurs à
un, direction de filtrage simple, de la dimension vers le fait) :

| De (côté plusieurs) | Vers (côté un) |
|---|---|
| Fait_Consommation[id_date] | Dim_Date[id_date] |
| Fait_Consommation[id_temps] | Dim_Temps[id_temps] |
| Fait_Consommation[sk_compteur] | Dim_Compteur[sk_compteur] |
| Fait_Consommation[id_client] | Dim_Client[id_client] |
| Fait_Consommation[id_zone] | Dim_Zone[id_zone] |
| Fait_Consommation[sk_tarif] | Dim_Tarif[sk_tarif] |
| Fait_Consommation[id_meteo] | Dim_Meteo[id_meteo] |
| Dim_Client[id_type_client] | Dim_TypeClient[id_type_client] |
| Dim_Zone[id_region] | Dim_Region[id_region] |
| Fait_Incidents[id_date] | Dim_Date[id_date] |
| Fait_Incidents[id_temps] | Dim_Temps[id_temps] |
| Fait_Incidents[id_zone] | Dim_Zone[id_zone] |
| Fait_Incidents[id_meteo] | Dim_Meteo[id_meteo] |
| Compteurs_Suspects[id_client] | Dim_Client[id_client] |
| Compteurs_Suspects[id_zone] | Dim_Zone[id_zone] |
| Compteurs_Suspects[debut_semaine] | Dim_Date[date] |
| Conso_Hebdo[id_client] | Dim_Client[id_client] |

Ne pas relier `Dim_Meteo[id_region]` à `Dim_Region` : ce second chemin vers la région rendrait le
modèle ambigu (Power BI désactiverait l'une des deux relations). La région de la météo est déjà
cohérente avec la zone du compteur, puisque l'ETL rattache la météo par la région de la zone.

Puis :
- sélectionner Dim_Date > Outils de table > **Marquer comme table de dates** > colonne `date` ;
- trier `Dim_Date[nom_mois]` par `mois`, `Dim_Date[nom_jour]` par `jour_semaine`,
  `Dim_Temps[tranche_horaire]` par `ordre_tranche`, `Dim_Temps[libelle]` par `id_temps` ;
- masquer en vue Rapport toutes les colonnes de clés (`id_*`, `sk_*`).

## 3. Hiérarchies

- Dim_Zone : clic droit sur `quartier` > Créer une hiérarchie. Pour obtenir
  **Région > Zone**, ajouter d'abord dans Dim_Zone une colonne calculée
  `Région = RELATED ( Dim_Region[nom_region] )`, puis créer la hiérarchie Région > Commune > Quartier.
- Dim_Date : hiérarchie **Année > Trimestre > Mois > Jour** avec `annee`, `trimestre`,
  `nom_mois`, `date`.

Catégorie de données : `Dim_Zone[latitude]` = Latitude, `Dim_Zone[longitude]` = Longitude,
`Région` = État ou province.

## 4. Mesures

Créer la table `_Mesures` et copier les mesures de `mesures_dax.md`.

## 5. Pages du rapport

Règles communes : 5 à 7 visuels par page, cartes KPI en haut à gauche, mêmes segments
(Année, Région) sur chaque page avec synchronisation (Affichage > Synchroniser les segments),
titres formulés comme des messages.

### Page 1 - Vue stratégique (Direction générale)

| Visuel | Champs |
|---|---|
| 4 cartes KPI | Conso MWh, Variation %, CA estimé M FCFA, SAIDI (couleur : mesures `Couleur ...`) |
| Graphique en courbes | Axe : Dim_Date[nom_mois] ; Valeurs : Conso MWh et Conso N-1 ; titre : `Titre variation` |
| Carte (bulles) | Latitude/Longitude de Dim_Zone ; taille : Conso MWh ; info-bulle : SAIDI, Variation % |
| Histogramme groupé | Axe : Dim_Region[nom_region] ; Valeurs : CA estimé M FCFA, CA N-1 M FCFA |
| Segments | Dim_Date[annee] (sélection unique, 2025 par défaut), Dim_Region[nom_region] |

### Page 2 - Vue tactique (Commercial et Technique)

| Visuel | Champs |
|---|---|
| Courbes (profil de charge) | Axe : Dim_Temps[libelle] ; Valeurs : Conso kWh ; Légende : Dim_TypeClient[segment] ; titre : `Titre pointe` |
| Histogramme empilé 100 % | Axe : Dim_TypeClient[segment] ; Valeurs : Conso MWh ; Légende : Dim_Temps[tranche_horaire] |
| Nuage de points (effet météo) | Axe X : Température moyenne ; Axe Y : Conso moyenne par client kWh/jour ; Détails : Dim_Date[date] ; Légende : segment |
| Tableau (classement des zones) | Dim_Zone[quartier], Nb coupures, SAIDI, SAIFI, CAIDI min ; tri par SAIDI décroissant ; barres de données sur SAIDI |
| Carte KPI | Part HC % (couleur `Couleur Part HC`) |
| Segments | Année, Région, Dim_Date[jour_ouvre] |

### Page 3 - Vue opérationnelle (Contrôle des pertes)

| Visuel | Champs |
|---|---|
| Cartes KPI | Compteurs suspects, Taux compteurs suspects %, kWh manquants estimés |
| Tableau des suspects | Compteurs_Suspects : id_compteur, nom_client, segment, quartier, debut_semaine, kwh_semaine, kwh_attendus, baisse_pct ; filtre visuel rang_alerte = 1 |
| Courbe d'historique | Conso_Hebdo : Axe debut_semaine ; Valeurs kwh_sem (filtré par le compteur sélectionné) |
| Segments | Dim_Zone[quartier], Dim_TypeClient[segment] |

**Extraction (drill-through) vers la courbe de charge** : créer une page masquée
« Courbe de charge » ; y placer dans « Champs d'extraction » `Dim_Client[code_client]` ;
ajouter un graphique en courbes (Axe : Dim_Date[date] puis Dim_Temps[libelle] ; Valeurs : Conso kWh),
une carte « nom du client » et un tableau des statuts (Dim_Compteur : statut, date_debut, date_fin).
Sur la page 3, clic droit sur un compteur suspect > Extraire > Courbe de charge.

## 6. Enregistrer

Fichier > Enregistrer sous > `SmartGrid.pbix`. Les captures des trois pages vont dans le rapport
Word (section 8) et le fichier .pbix dans le dépôt Git (dossier `powerbi/`).
