"""Accès à PostgreSQL : exécution de scripts, requêtes vers pandas, chargement par COPY."""
import io
import sys
from pathlib import Path

import pandas as pd
import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402


def connexion():
    cnx = psycopg2.connect(**config.PG)
    cnx.autocommit = True        # chaque étape est validée ; l'idempotence est gérée par période
    return cnx


def executer(cnx, sql, params=None):
    with cnx.cursor() as cur:
        cur.execute(sql, params)
        try:
            return cur.fetchall()
        except psycopg2.ProgrammingError:      # instruction sans résultat
            return None


def executer_fichier(cnx, chemin):
    sql = Path(chemin).read_text(encoding="utf-8")
    with cnx.cursor() as cur:
        cur.execute(sql)


def valeur(cnx, sql, params=None):
    with cnx.cursor() as cur:
        cur.execute(sql, params)
        ligne = cur.fetchone()
        return ligne[0] if ligne else None


def requete_df(cnx, sql, params=None):
    with cnx.cursor() as cur:
        cur.execute(sql, params)
        colonnes = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=colonnes)


def copier_df(cnx, df, table, colonnes=None):
    """Charge un DataFrame dans une table avec COPY (beaucoup plus rapide que des INSERT)."""
    colonnes = colonnes or list(df.columns)
    tampon = io.StringIO()
    df[colonnes].to_csv(tampon, index=False, header=False, na_rep="",
                        date_format="%Y-%m-%d %H:%M:%S")
    tampon.seek(0)
    with cnx.cursor() as cur:
        cur.copy_expert(f"COPY {table} ({', '.join(colonnes)}) FROM STDIN WITH (FORMAT csv)", tampon)
    return len(df)
