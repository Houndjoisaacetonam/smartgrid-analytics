-- =============================================================================
-- SmartGrid Analytics - Zone de préparation (staging)
-- Copie brute des données extraites, avant transformation. Les tables sont
-- UNLOGGED : elles ne passent pas par le journal WAL (chargement plus rapide),
-- ce qui est acceptable puisqu'elles sont rechargées à chaque exécution.
-- =============================================================================
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS dw;
CREATE SCHEMA IF NOT EXISTS dm;

DROP TABLE IF EXISTS staging.stg_zones, staging.stg_types_client, staging.stg_clients,
    staging.stg_compteurs, staging.stg_statuts_compteurs, staging.stg_tarifs, staging.stg_meteo,
    staging.stg_coupures, staging.stg_jours_feries, staging.stg_mesures,
    staging.stg_mesures_propres CASCADE;

CREATE UNLOGGED TABLE staging.stg_zones (
    code_zone text, quartier text, commune text, region text,
    latitude numeric(8,5), longitude numeric(8,5));

CREATE UNLOGGED TABLE staging.stg_types_client (code_type text, segment text);

CREATE UNLOGGED TABLE staging.stg_clients (
    code_client text, nom_client text, code_type text, telephone text,
    code_zone text, date_souscription date);

CREATE UNLOGGED TABLE staging.stg_compteurs (
    id_compteur text, code_client text, code_zone text, modele text,
    date_pose date, puissance_kva integer, statut text);

CREATE UNLOGGED TABLE staging.stg_statuts_compteurs (id_compteur text, statut text, date_effet date);

CREATE UNLOGGED TABLE staging.stg_tarifs (
    code_tarif text, code_type text, libelle text,
    prix_kwh_hp numeric(10,2), prix_kwh_hc numeric(10,2), date_effet date);

CREATE UNLOGGED TABLE staging.stg_meteo (
    region text, date date, heure smallint, temperature numeric(4,1),
    humidite smallint, precipitations_mm numeric(6,1));

CREATE UNLOGGED TABLE staging.stg_coupures (
    id_coupure text, code_zone text, region text, debut timestamp, fin timestamp,
    duree_minutes integer, nb_clients_impactes integer, cause text);

CREATE UNLOGGED TABLE staging.stg_jours_feries (date date, libelle text);

-- mesures telles qu'extraites de Cassandra (aucune correction)
CREATE UNLOGGED TABLE staging.stg_mesures (
    id_compteur text, horodatage timestamp, kwh double precision, tension double precision);

-- mesures après transformation : grille complète, trous interpolés, aberrations corrigées
--   qualite : O = origine, I = interpolée, M = imputée (moyenne), C = valeur aberrante corrigée
CREATE UNLOGGED TABLE staging.stg_mesures_propres (
    id_compteur text, horodatage timestamp, kwh double precision,
    tension double precision, qualite char(1));
