"""Laboratoire des marchés (demande de l'auteur du 2026-12-10, 21 h 42) : page visuelle des sept actifs suivis par la
brique des seuils de prix du bot, avec l'éventail de la brique (où le prix a 80 % de chances d'être dans 30 jours), les
éventails des mois passés confrontés à ce qui s'est réellement passé, et l'essai préenregistré « marches-largeur ».

Lu dans le registre du bot (lecture seule) : registre/fred.csv (cours FRED), registre/marches-largeur.json (résultat de
l'essai, s'il existe), preenregistrements/marches-largeur.md (statut). Écrit docs/marches.json.

Le calcul de l'éventail reproduit la brique actuelle (seuils_prix.py du bot : volatilité des 30 derniers rendements
logarithmiques, annualisée par √252 ou √365, loi normale des log-prix, sans dérive, temps en jours civils / 365).
C'est un affichage de la brique déjà en service, pas un calcul de l'essai.

    python carte/marches.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "marches.json"
ACTIFS = [  # (série FRED, nom affiché, unité, jours de cotation par an)
    ("SP500", "S&P 500", "points", 252),
    ("NASDAQCOM", "Nasdaq Composite", "points", 252),
    ("DJIA", "Dow Jones", "points", 252),
    ("CBBTCUSD", "Bitcoin", "$", 365),
    ("CBETHUSD", "Éther", "$", 365),
    ("DCOILBRENTEU", "Pétrole Brent", "$ le baril", 252),
    ("DCOILWTICO", "Pétrole WTI", "$ le baril", 252),
]
PS = (0.1, 0.2, 0.4, 0.6, 0.8, 0.9)
HORIZON = 30          # jours civils
HISTOIRE = 400        # jours civils de cours affichés
PASSES = 6            # éventails passés confrontés au réel (départs espacés de 30 jours)


def quantile_normal(p: float) -> float:
    """Inverse de la loi normale (Acklam), identique à seuils_prix.quantile_normal."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - 0.02425:
        return -quantile_normal(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


Z = {p: quantile_normal(p) for p in PS}


def lire_series(bot: Path) -> dict[str, list[tuple[str, float]]]:
    s: dict[str, list[tuple[str, float]]] = {a[0]: [] for a in ACTIFS}
    f = bot / "registre" / "fred.csv"
    if not f.exists():
        return s
    for r in csv.DictReader(f.open(encoding="utf-8")):
        if r.get("serie") in s:
            try:
                v = float(r["valeur"])
            except (TypeError, ValueError):
                continue
            if v > 0:
                s[r["serie"]].append((r["jour"], v))
    for k in s:
        s[k].sort()
    return s


def sigma(pts: list[tuple[str, float]], avant: str, par_an: int, fenetre: int = 30) -> tuple[str, float, float] | None:
    """(jour du dernier cours, dernier cours, volatilité annualisée) avec les cours STRICTEMENT antérieurs à `avant`,
    comme seuils_prix.etat."""
    v = [(j, x) for j, x in pts if j < avant]
    if len(v) < fenetre + 1:
        return None
    r = [math.log(b[1] / a[1]) for a, b in zip(v[-fenetre - 1:-1], v[-fenetre:])]
    m = sum(r) / len(r)
    sd = math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))
    return v[-1][0], v[-1][1], sd * math.sqrt(par_an)


def eventail(j0: str, s0: float, sig: float, jours: int = HORIZON) -> list[dict]:
    out = []
    d0 = date.fromisoformat(j0)
    for k in range(0, jours + 1):
        e = sig * math.sqrt(max(k, 0) / 365.0)
        out.append({"j": (d0 + timedelta(days=k)).isoformat(),
                    **{f"p{int(p * 100)}": round(s0 * math.exp(e * Z[p]), 6) for p in PS}})
    return out


def cours_a(pts: list[tuple[str, float]], jour: str) -> tuple[str, float] | None:
    """Dernier cours publié au plus tard ce jour-là."""
    v = [(j, x) for j, x in pts if j <= jour]
    return v[-1] if v else None


