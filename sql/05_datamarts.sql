-- =============================================================================
-- Magasins de données (schéma dm) : vues matérialisées par domaine métier
--   Commercial : consommation mensuelle, profil horaire, effet météo
--   Technique  : qualité de service, consommation hebdomadaire et compteurs suspects
-- Elles sont rafraîchies par l'ETL à la fin de chaque exécution réussie.
-- =============================================================================
CREATE SCHEMA IF NOT EXISTS dm;
DROP MATERIALIZED VIEW IF EXISTS dm.mv_compteurs_suspects, dm.mv_conso_hebdo_compteur,
    dm.mv_qualite_service, dm.mv_meteo_conso_jour, dm.mv_profil_horaire,
    dm.mv_conso_mensuelle CASCADE;

-- ---------------------------------------------------------------- Commercial
CREATE MATERIALIZED VIEW dm.mv_conso_mensuelle AS
SELECT d.annee, d.mois, d.mois_annee,
       r.nom_region, z.commune, z.quartier, z.id_zone,
       tc.segment,
       sum(f.kwh)                                   AS kwh,
       sum(f.kwh) FILTER (WHERE f.est_heure_pleine)     AS kwh_hp,
       sum(f.kwh) FILTER (WHERE NOT f.est_heure_pleine) AS kwh_hc,
       sum(f.montant_estime)                        AS montant_fcfa,
       count(DISTINCT f.id_client)                  AS nb_clients
FROM dw.fait_consommation f
JOIN dw.dim_date d         ON d.id_date = f.id_date
JOIN dw.dim_zone z         ON z.id_zone = f.id_zone
JOIN dw.dim_region r       ON r.id_region = z.id_region
JOIN dw.dim_client c       ON c.id_client = f.id_client
JOIN dw.dim_type_client tc ON tc.id_type_client = c.id_type_client
GROUP BY d.annee, d.mois, d.mois_annee, r.nom_region, z.commune, z.quartier, z.id_zone, tc.segment;
CREATE INDEX ON dm.mv_conso_mensuelle (annee, mois);

-- profil de charge moyen : kWh moyens par demi-heure et par jour, selon le segment
CREATE MATERIALIZED VIEW dm.mv_profil_horaire AS
SELECT d.annee, tc.segment, d.jour_ouvre, t.id_temps, t.libelle, t.tranche_horaire, t.ordre_tranche,
       sum(f.kwh)                       AS kwh,
       count(DISTINCT f.id_date)        AS nb_jours,
       sum(f.kwh) / count(DISTINCT f.id_date) AS kwh_moyen_par_jour
FROM dw.fait_consommation f
JOIN dw.dim_date d         ON d.id_date = f.id_date
JOIN dw.dim_temps t        ON t.id_temps = f.id_temps
JOIN dw.dim_client c       ON c.id_client = f.id_client
JOIN dw.dim_type_client tc ON tc.id_type_client = c.id_type_client
GROUP BY d.annee, tc.segment, d.jour_ouvre, t.id_temps, t.libelle, t.tranche_horaire, t.ordre_tranche;

-- consommation journalière moyenne par compteur, segment et région, avec la météo du jour
CREATE MATERIALIZED VIEW dm.mv_meteo_conso_jour AS
WITH conso AS (
    SELECT f.id_date, z.id_region, tc.segment,
           sum(f.kwh) / count(DISTINCT f.sk_compteur) AS kwh_par_compteur
    FROM dw.fait_consommation f
    JOIN dw.dim_zone z         ON z.id_zone = f.id_zone
    JOIN dw.dim_client c       ON c.id_client = f.id_client
    JOIN dw.dim_type_client tc ON tc.id_type_client = c.id_type_client
    GROUP BY f.id_date, z.id_region, tc.segment
), meteo AS (
    SELECT to_char(m.date, 'YYYYMMDD')::int AS id_date, m.id_region,
           avg(m.temperature) AS temperature_moy, max(m.temperature) AS temperature_max,
           sum(m.precipitations_mm) AS pluie_mm
    FROM dw.dim_meteo m GROUP BY m.date, m.id_region
)
SELECT c.id_date, d.date, d.annee, d.mois, d.jour_ouvre, r.nom_region, c.segment,
       c.kwh_par_compteur, m.temperature_moy, m.temperature_max, m.pluie_mm
FROM conso c
JOIN meteo m       ON m.id_date = c.id_date AND m.id_region = c.id_region
JOIN dw.dim_date d ON d.id_date = c.id_date
JOIN dw.dim_region r ON r.id_region = c.id_region;

