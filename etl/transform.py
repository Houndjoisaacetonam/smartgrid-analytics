"""Transformation des mesures d'un mois.

  1. suppression des doublons (compteur, horodatage) ;
  2. détection des valeurs aberrantes : consommation négative ou supérieure au
     plafond physique (puissance souscrite x 0,5 h) -> valeur retirée puis
     remplacée (qualité C) ;
  3. reconstitution de la grille complète des demi-heures attendues, à partir de
     la date de pose de chaque compteur ;
  4. interpolation linéaire des trous courts (2 h au plus, qualité I) ;
  5. imputation des trous longs par la médiane du compteur pour la même
     demi-heure du mois (qualité M).
Les autres transformations (tranche horaire, montant estimé, rattachement météo,
clés de substitution) sont faites en SQL lors du chargement des faits.
"""
import numpy as np
import pandas as pd

LIMITE_INTERPOLATION = 4          # 4 demi-heures consécutives = 2 h


def trous_longs(manque, limite):
    """Masque des valeurs manquantes appartenant à une suite de plus de `limite` manques."""
    masque = np.zeros_like(manque)
    for r in range(manque.shape[0]):
        d = np.diff(np.concatenate(([0], manque[r].astype(np.int8), [0])))
        debuts, fins = np.where(d == 1)[0], np.where(d == -1)[0]
        for s, e in zip(debuts, fins):
            if e - s > limite:
                masque[r, s:e] = True
    return masque


def transformer(df, ref, debut, fin):
    stats = {"source": len(df)}
    df = df.copy()

    # 1. doublons
    doublons = df.duplicated(["id_compteur", "horodatage"], keep="last")
    stats["doublons"] = int(doublons.sum())
    df = df[~doublons]

    # 2. valeurs aberrantes
    plafond = df["id_compteur"].map(ref.set_index("id_compteur")["puissance_kva"] * 0.5)
    negatif = df["kwh"] < 0
    depasse = df["kwh"] > plafond
    stats["negatifs"] = int(negatif.sum())
    stats["depassements_plafond"] = int(depasse.sum())
    aberrant = negatif | depasse
    stats["kwh_source_valide"] = float(df.loc[~aberrant, "kwh"].sum())
    df.loc[aberrant, "kwh"] = np.nan

    # 3. grille complète compteurs x demi-heures
    ts = pd.date_range(debut, pd.Timestamp(fin) + pd.Timedelta(hours=23, minutes=30), freq="30min")
    cpts = ref["id_compteur"].to_numpy()
    kwh = (df.pivot(index="id_compteur", columns="horodatage", values="kwh")
           .reindex(index=cpts, columns=ts))
    tension = (df.pivot(index="id_compteur", columns="horodatage", values="tension")
               .reindex(index=cpts, columns=ts))
    recu = (df.assign(v=1).pivot(index="id_compteur", columns="horodatage", values="v")
            .reindex(index=cpts, columns=ts).notna().to_numpy())
    corrige = (df.assign(v=aberrant.to_numpy()).pivot(index="id_compteur", columns="horodatage", values="v")
               .reindex(index=cpts, columns=ts).fillna(False).astype(bool).to_numpy())
    attendu = ts.to_numpy()[None, :] >= ref["date_pose"].to_numpy()[:, None]
    stats["attendues"] = int(attendu.sum())
    stats["manquantes"] = int((attendu & ~recu).sum())

    # 4. interpolation linéaire des trous courts, compteur par compteur (axe du temps)
    #    (seuls les trous de 4 demi-heures au plus sont interpolés ; un trou plus
    #    long est laissé entier à l'imputation, et non comblé à moitié)
    brut = kwh.to_numpy().copy()
    interp = kwh.interpolate(axis=1, method="linear", limit_area="inside").to_numpy().copy()
    interp[trous_longs(np.isnan(brut), LIMITE_INTERPOLATION)] = np.nan

    # 5. imputation des trous restants par la médiane (compteur, demi-heure) du mois
    hh = (ts.hour * 2 + ts.minute // 30).to_numpy()
    mediane = pd.DataFrame(brut).T.groupby(hh).median().T.to_numpy()     # (compteurs, 48)
    impute = np.isnan(interp) & attendu
    final = np.where(impute, mediane[:, hh], interp)
    final = np.where(np.isnan(final) & attendu, 0.0, final)  # compteur sans aucune mesure ce mois-ci

    qualite = np.full(brut.shape, "O", dtype="<U1")
    qualite[np.isnan(brut) & ~impute] = "I"
    qualite[impute] = "M"
    qualite[corrige & ~impute] = "C"

    i, t = np.where(attendu)
    propre = pd.DataFrame({
        "id_compteur": cpts[i],
        "horodatage": ts.to_numpy()[t],
        "kwh": np.round(final[i, t], 4),
        "tension": tension.to_numpy()[i, t],
        "qualite": qualite[i, t]})
    stats["propres"] = len(propre)
    stats["interpolees"] = int((propre.qualite == "I").sum())
    stats["imputees"] = int((propre.qualite == "M").sum())
    stats["corrigees"] = int((propre.qualite == "C").sum())
    stats["kwh_propre"] = float(propre["kwh"].sum())
    stats["kwh_origine"] = float(propre.loc[propre.qualite == "O", "kwh"].sum())
    return propre, stats