def actif(serie: str, nom: str, unite: str, par_an: int, pts: list[tuple[str, float]]) -> dict | None:
    if len(pts) < 60:
        return None
    dernier = pts[-1][0]
    debut = (date.fromisoformat(dernier) - timedelta(days=HISTOIRE)).isoformat()
    lendemain = (date.fromisoformat(dernier) + timedelta(days=1)).isoformat()
    e = sigma(pts, lendemain, par_an)
    if not e:
        return None
    j0, s0, sig = e
    passes = []
    for i in range(PASSES, 0, -1):
        depart = (date.fromisoformat(dernier) - timedelta(days=HORIZON * i)).isoformat()
        ep = sigma(pts, depart, par_an)
        if not ep:
            continue
        jd, sd, sgd = ep
        fin = (date.fromisoformat(jd) + timedelta(days=HORIZON)).isoformat()
        reel = cours_a(pts, fin)
        if not reel or reel[0] <= jd:
            continue
        ev = eventail(jd, sd, sgd)
        bout = ev[-1]
        dedans = bout["p10"] <= reel[1] <= bout["p90"]
        passes.append({"depart": jd, "cours_depart": sd, "sigma": round(sgd, 4), "eventail": ev,
                       "fin": reel[0], "cours_fin": reel[1], "dans_80": dedans})
    an = cours_a(pts, (date.fromisoformat(dernier) - timedelta(days=365)).isoformat())
    return {
        "serie": serie, "nom": nom, "unite": unite,
        "cours": [[j, x] for j, x in pts if j >= debut],
        "dernier": {"jour": j0, "cours": s0},
        "sur_un_an": round(s0 / an[1] - 1, 4) if an else None,
        "sigma_annuel": round(sig, 4),
        "mouvement_30j": round(sig * math.sqrt(HORIZON / 365.0), 4),   # un écart-type sur 30 jours, en part du cours
        "eventail": eventail(j0, s0, sig),
        "passes": passes,
    }


def essai(bot: Path) -> dict:
    """État de l'essai préenregistré : projet, validé, ou résultat publié par le bot."""
    pre = bot / "preenregistrements" / "marches-largeur.md"
    res = bot / "registre" / "marches-largeur.json"
    etat = {"preenregistrement": "preenregistrements/marches-largeur.md", "statut": "absent", "resultat": None}
    if pre.exists():
        t = pre.read_text(encoding="utf-8")
        etat["statut"] = "projet" if "Statut : PROJET" in t else "valide"
    if res.exists():
        try:
            etat["resultat"] = json.loads(res.read_text(encoding="utf-8"))
            etat["statut"] = "resultat"
        except ValueError:
            pass
    return etat


def essai2(bot: Path) -> dict | None:
    """Second essai (2026-12-10) : correction de continuité et recalage en matriochka, confirmé sur des actifs neufs."""
    f = bot / "registre" / "marches-matriochka-a.json"
    if not f.exists():
        return None
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return {"questions": r.get("questions"), "bras": r.get("bras", []), "pertes": r.get("pertes"),
            "couches_gardees": (r.get("reglage") or {}).get("couches_gardees"),
            "calibration_touche": r.get("calibration_touche"), "par_actif": r.get("par_actif")}


def essai3(bot: Path) -> dict | None:
    """Troisième essai (2026-12-11) : questions « atteint avant » jugées au plus haut ou au plus bas de séance."""
    f = bot / "registre" / "marches-seance.json"
    if not f.exists():
        return None
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return {"questions": r.get("questions"), "bras": r.get("bras", []), "part_oui": r.get("part_oui"),
            "p_moyennes": r.get("p_moyennes"), "vraies": r.get("verification_secondaire_vraies_questions")}


def _lire(bot: Path, nom: str) -> dict | None:
    f = bot / "registre" / f"{nom}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except ValueError:
        return None


def _banc(nom: str, delta: float, ic: list, ok: bool) -> dict:
    """Ligne d'un essai jugé sur le banc de questions de seuil de prix (écart de perte, < 0 = mieux que la brique)."""
    return {"nom": nom, "delta": delta, "ic": ic, "ok": bool(ok)}


