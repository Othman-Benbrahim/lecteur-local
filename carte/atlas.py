"""Atlas des possibles (idée de l'auteur, 2026-12-13, 21 h 35 : « une page visuelle sous forme de carte du monde
dynamique… de façon synthétique les apports de nos recherches… se mettre à la portée du public »). Lecture seule du
registre du bot ; écrit docs/atlas.json (public : nos calculs, noms de pays, noms de sujets, verdicts des tests
préenregistrés ; aucune donnée tierce à licence restreinte, aucun titre d'article, aucune cote).

Trois couches par pays :
- risque de conflit le mois prochain (brique conflit en ombre, avec le nom du modèle et le mois visé) ;
- ce qui se prépare : questions possibles du jour (calendrier, attention), rattachées au pays par leur compartiment
  de la carte ou par le nom du pays dans leur intitulé ;
- ce qui bouge : séries qui viennent de sauter ou de toucher un extrême (possibles « seuil » et « induction »).
Plus la liste des tests préenregistrés du dépôt et leur verdict, gagnés comme perdus.

    python carte/atlas.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import csv
import json
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "atlas.json"
PAYS = ICI / "docs" / "atlas" / "pays.json"
DONNEES = ICI / "docs" / "donnees.json"
GITHUB = "https://github.com/Othman-Benbrahim/metac-bot-template/blob/main/"
DEMONYMES = {"Serbian": "SRB", "Russian": "RUS", "Ukrainian": "UKR", "Chinese": "CHN", "American": "USA", "French": "FRA",
             "German": "DEU", "Iranian": "IRN", "Israeli": "ISR", "Japanese": "JPN", "Indian": "IND", "Brazilian": "BRA",
             "Turkish": "TUR", "Polish": "POL", "Hungarian": "HUN", "Romanian": "ROU", "Bulgarian": "BGR", "Czech": "CZE",
             "Chilean": "CHL", "Colombian": "COL", "Peruvian": "PER", "Mexican": "MEX", "Canadian": "CAN",
             "Australian": "AUS", "British": "GBR", "Italian": "ITA", "Spanish": "ESP", "Portuguese": "PRT",
             "Dutch": "NLD", "Belgian": "BEL", "Swedish": "SWE", "Norwegian": "NOR", "Danish": "DNK", "Finnish": "FIN",
             "Greek": "GRC", "South Korean": "KOR", "Taiwanese": "TWN", "Venezuelan": "VEN", "Argentine": "ARG",
             "Argentinian": "ARG", "Egyptian": "EGY", "Nigerian": "NGA", "Kenyan": "KEN", "Ethiopian": "ETH",
             "Pakistani": "PAK", "Bangladeshi": "BGD", "Thai": "THA", "Vietnamese": "VNM", "Indonesian": "IDN",
             "Philippine": "PHL", "Saudi": "SAU", "Syrian": "SYR", "Lebanese": "LBN", "Iraqi": "IRQ", "Fed": "USA",
             "FOMC": "USA", "ECB": None, "BCE": None, "États-Unis": "USA", "US": "USA", "U.S.": "USA",
             "United States": "USA", "Royaume-Uni": "GBR", "UK": "GBR", "Russie": "RUS", "Chine": "CHN"}


def lire(f: Path, defaut=None):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def motif_pays(pays: dict) -> list[tuple[re.Pattern, str]]:
    noms = {}
    for v in pays.values():
        for n in (v["en"], v["fr"], v.get("commun")):
            if n and len(n) >= 4:
                noms[n] = v["a3"]
    noms.update({k: v for k, v in DEMONYMES.items() if v})
    return [(re.compile(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])"), a3) for n, a3 in sorted(noms.items(), key=lambda x: -len(x[0]))]


def pays_du_texte(texte: str, motifs) -> set[str]:
    return {a3 for r, a3 in motifs if r.search(texte or "")}


def verdicts(bot: Path) -> list[dict]:
    """Tous les tests préenregistrés du registre qui ont rendu un verdict : gagnés, perdus ou neutres."""
    out = []
    for f in sorted((bot / "registre").glob("*.json")):
        d = lire(f)
        if not isinstance(d, dict) or not isinstance(d.get("preenregistrement"), str) or d.get("INVALIDE"):
            continue                                  # passage déclaré invalide : jamais montré comme un verdict
        v, gagne = d.get("verdict"), d.get("gagne")
        if f.name == "banc-views-candidats.json" and d.get("meilleur_qui_tient"):
            k = d["meilleur_qui_tient"]
            v, gagne = f"le candidat {k} tient la route face à VIEWS (Brier {d['brier'][k]} contre {d['brier']['views']})", True
        if not isinstance(v, str) or not v.strip():
            continue
        if gagne is None:
            if re.search(r"ne (tient|gagne) pas|non atteint|aucun[e]? \w+ ne bat|échou", v):
                gagne = False
            elif re.search(r"tient la route|\bmeilleure\b|\bgagne\b|réussite", v) and "ne " not in v[:12]:
                gagne = True
        prereg = d["preenregistrement"].split(" (")[0].strip()
        p = bot / prereg
        titre, quand = prereg, ""
        if p.exists():
            t = p.read_text(encoding="utf-8")
            m = re.search(r"^#\s+(.+)$", t, re.M)
            titre = re.sub(r"\s*\((préenregistrement|preregistration)[^)]*\)", "", m.group(1)).strip() if m else prereg
            q = re.search(r"(20\d\d-\d\d-\d\d)", t)
            quand = q.group(1) if q else ""
        out.append({"titre": titre[:140], "verdict": v.strip()[:260], "gagne": gagne, "date": quand,
                    "lien": GITHUB + prereg})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


def _csv(f: Path) -> list[dict]:
    try:
        return list(csv.DictReader(f.open(encoding="utf-8")))
    except OSError:
        return []


def a_venir(bot: Path, a2: dict, auj: date, jours: int = 30) -> dict[str, list[dict]]:
    """Élections et décisions datées des 30 prochains jours, par pays (calendrier des moments et des élections)."""
    fin, out = (auj + timedelta(days=jours)).isoformat(), {}
    for r in _csv(bot / "registre" / "moments.csv"):
        if auj.isoformat() <= r["date"] <= fin and r["pays"] in a2:
            out.setdefault(a2[r["pays"]], []).append({"date": r["date"], "nom": lisible(r["evenement"]), "famille": r["famille"]})
    vus = {(a3, e["date"]) for a3, L in out.items() for e in L if e["famille"] == "Élection"}
    for r in _csv(bot / "registre" / "elections.csv"):
        if auj.isoformat() <= r["date"] <= fin and r["pays"] in a2 and (a2[r["pays"]], r["date"]) not in vus:
            nom = r["nom"] if not re.fullmatch(r"Q\d+", r["nom"] or "") else "Élection"
            out.setdefault(a2[r["pays"]], []).append({"date": r["date"], "nom": nom, "famille": "Élection"})
    for k, L in out.items():
        L.sort(key=lambda e: e["date"])
        groupes = {}  # plusieurs statistiques publiées le même jour : une seule ligne
        for e in L:
            cle = (e["date"], e["famille"]) if e["famille"] == "Statistique publiée" else (e["date"], e["famille"], e["nom"])
            g = groupes.setdefault(cle, dict(e, nom=[]))
            g["nom"].append(e["nom"])
        out[k] = [dict(g, nom=", ".join(dict.fromkeys(g["nom"]))) for g in groupes.values()]
    return out


ACCENTS = {"economie": "économie", "detail": "détail", "pmi": "PMI", "pib": "PIB", "ipc": "IPC", "credit": "crédit",
           "echanges": "échanges", "salaries": "salariés", "energie": "énergie", "metaux": "métaux", "importes": "importés"}


def lisible(nom: str) -> str:
    """Un nom interne (« prix_logements ») devient lisible (« Prix logements ») ; un vrai nom reste tel quel."""
    if not re.fullmatch(r"[a-z0-9_]+", nom or ""):
        return nom
    mots = [ACCENTS.get(m, m) for m in nom.split("_")]
    t = " ".join(mots)
    return t[:1].upper() + t[1:]


def coupures(bot: Path, a2: dict, auj: date, jours: int = 30) -> dict[str, int]:
    """Jours des 30 derniers où l'Internet du pays est tombé sous 90 % de sa médiane des 7 jours d'avant (IODA, BGP)."""
    par = {}
    for r in _csv(bot / "registre" / "reserve" / "ioda.csv"):
        if r["serie"].startswith("bgp:"):
            par.setdefault(r["serie"].split(":")[-1], []).append((r["jour"], float(r["valeur"])))
    debut, out = (auj - timedelta(days=jours)).isoformat(), {}
    for p, L in par.items():
        if p not in a2:
            continue
        L.sort()
        n = 0
        for i in range(7, len(L)):
            med = statistics.median(v for _, v in L[i - 7:i])
            n += L[i][0] >= debut and med > 0 and L[i][1] < 0.9 * med
        out[a2[p]] = n
    return out


def censure(bot: Path, a2: dict, auj: date, jours: int = 30) -> dict[str, dict]:
    """Part des mesures OONI des 30 derniers jours confirmées comme bloquées (censure du réseau)."""
    debut, agg = (auj - timedelta(days=jours)).isoformat(), {}
    for r in _csv(bot / "registre" / "ooni-censure.csv"):
        if r["jour"] >= debut and r["pays"] in a2:
            x = agg.setdefault(a2[r["pays"]], [0, 0])
            x[0] += int(r["mesures"] or 0)
            x[1] += int(r["confirmees"] or 0)
    return {k: {"part": round(c / m, 4), "mesures": m} for k, (m, c) in agg.items() if m >= 30}


def feux(bot: Path, a2: dict, auj: date, jours: int = 30) -> dict[str, dict]:
    """Détections d'incendies des 30 derniers jours, rapportées à la moyenne des mêmes semaines des années passées."""
    debut = auj - timedelta(days=jours)
    recents, passe = {}, {}
    for f in ("feux.csv", "feux-historique.csv"):
        for r in _csv(bot / "registre" / f):
            if r["pays"] not in a2:
                continue
            j = date.fromisoformat(r["jour"])
            v = float(r["detections"] or 0)
            if debut < j <= auj:
                recents[a2[r["pays"]]] = recents.get(a2[r["pays"]], 0) + v
            elif j.year < auj.year:
                try:
                    j2 = j.replace(year=auj.year)
                except ValueError:
                    continue
                if debut < j2 <= auj:
                    passe.setdefault(a2[r["pays"]], {}).setdefault(j.year, 0)
                    passe[a2[r["pays"]]][j.year] += v
    out = {}
    for k, n in recents.items():
        moy = statistics.mean(passe[k].values()) if passe.get(k) else None
        out[k] = {"n": int(n), "rapport": round(n / moy, 2) if moy else None}
    return out


