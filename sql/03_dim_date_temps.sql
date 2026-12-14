-- =============================================================================
-- Génération des dimensions Date (2023-2026) et Temps (48 demi-heures)
-- Les jours fériés sont ajoutés ensuite par l'ETL à partir du référentiel
-- referentiels/jours_feries_benin.csv (voir dw.maj_jours_feries).
-- =============================================================================
INSERT INTO dw.dim_date (id_date, date, jour, jour_semaine, nom_jour, semaine, annee_iso, id_semaine,
                         mois, nom_mois, mois_annee, trimestre, annee, saison, jour_ouvre)
SELECT to_char(d, 'YYYYMMDD')::int,
       d,
       extract(day FROM d),
       extract(isodow FROM d),
       (ARRAY['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche'])[extract(isodow FROM d)],
       extract(week FROM d),
       extract(isoyear FROM d),
       extract(isoyear FROM d) * 100 + extract(week FROM d),
       extract(month FROM d),
       (ARRAY['Janvier','Février','Mars','Avril','Mai','Juin','Juillet','Août','Septembre',
              'Octobre','Novembre','Décembre'])[extract(month FROM d)],
       to_char(d, 'YYYY-MM'),
       extract(quarter FROM d),
       extract(year FROM d),
       CASE WHEN extract(month FROM d) IN (12, 1, 2, 3) THEN 'Grande saison sèche'
            WHEN extract(month FROM d) IN (4, 5, 6, 7)  THEN 'Grande saison des pluies'
            WHEN extract(month FROM d) = 8              THEN 'Petite saison sèche'
            ELSE 'Petite saison des pluies' END,
       extract(isodow FROM d) < 6
FROM generate_series(DATE '2023-01-01', DATE '2026-12-31', interval '1 day') AS g(d);

-- 48 demi-heures ; heures creuses de 22 h à 6 h
INSERT INTO dw.dim_temps (id_temps, heure_debut, heure_fin, heure, libelle, tranche_horaire,
                          ordre_tranche, est_heure_pleine, periode_tarifaire)
SELECT n + 1,
       make_time(n / 2, (n % 2) * 30, 0),
       make_time(n / 2, (n % 2) * 30, 0) + interval '30 minutes',
       n / 2,
       to_char(make_time(n / 2, (n % 2) * 30, 0), 'HH24:MI') || '-' ||
       CASE WHEN n = 47 THEN '24:00'
            ELSE to_char(make_time(n / 2, (n % 2) * 30, 0) + interval '30 minutes', 'HH24:MI') END,
       CASE WHEN n < 12 THEN 'Nuit' WHEN n < 24 THEN 'Matin' WHEN n < 36 THEN 'Après-midi'
            WHEN n < 44 THEN 'Pointe soir' ELSE 'Soirée' END,
       CASE WHEN n < 12 THEN 1 WHEN n < 24 THEN 2 WHEN n < 36 THEN 3 WHEN n < 44 THEN 4 ELSE 5 END,
       n BETWEEN 12 AND 43,
       CASE WHEN n BETWEEN 12 AND 43 THEN 'HP' ELSE 'HC' END
FROM generate_series(0, 47) AS g(n);
