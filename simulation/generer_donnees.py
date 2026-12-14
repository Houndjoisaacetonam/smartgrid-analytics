"""Simulation des données SmartGrid (option B du sujet).

Produit, dans data/brut :
  - les référentiels CSV : zones, types de clients, clients, compteurs,
    historique des statuts, tarifs, météo horaire par région ;
  - les coupures et les événements (surconsommations, retours de tension) ;
  - les mesures demi-horaires, un fichier CSV compressé par mois ;
  - dans data/brut/controle, la liste des anomalies injectées (vérité
    terrain), qui sert uniquement à évaluer la détection d'anomalies.

Les anomalies sont injectées volontairement : fraudes (chute durable de la
consommation), pannes de compteur, pertes de transmission, valeurs
aberrantes, coupures de zone et délestages.

Utilisation :  python simulation/generer_donnees.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

rng = np.random.default_rng(config.GRAINE)

# ---------------------------------------------------------------------------
# 1. Géographie : 23 quartiers dans 4 communes (une commune par département)
# ---------------------------------------------------------------------------
ZONES = [
    # code, quartier, commune, region, lat, lon, fragilite (coupures / mois)
    ("COT-AKP", "Akpakpa", "Cotonou", "Littoral", 6.355, 2.455, 2.6),
    ("COT-CAD", "Cadjèhoun", "Cotonou", "Littoral", 6.355, 2.385, 0.8),
    ("COT-FID", "Fidjrossè", "Cotonou", "Littoral", 6.370, 2.350, 1.2),
    ("COT-GAN", "Ganhi", "Cotonou", "Littoral", 6.355, 2.430, 0.6),
    ("COT-GBE", "Gbégamey", "Cotonou", "Littoral", 6.370, 2.405, 1.0),
    ("COT-AGL", "Agla", "Cotonou", "Littoral", 6.390, 2.380, 1.9),
    ("COT-ZOG", "Zogbo", "Cotonou", "Littoral", 6.385, 2.410, 1.4),
    ("COT-SRI", "Sainte-Rita", "Cotonou", "Littoral", 6.375, 2.420, 0.9),
    ("PNO-OUA", "Ouando", "Porto-Novo", "Ouémé", 6.505, 2.615, 1.5),
    ("PNO-TOK", "Tokpota", "Porto-Novo", "Ouémé", 6.485, 2.620, 1.3),
    ("PNO-DJE", "Djègan-Kpèvi", "Porto-Novo", "Ouémé", 6.480, 2.600, 2.0),
    ("PNO-HOU", "Houinmè", "Porto-Novo", "Ouémé", 6.495, 2.625, 1.1),
    ("PNO-DOW", "Dowa", "Porto-Novo", "Ouémé", 6.490, 2.610, 1.7),
    ("ABC-GOD", "Godomey", "Abomey-Calavi", "Atlantique", 6.400, 2.340, 2.2),
    ("ABC-CEN", "Calavi-Centre", "Abomey-Calavi", "Atlantique", 6.450, 2.355, 1.6),
    ("ABC-TOG", "Togba", "Abomey-Calavi", "Atlantique", 6.470, 2.320, 3.0),
    ("ABC-AKA", "Akassato", "Abomey-Calavi", "Atlantique", 6.500, 2.360, 3.4),
    ("ABC-TGD", "Togoudo", "Abomey-Calavi", "Atlantique", 6.430, 2.340, 2.4),
    ("PKO-BAN", "Banikanni", "Parakou", "Borgou", 9.345, 2.615, 2.9),
    ("PKO-ZON", "Zongo", "Parakou", "Borgou", 9.335, 2.630, 2.5),
    ("PKO-ALB", "Albarika", "Parakou", "Borgou", 9.350, 2.605, 2.1),
    ("PKO-LAD", "Ladjifarani", "Parakou", "Borgou", 9.320, 2.620, 3.6),
    ("PKO-TIT", "Titirou", "Parakou", "Borgou", 9.360, 2.640, 3.1),
]
zones = pd.DataFrame(ZONES, columns=["code_zone", "quartier", "commune", "region",
                                     "latitude", "longitude", "fragilite"])
REGIONS = ["Littoral", "Ouémé", "Atlantique", "Borgou"]
POIDS_COMMUNE = {"Cotonou": 0.40, "Abomey-Calavi": 0.25, "Porto-Novo": 0.20, "Parakou": 0.15}
CROISSANCE_2025 = {"Littoral": 1.03, "Ouémé": 1.02, "Atlantique": 1.08, "Borgou": 1.06}

# ---------------------------------------------------------------------------
# 2. Segments de clientèle et profils de charge
# ---------------------------------------------------------------------------
TYPES = pd.DataFrame([
    ("MEN", "Ménage"), ("COM", "Commerce"), ("IND", "Industrie"), ("ADM", "Administration")],
    columns=["code_type", "segment"])
PART_SEGMENT = {"MEN": 0.72, "COM": 0.18, "ADM": 0.06, "IND": 0.04}
# consommation journalière moyenne (kWh) et dispersion log-normale
CONSO_JOUR = {"MEN": (6.5, 0.45), "COM": (35, 0.5), "ADM": (90, 0.4), "IND": (700, 0.5)}
# sensibilité à la chaleur (climatisation) : +beta par °C au-dessus de 27 °C
BETA_TEMP = {"MEN": 0.030, "COM": 0.050, "ADM": 0.060, "IND": 0.010}
# plafond physique par demi-heure (kWh) lié à la puissance souscrite
PUISSANCE_KVA = {"MEN": 6, "COM": 30, "ADM": 80, "IND": 800}
SEGMENTS = ["MEN", "COM", "ADM", "IND"]


def profil(points):
    """Construit un profil de 48 demi-heures par interpolation de points (heure, niveau)."""
    h = np.arange(48) / 2
    xs, ys = zip(*points)
    return np.interp(h, xs, ys)


PROFILS = {
    # (jour ouvré, week-end ou jour férié)
    "MEN": (profil([(0, .30), (5, .25), (6.5, .65), (8, .55), (12, .45), (17, .55), (19, .95),
                    (20.5, 1.0), (22, .80), (23.5, .40)]),
            profil([(0, .32), (6, .30), (8, .60), (12, .65), (17, .65), (19, 1.0), (21, 1.0),
                    (23.5, .45)]) * 1.10),
    "COM": (profil([(0, .15), (6, .15), (7.5, .70), (9, 1.0), (13, 1.15), (16, 1.05), (19, .90),
                    (20.5, .45), (22, .18), (23.5, .15)]),
            profil([(0, .15), (7, .15), (9, .70), (13, .80), (18, .70), (21, .30), (23.5, .15)]) * .70),
    "ADM": (profil([(0, .12), (7, .15), (8, .90), (10, 1.0), (14, 1.05), (17, .80), (18, .25),
                    (23.5, .12)]),
            profil([(0, .12), (23.5, .12)]) * 1.0),
    "IND": (profil([(0, .45), (5.5, .50), (6.5, 1.0), (14, 1.0), (14.5, .95), (21.5, 1.0),
                    (22.5, .55), (23.5, .45)]),
            profil([(0, .40), (6, .45), (8, .60), (18, .60), (22, .45), (23.5, .40)])),
}
# normalisation : la somme des 48 coefficients d'un jour ouvré vaut 1
FORME = np.zeros((4, 2, 48))
for k, seg in enumerate(SEGMENTS):
    ouvre, repos = PROFILS[seg]
    FORME[k, 0] = ouvre / ouvre.sum()
    FORME[k, 1] = repos / ouvre.sum()

NOMS = ["Houndjo", "Adjovi", "Agossou", "Ahouandjinou", "Dossou", "Hounkpatin", "Kpadonou",
        "Sossa", "Zinsou", "Gbaguidi", "Akpovi", "Tossou", "Avocè", "Lokossou", "Assogba",
        "Hounsou", "Dansou", "Kiki", "Djossou", "Bio", "Orou", "Sanni", "Yarou", "Chabi",
        "Gounou", "Worou", "Soumanou", "Alassane", "Badarou", "Akanni", "Atin", "Glèlè",
        "Hessou", "Amoussou", "Codjo", "Fagla", "Vodounon", "Ahyi", "Dégbé", "Kossou"]
PRENOMS = ["Koffi", "Comlan", "Sèna", "Afi", "Rachidatou", "Moussa", "Aïcha", "Ulrich", "Arnaud",
           "Brice", "Gildas", "Mireille", "Prudence", "Romaric", "Fiacre", "Euloge", "Josué",
           "Nadège", "Bernadette", "Fatoumata", "Ibrahim", "Abdou", "Chantal", "Hervé",
           "Sylvain", "Pélagie", "Edwige", "Fifamè", "Dodji", "Sêdjro", "Mahugnon", "Caleb"]
COMMERCES = ["Boutique", "Pharmacie", "Supermarché", "Hôtel", "Restaurant", "Cybercafé",
             "Quincaillerie", "Boulangerie", "Salon de coiffure", "Atelier de couture"]
INDUSTRIES = ["Égrenage de coton", "Transformation de cajou", "Boulangerie industrielle",
              "Fabrique de glace", "Recyclage plastique", "Atelier métallurgique",
              "Imprimerie", "Eau minérale", "Huilerie", "Menuiserie industrielle"]
ADMINS = ["Mairie annexe", "Centre de santé", "CEG", "Lycée", "Commissariat",
          "Direction départementale", "Bibliothèque municipale", "Centre de promotion sociale"]
MODELES = ["Itron ACE6000", "Landis+Gyr E450", "Hexing HXE310", "Sagemcom XS"]


def jours_feries():
    f = pd.read_csv(config.RACINE / "referentiels" / "jours_feries_benin.csv", parse_dates=["date"])
    return set(f["date"].dt.date)


# ---------------------------------------------------------------------------
# 3. Clients et compteurs
# ---------------------------------------------------------------------------
def generer_clients_compteurs(debut, fin):
    n = config.NB_COMPTEURS
    seg = rng.choice(SEGMENTS, size=n, p=[PART_SEGMENT[s] for s in SEGMENTS])
    # répartition géographique : les industries se concentrent dans quelques quartiers
    communes = list(POIDS_COMMUNE)
    code_zone = []
    for s in seg:
        if s == "IND":
            code_zone.append(rng.choice(["COT-AKP", "COT-AKP", "ABC-GOD", "PKO-ZON", "PNO-DJE"]))
        else:
            c = rng.choice(communes, p=list(POIDS_COMMUNE.values()))
            code_zone.append(rng.choice(zones.loc[zones.commune == c, "code_zone"].to_numpy()))
    code_zone = np.array(code_zone)
    quartier = zones.set_index("code_zone").loc[code_zone, "quartier"].to_numpy()

    noms = []
    for s, q in zip(seg, quartier):
        if s == "MEN":
            noms.append(f"{rng.choice(PRENOMS)} {rng.choice(NOMS).upper()}")
        elif s == "COM":
            noms.append(f"{rng.choice(COMMERCES)} {rng.choice(NOMS)}")
        elif s == "IND":
            noms.append(f"{rng.choice(INDUSTRIES)} {q}")
        else:
            noms.append(f"{rng.choice(ADMINS)} de {q}")

    # 92 % des compteurs sont posés avant le début ; 8 % pendant la période
    # (nouveaux raccordements, plus nombreux à Abomey-Calavi)
    d0, d1 = pd.Timestamp(debut), pd.Timestamp(fin)
    anciens = pd.to_datetime(rng.integers(pd.Timestamp("2019-01-01").value // 86_400_000_000_000,
                                          d0.value // 86_400_000_000_000, n), unit="D")
    p_nouveau = np.where(np.char.startswith(code_zone.astype(str), "ABC"), 0.16, 0.06)
    nouveau = rng.random(n) < p_nouveau
    recents = pd.to_datetime(rng.integers(d0.value // 86_400_000_000_000,
                                          (d1 - pd.Timedelta(days=60)).value // 86_400_000_000_000, n),
                             unit="D")
    date_pose = np.where(nouveau, recents, anciens)
    date_pose = pd.to_datetime(date_pose).normalize()
    date_souscription = date_pose - pd.to_timedelta(rng.integers(3, 40, n), unit="D")

    ids = [f"CPT-{i:05d}" for i in range(1, n + 1)]
    codes_clients = [f"CLI-{i:05d}" for i in range(1, n + 1)]
    telephones = [f"01 {rng.integers(90, 98)} {rng.integers(10, 99)} {rng.integers(10, 99)} "
                  f"{rng.integers(10, 99)}" for _ in range(n)]
    clients = pd.DataFrame({
        "code_client": codes_clients, "nom_client": noms, "code_type": seg,
        "telephone": telephones, "code_zone": code_zone,
        "date_souscription": date_souscription.date})
    compteurs = pd.DataFrame({
        "id_compteur": ids, "code_client": codes_clients, "code_zone": code_zone,
        "modele": rng.choice(MODELES, n, p=[.35, .30, .20, .15]),
        "date_pose": date_pose.date,
        "puissance_kva": [PUISSANCE_KVA[s] for s in seg]})
    return clients, compteurs


# ---------------------------------------------------------------------------
# 4. Météo horaire par région
# ---------------------------------------------------------------------------
T_MOIS = {  # température moyenne mensuelle (°C)
    "cote": [27.5, 28.5, 29.0, 29.0, 28.0, 26.5, 25.8, 25.5, 26.2, 27.0, 28.0, 27.5],
    "nord": [26.5, 28.5, 30.5, 30.0, 28.5, 26.5, 25.5, 25.0, 25.5, 26.5, 27.0, 26.0],
}
AMPLITUDE = {"cote": [3.5] * 12, "nord": [7, 7, 6.5, 5.5, 4.5, 4, 3.5, 3.5, 4, 4.5, 6, 7]}
P_PLUIE = {  # probabilité qu'un jour soit pluvieux
    "cote": [.03, .06, .15, .35, .50, .65, .35, .20, .30, .40, .20, .05],
    "nord": [0, .01, .05, .20, .40, .55, .65, .75, .70, .35, .05, 0],
}


def generer_meteo(debut, fin):
    heures = pd.date_range(debut, pd.Timestamp(fin) + pd.Timedelta(hours=23), freq="h")
    jours = pd.date_range(debut, fin, freq="D")
    lignes = []
    for region in REGIONS:
        clim = "nord" if region == "Borgou" else "cote"
        # anomalie journalière autocorrélée (AR(1))
        anomalie = np.zeros(len(jours))
        for i in range(1, len(jours)):
            anomalie[i] = 0.75 * anomalie[i - 1] + rng.normal(0, 0.6)
        pluie_jour = rng.random(len(jours)) < np.array(P_PLUIE[clim])[jours.month - 1]
        heure_pluie = rng.integers(12, 23, len(jours))
        duree_pluie = rng.integers(1, 5, len(jours))
        intensite = rng.gamma(1.6, 6, len(jours))

        m = heures.month.to_numpy() - 1
        j = (heures.normalize() - pd.Timestamp(debut)).days.to_numpy()
        h = heures.hour.to_numpy()
        diurne = np.cos((h - 14) / 24 * 2 * np.pi)      # maximum à 14 h, minimum vers 2 h
        t = (np.array(T_MOIS[clim])[m] + np.array(AMPLITUDE[clim])[m] * diurne + anomalie[j]
             + np.where(heures.year == 2025, 0.3, 0) + rng.normal(0, 0.4, len(heures)))
        pleut = pluie_jour[j] & (h >= heure_pluie[j]) & (h < heure_pluie[j] + duree_pluie[j])
        precip = np.where(pleut, intensite[j] / duree_pluie[j] * rng.uniform(.5, 1.5, len(h)), 0)
        t = np.where(pleut, t - 2.5, t)
        if clim == "cote":
            hum = 82 - 9 * diurne + rng.normal(0, 3, len(h))
        else:
            seche = np.isin(m, [10, 11, 0, 1, 2])
            hum = np.where(seche, 38, 78) - np.where(seche, 10, 8) * diurne + rng.normal(0, 4, len(h))
        hum = np.clip(np.where(pleut, hum + 10, hum), 12, 100)
        lignes.append(pd.DataFrame({
            "region": region, "date": heures.date, "heure": h,
            "temperature": t.round(1), "humidite": hum.round(0).astype(int),
            "precipitations_mm": precip.round(1)}))
    return pd.concat(lignes, ignore_index=True)


# ---------------------------------------------------------------------------
# 5. Coupures (incidents de zone et délestages régionaux)
# ---------------------------------------------------------------------------
CAUSES = ["Surcharge du transformateur", "Intempéries", "Défaut de câble", "Maintenance programmée"]


def generer_coupures(debut, fin, compteurs):
    jours = pd.date_range(debut, fin, freq="D")
    nb_cpt_zone = compteurs.groupby("code_zone").size()
    lignes = []
    for z in zones.itertuples():
        for d in jours:
            pluie = d.month in ([4, 5, 6, 7, 9, 10] if z.region != "Borgou" else [5, 6, 7, 8, 9])
            amelioration = 0.75 if (d.year == 2025 and z.commune == "Cotonou") else 1.0
            lam = z.fragilite / 30 * (1.6 if pluie else 1.0) * amelioration
            for _ in range(rng.poisson(lam)):
                p = np.array([.40, .30 if pluie else .10, .22, .08])
                cause = rng.choice(CAUSES, p=p / p.sum())
                if cause == "Surcharge du transformateur":
                    heure = rng.uniform(18, 22.5)
                elif cause == "Intempéries":
                    heure = rng.uniform(13, 23)
                elif cause == "Maintenance programmée":
                    heure = rng.uniform(8, 12)
                else:
                    heure = rng.uniform(0, 24)
                duree = float(np.clip(rng.lognormal(np.log(55), 0.8), 10, 480))
                if cause == "Maintenance programmée":
                    duree = float(rng.choice([120, 180, 240]))
                n_zone = int(nb_cpt_zone.get(z.code_zone, 0))
                touches = max(1, int(round(n_zone * rng.uniform(.4, 1.0)))) if n_zone else 0
                debut_c = d + pd.Timedelta(minutes=int(heure * 60))
                lignes.append((z.code_zone, z.region, debut_c, duree, touches, cause))
    # délestages : toutes les zones d'une région coupées en même temps (soir)
    for region, nb in [("Borgou", 26), ("Atlantique", 10), ("Ouémé", 8), ("Littoral", 4)]:
        for d in rng.choice(jours[jours.year == 2024], nb, replace=False):
            debut_c = pd.Timestamp(d) + pd.Timedelta(minutes=int(rng.uniform(18.5, 20) * 60))
            duree = float(rng.choice([90, 120, 150, 180]))
            for z in zones[zones.region == region].itertuples():
                n_zone = int(nb_cpt_zone.get(z.code_zone, 0))
                if n_zone:
                    lignes.append((z.code_zone, region, debut_c, duree, n_zone, "Délestage"))
    c = pd.DataFrame(lignes, columns=["code_zone", "region", "debut", "duree_minutes",
                                      "nb_clients_impactes", "cause"])
    c = c[c.nb_clients_impactes > 0].sort_values("debut").reset_index(drop=True)
    c["duree_minutes"] = c["duree_minutes"].round(0).astype(int)
    c["fin"] = c["debut"] + pd.to_timedelta(c["duree_minutes"], unit="m")
    c.insert(0, "id_coupure", [f"COU-{i:06d}" for i in range(1, len(c) + 1)])
    return c[["id_coupure", "code_zone", "region", "debut", "fin", "duree_minutes",
              "nb_clients_impactes", "cause"]]


# ---------------------------------------------------------------------------
# 6. Anomalies de compteurs (fraudes et pannes) et historique des statuts
# ---------------------------------------------------------------------------
def generer_anomalies(compteurs, clients, debut, fin):
    n = len(compteurs)
    seg = clients["code_type"].to_numpy()
    pose = pd.to_datetime(compteurs["date_pose"])
    eligibles = np.where(np.isin(seg, ["MEN", "COM"]) & (pose < pd.Timestamp("2024-06-01")))[0]
    fraudes = rng.choice(eligibles, size=max(1, int(0.04 * n)), replace=False)
    reste = np.setdiff1d(np.arange(n), fraudes)
    pannes = rng.choice(reste[pose.iloc[reste] < pd.Timestamp("2024-03-01")],
                        size=max(1, int(0.012 * n)), replace=False)
    lignes = []
    for i in fraudes:
        d = pd.Timestamp("2024-04-01") + pd.Timedelta(days=int(rng.integers(0, 600)))
        lignes.append((compteurs.id_compteur[i], "FRAUDE", d.normalize(), pd.NaT,
                       round(float(rng.uniform(.12, .28)), 2)))
    for i in pannes:
        d = pd.Timestamp("2024-02-01") + pd.Timedelta(days=int(rng.integers(0, 640)))
        lignes.append((compteurs.id_compteur[i], "PANNE", d.normalize(),
                       (d + pd.Timedelta(days=int(rng.integers(14, 45)))).normalize(), 0.0))
    anomalies = pd.DataFrame(lignes, columns=["id_compteur", "type_anomalie", "date_debut",
                                              "date_fin", "facteur"])

    # historique des statuts : ACTIF à la pose, EN_MAINTENANCE pendant les pannes
    # (détectées une semaine après), SOUS_SURVEILLANCE pour un tiers des fraudes
    # (repérées par les agents environ deux mois après le début).
    statuts = [(c.id_compteur, "ACTIF", pd.Timestamp(c.date_pose)) for c in compteurs.itertuples()]
    for a in anomalies.itertuples():
        if a.type_anomalie == "PANNE":
            statuts.append((a.id_compteur, "EN_MAINTENANCE", a.date_debut + pd.Timedelta(days=7)))
            statuts.append((a.id_compteur, "ACTIF", a.date_fin))
        elif rng.random() < 0.35:
            d = a.date_debut + pd.Timedelta(days=int(rng.integers(45, 90)))
            if d <= pd.Timestamp(fin):
                statuts.append((a.id_compteur, "SOUS_SURVEILLANCE", d))
    statuts = pd.DataFrame(statuts, columns=["id_compteur", "statut", "date_effet"])
    statuts = statuts.sort_values(["id_compteur", "date_effet"]).reset_index(drop=True)
    statuts["date_effet"] = statuts["date_effet"].dt.date
    return anomalies, statuts


def generer_tarifs():
    # prix en FCFA/kWh, hausse au 1er juillet 2025 (déclenche la SCD de type 2)
    lignes = [
        ("T-MEN", "MEN", "Tarif domestique", 115, 95, "2020-01-01"),
        ("T-COM", "COM", "Tarif professionnel", 128, 108, "2020-01-01"),
        ("T-ADM", "ADM", "Tarif administration", 130, 110, "2020-01-01"),
        ("T-IND", "IND", "Tarif industriel moyenne tension", 105, 82, "2020-01-01"),
        ("T-MEN", "MEN", "Tarif domestique", 122, 98, "2025-07-01"),
        ("T-COM", "COM", "Tarif professionnel", 136, 104, "2025-07-01"),
        ("T-ADM", "ADM", "Tarif administration", 138, 112, "2025-07-01"),
        ("T-IND", "IND", "Tarif industriel moyenne tension", 112, 80, "2025-07-01"),
    ]
    return pd.DataFrame(lignes, columns=["code_tarif", "code_type", "libelle",
                                         "prix_kwh_hp", "prix_kwh_hc", "date_effet"])


# ---------------------------------------------------------------------------
# 7. Mesures demi-horaires, générées mois par mois (vectorisé)
# ---------------------------------------------------------------------------
def generer_mesures(clients, compteurs, meteo, coupures, anomalies, debut, fin):
    config.DOSSIER_MESURES.mkdir(parents=True, exist_ok=True)
    n = len(compteurs)
    seg_idx = np.array([SEGMENTS.index(s) for s in clients["code_type"]])
    reg_of_zone = zones.set_index("code_zone")["region"]
    reg_idx = np.array([REGIONS.index(reg_of_zone[z]) for z in compteurs["code_zone"]])
    zone_codes = compteurs["code_zone"].to_numpy()
    moy = np.array([CONSO_JOUR[SEGMENTS[k]][0] for k in seg_idx])
    sig = np.array([CONSO_JOUR[SEGMENTS[k]][1] for k in seg_idx])
    base = moy * np.exp(rng.normal(0, sig) - sig ** 2 / 2)
    beta = np.array([BETA_TEMP[SEGMENTS[k]] for k in seg_idx])
    plafond = np.array([PUISSANCE_KVA[SEGMENTS[k]] * 0.5 for k in seg_idx])
    croissance = np.array([CROISSANCE_2025[REGIONS[r]] for r in reg_idx])
    pose = pd.to_datetime(compteurs["date_pose"]).to_numpy()
    feries = jours_feries()

    # météo : matrice (région, heure)
    meteo = meteo.copy()
    meteo["ts"] = pd.to_datetime(meteo["date"]) + pd.to_timedelta(meteo["heure"], unit="h")
    temp = meteo.pivot(index="ts", columns="region", values="temperature")[REGIONS]

    evenements = []
    stats = []
    mois = pd.period_range(debut, fin, freq="M")
    idx_cpt = {c: i for i, c in enumerate(compteurs["id_compteur"])}
    for p in mois:
        t0 = max(p.start_time, pd.Timestamp(debut))
        t1 = min(p.end_time.floor("30min"), pd.Timestamp(fin) + pd.Timedelta(hours=23, minutes=30))
        ts = pd.date_range(t0, t1, freq="30min")
        H = len(ts)
        hh = (ts.hour * 2 + ts.minute // 30).to_numpy()
        jour = ts.normalize()
        # profil « repos » le week-end et les jours fériés (administrations fermées)
        repos = ((ts.dayofweek >= 5) | np.isin(jour.date, list(feries))).astype(int)
        forme = FORME[seg_idx[:, None], repos[None, :], hh[None, :]]
        t_heure = temp.reindex(ts.floor("h")).to_numpy().T          # (4, H)
        t_mat = t_heure[reg_idx]                                     # (n, H)
        effet_chaleur = 1 + beta[:, None] * np.clip(t_mat - 27, 0, None)
        n_jours = (jour - jour[0]).days.to_numpy()
        bruit_jour = np.exp(rng.normal(0, .08, (n, n_jours.max() + 1)))[:, n_jours]
        bruit = np.exp(rng.normal(0, .18, (n, H)) - .18 ** 2 / 2)
        an = np.where(ts.year == 2025, 1, 0)
        kwh = base[:, None] * forme * effet_chaleur * bruit_jour * bruit * \
            np.where(an[None, :] == 1, croissance[:, None], 1.0)
        tension = rng.normal(230, 3.5, (n, H))
        # baisse de tension aux heures de pointe dans les zones fragiles
        fragile = zones.set_index("code_zone").loc[zone_codes, "fragilite"].to_numpy()
        pointe = (hh >= 37) & (hh <= 44)
        tension -= np.outer(np.clip(fragile - 1.5, 0, None) * 4, pointe)

        # anomalies de compteur
        for a in anomalies.itertuples():
            i = idx_cpt[a.id_compteur]
            if a.type_anomalie == "FRAUDE":
                m = ts >= a.date_debut
                kwh[i, m] *= a.facteur
            else:
                m = (ts >= a.date_debut) & (ts < a.date_fin)
                kwh[i, m] = 0.0
                tension[i, m] = 0.0

        # coupures : consommation nulle pour une partie des compteurs de la zone
        cm = coupures[(coupures.fin > t0) & (coupures.debut <= t1 + pd.Timedelta(minutes=30))]
        for c in cm.itertuples():
            cand = np.where(zone_codes == c.code_zone)[0]
            touches = rng.choice(cand, size=min(len(cand), c.nb_clients_impactes), replace=False)
            m = (ts + pd.Timedelta(minutes=30) > c.debut) & (ts < c.fin)
            if not m.any():
                continue
            kwh[np.ix_(touches, np.where(m)[0])] = 0.0
            tension[np.ix_(touches, np.where(m)[0])] = 0.0
            k = np.searchsorted(ts, c.fin)
            if k < H:  # pic au retour de la tension
                tension[touches, k] = rng.uniform(245, 258, len(touches))
                for i in touches[:3]:
                    evenements.append((compteurs.id_compteur[i], "RETOUR_TENSION", ts[k],
                                       round(float(tension[i, k]), 1)))

        # surconsommations réelles (ponctuelles, sous le plafond physique)
        sur = rng.random((n, H)) < 0.0012
        kwh = np.where(sur, np.minimum(kwh * rng.uniform(2.5, 3.5, (n, H)), plafond[:, None] * .95), kwh)
        for i, t in zip(*np.where(sur & (kwh > 0))):
            evenements.append((compteurs.id_compteur[i], "SURCONSOMMATION", ts[t], round(float(kwh[i, t]), 3)))

        # valeurs aberrantes (erreurs de capteur)
        ab = rng.random((n, H)) < 0.0002
        signe = rng.random((n, H)) < 0.35
        kwh = np.where(ab & signe, -np.abs(kwh) - rng.uniform(.1, 2, (n, H)), kwh)
        kwh = np.where(ab & ~signe, plafond[:, None] * rng.uniform(3, 12, (n, H)), kwh)

        # compteurs pas encore posés et pertes de transmission
        present = ts.to_numpy()[None, :] >= pose[:, None]
        perte = rng.random((n, H)) < 0.006
        # trous plus longs : 1 % des compteurs-jours perdent un bloc de 2 à 10 mesures
        for i in range(n):
            for d in np.where(rng.random(n_jours.max() + 1) < 0.01)[0]:
                debut_trou = np.where(n_jours == d)[0][0] + rng.integers(0, 40)
                perte[i, debut_trou: debut_trou + rng.integers(2, 11)] = True
        garde = present & ~perte

        ii, tt = np.where(garde)
        df = pd.DataFrame({
            "id_compteur": compteurs["id_compteur"].to_numpy()[ii],
            "horodatage": ts.to_numpy()[tt],
            "kwh": kwh[ii, tt].round(4),
            "tension": tension[ii, tt].round(1)})
        df.to_csv(config.DOSSIER_MESURES / f"mesures_{p}.csv.gz", index=False,
                  date_format="%Y-%m-%d %H:%M:%S", compression="gzip")
        stats.append((str(p), len(df), int(present.sum()), round(float(df.kwh.clip(lower=0).sum()), 1)))
        print(f"  {p} : {len(df):>9,} mesures".replace(",", " "))
    ev = pd.DataFrame(evenements, columns=["id_compteur", "type_evenement", "horodatage", "valeur"])
    ev.insert(0, "id_evenement", [f"EVT-{i:07d}" for i in range(1, len(ev) + 1)])
    return ev, pd.DataFrame(stats, columns=["mois", "mesures_ecrites", "mesures_attendues", "kwh"])


def main():
    debut, fin = config.DATE_DEBUT, config.DATE_FIN
    config.DOSSIER_BRUT.mkdir(parents=True, exist_ok=True)
    (config.DOSSIER_BRUT / "controle").mkdir(exist_ok=True)
    print(f"Simulation de {config.NB_COMPTEURS} compteurs du {debut} au {fin}")

    clients, compteurs = generer_clients_compteurs(debut, fin)
    meteo = generer_meteo(debut, fin)
    coupures = generer_coupures(debut, fin, compteurs)
    anomalies, statuts = generer_anomalies(compteurs, clients, debut, fin)
    tarifs = generer_tarifs()

    # statut courant (dernier statut connu à la date de fin)
    courant = statuts.groupby("id_compteur").tail(1).set_index("id_compteur")["statut"]
    compteurs["statut"] = compteurs["id_compteur"].map(courant)

    zones.drop(columns="fragilite").to_csv(config.DOSSIER_BRUT / "zones.csv", index=False)
    TYPES.to_csv(config.DOSSIER_BRUT / "types_client.csv", index=False)
    clients.to_csv(config.DOSSIER_BRUT / "clients.csv", index=False)
    compteurs.to_csv(config.DOSSIER_BRUT / "compteurs.csv", index=False)
    statuts.to_csv(config.DOSSIER_BRUT / "statuts_compteurs.csv", index=False)
    tarifs.to_csv(config.DOSSIER_BRUT / "tarifs.csv", index=False)
    meteo.to_csv(config.DOSSIER_BRUT / "meteo.csv", index=False)
    coupures.to_csv(config.DOSSIER_BRUT / "coupures.csv", index=False, date_format="%Y-%m-%d %H:%M:%S")
    print(f"Référentiels écrits : {len(clients)} clients, {len(coupures)} coupures, "
          f"{len(meteo)} relevés météo")

    evenements, stats = generer_mesures(clients, compteurs, meteo, coupures, anomalies, debut, fin)
    evenements.to_csv(config.DOSSIER_BRUT / "evenements.csv", index=False,
                      date_format="%Y-%m-%d %H:%M:%S")
    anomalies.to_csv(config.DOSSIER_BRUT / "controle" / "anomalies_injectees.csv", index=False)
    stats.to_csv(config.DOSSIER_BRUT / "controle" / "volumes_simulation.csv", index=False)
    print(f"Terminé : {stats.mesures_ecrites.sum():,} mesures, {len(evenements):,} événements"
          .replace(",", " "))


if __name__ == "__main__":
    main()
