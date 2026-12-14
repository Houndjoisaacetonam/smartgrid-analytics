"""Chargement des données simulées dans Cassandra et exécution des requêtes Q1 à Q4.

  python nosql_cassandra/charger_cassandra.py            # schéma + chargement complet
  python nosql_cassandra/charger_cassandra.py --requetes # seulement Q1 à Q4

Principes de chargement :
  - requêtes préparées (analysées une fois par le serveur) ;
  - un lot UNLOGGED par partition (les 48 mesures d'un compteur pour un jour) :
    toutes les lignes du lot vont au même nœud, ce qui reste efficace ;
  - exécution concurrente (plusieurs dizaines de requêtes en vol).
"""
import argparse
import re
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

try:  # Python 3.12 n'a plus asyncore ; le paquet pyasyncore le remplace
    import asyncore  # noqa: F401
except ImportError:  # pragma: no cover
    pass

from cassandra.cluster import Cluster, ExecutionProfile, EXEC_PROFILE_DEFAULT  # noqa: E402
from cassandra.concurrent import execute_concurrent, execute_concurrent_with_args  # noqa: E402
from cassandra.policies import DCAwareRoundRobinPolicy  # noqa: E402
from cassandra.query import BatchStatement, BatchType  # noqa: E402

ICI = Path(__file__).resolve().parent


def connexion(keyspace=None):
    profil = ExecutionProfile(load_balancing_policy=DCAwareRoundRobinPolicy(local_dc="datacenter1"),
                              request_timeout=60)
    cluster = Cluster(config.CASSANDRA_HOTES, port=config.CASSANDRA_PORT,
                      execution_profiles={EXEC_PROFILE_DEFAULT: profil}, protocol_version=5)
    session = cluster.connect(keyspace)
    return cluster, session


def instructions_cql(chemin):
    """Découpe un fichier CQL en instructions (gère les commentaires et les lots BEGIN ... APPLY BATCH)."""
    texte = "\n".join(l for l in Path(chemin).read_text(encoding="utf-8").splitlines()
                      if not l.strip().startswith("--"))
    morceaux, lot = [], None
    for brut in texte.split(";"):
        s = brut.strip()
        if not s:
            continue
        if lot is not None:
            lot.append(s)
            if re.search(r"(?is)APPLY\s+BATCH$", s):
                morceaux.append(";\n".join(lot) + ";")
                lot = None
            continue
        if re.match(r"(?is)^BEGIN\s+(UNLOGGED\s+)?BATCH", s):
            lot = [s]
            continue
        morceaux.append(s)
    return morceaux


def executer_fichier(session, chemin):
    for s in instructions_cql(chemin):
        session.execute(s)
    print(f"{Path(chemin).name} : exécuté")


# ---------------------------------------------------------------------------
def charger_referentiels(session):
    brut = config.DOSSIER_BRUT
    zones = pd.read_csv(brut / "zones.csv")
    clients = pd.read_csv(brut / "clients.csv")
    types = pd.read_csv(brut / "types_client.csv")
    compteurs = pd.read_csv(brut / "compteurs.csv", parse_dates=["date_pose"])
    c = (compteurs.merge(clients[["code_client", "nom_client", "code_type"]], on="code_client")
         .merge(types, on="code_type").merge(zones[["code_zone", "quartier"]], on="code_zone"))
    ins = session.prepare(
        "INSERT INTO compteurs_par_zone (code_zone, id_compteur, quartier, code_client, nom_client,"
        " type_client, modele, statut, date_pose) VALUES (?,?,?,?,?,?,?,?,?)")
    params = [(r.code_zone, r.id_compteur, r.quartier, r.code_client, r.nom_client, r.segment,
               r.modele, r.statut, r.date_pose.date()) for r in c.itertuples()]
    execute_concurrent_with_args(session, ins, params, concurrency=config.CASSANDRA_CONCURRENCE)
    print(f"compteurs_par_zone : {len(params)} lignes")

    coupures = pd.read_csv(brut / "coupures.csv", parse_dates=["debut", "fin"])
    coupures = coupures.merge(zones[["code_zone", "quartier"]], on="code_zone")
    ins = session.prepare(
        "INSERT INTO coupures_par_region_jour (region, jour, heure_debut, id_coupure, code_zone,"
        " quartier, heure_fin, duree_minutes, nb_clients_impactes, cause) VALUES (?,?,?,?,?,?,?,?,?,?)")
    params = [(r.region, r.debut.date(), r.debut.to_pydatetime(), r.id_coupure, r.code_zone,
               r.quartier, r.fin.to_pydatetime(), int(r.duree_minutes), int(r.nb_clients_impactes),
               r.cause) for r in coupures.itertuples()]
    execute_concurrent_with_args(session, ins, params, concurrency=config.CASSANDRA_CONCURRENCE)
    print(f"coupures_par_region_jour : {len(params)} lignes")


