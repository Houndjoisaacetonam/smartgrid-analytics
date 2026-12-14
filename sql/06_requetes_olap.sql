-- =============================================================================
-- Partie D - Analyse OLAP en SQL sur l'entrepôt
-- Chaque requête est précédée d'un repère « -- [Rn] » utilisé par le notebook.
-- =============================================================================

-- [R1] Consommation par région, zone et mois (2025) avec sous-totaux et total
--      général (ROLLUP). GROUPING() distingue les lignes de sous-total.
SELECT CASE WHEN GROUPING(r.nom_region) = 1 THEN 'TOTAL GÉNÉRAL' ELSE r.nom_region END AS region,
       CASE WHEN GROUPING(r.nom_region) = 1 THEN ''
            WHEN GROUPING(z.quartier) = 1 THEN 'Sous-total région' ELSE z.quartier END   AS zone,
       CASE WHEN GROUPING(d.mois_annee) = 1 AND GROUPING(z.quartier) = 0 THEN 'Total zone'
            WHEN GROUPING(d.mois_annee) = 1 THEN '' ELSE d.mois_annee END              AS mois,
       round(sum(f.kwh) / 1000, 2) AS conso_mwh
FROM dw.fait_consommation f
JOIN dw.dim_date d   ON d.id_date = f.id_date
JOIN dw.dim_zone z   ON z.id_zone = f.id_zone
JOIN dw.dim_region r ON r.id_region = z.id_region
WHERE d.annee = 2025
GROUP BY ROLLUP (r.nom_region, z.quartier, d.mois_annee)
ORDER BY r.nom_region NULLS LAST, z.quartier NULLS LAST, d.mois_annee NULLS LAST;

-- [R2] Croisement segment x tranche horaire (CUBE) en 2025.
--      Les tranches n'ont pas la même durée : on compare donc aussi la puissance
--      moyenne appelée (kWh par heure de tranche), qui montre où est la pointe.
SELECT coalesce(tc.segment, 'Tous segments')      AS segment,
       coalesce(t.tranche_horaire, 'Toute la journée') AS tranche,
       round(sum(f.kwh) / 1000, 1)                AS conso_mwh,
       round(100 * sum(f.kwh) / sum(sum(f.kwh)) OVER (PARTITION BY GROUPING(tc.segment), tc.segment,
                                                      GROUPING(t.tranche_horaire)), 1) AS part_pct,
       round(sum(f.kwh) / (count(DISTINCT f.id_temps) / 2.0) / count(DISTINCT f.id_date), 1)
                                                  AS kw_moyens_appeles
FROM dw.fait_consommation f
JOIN dw.dim_temps t        ON t.id_temps = f.id_temps
JOIN dw.dim_client c       ON c.id_client = f.id_client
JOIN dw.dim_type_client tc ON tc.id_type_client = c.id_type_client
WHERE f.id_date BETWEEN 20250101 AND 20251231
GROUP BY CUBE (tc.segment, t.tranche_horaire)
ORDER BY GROUPING(tc.segment), tc.segment, GROUPING(t.tranche_horaire), min(t.ordre_tranche);

-- [R3] Corrélation entre température et consommation, par segment (CORR).
--      Niveau journalier : consommation moyenne par compteur et température
--      moyenne du jour, par région. REGR_SLOPE donne les kWh gagnés par °C.
SELECT segment,
       round(corr(kwh_par_compteur, temperature_moy)::numeric, 3)       AS correlation,
       round(regr_slope(kwh_par_compteur, temperature_moy)::numeric, 3) AS kwh_par_degre,
       round((100 * regr_slope(kwh_par_compteur, temperature_moy) / avg(kwh_par_compteur))::numeric, 1)
                                                                        AS variation_pct_par_degre,
       round(avg(kwh_par_compteur)::numeric, 1)                         AS kwh_jour_moyen,
       count(*)                                                         AS nb_observations
FROM dm.mv_meteo_conso_jour
WHERE jour_ouvre
GROUP BY segment
ORDER BY correlation DESC;

-- [R4] Les 5 zones les plus touchées par les coupures dans chaque région (2025),
--      classées par minutes-clients perdues (numérateur du SAIDI).
WITH zones AS (
    SELECT r.nom_region, z.quartier,
           count(*)                         AS nb_coupures,
           sum(i.minutes_clients)           AS minutes_clients,
           round(avg(i.duree_minutes))      AS duree_moyenne_min,
           RANK() OVER (PARTITION BY r.nom_region ORDER BY sum(i.minutes_clients) DESC) AS rang
    FROM dw.fait_incidents i
    JOIN dw.dim_zone z   ON z.id_zone = i.id_zone
    JOIN dw.dim_region r ON r.id_region = z.id_region
    WHERE i.id_date BETWEEN 20250101 AND 20251231
    GROUP BY r.nom_region, z.quartier
)
SELECT * FROM zones WHERE rang <= 5 ORDER BY nom_region, rang;

-- [R5] Détection d'anomalies : compteurs dont la consommation hebdomadaire chute
--      de plus de 70 % par rapport à leur moyenne glissante sur 4 semaines.
--      (même logique que la vue dm.mv_compteurs_suspects, écrite ici en entier)
WITH hebdo AS (
    SELECT c.id_compteur, d.id_semaine, min(d.date) AS debut_semaine,
           sum(f.kwh) AS kwh_sem, count(*) AS nb_demi_heures,
           sum(f.kwh) / count(*) AS kwh_moyen
    FROM dw.fait_consommation f
    JOIN dw.dim_date d     USING (id_date)
    JOIN dw.dim_compteur c ON c.sk_compteur = f.sk_compteur
    GROUP BY c.id_compteur, d.id_semaine
), glissant AS (
    SELECT *, avg(kwh_moyen) OVER (PARTITION BY id_compteur ORDER BY id_semaine
                                   ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS moy_4s,
              count(*)       OVER (PARTITION BY id_compteur ORDER BY id_semaine
                                   ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS nb_ref
    FROM hebdo
    WHERE nb_demi_heures >= 96
)
SELECT id_compteur, id_semaine, debut_semaine, round(kwh_sem::numeric, 1) AS kwh_semaine,
       round((moy_4s * nb_demi_heures)::numeric, 1) AS kwh_attendus,
       round((100 * (1 - kwh_moyen / moy_4s))::numeric, 1) AS baisse_pct
FROM glissant
WHERE nb_ref = 4 AND kwh_moyen < 0.3 * moy_4s
ORDER BY id_compteur, id_semaine;

-- [R6] voir sql/07_performance.sql (EXPLAIN ANALYZE avec et sans vue matérialisée)
