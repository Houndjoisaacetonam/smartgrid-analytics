-- =============================================================================
-- Exemples d'insertions manuelles (cqlsh). Le chargement en masse des données
-- simulées est fait par charger_cassandra.py (requêtes préparées, lots par
-- partition, exécution concurrente).
-- =============================================================================
USE smartgrid;

-- Q1 : trois mesures d'un compteur de test le 15 mars 2025
INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh, tension)
VALUES ('CPT-TEST1', '2025-03-15', '2025-03-15 19:00:00+0000', 0.412, 229.4);
INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh, tension)
VALUES ('CPT-TEST1', '2025-03-15', '2025-03-15 19:30:00+0000', 0.455, 228.1);
INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh, tension)
VALUES ('CPT-TEST1', '2025-03-15', '2025-03-15 20:00:00+0000', 0.430, 227.9);

-- Les lots sont acceptables lorsqu'ils visent UNE seule partition
BEGIN UNLOGGED BATCH
  INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh, tension)
  VALUES ('CPT-TEST1', '2025-03-15', '2025-03-15 20:30:00+0000', 0.401, 228.6);
  INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh, tension)
  VALUES ('CPT-TEST1', '2025-03-15', '2025-03-15 21:00:00+0000', 0.377, 229.0);
APPLY BATCH;

-- Q2 : un compteur dans la zone de test
INSERT INTO compteurs_par_zone (code_zone, id_compteur, quartier, code_client, nom_client,
                                type_client, modele, statut, date_pose)
VALUES ('ZONE-TEST', 'CPT-TEST1', 'Quartier test', 'CLI-TEST1', 'Sèna DOSSOU',
        'Ménage', 'Itron ACE6000', 'ACTIF', '2022-05-10');

-- Q3 : une coupure de test
INSERT INTO coupures_par_region_jour (region, jour, heure_debut, id_coupure, code_zone, quartier,
                                      heure_fin, duree_minutes, nb_clients_impactes, cause)
VALUES ('Région test', '2025-03-15', '2025-03-15 19:42:00+0000', 'COU-TEST1', 'ZONE-TEST',
        'Quartier test', '2025-03-15 20:37:00+0000', 55, 14, 'Surcharge du transformateur');

-- Q4 : agrégat journalier de test
INSERT INTO conso_journaliere_par_client (code_client, mois, jour, id_compteur,
                                          kwh_total, kwh_hp, kwh_hc, nb_mesures)
VALUES ('CLI-TEST1', '2025-03', '2025-03-15', 'CPT-TEST1', 7.84, 6.12, 1.72, 48);

-- Une mesure peut aussi recevoir une durée de vie (TTL, en secondes), utile pour
-- purger automatiquement le détail brut après deux ans :
INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh, tension)
VALUES ('CPT-TEST1', '2025-03-15', '2025-03-15 21:30:00+0000', 0.352, 229.2)
USING TTL 63072000;

-- Nettoyage des lignes de test
DELETE FROM mesures_par_compteur_jour WHERE id_compteur = 'CPT-TEST1' AND jour = '2025-03-15';
DELETE FROM compteurs_par_zone WHERE code_zone = 'ZONE-TEST';
DELETE FROM coupures_par_region_jour WHERE region = 'Région test' AND jour = '2025-03-15';
DELETE FROM conso_journaliere_par_client WHERE code_client = 'CLI-TEST1' AND mois = '2025-03';