def charger_mesures(session, mois=None):
    """Charge les fichiers de mesures (tous, ou seulement la liste de mois AAAA-MM donnée)."""
    ins = session.prepare("INSERT INTO mesures_par_compteur_jour (id_compteur, jour, horodatage, kwh,"
                          " tension) VALUES (?,?,?,?,?)")
    ins_jour = session.prepare(
        "INSERT INTO conso_journaliere_par_client (code_client, mois, jour, id_compteur, kwh_total,"
        " kwh_hp, kwh_hc, nb_mesures) VALUES (?,?,?,?,?,?,?,?)")
    client_de = pd.read_csv(config.DOSSIER_BRUT / "compteurs.csv").set_index("id_compteur")["code_client"]
    fichiers = sorted(config.DOSSIER_MESURES.glob("mesures_*.csv.gz"))
    if mois:
        fichiers = [f for f in fichiers if f.stem.split("_")[1].replace(".csv", "") in mois]
    total, t0 = 0, time.time()
    for f in fichiers:
        df = pd.read_csv(f, parse_dates=["horodatage"])
        df["jour"] = df["horodatage"].dt.date
        lots = []
        for (cpt, jour), g in df.groupby(["id_compteur", "jour"], sort=False):
            b = BatchStatement(batch_type=BatchType.UNLOGGED)
            for h, k, t in zip(g["horodatage"], g["kwh"], g["tension"]):
                b.add(ins, (cpt, jour, h.to_pydatetime(), float(k), float(t)))
            lots.append((b, None))
        res = execute_concurrent(session, lots, concurrency=config.CASSANDRA_CONCURRENCE,
                                 raise_on_first_error=False)
        # un lot refusé (délai dépassé sur une machine chargée) est rejoué une fois, seul
        echecs = [lots[i][0] for i, (ok, _) in enumerate(res) if not ok]
        erreurs = 0
        for b in echecs:
            try:
                session.execute(b, timeout=120)
            except Exception:  # noqa: BLE001
                erreurs += 1

        # agrégats journaliers par client (table de Q4), calculés à l'écriture
        hh = df["horodatage"].dt.hour * 2 + df["horodatage"].dt.minute // 30
        df["kwh_ok"] = df["kwh"].clip(lower=0)
        df["kwh_hc"] = df["kwh_ok"].where((hh < 12) | (hh >= 44), 0.0)   # heures creuses : 22 h - 6 h
        j = df.groupby(["id_compteur", "jour"]).agg(
            kwh_total=("kwh_ok", "sum"), kwh_hc=("kwh_hc", "sum"),
            nb_mesures=("kwh", "size")).reset_index()
        j["kwh_hp"] = j["kwh_total"] - j["kwh_hc"]
        params = [(client_de[r.id_compteur], r.jour.strftime("%Y-%m"), r.jour, r.id_compteur,
                   round(r.kwh_total, 4), round(r.kwh_hp, 4), round(r.kwh_hc, 4), int(r.nb_mesures))
                  for r in j.itertuples()]
        execute_concurrent_with_args(session, ins_jour, params, concurrency=config.CASSANDRA_CONCURRENCE)
        total += len(df)
        debit = total / (time.time() - t0)
        print(f"{f.name} : {len(df):,} mesures, {len(lots):,} partitions, {erreurs} erreurs "
              f"({debit:,.0f} mesures/s)".replace(",", " "))
    return total


# ---------------------------------------------------------------------------
REQUETES = {
    "Q1": ("SELECT horodatage, kwh, tension FROM mesures_par_compteur_jour "
           "WHERE id_compteur = %s AND jour = %s"),
    "Q2": ("SELECT id_compteur, nom_client, type_client, modele, statut FROM compteurs_par_zone "
           "WHERE code_zone = %s"),
    "Q3": ("SELECT heure_debut, quartier, duree_minutes, nb_clients_impactes, cause "
           "FROM coupures_par_region_jour WHERE region = %s AND jour = %s"),
    "Q4": ("SELECT jour, kwh_total, kwh_hp, kwh_hc, nb_mesures FROM conso_journaliere_par_client "
           "WHERE code_client = %s AND mois = %s"),
}


def interroger(session, q, *params):
    """Exécute une des requêtes Q1 à Q4 et renvoie un DataFrame et la durée (ms)."""
    t = time.perf_counter()
    lignes = list(session.execute(REQUETES[q], params))
    duree = (time.perf_counter() - t) * 1000
    return pd.DataFrame(lignes), duree


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--requetes", action="store_true", help="exécuter seulement Q1 à Q4")
    p.add_argument("--mois", nargs="*", help="mois à charger (AAAA-MM), tous par défaut")
    a = p.parse_args()
    cluster, session = connexion()
    if not a.requetes:
        executer_fichier(session, ICI / "01_schema.cql")
        session.set_keyspace(config.CASSANDRA_KEYSPACE)
        charger_referentiels(session)
        n = charger_mesures(session, a.mois)
        print(f"Total : {n:,} mesures chargées".replace(",", " "))
    session.set_keyspace(config.CASSANDRA_KEYSPACE)
    import datetime as dt
    for q, prm in [("Q1", ("CPT-00042", dt.date(2025, 3, 12))), ("Q2", ("COT-AKP",)),
                   ("Q3", ("Borgou", dt.date(2024, 7, 23))), ("Q4", ("CLI-00042", "2025-03"))]:
        df, ms = interroger(session, q, *prm)
        print(f"\n{q} {prm} : {len(df)} lignes en {ms:.1f} ms")
        print(df.head(10).to_string(index=False))
    cluster.shutdown()


if __name__ == "__main__":
    main()
