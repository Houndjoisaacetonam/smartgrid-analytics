"""Simulation du flux temps réel dans Redis.

On rejoue une journée de mesures, demi-heure par demi-heure, comme si les
compteurs les envoyaient en direct :
  - HSET   compteur:<id>:derniere     -> dernière mesure (Hash)
  - SET EX alerte:surconso:<id>:<t>   -> alerte conservée 24 h (TTL)
  - ZINCRBY classement:conso:<jour>   -> classement des plus gros consommateurs
  - INCR / DECR coupures:en_cours:<zone> au début et à la fin des coupures

  python nosql_redis/temps_reel.py --jour 2025-09-29 --photo 20:00
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import redis

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

TTL_ALERTE = 24 * 3600
TTL_CLASSEMENT = 2 * 24 * 3600


def client():
    return redis.Redis(host=config.REDIS_HOTE, port=config.REDIS_PORT, decode_responses=True)


def seuils_surconsommation(jour):
    """Seuil d'alerte par compteur : 2,2 fois son 95e centile sur les 28 jours précédents."""
    j = pd.Timestamp(jour)
    mois = sorted({(j - pd.Timedelta(days=d)).strftime("%Y-%m") for d in (0, 28)})
    hist = pd.concat(pd.read_csv(config.DOSSIER_MESURES / f"mesures_{m}.csv.gz",
                                 parse_dates=["horodatage"]) for m in mois)
    hist = hist[(hist.horodatage < j) & (hist.horodatage >= j - pd.Timedelta(days=28))]
    hist = hist[(hist.kwh >= 0) & (hist.kwh < 1000)]
    return (hist.groupby("id_compteur")["kwh"].quantile(0.95) * 2.2).clip(lower=0.2)


def rejouer(jour, photo="20:00", r=None):
    r = r or client()
    r.flushdb()
    j = pd.Timestamp(jour)
    mesures = pd.read_csv(config.DOSSIER_MESURES / f"mesures_{j:%Y-%m}.csv.gz", parse_dates=["horodatage"])
    mesures = mesures[mesures.horodatage.dt.normalize() == j].sort_values("horodatage")
    zone_de = pd.read_csv(config.DOSSIER_BRUT / "compteurs.csv").set_index("id_compteur")["code_zone"]
    coupures = pd.read_csv(config.DOSSIER_BRUT / "coupures.csv", parse_dates=["debut", "fin"])
    coupures = coupures[(coupures.debut < j + pd.Timedelta(days=1)) & (coupures.fin >= j)]
    seuils = seuils_surconsommation(jour)
    cle_classement = f"classement:conso:{j:%Y-%m-%d}"
    instant_photo = j + pd.Timedelta(photo + ":00")
    resultat = {"jour": str(j.date()), "nb_mesures": len(mesures), "nb_alertes": 0}

    debuts_traites, fins_traitees = set(), set()
    for t, lot in mesures.groupby("horodatage"):
        pipe = r.pipeline(transaction=False)
        for m in lot.itertuples():
            pipe.hset(f"compteur:{m.id_compteur}:derniere",
                      mapping={"horodatage": str(t), "kwh": m.kwh, "tension": m.tension,
                               "zone": zone_de[m.id_compteur]})
            if 0 <= m.kwh < 1000:      # une valeur aberrante n'entre pas dans le classement
                pipe.zincrby(cle_classement, m.kwh, m.id_compteur)
            seuil = seuils.get(m.id_compteur)
            if seuil is not None and m.kwh > seuil and m.kwh < 1000:
                pipe.set(f"alerte:surconso:{m.id_compteur}:{t:%Y-%m-%dT%H:%M}",
                         json.dumps({"kwh": m.kwh, "seuil": round(float(seuil), 3),
                                     "zone": zone_de[m.id_compteur]}), ex=TTL_ALERTE)
                resultat["nb_alertes"] += 1
        # coupures qui commencent ou se terminent pendant cette demi-heure
        fin_pas = t + pd.Timedelta(minutes=30)
        for c in coupures.itertuples():
            if c.id_coupure not in debuts_traites and c.debut < fin_pas:
                pipe.incr(f"coupures:en_cours:{c.code_zone}")
                debuts_traites.add(c.id_coupure)
            if c.id_coupure not in fins_traitees and c.fin < fin_pas and c.id_coupure in debuts_traites:
                pipe.decr(f"coupures:en_cours:{c.code_zone}")
                fins_traitees.add(c.id_coupure)
        pipe.expire(cle_classement, TTL_CLASSEMENT)
        pipe.execute()

        if t == instant_photo:
            cles = sorted(r.scan_iter(match="coupures:en_cours:*"))
            valeurs = r.mget(cles) if cles else []
            resultat["coupures_en_cours_photo"] = {k.split(":")[-1]: int(v) for k, v in zip(cles, valeurs)
                                                   if int(v) > 0}
            resultat["top10_photo"] = r.zrevrange(cle_classement, 0, 9, withscores=True)

    resultat["top10_fin_journee"] = r.zrevrange(cle_classement, 0, 9, withscores=True)
    exemple = mesures.id_compteur.iloc[0]
    resultat["exemple_hash"] = (exemple, r.hgetall(f"compteur:{exemple}:derniere"))
    alertes = sorted(r.scan_iter(match="alerte:surconso:*", count=1000))
    resultat["exemples_alertes"] = [(k, r.ttl(k), r.get(k)) for k in alertes[:5]]
    resultat["nb_cles"] = r.dbsize()
    return resultat


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jour", default="2025-09-29")
    p.add_argument("--photo", default="20:00", help="heure de la photo de l'état du réseau (HH:MM)")
    a = p.parse_args()
    res = rejouer(a.jour, a.photo)
    print(f"Journée rejouée : {res['jour']} ({res['nb_mesures']} mesures, {res['nb_alertes']} alertes)")
    print(f"\nCoupures en cours à {a.photo} :", res.get("coupures_en_cours_photo"))
    print("\nTop 10 de la journée (kWh) :")
    for rang, (cpt, kwh) in enumerate(res["top10_fin_journee"], 1):
        print(f"  {rang:>2}. {cpt}  {kwh:,.1f}".replace(",", " "))
    print("\nDernière mesure de", res["exemple_hash"][0], ":", res["exemple_hash"][1])
    print("\nExemples d'alertes (clé, TTL restant en s, valeur) :")
    for a_ in res["exemples_alertes"]:
        print("  ", a_)
    print("\nNombre de clés dans Redis :", res["nb_cles"])


if __name__ == "__main__":
    main()
