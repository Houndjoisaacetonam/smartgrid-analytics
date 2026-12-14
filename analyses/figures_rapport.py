"""Figures et chiffres clés utilisés dans le rapport et la note de synthèse.

  python analyses/figures_rapport.py   -> sorties/figures/*.png et sorties/chiffres_cles.json
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.db import connexion, requete_df  # noqa: E402
from analyses.requetes import executer_requete  # noqa: E402

FIG = config.DOSSIER_SORTIES / "figures"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titlesize": 10, "axes.titleweight": "bold",
                     "figure.dpi": 150})
BLEU, ORANGE, GRIS, VERT, ROUGE = "#1F4E79", "#D9822B", "#8C8C8C", "#2E7D32", "#B03A2E"
COULEURS_SEG = {"Ménage": "#1F4E79", "Commerce": "#D9822B", "Administration": "#5B8C5A",
                "Industrie": "#8C8C8C"}


def sauver(fig, nom):
    fig.tight_layout()
    fig.savefig(FIG / f"{nom}.png", bbox_inches="tight")
    plt.close(fig)


def num(cnx, sql):
    return requete_df(cnx, sql).iloc[0, 0]


def main():
    cnx = connexion()
    c = {}

    # ---------------------------------------------------------------- chiffres
    an = requete_df(cnx, """SELECT d.annee, sum(kwh)/1000 AS mwh, sum(montant_estime)/1e6 AS mfcfa,
        sum(kwh) FILTER (WHERE NOT f.est_heure_pleine) / sum(kwh) AS part_hc,
        count(DISTINCT id_client) AS clients
        FROM dw.fait_consommation f JOIN dw.dim_date d USING (id_date) GROUP BY 1 ORDER BY 1""").set_index("annee")
    inc = requete_df(cnx, """SELECT d.annee, sum(minutes_clients) AS mc, sum(nb_clients_impactes) AS ci,
        count(*) AS n FROM dw.fait_incidents i JOIN dw.dim_date d USING (id_date) GROUP BY 1""").set_index("annee")
    for a in (2024, 2025):
        c[f"conso_mwh_{a}"] = round(float(an.loc[a, "mwh"]), 1)
        c[f"ca_mfcfa_{a}"] = round(float(an.loc[a, "mfcfa"]), 1)
        c[f"part_hc_{a}"] = round(float(an.loc[a, "part_hc"]) * 100, 1)
        c[f"clients_{a}"] = int(an.loc[a, "clients"])
        c[f"saidi_{a}"] = round(float(inc.loc[a, "mc"]) / int(an.loc[a, "clients"]))
        c[f"saifi_{a}"] = round(float(inc.loc[a, "ci"]) / int(an.loc[a, "clients"]), 1)
        c[f"coupures_{a}"] = int(inc.loc[a, "n"])
    c["variation_conso_pct"] = round((c["conso_mwh_2025"] / c["conso_mwh_2024"] - 1) * 100, 1)
    c["variation_ca_pct"] = round((c["ca_mfcfa_2025"] / c["ca_mfcfa_2024"] - 1) * 100, 1)
    perim = requete_df(cnx, """SELECT d.annee, sum(kwh)/1000 AS mwh FROM dw.fait_consommation f
        JOIN dw.dim_date d USING (id_date) JOIN dw.dim_compteur k USING (sk_compteur)
        WHERE k.date_pose < '2024-01-01' GROUP BY 1 ORDER BY 1""").set_index("annee")["mwh"]
    c["variation_perimetre_constant_pct"] = round((float(perim[2025]) / float(perim[2024]) - 1) * 100, 1)
    c["nouveaux_compteurs"] = int(num(cnx, "SELECT count(*) FROM dw.dim_compteur WHERE est_courant"
                                           " AND date_pose >= '2024-01-01'"))
    reg = requete_df(cnx, """SELECT r.nom_region, d.annee, sum(kwh)/1000 AS mwh FROM dw.fait_consommation f
        JOIN dw.dim_date d USING (id_date) JOIN dw.dim_zone z USING (id_zone)
        JOIN dw.dim_region r USING (id_region) GROUP BY 1, 2""").pivot(index="nom_region", columns="annee", values="mwh")
    c["variation_region_pct"] = {k: round(float(v), 1) for k, v in ((reg[2025] / reg[2024] - 1) * 100).items()}

    prof = requete_df(cnx, """SELECT segment, id_temps, libelle, tranche_horaire,
        sum(kwh_moyen_par_jour) FILTER (WHERE jour_ouvre) AS kwh_ouvre
        FROM dm.mv_profil_horaire WHERE annee = 2025 GROUP BY 1, 2, 3, 4 ORDER BY 2""")
    tot = prof.groupby("id_temps")["kwh_ouvre"].sum()
    c["facteur_pointe_reseau"] = round(float(tot.max() / tot.mean()), 2)
    c["heure_pointe_reseau"] = prof.drop_duplicates("id_temps").set_index("id_temps").loc[tot.idxmax(), "libelle"]
    men = prof[prof.segment == "Ménage"].set_index("id_temps")["kwh_ouvre"]
    c["facteur_pointe_menages"] = round(float(men.max() / men.mean()), 2)
    c["heure_pointe_menages"] = prof[prof.segment == "Ménage"].set_index("id_temps").loc[men.idxmax(), "libelle"]

    r2 = executer_requete(cnx, "R2")
    m = r2[(r2.segment == "Ménage") & (r2.tranche == "Pointe soir")]
    c["part_pointe_soir_menages_pct"] = float(m.part_pct.iloc[0])
    hc_seg = requete_df(cnx, """SELECT tc.segment, sum(kwh) FILTER (WHERE NOT f.est_heure_pleine) / sum(kwh) AS hc
        FROM dw.fait_consommation f JOIN dw.dim_client cl USING (id_client)
        JOIN dw.dim_type_client tc USING (id_type_client) WHERE f.id_date >= 20250101 GROUP BY 1""")
    c["part_hc_segment_pct"] = {r.segment: round(float(r.hc) * 100, 1) for r in hc_seg.itertuples()}
    r3 = executer_requete(cnx, "R3")
    c["correlation"] = {r.segment: {"corr": float(r.correlation), "pct_par_degre": float(r.variation_pct_par_degre)}
                        for r in r3.itertuples()}

    q = requete_df(cnx, """SELECT quartier, nom_region, sum(minutes_clients) AS mc, max(nb_clients) AS cl,
        sum(clients_impactes) AS ci, sum(nb_coupures) AS n FROM dm.mv_qualite_service WHERE annee = 2025
        GROUP BY 1, 2""")
    q["saidi"] = q.mc / q.cl
    q["saifi"] = q.ci / q.cl
    q = q.sort_values("saidi", ascending=False)
    c["top5_saidi"] = [{"zone": r.quartier, "region": r.nom_region, "saidi": round(float(r.saidi)),
                        "coupures": int(r.n)} for r in q.head(5).itertuples()]
    top5_mc = float(q.head(5).mc.sum())
    c["part_minutes_clients_top5_pct"] = round(top5_mc / float(q.mc.sum()) * 100, 1)
    causes = requete_df(cnx, """SELECT cause, count(*) AS n, sum(minutes_clients) AS mc FROM dw.fait_incidents i
        WHERE id_date >= 20250101 GROUP BY 1 ORDER BY 3 DESC""")
    c["causes_2025"] = {r.cause: {"n": int(r.n), "part_mc_pct": round(float(r.mc) / float(causes.mc.sum()) * 100, 1)}
                        for r in causes.itertuples()}

    r5 = executer_requete(cnx, "R5")
    actifs = int(num(cnx, "SELECT count(DISTINCT id_client) FROM dw.fait_consommation WHERE id_date >= 20251201"))
    c["compteurs_suspects"] = int(r5.id_compteur.nunique())
    c["alertes_suspects"] = len(r5)
    c["taux_suspects_pct"] = round(c["compteurs_suspects"] / actifs * 100, 1)
    verite = pd.read_csv(config.DOSSIER_BRUT / "controle" / "anomalies_injectees.csv")
    det = set(r5.id_compteur)
    verite["detecte"] = verite.id_compteur.isin(det)
    c["detection"] = {t: {"injectees": int(len(g)), "detectees": int(g.detecte.sum())}
                      for t, g in verite.groupby("type_anomalie")}
    c["faux_positifs"] = len(det - set(verite.id_compteur))

    # énergie non facturée estimée : compteurs restés bas après la première alerte
    h = requete_df(cnx, "SELECT id_compteur, id_semaine, kwh_moyen_demi_heure, nb_demi_heures FROM dm.mv_conso_hebdo_compteur")
    prem = r5.groupby("id_compteur").id_semaine.min()
    perte_kwh, persistants, liste_persistants = 0.0, 0, []
    for cpt, s0 in prem.items():
        x = h[h.id_compteur == cpt].sort_values("id_semaine")
        avant = x[x.id_semaine < s0].tail(4).kwh_moyen_demi_heure.mean()
        apres = x[x.id_semaine >= s0]
        if apres.kwh_moyen_demi_heure.tail(4).mean() < 0.5 * avant:      # chute durable
            persistants += 1
            liste_persistants.append(cpt)
            perte_kwh += float(((avant - apres.kwh_moyen_demi_heure) * apres.nb_demi_heures).clip(lower=0).sum())
    c["suspects_chute_durable"] = persistants
    c["energie_non_facturee_mwh"] = round(perte_kwh / 1000, 1)
    c["perte_mfcfa_estimee"] = round(perte_kwh * 120 / 1e6, 1)          # prix moyen ménage/commerce ~120 FCFA
    vol = requete_df(cnx, "SELECT sum(nb_lignes_source) AS s, sum(nb_lignes_faits) AS f FROM dw.etl_log WHERE statut='SUCCES'")
    c["lignes_source"] = int(vol.s.iloc[0])
    c["lignes_faits"] = int(vol.f.iloc[0])
    (config.DOSSIER_SORTIES / "chiffres_cles.json").write_text(json.dumps(c, ensure_ascii=False, indent=2),
                                                                encoding="utf-8")

    # ---------------------------------------------------------------- figures
    mens = requete_df(cnx, """SELECT d.annee, d.mois, sum(kwh)/1000 AS mwh FROM dw.fait_consommation f
        JOIN dw.dim_date d USING (id_date) GROUP BY 1, 2 ORDER BY 1, 2""")
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    mois = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
    for a, coul, st in [(2024, GRIS, "--"), (2025, BLEU, "-")]:
        s = mens[mens.annee == a]
        ax.plot(mois, s.mwh, st, color=coul, marker="o", ms=3, lw=1.8, label=str(a))
    ax.set_ylabel("MWh")
    ax.set_title(f"La consommation progresse de {c['variation_conso_pct']} % en 2025 "
                 f"({c['variation_perimetre_constant_pct']} % à parc constant)".replace(".", ","), loc="left")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=.3)
    sauver(fig, "evolution_mensuelle")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    lib = prof.drop_duplicates("id_temps").set_index("id_temps")["libelle"]
    for seg, g in prof.groupby("segment"):
        y = g.set_index("id_temps")["kwh_ouvre"]
        ax.plot(range(48), y / y.mean(), color=COULEURS_SEG[seg], lw=1.8, label=seg)
    ax.axvspan(36, 44, color=ORANGE, alpha=.08)
    ax.text(40, 0.12, "pointe soir", ha="center", color=ORANGE, fontsize=8)
    ax.set_xticks(range(0, 48, 4))
    ax.set_xticklabels([lib[i + 1][:5] for i in range(0, 48, 4)])
    ax.set_ylabel("indice (moyenne = 1)")
    ax.set_title("Profil de charge d'un jour ouvré en 2025, par segment", loc="left")
    ax.legend(frameon=False, ncol=4, fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.12))
    ax.grid(axis="y", alpha=.3)
    sauver(fig, "profil_charge")

    det_r2 = r2[(r2.segment != "Tous segments") & (r2.tranche != "Toute la journée")]
    piv = det_r2.pivot(index="segment", columns="tranche", values="part_pct")[
        ["Nuit", "Matin", "Après-midi", "Pointe soir", "Soirée"]]
    fig, ax = plt.subplots(figsize=(6.0, 2.4))
    im = ax.imshow(piv.to_numpy(dtype=float), cmap="Blues", aspect="auto")
    ax.set_xticks(range(5)); ax.set_xticklabels(piv.columns)
    ax.set_yticks(range(len(piv))); ax.set_yticklabels(piv.index)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = float(piv.iloc[i, j])
            ax.text(j, i, f"{v:.1f} %".replace(".", ","), ha="center", va="center",
                    color="white" if v > 30 else "black", fontsize=8)
    ax.set_title("Répartition de la consommation 2025 de chaque segment par tranche (CUBE)", loc="left")
    sauver(fig, "cube_segment_tranche")

    mj = requete_df(cnx, """SELECT segment, temperature_moy, kwh_par_compteur FROM dm.mv_meteo_conso_jour
        WHERE jour_ouvre AND segment IN ('Ménage', 'Commerce') AND nom_region = 'Littoral'""")
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.6))
    for ax, seg in zip(axes, ["Ménage", "Commerce"]):
        g = mj[mj.segment == seg]
        ax.scatter(g.temperature_moy, g.kwh_par_compteur, s=6, alpha=.5, color=COULEURS_SEG[seg])
        ax.set_title(f"{seg} (r = {c['correlation'][seg]['corr']:.2f})".replace(".", ","), loc="left")
        ax.set_xlabel("température moyenne du jour (°C)")
        ax.set_ylabel("kWh par compteur et par jour")
        ax.grid(alpha=.3)
    fig.suptitle("Effet de la chaleur sur la consommation (Littoral, jours ouvrés)", x=0.01, ha="left",
                 fontsize=10, fontweight="bold")
    sauver(fig, "effet_meteo")

    top = q.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.0, 2.9))
    col = [ROUGE if v > 2500 else ORANGE if v > 1500 else VERT for v in top.saidi]
    ax.barh(top.quartier + " (" + top.nom_region + ")", top.saidi, color=col)
    ax.axvline(1500, color=GRIS, ls="--", lw=1)
    ax.text(1520, len(top) - 0.4, "objectif 1 500 min", color=GRIS, fontsize=7)
    ax.set_xlabel("SAIDI 2025 (minutes de coupure par client)")
    ax.set_title("Les 10 zones au SAIDI le plus élevé en 2025", loc="left")
    sauver(fig, "saidi_zones")

    cpt = liste_persistants[0]       # exemple de chute durable (profil de fraude)
    ex = h[h.id_compteur == cpt].sort_values("id_semaine").reset_index(drop=True)
    al = set(r5[r5.id_compteur == cpt].id_semaine)
    fig, ax = plt.subplots(figsize=(6.4, 2.5))
    ax.plot(range(len(ex)), ex.kwh_moyen_demi_heure * 336, color=BLEU, lw=1.5)
    idx = [i for i, s in enumerate(ex.id_semaine) if s in al]
    ax.scatter(idx, ex.kwh_moyen_demi_heure.iloc[idx] * 336, color=ROUGE, zorder=3, s=20, label="semaine en alerte")
    pas = max(1, len(ex) // 8)
    ax.set_xticks(range(0, len(ex), pas))
    ax.set_xticklabels([f"{str(s)[:4]}-S{str(s)[4:]}" for s in ex.id_semaine.iloc[::pas]], fontsize=7)
    ax.set_ylabel("kWh par semaine")
    ax.set_title(f"Compteur {cpt} : chute brutale et durable de la consommation", loc="left")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=.3)
    sauver(fig, "exemple_suspect")
    c["exemple_suspect"] = cpt

    q1 = pd.read_csv(config.DOSSIER_MESURES / "mesures_2025-03.csv.gz", parse_dates=["horodatage"])
    q1 = q1[(q1.id_compteur == "CPT-00042") & (q1.horodatage.dt.date == pd.Timestamp("2025-03-12").date())]
    fig, ax = plt.subplots(figsize=(6.4, 2.3))
    ax.bar(q1.horodatage.dt.strftime("%H:%M"), q1.kwh, color=BLEU, width=.8)
    ax.set_xticks(range(0, len(q1), 4))
    ax.set_xticklabels(q1.horodatage.dt.strftime("%H:%M").iloc[::4], fontsize=7)
    ax.set_ylabel("kWh")
    ax.set_title("Q1 : courbe de charge du compteur CPT-00042 le 12/03/2025 (48 lignes, 1 partition)", loc="left")
    sauver(fig, "q1_courbe_charge")

    (config.DOSSIER_SORTIES / "chiffres_cles.json").write_text(json.dumps(c, ensure_ascii=False, indent=2),
                                                                encoding="utf-8")
    print(json.dumps(c, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