def journal(bot: Path) -> list[dict]:
    """Tous les essais préenregistrés sur les marchés après les trois premiers (2026-12-11), verdict du critère tel quel."""
    J = []
    r = _lire(bot, "marches-naissance")
    if r:
        b = r["epreuve_apres_choc"]["bras"][0]
        J.append({"titre": "Naissance des questions (mêler volatilité du mois et de l'année après un choc)", "date": r["calcule"][:10],
                  "verdict": "critère atteint" if b["gagne"] else "critère non atteint",
                  "note": "Non mis en service : la relecture indépendante l'a jugé fragile.",
                  "lignes": [_banc("N1", b["delta"], b["ic"], b["gagne"])]})
    r = _lire(bot, "marches-chiffres-ronds")
    if r:
        b = r["epreuve_seuils_ronds"]["bras"][0]
        J.append({"titre": "Chiffres ronds (les prix butent-ils sur 100, 50 000 ?)", "date": r["calcule"][:10],
                  "verdict": "critère atteint" if b["gagne"] else "critère non atteint", "lignes": [_banc("O1", b["delta"], b["ic"], b["gagne"])]})
    r = _lire(bot, "marches-stablecoins")
    if r:
        J.append({"titre": "Argent des stablecoins", "date": r["calcule"][:10], "verdict": "critère non atteint",
                  "lignes": [_banc(b["id"], b["delta"], b["ic"], b["gagne"]) for b in r["epreuve"]["bras"]]})
    r = _lire(bot, "marches-humeur")
    if r:
        L = [{"nom": k.split("_", 1)[1].replace("_", " "), "texte": f"p après Holm {v['p_holm']}", "ok": v["tient"]}
             for k, v in r["au_critere"].items()]
        J.append({"titre": "Humeur des investisseurs (pluie, changement d'heure, nuits longues, football)", "date": r["calcule"][:10],
                  "verdict": "critère atteint" if any(x["ok"] for x in L) else "critère non atteint", "lignes": L})
    r = _lire(bot, "marches-bots")
    if r:
        L = [{"nom": k.replace("_", " "), "texte": f"pente {v['pente']:+.4g} · p après Holm {v['p_holm']}", "ok": v["tient"]}
             for k, v in r["partie_a"].items()]
        b = r["partie_b"]
        J.append({"titre": "Programmes de marché, famille par famille (partie A) et jugement de foule (partie B)", "date": r["calcule"][:10],
                  "verdict": f"partie A : {sum(x['ok'] for x in L)} tests sur {len(L)} ; partie B : " + ("critère atteint" if b["tient"] else "critère non atteint"),
                  "lignes": L + [_banc("Foule (partie B)", b["delta_foule"], b["ic"], b["tient"])]})
    r = _lire(bot, "marches-agitation")
    if r:
        c = r["critere"]
        J.append({"titre": "Volatilité corrigée par l'agitation annoncée par les programmes", "date": r["calcule"][:10],
                  "verdict": "critère atteint" if c["gagne"] else "critère non atteint",
                  "note": "Partie 2 (confirmation sur données neuves) : lecture le 31 mars 2027.",
                  "lignes": [_banc("Ensemble", c["delta"], c["ic"], c["gagne"])]})
    r = _lire(bot, "marches-bots-combinaisons")
    if r:
        L = [_banc(f"{k} : {' + '.join(v['retenue']['direction'] + v['retenue']['agitation'])}", v["epreuve"]["delta"], v["epreuve"]["ic"], v["gagne"])
             for k, v in r["categories"].items()]
        J.append({"titre": "Combinaisons de programmes, catégorie par catégorie", "date": r["calcule"][:10],
                  "verdict": "critère atteint" if any(x["ok"] for x in L) else "critère non atteint", "lignes": L})
    r = _lire(bot, "marches-familles")
    if r:
        L = [_banc(f"{c} · {f}", v["epreuve"]["delta"], v["epreuve"]["ic"], v["pertinente"])
             for c, F in r["categories"].items() for f, v in F.items()]
        J.append({"titre": "Chaque famille de programmes seule, par catégorie", "date": r["calcule"][:10],
                  "verdict": f"critère atteint pour {sum(x['ok'] for x in L)} test sur {len(L)}",
                  "note": "En service : NASDAQ, flux du ciblage de volatilité (effet quasi nul).", "lignes": L})
    r = _lire(bot, "juge-agitation-comptage")
    if r:
        J.append({"titre": "Juge informé de l'agitation annoncée", "date": "2026-12-11", "verdict": "arrêté : trop peu de questions",
                  "lignes": [{"nom": "questions admissibles", "texte": f"{r['admissibles']} (minimum {r['minimum']})", "ok": False}]})
    for e in J:
        e["ok"] = any(l.get("ok") for l in e["lignes"])
    return J