ALIAS_ACLED = {"democratic republic of congo": "COD", "republic of congo": "COG", "ivory coast": "CIV", "eswatini": "SWZ",
               "east timor": "TLS", "cape verde": "CPV", "kosovo": "XKX", "palestine": "PSE", "turkey": "TUR",
               "czech republic": "CZE", "north macedonia": "MKD", "macedonia": "MKD", "micronesia": "FSM",
               "bahamas": "BHS", "gambia": "GMB", "vatican city": "VAT", "caribbean netherlands": "BES",
               "saint-barthelemy": "BLM", "russia": "RUS", "iran": "IRN", "syria": "SYR", "vietnam": "VNM",
               "laos": "LAO", "south korea": "KOR", "north korea": "PRK", "bolivia": "BOL", "venezuela": "VEN",
               "tanzania": "TZA", "moldova": "MDA", "taiwan": "TWN", "brunei": "BRN", "falkland islands": "FLK",
               "virgin islands, british": "VGB", "virgin islands, u.s.": "VIR", "curacao": "CUW", "reunion": "REU", "saint-martin": "MAF", "united states": "USA", "united kingdom": "GBR"}


def tension(T: dict, pays: dict) -> tuple[dict[str, int], list[str]]:
    """Crans de tension ACLED (0 à 3, seule chose publiée des données ACLED) rattachés aux codes pays de la carte."""
    noms = {}
    for v in pays.values():
        for n in (v.get("en"), v.get("commun"), v.get("fr")):
            if n:
                noms.setdefault(n.lower(), v["a3"])
    out, inconnus = {}, []
    for nom, k in (T.get("pays") or {}).items():
        a3 = ALIAS_ACLED.get(nom.lower()) or noms.get(nom.lower())
        if a3:
            out[a3] = max(out.get(a3, 0), int(k))
        else:
            inconnus.append(nom)
    return out, sorted(inconnus)


