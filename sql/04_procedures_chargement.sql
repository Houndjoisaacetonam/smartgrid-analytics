-- =============================================================================
-- Procédures de chargement de l'entrepôt (appelées par etl/run_etl.py)
-- Ordre : dimensions d'abord, faits ensuite.
-- =============================================================================

-- Jours fériés : mise à jour de dim_date
CREATE OR REPLACE FUNCTION dw.maj_jours_feries() RETURNS integer LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
    UPDATE dw.dim_date d
       SET jour_ferie = true, libelle_ferie = f.libelle, jour_ouvre = false
      FROM staging.stg_jours_feries f
     WHERE d.date = f.date AND NOT d.jour_ferie;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END $$;

-- Dimensions sans historique (type 1 : la dernière valeur écrase la précédente)
CREATE OR REPLACE FUNCTION dw.maj_dimensions_simples() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO dw.dim_region (nom_region)
    SELECT DISTINCT region FROM staging.stg_zones
    ON CONFLICT (nom_region) DO NOTHING;

    INSERT INTO dw.dim_zone (code_zone, quartier, commune, latitude, longitude, id_region)
    SELECT z.code_zone, z.quartier, z.commune, z.latitude, z.longitude, r.id_region
    FROM staging.stg_zones z JOIN dw.dim_region r ON r.nom_region = z.region
    ON CONFLICT (code_zone) DO UPDATE
       SET quartier = EXCLUDED.quartier, commune = EXCLUDED.commune,
           latitude = EXCLUDED.latitude, longitude = EXCLUDED.longitude,
           id_region = EXCLUDED.id_region;

    INSERT INTO dw.dim_type_client (code_type, segment)
    SELECT code_type, segment FROM staging.stg_types_client
    ON CONFLICT (code_type) DO UPDATE SET segment = EXCLUDED.segment;

    INSERT INTO dw.dim_client (code_client, nom_client, telephone_masque, date_souscription, id_type_client)
    SELECT c.code_client, c.nom_client,
           left(c.telephone, 5) || ' ** ** ' || right(c.telephone, 2),
           c.date_souscription, t.id_type_client
    FROM staging.stg_clients c JOIN dw.dim_type_client t ON t.code_type = c.code_type
    ON CONFLICT (code_client) DO UPDATE
       SET nom_client = EXCLUDED.nom_client, telephone_masque = EXCLUDED.telephone_masque,
           id_type_client = EXCLUDED.id_type_client;

    -- météo : catégorie calculée par règle métier
    INSERT INTO dw.dim_meteo (id_region, date, heure, temperature, humidite, precipitations_mm, categorie)
    SELECT r.id_region, m.date, m.heure, m.temperature, m.humidite, m.precipitations_mm,
           CASE WHEN m.precipitations_mm >= 0.5 THEN 'Pluvieux'
                WHEN m.temperature >= 33 THEN 'Très chaud'
                WHEN m.temperature >= 30 THEN 'Chaud'
                WHEN m.humidite < 40 AND extract(month FROM m.date) IN (11, 12, 1, 2) THEN 'Harmattan'
                WHEN m.temperature < 24 THEN 'Frais'
                ELSE 'Doux' END
    FROM staging.stg_meteo m JOIN dw.dim_region r ON r.nom_region = m.region
    ON CONFLICT (id_region, date, heure) DO NOTHING;
END $$;

-- -----------------------------------------------------------------------------
-- SCD de type 2 sur le statut du compteur
-- Pour chaque changement de statut connu jusqu'à p_fin, on ferme la version
-- courante (date_fin = veille du changement, est_courant = false) et on insère
-- une nouvelle version avec une nouvelle clé de substitution.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION dw.maj_dim_compteur(p_fin date) RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
    r record; cur record; n integer := 0;
BEGIN
    FOR r IN
        SELECT s.id_compteur, s.statut, s.date_effet, c.modele, c.date_pose, c.puissance_kva
        FROM staging.stg_statuts_compteurs s
        JOIN staging.stg_compteurs c ON c.id_compteur = s.id_compteur
        WHERE s.date_effet <= p_fin
        ORDER BY s.id_compteur, s.date_effet
    LOOP
        SELECT * INTO cur FROM dw.dim_compteur WHERE id_compteur = r.id_compteur AND est_courant;
        IF NOT FOUND THEN
            INSERT INTO dw.dim_compteur (id_compteur, modele, date_pose, puissance_kva, statut, date_debut)
            VALUES (r.id_compteur, r.modele, r.date_pose, r.puissance_kva, r.statut, r.date_effet);
            n := n + 1;
        ELSIF r.date_effet > cur.date_debut AND r.statut <> cur.statut THEN
            UPDATE dw.dim_compteur
               SET date_fin = r.date_effet - 1, est_courant = false
             WHERE sk_compteur = cur.sk_compteur;
            INSERT INTO dw.dim_compteur (id_compteur, modele, date_pose, puissance_kva, statut, date_debut)
            VALUES (r.id_compteur, r.modele, r.date_pose, r.puissance_kva, r.statut, r.date_effet);
            n := n + 1;
        END IF;
    END LOOP;
    RETURN n;   -- nombre de versions créées
END $$;

-- SCD de type 2 sur le tarif (même principe)
CREATE OR REPLACE FUNCTION dw.maj_dim_tarif(p_fin date) RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
    r record; cur record; n integer := 0;