def apprentissage(bot: Path) -> dict | None:
    """Modèle qui apprend (apprentissage_marches.py du bot) : écart de score cumulé de chaque challenger à la brique en
    service, phase reconstituée (rétro) puis en avant ; réglages appris mois par mois."""
    d = bot / "registre" / "apprentissage"
    try:
        S = json.loads((d / "scores.json").read_text(encoding="utf-8"))
        R = json.loads((d / "reglages.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    def reduire(c, n=160):
        if len(c) <= n:
            return c
        pas = len(c) / n
        return [c[int(i * pas)] for i in range(n)] + [c[-1]]
    par = {}
    for a in S["phases"].get("retro", {}):
        par[a] = {ph: reduire((S["phases"].get(ph, {}).get(a) or {}).get("courbe", [])) for ph in ("retro", "avant")}
        par[a]["notees"] = {ph: (S["phases"].get(ph, {}).get(a) or {}).get("questions_notees", {}) for ph in ("retro", "avant")}
    nu = {a: [{"mois": m[:7], **(v["nu"].get(a) or {})} for m, v in sorted(R.items())] for a in par}
    return {"genere": S.get("genere"), "methodes": S.get("methodes"), "par_actif": par, "nu": nu,
            "w": [{"mois": m[:7], "w": v.get("w")} for m, v in sorted(R.items())]}


def boursieres(bot: Path) -> dict | None:
    """Micro-hypothèses boursières (préenregistrement micro-hypotheses-boursieres.md du bot, validé le 2026-12-11 à
    16 h 46) : vertes, historique des lots, fichiers texte hebdomadaires (archivés après un mois, liens numérotés)."""
    import shutil
    from datetime import timedelta
    d = bot / "registre" / "micro-boursieres"
    if not d.exists():
        return None
    lots = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(d.glob("lot-*.json"))]
    dest = ICI / "docs" / "boursieres-verts"
    dest.mkdir(parents=True, exist_ok=True)
    F = []
    for motif, sorte in (("verts-*.txt", "vertes"), ("ressources-*.txt", "ressources")):   # 2026-12-13 : puits des grises
        for f in sorted(d.glob(motif)):
            shutil.copyfile(f, dest / f.name)
            n = sum(1 for l in f.read_text(encoding="utf-8").splitlines() if l[:1].isdigit())
            F.append({"date": f.stem.split("-", 1)[1], "sorte": sorte, "fichier": f"boursieres-verts/{f.name}", "hypotheses": n})
    F.sort(key=lambda x: (x["date"], x["sorte"]))
    limite = (datetime.now(timezone.utc).date() - timedelta(days=30)).isoformat()
    arch = [x for x in F if x["date"] < limite]
    for i, x in enumerate(arch, 1):
        x["numero"] = i
    der = lots[-1] if lots else {}
    garde = ("source", "nom", "cible", "mesure", "sens", "k", "pas", "r_d", "r_c", "n_d", "n_c", "coupure", "niveau2", "deja_mesuree")
    return {"dernier": {k: v for k, v in der.items() if k not in ("verts", "gris")} if der else None,
            "verts": [{k: v.get(k) for k in garde} for v in der.get("verts", [])],
            "historique": [{"date": l["date"], **l["compte"], "testees": l["testees"], "n2": l.get("niveau2_pertinentes", 0)}
                           for l in lots],
            "fichiers_recents": [x for x in F if x["date"] >= limite][::-1], "archives": arch[::-1]}


def principal(bot: Path) -> dict:
    s = lire_series(bot)
    actifs = [a for a in (actif(c, n, u, p, s[c]) for c, n, u, p in ACTIFS) if a]
    d = {"genere": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "horizon_jours": HORIZON,
         "actifs": actifs, "essai": essai(bot), "essai2": essai2(bot), "essai3": essai3(bot), "journal": journal(bot),
         "apprentissage": apprentissage(bot), "boursieres": boursieres(bot)}
    SORTIE.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return d


if __name__ == "__main__":
    d = principal(Path(sys.argv[1] if len(sys.argv) > 1 else "bot"))
    print(f"marches.json : {len(d['actifs'])} actifs, essai {d['essai']['statut']}")
