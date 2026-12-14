-- =============================================================================
-- SmartGrid Analytics - Entrepôt de données (schéma dw) - modèle en flocon
--   Faits    : fait_consommation (snapshot périodique, grain = compteur x demi-heure)
--              fait_incidents    (transactionnelle, grain = une coupure)
--   Flocons  : dim_client -> dim_type_client ; dim_zone -> dim_region ;
--              dim_meteo -> dim_region
--   SCD 2    : dim_compteur (statut), dim_tarif (prix)
-- Le script est rejouable : il supprime puis recrée l'entrepôt.
-- =============================================================================
CREATE SCHEMA IF NOT EXISTS dw;
DROP SCHEMA IF EXISTS dm CASCADE;
CREATE SCHEMA dm;

DROP TABLE IF EXISTS dw.fait_consommation, dw.fait_incidents, dw.dim_meteo, dw.dim_compteur,
    dw.dim_tarif, dw.dim_client, dw.dim_type_client, dw.dim_zone, dw.dim_region,
    dw.dim_temps, dw.dim_date, dw.controle_qualite, dw.etl_log CASCADE;

-- -----------------------------------------------------------------------------
-- Dimensions de temps
-- -----------------------------------------------------------------------------
CREATE TABLE dw.dim_date (
    id_date         integer PRIMARY KEY,          -- AAAAMMJJ, clé « intelligente » lisible
    date            date NOT NULL UNIQUE,
    jour            smallint NOT NULL,            -- 1 à 31
    jour_semaine    smallint NOT NULL,            -- 1 = lundi ... 7 = dimanche
    nom_jour        varchar(10) NOT NULL,
    semaine         smallint NOT NULL,            -- semaine ISO
    annee_iso       smallint NOT NULL,
    id_semaine      integer NOT NULL,             -- annee_iso * 100 + semaine (tri continu)
    mois            smallint NOT NULL,
    nom_mois        varchar(10) NOT NULL,
    mois_annee      char(7) NOT NULL,             -- AAAA-MM
    trimestre       smallint NOT NULL,
    annee           smallint NOT NULL,
    saison          varchar(30) NOT NULL,         -- saisons climatiques du sud du Bénin
    jour_ouvre      boolean NOT NULL,
    jour_ferie      boolean NOT NULL DEFAULT false,
    libelle_ferie   varchar(60)
);

CREATE TABLE dw.dim_temps (
    id_temps          smallint PRIMARY KEY,       -- 1 à 48
    heure_debut       time NOT NULL,
    heure_fin         time NOT NULL,
    heure             smallint NOT NULL,
    libelle           varchar(15) NOT NULL,       -- ex. 19:30-20:00
    tranche_horaire   varchar(20) NOT NULL,       -- Nuit, Matin, Après-midi, Pointe soir, Soirée
    ordre_tranche     smallint NOT NULL,
    est_heure_pleine  boolean NOT NULL,
    periode_tarifaire char(2) NOT NULL            -- HP / HC
);

-- -----------------------------------------------------------------------------
-- Géographie (flocon : zone -> région)
-- -----------------------------------------------------------------------------
CREATE TABLE dw.dim_region (
    id_region    serial PRIMARY KEY,
    nom_region   varchar(40) NOT NULL UNIQUE,     -- département
    pays         varchar(20) NOT NULL DEFAULT 'Bénin'
);

CREATE TABLE dw.dim_zone (
    id_zone      serial PRIMARY KEY,
    code_zone    varchar(10) NOT NULL UNIQUE,     -- clé naturelle
    quartier     varchar(40) NOT NULL,
    commune      varchar(40) NOT NULL,
    latitude     numeric(8,5),
    longitude    numeric(8,5),
    id_region    integer NOT NULL REFERENCES dw.dim_region(id_region)
);

-- -----------------------------------------------------------------------------
-- Clientèle (flocon : client -> type de client)
-- -----------------------------------------------------------------------------
CREATE TABLE dw.dim_type_client (
    id_type_client  serial PRIMARY KEY,
    code_type       varchar(3) NOT NULL UNIQUE,
    segment         varchar(20) NOT NULL
);