def principal(bot: Path) -> dict:
    pays = lire(PAYS, {})
    a3_nom = {v["a3"]: (v.get("commun") or v["fr"]) for v in pays.values()}
    a2 = {v["a2"]: v["a3"] for v in pays.values() if v.get("a2")}
    a2["UK"] = "GBR"
    auj = datetime.now(timezone.utc).date()
    motifs = motif_pays(pays)
    comp_pays = {n["id"]: n.get("pays") or [] for n in (lire(DONNEES, {}) or {}).get("noeuds", []) if n.get("sorte") == "compartiment"}
    P = {}

    def fiche(a3):
        return P.setdefault(a3, {"nom": a3_nom.get(a3, a3), "conflit": None, "prepare": [], "bouge": [], "a_venir": [],
                                 "coupures": None, "censure": None, "feux": None, "tension": None,
                                 "couverture": 0})
    c = lire(bot / "registre" / "brique-conflit" / "carte.json", {}) or {}
    for x in c.get("pays", []):
        fiche(x["iso3"])["conflit"] = {"p": x["p"], "morts": x.get("morts_mois_info")}
    fs = sorted((bot / "registre" / "questions-possibles").glob("20*.json"))
    L = lire(fs[-1], {}) if fs else {}
    for p in (L or {}).get("possibles", []):
        lieux = set(comp_pays.get(p.get("compartiment"), [])) | pays_du_texte(p.get("nom", ""), motifs)
        e = {"mecanisme": p["mecanisme"], "nom": p["nom"], "pourquoi": p.get("pourquoi", ""), "jusquau": p.get("jusquau", ""),
             "tournure": (p.get("tournures") or [""])[0], "nouveau": bool(p.get("nouveau"))}
        for a3 in lieux:
            fiche(a3)["bouge" if p["mecanisme"] in ("seuil", "induction") else "prepare"].append(e)
    for a3, ev in a_venir(bot, a2, auj).items():
        fiche(a3)["a_venir"] = ev[:12]
    for a3, n in coupures(bot, a2, auj).items():
        fiche(a3)["coupures"] = n
    for a3, x in censure(bot, a2, auj).items():
        fiche(a3)["censure"] = x
    for a3, x in feux(bot, a2, auj).items():
        fiche(a3)["feux"] = x
    T = lire(bot / "registre" / "acled-tension.json", {}) or {}
    t_pays, t_inconnus = tension(T, pays)
    for a3, k in t_pays.items():
        fiche(a3)["tension"] = k
    for lieux in comp_pays.values():
        for a3 in set(lieux):
            fiche(a3)["couverture"] += 1
    V = verdicts(bot)
    out = {"genere": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "conflit": {"mois_info": c.get("mois_info"), "mois_cible": c.get("mois_cible"), "modele": c.get("modele"),
                       "titre": c.get("titre")},
           "possibles": {"date": (L or {}).get("date"), "total": len((L or {}).get("possibles", [])),
                         "sans_pays": sum(1 for p in (L or {}).get("possibles", [])
                                          if not (set(comp_pays.get(p.get("compartiment"), [])) | pays_du_texte(p.get("nom", ""), motifs)))},
           "tension": {k: T.get(k) for k in ("titre", "citation", "acces", "semaine_fin", "filtres", "transformation", "crans")}
                      | {"inconnus": t_inconnus} if T else None,
           "pays": P,
           "tests": {"total": len(V), "gagnes": sum(v["gagne"] is True for v in V), "perdus": sum(v["gagne"] is False for v in V),
                     "liste": V}}
    SORTIE.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


if __name__ == "__main__":
    r = principal(Path(sys.argv[1]))
    print(f"atlas : {len(r['pays'])} pays, {r['tests']['total']} tests ({r['tests']['gagnes']} gagnés, {r['tests']['perdus']} perdus)")
