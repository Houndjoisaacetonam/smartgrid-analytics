-- =============================================================================
-- SmartGrid Analytics - Partie A - Modèle Cassandra guidé par les requêtes
-- Une table par requête : les données sont dupliquées volontairement
-- (dénormalisation) car Cassandra ne fait pas de jointure.
-- =============================================================================

-- Un seul nœud dans Colab : SimpleStrategy avec un facteur de réplication de 1.
-- En production (plusieurs centres de données) on utiliserait :
--   WITH replication = {'class': 'NetworkTopologyStrategy', 'dc_cotonou': 3, 'dc_parakou': 3}
CREATE KEYSPACE IF NOT EXISTS smartgrid
  WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1};

USE smartgrid;

-- -----------------------------------------------------------------------------
-- Q1 : courbe de charge d'un compteur pour une journée donnée
--   Clé de partition (id_compteur, jour) : une partition = 48 mesures au plus.
--   Clé de clustering horodatage ASC : la courbe sort déjà triée dans l'ordre
--   chronologique, sans tri côté client.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS mesures_par_compteur_jour (
    id_compteur  text,
    jour         date,
    horodatage   timestamp,
    kwh          double,
    tension      double,
    PRIMARY KEY ((id_compteur, jour), horodatage)
) WITH CLUSTERING ORDER BY (horodatage ASC)
  AND compaction = {'class': 'TimeWindowCompactionStrategy',
                    'compaction_window_unit': 'DAYS', 'compaction_window_size': 7};

-- -----------------------------------------------------------------------------
-- Q2 : liste des compteurs d'une zone avec leur type de client
--   Clé de partition code_zone : tous les compteurs d'un quartier sont lus en
--   une seule requête sur un seul nœud. Clé de clustering id_compteur : unicité
--   de la ligne et liste triée par numéro de compteur.
--   Le segment et le nom du client sont recopiés (dénormalisation).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS compteurs_par_zone (
    code_zone    text,
    id_compteur  text,
    quartier     text,
    code_client  text,
    nom_client   text,
    type_client  text,
    modele       text,
    statut       text,
    date_pose    date,
    PRIMARY KEY ((code_zone), id_compteur)
) WITH CLUSTERING ORDER BY (id_compteur ASC);

-- -----------------------------------------------------------------------------
-- Q3 : coupures survenues un jour donné dans une région, triées par heure
--   Clé de partition (region, jour) : une partition = les coupures d'une région
--   pour une journée (quelques dizaines de lignes au plus).
--   Clustering (heure_debut, id_coupure) : tri chronologique ; id_coupure
--   départage deux coupures qui commencent à la même minute (délestage).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS coupures_par_region_jour (
    region               text,
    jour                 date,
    heure_debut          timestamp,
    id_coupure           text,
    code_zone            text,
    quartier             text,
    heure_fin            timestamp,
    duree_minutes        int,
    nb_clients_impactes  int,
    cause                text,
    PRIMARY KEY ((region, jour), heure_debut, id_coupure)
) WITH CLUSTERING ORDER BY (heure_debut ASC, id_coupure ASC);

-- -----------------------------------------------------------------------------
-- Q4 : consommation journalière d'un client sur un mois
--   Clé de partition (code_client, mois) : au plus 31 lignes par partition.
--   Clustering jour ASC. Les agrégats journaliers sont calculés à l'écriture
--   (pré-agrégation), car Cassandra n'est pas fait pour agréger à la lecture.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS conso_journaliere_par_client (
    code_client  text,
    mois         text,          -- format AAAA-MM
    jour         date,
    id_compteur  text,
    kwh_total    double,
    kwh_hp       double,
    kwh_hc       double,
    nb_mesures   int,
    PRIMARY KEY ((code_client, mois), jour)
) WITH CLUSTERING ORDER BY (jour ASC);
