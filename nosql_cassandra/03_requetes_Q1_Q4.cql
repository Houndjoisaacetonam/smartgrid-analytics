-- =============================================================================
-- Requêtes Q1 à Q4. Chacune fournit la clé de partition complète : Cassandra
-- sait sur quel nœud lire et ne parcourt qu'une seule partition.
-- =============================================================================
USE smartgrid;

-- Q1 : courbe de charge du compteur CPT-00042 le 12 mars 2025
SELECT horodatage, kwh, tension
FROM mesures_par_compteur_jour
WHERE id_compteur = 'CPT-00042' AND jour = '2025-03-12';

-- Q1 bis : seulement la pointe du soir (filtre sur la clé de clustering)
SELECT horodatage, kwh
FROM mesures_par_compteur_jour
WHERE id_compteur = 'CPT-00042' AND jour = '2025-03-12'
  AND horodatage >= '2025-03-12 18:00:00+0000' AND horodatage < '2025-03-12 23:00:00+0000';

-- Q2 : compteurs du quartier Akpakpa avec leur type de client
SELECT id_compteur, nom_client, type_client, modele, statut
FROM compteurs_par_zone
WHERE code_zone = 'COT-AKP';

-- Q3 : coupures du 23 juillet 2024 dans le Borgou, par ordre chronologique
SELECT heure_debut, quartier, duree_minutes, nb_clients_impactes, cause
FROM coupures_par_region_jour
WHERE region = 'Borgou' AND jour = '2024-07-23';

-- Q4 : consommation journalière du client CLI-00042 en mars 2025
SELECT jour, kwh_total, kwh_hp, kwh_hc, nb_mesures
FROM conso_journaliere_par_client
WHERE code_client = 'CLI-00042' AND mois = '2025-03';

-- Contre-exemple : cette requête est refusée, car elle ne précise pas la clé de
-- partition et obligerait Cassandra à parcourir tout le cluster.
-- SELECT * FROM mesures_par_compteur_jour WHERE kwh > 5;
--   => InvalidRequest: ... use ALLOW FILTERING