CREATE TABLE dw.dim_client (
    id_client          serial PRIMARY KEY,
    code_client        varchar(12) NOT NULL UNIQUE,
    nom_client         varchar(80) NOT NULL,
    telephone_masque   varchar(20),               -- donnée personnelle : masquée dès l'entrepôt
    date_souscription  date,
    id_type_client     integer NOT NULL REFERENCES dw.dim_type_client(id_type_client)
);

-- -----------------------------------------------------------------------------
-- Dimensions à évolution lente de type 2
-- -----------------------------------------------------------------------------
CREATE TABLE dw.dim_compteur (
    sk_compteur    serial PRIMARY KEY,            -- clé de substitution
    id_compteur    varchar(12) NOT NULL,          -- clé naturelle (source)
    modele         varchar(30) NOT NULL,
    date_pose      date NOT NULL,
    puissance_kva  integer NOT NULL,
    statut         varchar(20) NOT NULL,          -- attribut historisé
    date_debut     date NOT NULL,
    date_fin       date NOT NULL DEFAULT DATE '9999-12-31',
    est_courant    boolean NOT NULL DEFAULT true,
    UNIQUE (id_compteur, date_debut)
);
CREATE UNIQUE INDEX ux_compteur_courant ON dw.dim_compteur(id_compteur) WHERE est_courant;

CREATE TABLE dw.dim_tarif (
    sk_tarif       serial PRIMARY KEY,
    code_tarif     varchar(10) NOT NULL,
    code_type      varchar(3) NOT NULL,
    libelle        varchar(60) NOT NULL,
    prix_kwh_hp    numeric(10,2) NOT NULL,        -- FCFA par kWh en heures pleines
    prix_kwh_hc    numeric(10,2) NOT NULL,        -- FCFA par kWh en heures creuses
    date_effet     date NOT NULL,                 -- début de validité
    date_fin       date NOT NULL DEFAULT DATE '9999-12-31',
    est_courant    boolean NOT NULL DEFAULT true,
    UNIQUE (code_tarif, date_effet)
);
CREATE UNIQUE INDEX ux_tarif_courant ON dw.dim_tarif(code_tarif) WHERE est_courant;

-- -----------------------------------------------------------------------------
-- Météo horaire, rattachée par région, date et heure
-- -----------------------------------------------------------------------------
CREATE TABLE dw.dim_meteo (
    id_meteo           serial PRIMARY KEY,
    id_region          integer NOT NULL REFERENCES dw.dim_region(id_region),
    date               date NOT NULL,
    heure              smallint NOT NULL,
    temperature        numeric(4,1),
    humidite           smallint,
    precipitations_mm  numeric(6,1),
    categorie          varchar(20),               -- Pluvieux, Très chaud, Chaud, Harmattan, Doux
    UNIQUE (id_region, date, heure)
);

-- -----------------------------------------------------------------------------
-- Fait_Consommation : snapshot périodique, une ligne = un compteur x une demi-heure
-- Partitionnée par mois (plages de id_date).
-- -----------------------------------------------------------------------------
CREATE TABLE dw.fait_consommation (
    id_date           integer  NOT NULL REFERENCES dw.dim_date(id_date),
    id_temps          smallint NOT NULL REFERENCES dw.dim_temps(id_temps),
    sk_compteur       integer  NOT NULL REFERENCES dw.dim_compteur(sk_compteur),
    id_client         integer  NOT NULL REFERENCES dw.dim_client(id_client),
    id_zone           integer  NOT NULL REFERENCES dw.dim_zone(id_zone),
    sk_tarif          integer  NOT NULL REFERENCES dw.dim_tarif(sk_tarif),
    id_meteo          integer           REFERENCES dw.dim_meteo(id_meteo),
    kwh               numeric(10,4) NOT NULL,          -- mesure additive
    montant_estime    numeric(12,2) NOT NULL,          -- FCFA, additive
    est_heure_pleine  boolean NOT NULL,                -- indicateur (comptage HP/HC)
    qualite           char(1) NOT NULL DEFAULT 'O',    -- O, I, M, C (voir staging)
    PRIMARY KEY (sk_compteur, id_date, id_temps)
) PARTITION BY RANGE (id_date);

