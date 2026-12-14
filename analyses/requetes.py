"""Outils pour exécuter les requêtes OLAP et les mesures de performance depuis Python."""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.db import requete_df  # noqa: E402


def charger_requetes(fichier):
    """Découpe un fichier SQL en requêtes nommées d'après leur repère « -- [Xn] »."""
    texte = (config.RACINE / "sql" / fichier).read_text(encoding="utf-8")
    blocs = re.split(r"^-- \[(\w+)\][^\n]*\n", texte, flags=re.M)
    requetes = {}
    for nom, corps in zip(blocs[1::2], blocs[2::2]):
        lignes = [l for l in corps.splitlines() if not l.strip().startswith("--")]
        sql = "\n".join(lignes).strip().rstrip(";").strip()
        if sql:
            requetes[nom] = sql
    return requetes


def executer_requete(cnx, nom, fichier="06_requetes_olap.sql"):
    return requete_df(cnx, charger_requetes(fichier)[nom])


def temps_execution(cnx, sql, repetitions=5):
    """Exécute EXPLAIN ANALYZE plusieurs fois et renvoie le temps médian (ms) et le plan."""
    temps, plan = [], None
    for _ in range(repetitions):
        df = requete_df(cnx, sql)
        plan = "\n".join(str(v) for v in df.iloc[:, 0])
        m = re.search(r"Execution Time: ([\d.]+) ms", plan)
        temps.append(float(m.group(1)))
    return float(pd.Series(temps).median()), plan


def comparer_performances(cnx, repetitions=5):
    req = charger_requetes("07_performance.sql")
    lignes = []
    for nom, libelle in [("P1", "R1 sur la table de faits"), ("P2", "R1 sur la vue matérialisée"),
                         ("P3", "Somme d'un mois, filtre sur id_date (élagage)"),
                         ("P4", "Somme d'un mois, filtre via dim_date"),
                         ("P5", "Consommation d'un client (index)")]:
        ms, plan = temps_execution(cnx, req[nom], repetitions)
        parts = len(set(re.findall(r"fait_consommation_(\d{4}_\d{2}|defaut)", plan)))
        lignes.append({"requete": nom, "description": libelle, "temps_median_ms": round(ms, 1),
                       "partitions_lues": parts or None})
    return pd.DataFrame(lignes)
