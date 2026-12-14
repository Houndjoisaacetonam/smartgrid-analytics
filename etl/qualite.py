"""Contrôle qualité d'une exécution de l'ETL et génération du rapport qualité."""
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.db import executer, requete_df, valeur  # noqa: E402


def f(n):
    """Nombre avec espace comme séparateur de milliers."""
    return f"{n:,.0f}".replace(",", " ")


def f1(x):
    return f"{x:,.1f}".replace(",", " ").replace(".", ",")


def _ligne(nom, val, seuil, ok, commentaire, info=False):
    return {"controle": nom, "valeur": val, "seuil": seuil,
            "resultat": "INFO" if info else ("OK" if ok else "ALERTE"), "commentaire": commentaire}


def controler(cnx, id_exec, debut, fin, stats, n_faits, n_incidents):
    """stats : somme des statistiques de transformation (voir etl/transform.py)."""
    p = (debut, fin)
    j0, j1 = int(pd.Timestamp(debut).strftime("%Y%m%d")), int(pd.Timestamp(fin).strftime("%Y%m%d"))
    n_staging = valeur(cnx, "SELECT count(*) FROM staging.stg_mesures")
    n_propres = valeur(cnx, "SELECT count(*) FROM staging.stg_mesures_propres")
    kwh_propres = float(valeur(cnx, "SELECT coalesce(sum(round(kwh::numeric, 4)), 0) FROM staging.stg_mesures_propres"))
    agr = requete_df(cnx, """
        SELECT count(*) AS n, coalesce(sum(kwh), 0) AS kwh,
               coalesce(sum(kwh) FILTER (WHERE qualite = 'O'), 0) AS kwh_origine,
               count(*) FILTER (WHERE id_meteo IS NULL) AS sans_meteo
        FROM dw.fait_consommation WHERE id_date BETWEEN %s AND %s""", (j0, j1)).iloc[0]
    n_coupures = valeur(cnx, "SELECT count(*) FROM staging.stg_coupures WHERE debut >= %s AND debut < %s::date + 1", p)
    sans_mesure = valeur(cnx, """
        SELECT count(*) FROM dw.dim_compteur c
        WHERE c.est_courant AND c.statut = 'ACTIF' AND c.date_pose <= %s
          AND NOT EXISTS (SELECT 1 FROM staging.stg_mesures m WHERE m.id_compteur = c.id_compteur)""", (fin,))
    date_max = valeur(cnx, "SELECT max(id_date) FROM dw.fait_consommation")

    taux_manq = stats["manquantes"] / stats["attendues"] if stats["attendues"] else 0
    taux_aber = (stats["negatifs"] + stats["depassements_plafond"]) / stats["source"] if stats["source"] else 0
    ecart_kwh = abs(float(agr.kwh) - kwh_propres) / kwh_propres if kwh_propres else 0
    ecart_origine = abs(float(agr.kwh_origine) - stats["kwh_origine"]) / max(stats["kwh_origine"], 1)

    lignes = [
        _ligne("Volume source -> staging (lignes)", n_staging, "égalité", n_staging == stats["source"],
               f"source : {f(stats['source'])} ; staging : {f(n_staging)}"),
        _ligne("Volume staging propre -> faits (lignes)", int(agr.n), "égalité", int(agr.n) == n_propres,
               f"mesures propres : {f(n_propres)} ; faits : {f(int(agr.n))} ; rejets : {f(n_propres - int(agr.n))}"),
        _ligne("Somme de contrôle kWh (propres vs faits)", round(ecart_kwh * 100, 4), "< 0,01 %",
               ecart_kwh < 1e-4, f"staging : {f1(kwh_propres)} kWh ; entrepôt : {f1(float(agr.kwh))} kWh"),
        _ligne("Somme de contrôle kWh des mesures d'origine", round(ecart_origine * 100, 4), "< 0,01 %",
               ecart_origine < 1e-4, "les mesures non modifiées doivent arriver intactes dans l'entrepôt"),
        _ligne("Taux de valeurs manquantes (%)", round(taux_manq * 100, 3), "< 2 %", taux_manq < 0.02,
               f"{f(stats['manquantes'])} demi-heures manquantes sur {f(stats['attendues'])} attendues"),
        _ligne("Valeurs interpolées (trous de 2 h au plus)", stats["interpolees"], "-", True,
               "interpolation linéaire", info=True),
        _ligne("Valeurs imputées (trous de plus de 2 h)", stats["imputees"], "-", True,
               "médiane du compteur pour la même demi-heure du mois", info=True),
        _ligne("Taux de valeurs aberrantes (%)", round(taux_aber * 100, 4), "< 0,1 %", taux_aber < 0.001,
               f"{stats['negatifs']} négatives, {stats['depassements_plafond']} au-dessus du plafond physique"),
        _ligne("Doublons (compteur, horodatage) en source", stats["doublons"], "0", stats["doublons"] == 0,
               "Cassandra écrase les doublons à l'écriture (même clé primaire)"),
        _ligne("Faits sans rattachement météo", int(agr.sans_meteo), "0", int(agr.sans_meteo) == 0,
               "jointure région x date x heure"),
        _ligne("Incidents chargés / coupures en source", n_incidents, f"= {n_coupures}",
               n_incidents == n_coupures, "toutes les coupures de la période doivent être chargées"),
        _ligne("Compteurs actifs sans aucune mesure sur la période", sans_mesure, "0", sans_mesure == 0,
               "compteur muet : panne de communication possible"),
        _ligne("Fraîcheur : dernière date chargée", date_max, str(j1), date_max == j1,
               "la dernière date de l'entrepôt doit être la fin de la période"),
    ]
    res = pd.DataFrame(lignes)
    for r in res.itertuples():
        executer(cnx, "INSERT INTO dw.controle_qualite (id_execution, controle, valeur, seuil, resultat,"
                      " commentaire) VALUES (%s, %s, %s, %s, %s, %s)",
                 (id_exec, r.controle, float(r.valeur), r.seuil, r.resultat, r.commentaire))
    ecrire_rapport(id_exec, debut, fin, res, stats, n_faits)
    return res


def ecrire_rapport(id_exec, debut, fin, res, stats, n_faits):
    config.DOSSIER_SORTIES.mkdir(parents=True, exist_ok=True)
    chemin = config.DOSSIER_SORTIES / f"rapport_qualite_execution_{id_exec}.md"
    alertes = (res.resultat == "ALERTE").sum()
    l = [f"# Rapport qualité - exécution ETL n° {id_exec}", "",
         f"- Période chargée : du {debut} au {fin}",
         f"- Généré le : {datetime.now():%d/%m/%Y à %H:%M}",
         f"- Mesures lues en source : {f(stats['source'])}",
         f"- Lignes de faits chargées : {f(n_faits)}",
         f"- Contrôles en alerte : {alertes} sur {(res.resultat != 'INFO').sum()}", "",
         "| Contrôle | Valeur | Seuil | Résultat | Commentaire |", "|---|---|---|---|---|"]
    for r in res.itertuples():
        v = float(r.valeur)
        v = f(v) if v.is_integer() else f"{v:.4g}".replace(".", ",")
        l.append(f"| {r.controle} | {v} | {r.seuil} | {r.resultat} | {r.commentaire} |")
    chemin.write_text("\n".join(l) + "\n", encoding="utf-8")
    return chemin
