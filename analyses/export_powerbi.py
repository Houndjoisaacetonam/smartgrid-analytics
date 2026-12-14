"""Export de l'entrepôt pour Power BI Desktop.

PostgreSQL tourne dans Colab, que Power BI Desktop ne peut pas joindre : on
exporte donc les tables du schéma dw (et deux vues du schéma dm) en fichiers
Parquet, réunis dans sorties/powerbi_smartgrid.zip. Dans Power BI :
Obtenir les données > Dossier (ou Parquet), puis suivre powerbi/guide_powerbi.md.

La table de faits est exportée partition par partition pour limiter la mémoire.
Si pyarrow est absent, les fichiers sont écrits en CSV compressé.
"""
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.db import connexion, requete_df  # noqa: E402

TABLES = ["dim_date", "dim_temps", "dim_region", "dim_zone", "dim_type_client", "dim_client",
          "dim_compteur", "dim_tarif", "dim_meteo", "fait_incidents"]
VUES_DM = ["mv_compteurs_suspects", "mv_conso_hebdo_compteur"]
# colonnes converties en dates ; 9999-12-31 (fin de validité SCD 2) devient 2099-12-31,
# date que Power BI accepte sans difficulté
DATES = {"date", "date_debut", "date_fin", "date_pose", "date_effet", "date_souscription",
         "debut_semaine", "heure_debut", "heure_fin"}

try:
    import pyarrow as pa
    import pyarrow.parquet as pq
    PARQUET = True
except ImportError:  # pragma: no cover
    PARQUET = False


def lire_copy(cnx, sql):
    tampon = io.StringIO()
    with cnx.cursor() as cur:
        cur.copy_expert(f"COPY ({sql}) TO STDOUT WITH (FORMAT csv, HEADER true)", tampon)
    tampon.seek(0)
    df = pd.read_csv(tampon)
    for c in df.columns:
        texte = df[c].dtype == object or pd.api.types.is_string_dtype(df[c])
        if not texte or not df[c].notna().any():
            continue
        if set(df[c].dropna().unique()) <= {"t", "f"}:          # booléens PostgreSQL : « t » / « f »
            df[c] = df[c].map({"t": True, "f": False}).astype(bool)
        elif c in DATES and df[c].astype(str).str.len().min() >= 10:     # pas les heures seules
            df[c] = pd.to_datetime(df[c].replace("9999-12-31", "2099-12-31"), format="ISO8601")
    return df


def ecrire(df, dossier, nom):
    if PARQUET:
        chemin = dossier / f"{nom}.parquet"
        df.to_parquet(chemin, index=False)
    else:
        chemin = dossier / f"{nom}.csv.gz"
        df.to_csv(chemin, index=False, compression="gzip")
    return chemin


def exporter():
    cnx = connexion()
    dossier = config.DOSSIER_SORTIES / "powerbi"
    dossier.mkdir(parents=True, exist_ok=True)
    fichiers = []
    for t in TABLES:
        df = lire_copy(cnx, f"SELECT * FROM dw.{t}")
        fichiers.append(ecrire(df, dossier, t))
        print(f"{t:<28} {len(df):>10,} lignes".replace(",", " "))
    for v in VUES_DM:
        df = lire_copy(cnx, f"SELECT * FROM dm.{v}")
        fichiers.append(ecrire(df, dossier, v))
        print(f"{v:<28} {len(df):>10,} lignes".replace(",", " "))

    # table de faits : une partition (un mois) à la fois
    parts = requete_df(cnx, """SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
                               WHERE i.inhparent = 'dw.fait_consommation'::regclass ORDER BY 1""")
    total, writer = 0, None
    chemin = dossier / ("fait_consommation.parquet" if PARQUET else "fait_consommation.csv.gz")
    if not PARQUET and chemin.exists():
        chemin.unlink()
    for p in parts.relname:
        df = lire_copy(cnx, f"SELECT * FROM dw.{p}")
        if df.empty:
            continue
        if PARQUET:
            table = pa.Table.from_pandas(df, preserve_index=False)
            writer = writer or pq.ParquetWriter(chemin, table.schema, compression="snappy")
            writer.write_table(table)
        else:
            df.to_csv(chemin, mode="a", header=total == 0, index=False, compression="gzip")
        total += len(df)
    if writer:
        writer.close()
    fichiers.append(chemin)
    print(f"{'fait_consommation':<28} {total:>10,} lignes".replace(",", " "))

    archive = config.DOSSIER_SORTIES / "powerbi_smartgrid.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
        for f in fichiers:
            z.write(f, f"powerbi_smartgrid/{f.name}")
    print(f"Archive : {archive} ({archive.stat().st_size / 1e6:.0f} Mo)")
    return archive


if __name__ == "__main__":
    exporter()
