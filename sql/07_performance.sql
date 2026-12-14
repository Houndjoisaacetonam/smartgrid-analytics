-- =============================================================================
-- [R6] Mesure des gains de performance (EXPLAIN ANALYZE)
-- Même question que R1 (consommation par région, zone et mois 2025 avec ROLLUP),
-- d'abord sur la table de faits détaillée, puis sur la vue matérialisée.
-- =============================================================================

-- [P1] Sans vue matérialisée : lecture de ~8,7 millions de lignes de faits
EXPLAIN (ANALYZE, BUFFERS)
SELECT r.nom_region, z.quartier, d.mois_annee, sum(f.kwh) / 1000 AS conso_mwh
FROM dw.fait_consommation f
JOIN dw.dim_date d   ON d.id_date = f.id_date
JOIN dw.dim_zone z   ON z.id_zone = f.id_zone
JOIN dw.dim_region r ON r.id_region = z.id_region
WHERE d.annee = 2025
GROUP BY ROLLUP (r.nom_region, z.quartier, d.mois_annee);

-- [P2] Avec la vue matérialisée dm.mv_conso_mensuelle (quelques milliers de lignes
--      pré-agrégées par mois, zone et segment)
EXPLAIN (ANALYZE, BUFFERS)
SELECT nom_region, quartier, mois_annee, sum(kwh) / 1000 AS conso_mwh
FROM dm.mv_conso_mensuelle
WHERE annee = 2025
GROUP BY ROLLUP (nom_region, quartier, mois_annee);

-- [P3] Élagage de partitions : filtre direct sur la clé de partition (id_date).
--      Le plan ne parcourt que la partition fait_consommation_2025_03.
EXPLAIN (ANALYZE)
SELECT sum(kwh) FROM dw.fait_consommation
WHERE id_date BETWEEN 20250301 AND 20250331;

-- [P4] Même calcul filtré par une jointure sur dim_date : l'élagage n'est plus
--      décidé à la planification (PostgreSQL parcourt toutes les partitions ou
--      élague à l'exécution selon le plan). Filtrer sur id_date est donc préférable.
EXPLAIN (ANALYZE)
SELECT sum(f.kwh) FROM dw.fait_consommation f JOIN dw.dim_date d ON d.id_date = f.id_date
WHERE d.mois_annee = '2025-03';

-- [P5] Index : retrouver la consommation d'un client (index ix_fc_client)
EXPLAIN (ANALYZE)
SELECT sum(kwh) FROM dw.fait_consommation WHERE id_client = 42;
