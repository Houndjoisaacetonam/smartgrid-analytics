"""Extraction : référentiels CSV et mesures (Cassandra ou fichiers) vers le schéma staging."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.db import copier_df, executer  # noqa: E402

REFERENTIELS = {
    # fichier CSV -> table de staging
    "zones.csv": "staging.stg_zones",
    "types_client.csv": "staging.stg_types_client",
    "clients.csv": "staging.stg_clients",
    "compteurs.csv": "staging.stg_compteurs",
    "statuts_compteurs.csv": "staging.stg_statuts_compteurs",
    "tarifs.csv": "staging.stg_tarifs",
    "meteo.csv": "staging.stg_meteo",
    "coupures.csv": "staging.stg_coupures",
}


def charger_referentiels(cnx):
    """Copie brute des CSV dans staging (la table est vidée avant)."""
    volumes = {}
    for fichier, table in REFERENTIELS.items():
        df = pd.read_csv(config.DOSSIER_BRUT / fichier, dtype=str, keep_default_na=False)
        df = df.replace({"": None})
        executer(cnx, f"TRUNCATE {table}")
        volumes[table] = copier_df(cnx, df, table)
    feries = pd.read_csv(config.RACINE / "referentiels" / "jours_feries_benin.csv", dtype=str)
    executer(cnx, "TRUNCATE staging.stg_jours_feries")
    volumes["staging.stg_jours_feries"] = copier_df(cnx, feries, "staging.stg_jours_feries")
    return volumes


def compteurs_reference():
    c = pd.read_csv(config.DOSSIER_BRUT / "compteurs.csv", parse_dates=["date_pose"])
    t = pd.read_csv(config.DOSSIER_BRUT / "clients.csv")[["code_client", "code_type"]]
    return c.merge(t, on="code_client")


# ---------------------------------------------------------------------------
# Mesures
# ---------------------------------------------------------------------------
def _mois(debut, fin):
    for p in pd.period_range(debut, fin, freq="M"):
        yield p, max(p.start_time, pd.Timestamp(debut)), min(p.end_time.normalize(), pd.Timestamp(fin))


def mesures_depuis_fichiers(debut, fin):
    """Mode de secours : lit directement les CSV produits par la simulation."""
    for p, d0, d1 in _mois(debut, fin):
        df = pd.read_csv(config.DOSSIER_MESURES / f"mesures_{p}.csv.gz", parse_dates=["horodatage"])
        df = df[(df.horodatage >= d0) & (df.horodatage < d1 + pd.Timedelta(days=1))]
        yield p, d0, d1, df


def mesures_depuis_cassandra(debut, fin):
    """Lit chaque partition (compteur, jour) de la période : c'est l'accès prévu par le modèle,
    sans ALLOW FILTERING. Les lectures sont lancées en parallèle."""
    from cassandra.concurrent import execute_concurrent_with_args
    from nosql_cassandra.charger_cassandra import connexion

    cluster, session = connexion(config.CASSANDRA_KEYSPACE)
    requete = session.prepare("SELECT id_compteur, horodatage, kwh, tension FROM mesures_par_compteur_jour"
                              " WHERE id_compteur = ? AND jour = ?")
    ref = compteurs_reference()
    try:
        for p, d0, d1 in _mois(debut, fin):
            params = []
            for jour in pd.date_range(d0, d1, freq="D"):
                poses = ref.loc[ref.date_pose <= jour, "id_compteur"]
                params.extend((c, jour.date()) for c in poses)
            resultats = execute_concurrent_with_args(session, requete, params,
                                                     concurrency=config.CASSANDRA_CONCURRENCE * 2)
            lignes = []
            for ok, res in resultats:
                if not ok:
                    raise RuntimeError(f"lecture Cassandra en échec : {res}")
                lignes.extend(res)
            df = pd.DataFrame(lignes, columns=["id_compteur", "horodatage", "kwh", "tension"])
            df["horodatage"] = pd.to_datetime(df["horodatage"])
            yield p, d0, d1, df
    finally:
        cluster.shutdown()


def extraire_mesures(debut, fin, source=None):
    source = source or config.SOURCE_MESURES
    if source == "cassandra":
        return mesures_depuis_cassandra(debut, fin)
    return mesures_depuis_fichiers(debut, fin)
