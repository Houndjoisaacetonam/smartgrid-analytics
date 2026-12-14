# Dictionnaire de données de l'entrepôt (schéma dw)

Conventions : `id_*` = clé technique stable, `sk_*` = clé de substitution d'une dimension à
historique (SCD 2), `code_*` = clé naturelle venant de la source. Montants en FCFA, énergie en kWh.

## Fait_Consommation (dw.fait_consommation)
Snapshot périodique. Grain : la consommation d'un compteur pendant une demi-heure.
Partitionnée par mois (`PARTITION BY RANGE (id_date)`), clé primaire (sk_compteur, id_date, id_temps).

| Colonne | Type | Description | Règle / source |
|---|---|---|---|
| id_date | integer | Jour de la mesure (AAAAMMJJ) | FK Dim_Date, clé de partition |
| id_temps | smallint | Demi-heure de la journée (1 à 48) | FK Dim_Temps, calculée depuis l'horodatage |
| sk_compteur | integer | Version du compteur valable à la date de la mesure | FK Dim_Compteur (SCD 2) |
| id_client | integer | Client titulaire du compteur | FK Dim_Client |
| id_zone | integer | Quartier du compteur | FK Dim_Zone |
| sk_tarif | integer | Version du tarif valable à la date de la mesure | FK Dim_Tarif (SCD 2) |
| id_meteo | integer | Météo de la région à l'heure de la mesure | FK Dim_Meteo (région x date x heure) |
| kwh | numeric(10,4) | Énergie consommée pendant la demi-heure | mesure additive |
| montant_estime | numeric(12,2) | kwh x prix HP ou HC du tarif en vigueur | mesure additive |
| est_heure_pleine | boolean | Vrai de 6 h à 22 h | indicateur, sert au calcul de la part HC |
| qualite | char(1) | O origine, I interpolée, M imputée, C aberrante corrigée | traçabilité de l'ETL |

## Fait_Incidents (dw.fait_incidents)
Table de faits transactionnelle. Grain : une coupure dans une zone.

| Colonne | Type | Description |
|---|---|---|
| id_incident | serial | Clé technique |
| code_coupure | varchar(12) | Identifiant source de la coupure (dimension dégénérée) |
| id_date, id_temps | integer, smallint | Jour et demi-heure du début de la coupure |
| id_zone | integer | Zone coupée |
| id_meteo | integer | Météo au début de la coupure |
| cause | varchar(40) | Surcharge, intempéries, défaut de câble, maintenance, délestage |
| heure_debut, heure_fin | timestamp | Début et fin |
| duree_minutes | integer | Mesure : durée de l'interruption |
| nb_clients_impactes | integer | Mesure : clients privés de courant (numérateur du SAIFI) |
| minutes_clients | integer | Mesure : durée x clients (numérateur du SAIDI) |

## Dim_Date (dw.dim_date)
Générée par script SQL du 01/01/2023 au 31/12/2026. Jours fériés béninois ajoutés par l'ETL.
Colonnes : id_date (AAAAMMJJ), date, jour, jour_semaine (1 = lundi), nom_jour, semaine (ISO),
annee_iso, id_semaine (annee_iso x 100 + semaine), mois, nom_mois, mois_annee (AAAA-MM),
trimestre, annee, saison (grande et petite saisons sèches et des pluies du sud du Bénin),
jour_ouvre, jour_ferie, libelle_ferie.

## Dim_Temps (dw.dim_temps)
48 lignes, une par demi-heure. Colonnes : id_temps, heure_debut, heure_fin, heure, libelle
(ex. 19:30-20:00), tranche_horaire (Nuit 0-6 h, Matin 6-12 h, Après-midi 12-18 h, Pointe soir
18-22 h, Soirée 22-24 h), ordre_tranche, est_heure_pleine, periode_tarifaire (HP / HC).

## Dim_Compteur (dw.dim_compteur) - SCD type 2 sur le statut
| Colonne | Description |
|---|---|
| sk_compteur | Clé de substitution (une par version) |
| id_compteur | Numéro du compteur (clé naturelle) |
| modele, date_pose, puissance_kva | Attributs descriptifs |
| statut | ACTIF, EN_MAINTENANCE, SOUS_SURVEILLANCE (attribut historisé) |
| date_debut, date_fin | Période de validité de la version (9999-12-31 pour la version courante) |
| est_courant | Vrai pour la version en vigueur (index unique partiel) |

## Dim_Client (dw.dim_client) -> Dim_TypeClient (dw.dim_type_client)
Dim_Client : id_client, code_client, nom_client, telephone_masque (seuls les 5 premiers et les
2 derniers caractères sont conservés), date_souscription, id_type_client.
Dim_TypeClient : id_type_client, code_type (MEN, COM, IND, ADM), segment (Ménage, Commerce,
Industrie, Administration).

## Dim_Zone (dw.dim_zone) -> Dim_Region (dw.dim_region)
Dim_Zone : id_zone, code_zone, quartier, commune, latitude, longitude (approximatives),
id_region. Dim_Region : id_region, nom_region (département : Littoral, Ouémé, Atlantique,
Borgou), pays. Hiérarchie : quartier -> commune -> région.

## Dim_Tarif (dw.dim_tarif) - SCD type 2
sk_tarif, code_tarif, code_type, libelle, prix_kwh_hp, prix_kwh_hc (FCFA/kWh), date_effet,
date_fin, est_courant. Hausse au 01/07/2025 : chaque tarif a deux versions.

## Dim_Meteo (dw.dim_meteo)
Une ligne par région, date et heure. id_meteo, id_region, date, heure, temperature (°C),
humidite (%), precipitations_mm, categorie (Pluvieux si pluie >= 0,5 mm ; sinon Très chaud
>= 33 °C ; Chaud >= 30 °C ; Harmattan si humidité < 40 % de novembre à février ; Frais < 24 °C ;
Doux sinon).

## Tables de pilotage
- dw.etl_log : une ligne par exécution (période chargée, volumes, statut SUCCES / ECHEC /
  EN_COURS, message). `date_fin_chargee` de la dernière exécution réussie sert de filigrane.
- dw.controle_qualite : résultat de chaque contrôle qualité d'une exécution.

## Magasins de données (schéma dm, vues matérialisées)
| Vue | Domaine | Grain |
|---|---|---|
| mv_conso_mensuelle | Commercial | mois x zone x segment |
| mv_profil_horaire | Commercial | année x segment x jour ouvré x demi-heure |
| mv_meteo_conso_jour | Commercial | jour x région x segment |
| mv_qualite_service | Technique | mois x zone |
| mv_conso_hebdo_compteur | Technique | compteur x semaine |
| mv_compteurs_suspects | Contrôle des pertes | compteur x semaine en alerte |