BEGIN
    FOR r IN SELECT * FROM staging.stg_tarifs WHERE date_effet <= p_fin ORDER BY code_tarif, date_effet
    LOOP
        SELECT * INTO cur FROM dw.dim_tarif WHERE code_tarif = r.code_tarif AND est_courant;
        IF NOT FOUND THEN
            INSERT INTO dw.dim_tarif (code_tarif, code_type, libelle, prix_kwh_hp, prix_kwh_hc, date_effet)
            VALUES (r.code_tarif, r.code_type, r.libelle, r.prix_kwh_hp, r.prix_kwh_hc, r.date_effet);
            n := n + 1;
        ELSIF r.date_effet > cur.date_effet
              AND (r.prix_kwh_hp <> cur.prix_kwh_hp OR r.prix_kwh_hc <> cur.prix_kwh_hc) THEN
            UPDATE dw.dim_tarif SET date_fin = r.date_effet - 1, est_courant = false
             WHERE sk_tarif = cur.sk_tarif;
            INSERT INTO dw.dim_tarif (code_tarif, code_type, libelle, prix_kwh_hp, prix_kwh_hc, date_effet)
            VALUES (r.code_tarif, r.code_type, r.libelle, r.prix_kwh_hp, r.prix_kwh_hc, r.date_effet);
            n := n + 1;
        END IF;
    END LOOP;
    RETURN n;
END $$;

-- -----------------------------------------------------------------------------
-- Chargement des faits de consommation pour une période (idempotent :
-- les lignes de la période sont d'abord supprimées, puis rechargées).
-- Les clés de substitution sont retrouvées par jointure sur les clés naturelles
-- et, pour les SCD 2, sur la date de la mesure.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION dw.charger_faits_consommation(p_debut date, p_fin date)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE n bigint;
BEGIN
    DELETE FROM dw.fait_consommation
     WHERE id_date BETWEEN to_char(p_debut, 'YYYYMMDD')::int AND to_char(p_fin, 'YYYYMMDD')::int;

    INSERT INTO dw.fait_consommation (id_date, id_temps, sk_compteur, id_client, id_zone, sk_tarif,
                                      id_meteo, kwh, montant_estime, est_heure_pleine, qualite)
    SELECT to_char(m.horodatage, 'YYYYMMDD')::int,
           t.id_temps,
           c.sk_compteur,
           cl.id_client,
           z.id_zone,
           tf.sk_tarif,
           me.id_meteo,
           round(m.kwh::numeric, 4),
           round((m.kwh * CASE WHEN t.est_heure_pleine THEN tf.prix_kwh_hp ELSE tf.prix_kwh_hc END)::numeric, 2),
           t.est_heure_pleine,
           m.qualite
    FROM staging.stg_mesures_propres m
    JOIN dw.dim_temps t
      ON t.id_temps = extract(hour FROM m.horodatage)::int * 2 + (extract(minute FROM m.horodatage) >= 30)::int + 1
    JOIN dw.dim_compteur c
      ON c.id_compteur = m.id_compteur AND m.horodatage::date BETWEEN c.date_debut AND c.date_fin
    JOIN staging.stg_compteurs sc ON sc.id_compteur = m.id_compteur
    JOIN dw.dim_client cl        ON cl.code_client = sc.code_client
    JOIN dw.dim_type_client tc   ON tc.id_type_client = cl.id_type_client
    JOIN dw.dim_zone z           ON z.code_zone = sc.code_zone
    JOIN dw.dim_tarif tf
      ON tf.code_type = tc.code_type AND m.horodatage::date BETWEEN tf.date_effet AND tf.date_fin
    LEFT JOIN dw.dim_meteo me
      ON me.id_region = z.id_region AND me.date = m.horodatage::date
     AND me.heure = extract(hour FROM m.horodatage)
    WHERE m.horodatage >= p_debut AND m.horodatage < p_fin + 1;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END $$;

-- Chargement des incidents (coupures) pour une période
CREATE OR REPLACE FUNCTION dw.charger_incidents(p_debut date, p_fin date)
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
    DELETE FROM dw.fait_incidents
     WHERE id_date BETWEEN to_char(p_debut, 'YYYYMMDD')::int AND to_char(p_fin, 'YYYYMMDD')::int;

    INSERT INTO dw.fait_incidents (code_coupure, id_date, id_temps, id_zone, id_meteo, cause,
                                   heure_debut, heure_fin, duree_minutes, nb_clients_impactes,
                                   minutes_clients)
    SELECT s.id_coupure,
           to_char(s.debut, 'YYYYMMDD')::int,
           extract(hour FROM s.debut)::int * 2 + (extract(minute FROM s.debut) >= 30)::int + 1,
           z.id_zone,
           me.id_meteo,
           s.cause, s.debut, s.fin, s.duree_minutes, s.nb_clients_impactes,
           s.duree_minutes * s.nb_clients_impactes
    FROM staging.stg_coupures s
    JOIN dw.dim_zone z ON z.code_zone = s.code_zone
    LEFT JOIN dw.dim_meteo me
      ON me.id_region = z.id_region AND me.date = s.debut::date AND me.heure = extract(hour FROM s.debut)
    WHERE s.debut >= p_debut AND s.debut < p_fin + 1
      AND s.duree_minutes > 0;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END $$;
