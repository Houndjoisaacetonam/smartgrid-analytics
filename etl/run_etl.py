"""Orchestrateur de l'ETL incrémental SmartGrid.

  python etl/run_etl.py --init                 # crée staging + entrepôt (efface tout)
  python etl/run_etl.py --jusqua 2025-06-30    # 1re exécution : du début au 30/06/2025
  python etl/run_etl.py                        # exécution suivante : du lendemain du
                                               # dernier chargement réussi à SG_DATE_FIN

Le filigrane est lu dans dw.etl_log : on ne recharge que ce qui n'a pas encore
été chargé avec succès. Une exécution en échec ne fait pas avancer le filigrane ;
comme le chargement des faits supprime puis recharge la période, il suffit de
relancer le script.
"""
import argparse
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.db import connexion, copier_df, executer, executer_fichier, valeur  # noqa: E402
from etl.extract import charger_referentiels, compteurs_reference, extraire_mesures  # noqa: E402
from etl.qualite import controler  # noqa: E402
from etl.transform import transformer  # noqa: E402

SQL = config.RACINE / "sql"


def initialiser(cnx):
    for f in ["01_staging.sql", "02_dw_ddl.sql", "03_dim_date_temps.sql", "04_procedures_chargement.sql"]:
        executer_fichier(cnx, SQL / f)
        print(f"  {f} exécuté")


def filigrane(cnx):
    d = valeur(cnx, "SELECT max(date_fin_chargee) FROM dw.etl_log WHERE statut = 'SUCCES'")
    return pd.Timestamp(d) + pd.Timedelta(days=1) if d else pd.Timestamp(config.DATE_DEBUT)


def rafraichir_datamarts(cnx):
    vues = executer(cnx, "SELECT schemaname || '.' || matviewname FROM pg_matviews WHERE schemaname = 'dm'"
                         " ORDER BY matviewname") or []
    for (v,) in vues:
        executer(cnx, f"REFRESH MATERIALIZED VIEW {v}")
    return [v for (v,) in vues]


def executer_etl(jusqua=None, source=None, verbeux=True):
    log = print if verbeux else (lambda *a, **k: None)
    cnx = connexion()
    source = source or config.SOURCE_MESURES
    debut = filigrane(cnx)
    fin = pd.Timestamp(jusqua or config.DATE_FIN)
    if debut > fin:
        log(f"Rien à charger : l'entrepôt est à jour jusqu'au {(debut - pd.Timedelta(days=1)).date()}.")
        return None
    d0, d1 = debut.date(), fin.date()
    id_exec = valeur(cnx, "INSERT INTO dw.etl_log (source_mesures, date_debut_chargee, date_fin_chargee)"
                          " VALUES (%s, %s, %s) RETURNING id_execution", (source, d0, d1))
    log(f"Exécution n° {id_exec} : chargement du {d0} au {d1} (source des mesures : {source})")
    t0 = time.time()
    try:
        executer_fichier(cnx, SQL / "01_staging.sql")         # staging vidée à chaque exécution

        # 1. Extraction des référentiels et mise à jour des dimensions
        vol = charger_referentiels(cnx)
        log("  référentiels en staging :", ", ".join(f"{k.split('.')[-1]}={v}" for k, v in vol.items()))
        executer(cnx, "SELECT dw.maj_jours_feries()")
        executer(cnx, "SELECT dw.maj_dimensions_simples()")
        n_cpt = valeur(cnx, "SELECT dw.maj_dim_compteur(%s)", (d1,))
        n_tar = valeur(cnx, "SELECT dw.maj_dim_tarif(%s)", (d1,))
        log(f"  dimensions à jour (SCD 2 : {n_cpt} versions de compteur, {n_tar} versions de tarif créées)")

        # 2. Mesures : extraction -> staging brut -> transformation -> staging propre -> faits
        ref = compteurs_reference()
        stats, n_faits = Counter(), 0
        for mois, m0, m1, brut in extraire_mesures(d0, d1, source):
            copier_df(cnx, brut, "staging.stg_mesures", ["id_compteur", "horodatage", "kwh", "tension"])
            propre, s = transformer(brut, ref[ref.date_pose <= m1], m0, m1)
            copier_df(cnx, propre, "staging.stg_mesures_propres")
            # statistiques à jour : sans elles, l'optimiseur choisit un mauvais plan de jointure
            executer(cnx, "ANALYZE staging.stg_mesures_propres")
            n = valeur(cnx, "SELECT dw.charger_faits_consommation(%s, %s)", (m0.date(), m1.date()))
            stats.update(s)
            n_faits += n
            log(f"  {mois} : {s['source']:>8} lues, {s['manquantes']:>5} manquantes, "
                f"{s['negatifs'] + s['depassements_plafond']:>3} aberrantes -> {n:>8} faits")

        # 3. Incidents
        n_inc = valeur(cnx, "SELECT dw.charger_incidents(%s, %s)", (d0, d1))
        log(f"  incidents chargés : {n_inc}")

        # 4. Contrôle qualité
        res = controler(cnx, id_exec, d0, d1, stats, n_faits, n_inc)
        executer(cnx, """UPDATE dw.etl_log SET statut = 'SUCCES', fin_execution = now(),
                         nb_lignes_source = %s, nb_lignes_staging = %s, nb_lignes_propres = %s,
                         nb_lignes_faits = %s, nb_incidents = %s, message = %s
                         WHERE id_execution = %s""",
                 (stats["source"], stats["source"], stats["propres"], n_faits, n_inc,
                  f"{(res.resultat == 'ALERTE').sum()} contrôle(s) en alerte", id_exec))

        # 5. Rafraîchissement des magasins de données
        vues = rafraichir_datamarts(cnx)
        if vues:
            log(f"  {len(vues)} vues matérialisées rafraîchies")
        log(f"Terminé en {time.time() - t0:.0f} s")
        return id_exec
    except Exception as e:
        executer(cnx, "UPDATE dw.etl_log SET statut = 'ECHEC', fin_execution = now(), message = %s"
                      " WHERE id_execution = %s", (str(e)[:2000], id_exec))
        raise


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--init", action="store_true", help="(re)créer le staging et l'entrepôt")
    p.add_argument("--jusqua", help="date de fin de chargement (AAAA-MM-JJ)")
    p.add_argument("--source", choices=["cassandra", "fichiers"], help="source des mesures")
    a = p.parse_args()
    if a.init:
        print("Initialisation de la base :")
        initialiser(connexion())
    executer_etl(a.jusqua, a.source)


if __name__ == "__main__":
    main()