DO $$
DECLARE m date;
BEGIN
    FOR m IN SELECT generate_series(DATE '2024-01-01', DATE '2026-12-01', interval '1 month')::date LOOP
        EXECUTE format('CREATE TABLE dw.fait_consommation_%s PARTITION OF dw.fait_consommation
                        FOR VALUES FROM (%s) TO (%s)',
                       to_char(m, 'YYYY_MM'), to_char(m, 'YYYYMMDD'),
                       to_char(m + interval '1 month', 'YYYYMMDD'));
    END LOOP;
END $$;
CREATE TABLE dw.fait_consommation_defaut PARTITION OF dw.fait_consommation DEFAULT;

-- index créés sur la table mère : PostgreSQL les propage à chaque partition
CREATE INDEX ix_fc_date_zone   ON dw.fait_consommation (id_date, id_zone);
CREATE INDEX ix_fc_client      ON dw.fait_consommation (id_client);
CREATE INDEX ix_fc_meteo       ON dw.fait_consommation (id_meteo);

-- -----------------------------------------------------------------------------
-- Fait_Incidents : table de faits transactionnelle, une ligne = une coupure
-- -----------------------------------------------------------------------------
CREATE TABLE dw.fait_incidents (
    id_incident          serial PRIMARY KEY,
    code_coupure         varchar(12) NOT NULL UNIQUE,     -- dimension dégénérée
    id_date              integer  NOT NULL REFERENCES dw.dim_date(id_date),
    id_temps             smallint NOT NULL REFERENCES dw.dim_temps(id_temps),
    id_zone              integer  NOT NULL REFERENCES dw.dim_zone(id_zone),
    id_meteo             integer           REFERENCES dw.dim_meteo(id_meteo),
    cause                varchar(40) NOT NULL,
    heure_debut          timestamp NOT NULL,
    heure_fin            timestamp NOT NULL,
    duree_minutes        integer NOT NULL CHECK (duree_minutes > 0),
    nb_clients_impactes  integer NOT NULL CHECK (nb_clients_impactes >= 0),
    minutes_clients      integer NOT NULL                 -- durée x clients (numérateur du SAIDI)
);
CREATE INDEX ix_fi_date_zone ON dw.fait_incidents (id_date, id_zone);

-- -----------------------------------------------------------------------------
-- Tables de pilotage de l'ETL
-- -----------------------------------------------------------------------------
CREATE TABLE dw.etl_log (
    id_execution             serial PRIMARY KEY,
    debut_execution          timestamptz NOT NULL DEFAULT now(),
    fin_execution            timestamptz,
    source_mesures           varchar(20) NOT NULL,
    date_debut_chargee       date NOT NULL,
    date_fin_chargee         date NOT NULL,       -- filigrane : prochaine exécution = lendemain
    nb_lignes_source         bigint,
    nb_lignes_staging        bigint,
    nb_lignes_propres        bigint,
    nb_lignes_faits          bigint,
    nb_incidents             integer,
    statut                   varchar(10) NOT NULL DEFAULT 'EN_COURS'
                             CHECK (statut IN ('EN_COURS', 'SUCCES', 'ECHEC')),
    message                  text
);

CREATE TABLE dw.controle_qualite (
    id_controle    serial PRIMARY KEY,
    id_execution   integer NOT NULL REFERENCES dw.etl_log(id_execution),
    controle       varchar(80) NOT NULL,
    valeur         numeric,
    seuil          varchar(30),
    resultat       varchar(10) NOT NULL CHECK (resultat IN ('OK', 'ALERTE', 'INFO')),
    commentaire    text
);