-- ---------------------------------------------------------------- Technique
CREATE MATERIALIZED VIEW dm.mv_qualite_service AS
WITH clients_zone AS (       -- clients raccordés (ayant consommé) par zone et par mois
    SELECT d.annee, d.mois, f.id_zone, count(DISTINCT f.id_client) AS nb_clients
    FROM dw.fait_consommation f JOIN dw.dim_date d ON d.id_date = f.id_date
    GROUP BY d.annee, d.mois, f.id_zone
), incidents AS (
    SELECT d.annee, d.mois, i.id_zone,
           count(*)                   AS nb_coupures,
           sum(i.duree_minutes)       AS duree_totale_min,
           sum(i.minutes_clients)     AS minutes_clients,
           sum(i.nb_clients_impactes) AS clients_impactes
    FROM dw.fait_incidents i JOIN dw.dim_date d ON d.id_date = i.id_date
    GROUP BY d.annee, d.mois, i.id_zone
)
SELECT cz.annee, cz.mois, r.nom_region, z.commune, z.quartier, z.id_zone, cz.nb_clients,
       coalesce(i.nb_coupures, 0)      AS nb_coupures,
       coalesce(i.duree_totale_min, 0) AS duree_totale_min,
       coalesce(i.minutes_clients, 0)  AS minutes_clients,
       coalesce(i.clients_impactes, 0) AS clients_impactes
FROM clients_zone cz
LEFT JOIN incidents i ON i.annee = cz.annee AND i.mois = cz.mois AND i.id_zone = cz.id_zone
JOIN dw.dim_zone z   ON z.id_zone = cz.id_zone
JOIN dw.dim_region r ON r.id_region = z.id_region;

-- consommation hebdomadaire par compteur (base de la détection d'anomalies)
CREATE MATERIALIZED VIEW dm.mv_conso_hebdo_compteur AS
SELECT c.id_compteur, f.id_client, f.id_zone, d.id_semaine,
       min(d.date)       AS debut_semaine,
       sum(f.kwh)        AS kwh_sem,
       count(*)          AS nb_demi_heures,
       sum(f.kwh) / count(*) AS kwh_moyen_demi_heure
FROM dw.fait_consommation f
JOIN dw.dim_date d     ON d.id_date = f.id_date
JOIN dw.dim_compteur c ON c.sk_compteur = f.sk_compteur
GROUP BY c.id_compteur, f.id_client, f.id_zone, d.id_semaine;
CREATE INDEX ON dm.mv_conso_hebdo_compteur (id_compteur, id_semaine);

-- compteurs suspects : semaine dont la consommation chute de plus de 70 % par rapport
-- à la moyenne des 4 semaines précédentes (moyenne par demi-heure, pour ne pas
-- confondre une semaine incomplète avec une chute)
CREATE MATERIALIZED VIEW dm.mv_compteurs_suspects AS
WITH glissant AS (
    SELECT h.*,
           avg(kwh_moyen_demi_heure) OVER (PARTITION BY id_compteur ORDER BY id_semaine
                                           ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS moy_4s,
           count(*) OVER (PARTITION BY id_compteur ORDER BY id_semaine
                          ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS nb_sem_ref
    FROM dm.mv_conso_hebdo_compteur h
    WHERE nb_demi_heures >= 96             -- au moins 2 jours de mesures dans la semaine
), alertes AS (
    SELECT *, 1 - kwh_moyen_demi_heure / nullif(moy_4s, 0) AS baisse
    FROM glissant
    WHERE nb_sem_ref = 4 AND kwh_moyen_demi_heure < 0.3 * moy_4s
)
SELECT a.id_compteur, a.id_client, a.id_zone, cl.code_client, cl.nom_client, tc.segment, z.quartier, z.commune,
       r.nom_region, a.id_semaine, a.debut_semaine,
       round(a.kwh_sem::numeric, 2) AS kwh_semaine,
       round((a.moy_4s * a.nb_demi_heures)::numeric, 2) AS kwh_attendus,
       round(a.baisse::numeric * 100, 1) AS baisse_pct,
       row_number() OVER (PARTITION BY a.id_compteur ORDER BY a.id_semaine) AS rang_alerte
FROM alertes a
JOIN dw.dim_client cl      ON cl.id_client = a.id_client
JOIN dw.dim_type_client tc ON tc.id_type_client = cl.id_type_client
JOIN dw.dim_zone z         ON z.id_zone = a.id_zone
JOIN dw.dim_region r       ON r.id_region = z.id_region;
