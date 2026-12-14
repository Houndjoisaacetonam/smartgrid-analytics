"""Schémas d'architecture et du modèle en flocon (images pour le rapport)."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

FIG = config.DOSSIER_SORTIES / "figures"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans"})


def boite(ax, x, y, w, h, titre, lignes=(), coul="#1F4E79", fond="#EAF1F8", taille=8, pas=0.36, decal=0.62):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fond, ec=coul, lw=1.2))
    ax.text(x + w / 2, y + h - 0.16, titre, ha="center", va="top", fontsize=taille + 0.5,
            fontweight="bold", color=coul)
    for i, l in enumerate(lignes):
        ax.text(x + w / 2, y + h - decal - i * pas, l, ha="center", va="top", fontsize=taille - 0.5, color="#333")


def fleche(ax, x0, y0, x1, y1, coul="#555"):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", color=coul, lw=1.2, shrinkA=2, shrinkB=2))


def architecture():
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.set_xlim(0, 15); ax.set_ylim(0.0, 6.6); ax.axis("off")
    couches = ["1. Sources", "2. Staging", "3. Entrepôt", "4. Datamarts", "5. Restitution"]
    xs = [0.1, 3.3, 6.2, 9.1, 12.0]
    for x, c in zip(xs, couches):
        ax.text(x + 1.3, 6.45, c, ha="center", fontsize=8.5, fontweight="bold", color="#7F6000")
    boite(ax, 0.1, 4.2, 2.6, 1.9, "Cassandra", ["mesures 30 min", "4 tables (Q1-Q4)"])
    boite(ax, 0.1, 2.2, 2.6, 1.8, "Redis", ["état temps réel", "Hash, TTL, ZSET"], coul="#B03A2E", fond="#FBEDEB")
    boite(ax, 0.1, 0.2, 2.6, 1.8, "Fichiers CSV", ["clients, tarifs,", "météo, coupures"], coul="#555", fond="#F2F2F2")
    boite(ax, 3.3, 1.6, 2.4, 3.6, "ETL Python", ["extraction", "transformation", "contrôle qualité", "", "schéma staging", "(PostgreSQL)"],
          coul="#7F6000", fond="#FFF6DD")
    boite(ax, 6.2, 1.6, 2.4, 3.6, "Schéma dw", ["modèle en flocon", "2 faits, 9 dims", "partitions/mois", "SCD 2", "etl_log"])
    boite(ax, 9.1, 1.6, 2.4, 3.6, "Schéma dm", ["vues", "matérialisées :", "Commercial", "Technique", "Pertes"], coul="#2E7D32", fond="#EAF5EA")
    boite(ax, 12.0, 1.6, 2.8, 3.6, "Power BI", ["modèle sémantique", "mesures DAX", "3 tableaux de bord", "note de synthèse"],
          coul="#5B2C6F", fond="#F4ECF7")
    for y in (5.1, 3.1, 1.1):
        fleche(ax, 2.7, y, 3.3, 3.4)
    fleche(ax, 5.7, 3.4, 6.2, 3.4); fleche(ax, 8.6, 3.4, 9.1, 3.4); fleche(ax, 11.5, 3.4, 12.0, 3.4)
    ax.annotate("", xy=(13.4, 1.6), xytext=(1.4, 2.2),
                arrowprops=dict(arrowstyle="-|>", color="#B03A2E", lw=1, ls="--",
                                connectionstyle="arc3,rad=0.25"))
    ax.text(9.6, 0.9, "alertes temps réel (supervision)", color="#B03A2E", fontsize=7, ha="center")
    fig.savefig(FIG / "architecture.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def flocon():
    import functools
    global boite
    boite_base = boite
    boite = functools.partial(boite_base, pas=0.46, decal=0.85)
    fig, ax = plt.subplots(figsize=(7.2, 6.2))
    ax.set_xlim(0, 16); ax.set_ylim(0, 12.6); ax.axis("off")
    F, FF = "#B03A2E", "#FBEDEB"
    boite(ax, 5.4, 4.7, 4.8, 4.6, "Fait_Consommation",
          ["id_date, id_temps, sk_compteur", "id_client, id_zone, sk_tarif", "id_meteo", "kwh, montant_estime",
           "est_heure_pleine, qualite", "grain : compteur x 30 min", "partitionnée par mois"], coul=F, fond=FF, taille=7.6)
    boite(ax, 5.4, 0.2, 4.8, 2.6, "Fait_Incidents",
          ["id_date, id_temps, id_zone", "id_meteo, duree_minutes", "nb_clients_impactes", "grain : une coupure"],
          coul=F, fond=FF, taille=8)
    dims = {
        "Dim_Date": (0.2, 9.6, ["date, semaine, mois", "trimestre, année", "jour ouvré / férié"]),
        "Dim_Temps": (0.2, 6.4, ["48 demi-heures", "tranche horaire", "HP / HC"]),
        "Dim_Compteur": (5.9, 10.0, ["SCD 2 sur statut", "date_debut, date_fin", "est_courant"]),
        "Dim_Tarif": (11.6, 9.6, ["SCD 2", "prix HP / HC", "date_effet"]),
        "Dim_Meteo": (11.4, 3.4, ["temp., humidité", "pluie, catégorie", "région x date x h"]),
        "Dim_Client": (0.2, 3.2, ["code, nom", "téléphone masqué"]),
        "Dim_Zone": (11.6, 6.4, ["quartier, commune", "latitude, longitude"]),
    }
    for n, (x, y, l) in dims.items():
        boite(ax, x, y, 4.2 if n == "Dim_Zone" else 3.6 if n == "Dim_Meteo" else 3.8, 2.3, n, l, taille=8)
    boite(ax, 0.2, 0.2, 3.8, 2.0, "Dim_TypeClient", ["segment (flocon)"], coul="#2E7D32", fond="#EAF5EA", taille=8)
    boite(ax, 12.6, 0.2, 3.3, 2.0, "Dim_Region", ["département", "(flocon)"], coul="#2E7D32", fond="#EAF5EA", taille=8)
    c = (7.8, 7.05)
    for n, (x, y, _) in dims.items():
        cx, cy = x + 1.9, y + 1.15
        ax.plot([cx, c[0]], [cy, c[1]], color="#999", lw=1, zorder=0)
    for n in ["Dim_Date", "Dim_Temps"]:
        x, y, _ = dims[n]
        ax.plot([x + 3.8, 6.8], [y + 1.15, 1.5], color="#E3B5AF", lw=1, ls="--", zorder=0)
    for n in ["Dim_Zone", "Dim_Meteo"]:
        x, y, _ = dims[n]
        ax.plot([x, 9.0], [y + 1.15, 1.5], color="#E3B5AF", lw=1, ls="--", zorder=0)
    fleche(ax, 2.1, 3.2, 2.1, 2.2, "#2E7D32")
    fleche(ax, 15.55, 6.4, 15.55, 2.2, "#2E7D32")
    fleche(ax, 13.2, 3.4, 13.6, 2.2, "#2E7D32")
    ax.text(8, 12.45, "Modèle en flocon de l'entrepôt (schéma dw)", ha="center", fontsize=10, fontweight="bold")
    fig.savefig(FIG / "modele_flocon.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    boite = boite_base


if __name__ == "__main__":
    architecture()
    flocon()
    print("schémas écrits dans", FIG)
