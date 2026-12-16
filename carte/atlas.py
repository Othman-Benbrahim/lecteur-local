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


# ——— 2026-12-14 (« tu peux faire ça ? », 6 h 29) : liens, manifestations, économie, sujets, routes du commerce ———

def liens(bot: Path, a2: dict, auj: date, n_max: int = 70) -> tuple[list[dict], dict[str, dict]]:
    """Paires de pays dans l'actualité (GDELT, comptes mensuels) : les 2 derniers mois contre les 6 d'avant.
    Retourne les traits les plus fournis et, par pays, la part de conflit dans ses relations."""
    lignes = _csv(bot / "registre" / "gdelt-paires-mois.csv")
    mois = sorted({r["mois"] for r in lignes})
    if len(mois) < 8:
        return [], {}
    recents, passes = set(mois[-2:]), set(mois[-8:-2])
    P: dict[tuple[str, str], list[float]] = {}
    for r in lignes:
        a, b = a2.get(r["a"]), a2.get(r["b"])
        if not a or not b or a == b or r["mois"] not in recents | passes:
            continue
        k = tuple(sorted((a, b)))
        v = P.setdefault(k, [0, 0, 0, 0])
        e, c = float(r["evenements"] or 0), float(r["conflit"] or 0)
        if r["mois"] in recents:
            v[0] += e; v[1] += c
        else:
            v[2] += e; v[3] += c
    traits = []
    par_pays: dict[str, list[float]] = {}
    for (a, b), (e, c, e0, c0) in P.items():
        for x in (a, b):
            t = par_pays.setdefault(x, [0, 0])
            t[0] += e; t[1] += c
        if e < 20:
            continue
        part, part0 = c / e, (c0 / e0 if e0 else None)
        rythme = (e / 2) / (e0 / 6) if e0 else None
        traits.append({"a": a, "b": b, "evenements": int(e), "conflit": round(part, 2),
                       "conflit_avant": round(part0, 2) if part0 is not None else None,
                       "rythme": round(rythme, 2) if rythme else None})
    traits.sort(key=lambda t: -t["evenements"])
    pays = {x: {"part_conflit": round(c / e, 2), "evenements": int(e)} for x, (e, c) in par_pays.items() if e >= 30}
    return traits[:n_max], pays


def force_et_cooperation(bot: Path, a2: dict, auj: date, jours: int = 30) -> dict[str, dict]:
    """Par pays (acteur ou cible) : actes de coopération militaire et d'usage de la force (GDELT, 30 jours)."""
    debut = (auj - timedelta(days=jours)).isoformat()
    out: dict[str, dict] = {}
    for r in _csv(bot / "registre" / "gdelt-paires-jour.csv"):
        if r["jour"] < debut:
            continue
        for code in (r["a"], r["b"]):
            x = a2.get(code)
            if x:
                d = out.setdefault(x, {"coop_mil": 0, "force": 0})
                d["coop_mil"] += int(float(r["coop_mil"] or 0)); d["force"] += int(float(r["force"] or 0))
    return out


def fips_iso(bot: Path) -> dict[str, str]:
    """Table FIPS 10-4 → ISO 2 lettres reprise du bot (collecte_gdelt.FIPS_SECOURS, lue sans l'importer)."""
    import ast
    src = (bot / "collecte_gdelt.py").read_text(encoding="utf-8")
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FIPS_SECOURS":
            t = ast.literal_eval(n.value)
            t.update({"RI": "RS", "MJ": "ME", "OD": "SS"})
            return t
    return {}


def manifestations(bot: Path, a2: dict, fips: dict) -> dict[str, dict]:
    """Par pays : manifestations des 4 dernières semaines (GDELT, lieu de l'action) contre les 52 d'avant, en crans."""
    S: dict[str, dict[str, float]] = {}
    for r in _csv(bot / "registre" / "gdelt-manifestations-semaines.csv"):
        iso = fips.get(r["pays"])
        x = a2.get(iso) if iso else None
        if x:
            S.setdefault(x, {})[r["semaine"]] = S.get(x, {}).get(r["semaine"], 0) + float(r["manifs"] or 0)
    sem = sorted({s for d in S.values() for s in d})
    if len(sem) < 57:
        return {}
    rec, avant = sem[-5:-1], sem[-57:-5]                # dernière semaine écartée (souvent incomplète)
    out = {}
    for x, d in S.items():
        n = sum(d.get(s, 0) for s in rec)
        m = sum(d.get(s, 0) for s in avant) / len(avant) * 4
        if n < 10 or n - m < 5:
            k = 0
        else:
            r = (n + 1) / (m + 1)
            k = sum(r >= t for t in (1.25, 1.75, 2.5))
        out[x] = {"cran": k, "semaine_fin": rec[-1]}
    return out


def inflation_alimentaire(bot: Path, a2: dict) -> dict[str, dict]:
    """Par pays : dernière inflation annuelle des prix alimentaires (Banque mondiale, RTFP), version la plus récente."""
    der: dict[str, dict] = {}
    for r in _csv(bot / "registre" / "prix-alimentaires.csv"):
        x = a2.get(r["pays"])
        if not x or not r.get("inflation"):
            continue
        cle = (r["version"], r["mois"])
        if x not in der or cle > der[x]["_cle"]:
            der[x] = {"_cle": cle, "inflation": round(float(r["inflation"]), 1), "mois": r["mois"]}
    return {x: {"inflation": d["inflation"], "mois": d["mois"]} for x, d in der.items()}


def fond_structurel(bot: Path) -> tuple[dict[str, dict], dict]:
    """Par pays : gouvernance (moyenne des six scores WGI, 0 à 100) et corruption perçue (CPI, 0 à 100), telles que
    publiées ; 2026-12-16, accord de l'auteur (11 h 18). Du contexte, pas de la prévision."""
    F = lire(bot / "registre" / "fond-structurel.json", {}) or {}
    out = {}
    for a3, x in (F.get("pays") or {}).items():
        an = sorted({d["annee"] for d in (x.get("wgi") or {}).values()})
        if x.get("gouvernance") is None and not x.get("cpi"):
            continue
        out[a3] = {"gouvernance": x.get("gouvernance"), "annee_wgi": an[-1] if an else None,
                   "cpi": (x.get("cpi") or {}).get("score"), "annee_cpi": (x.get("cpi") or {}).get("annee")}
    return out, {"citations": F.get("citations"), "acces": F.get("acces")} if F else {}


def sujets(bot: Path, a2: dict, auj: date, jours: int = 30) -> dict[str, list]:
    """Par pays : écosystèmes des briefs des 30 derniers jours (nombre de briefs), du plus au moins fréquent."""
    debut = (auj - timedelta(days=jours)).isoformat()
    out: dict[str, dict[str, int]] = {}
    f = bot / "briefs" / "journal.jsonl"
    if not f.exists():
        return {}
    for l in f.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if (d.get("jour") or "") < debut or d.get("statut", "ok") != "ok":
            continue
        ecos = {c.split(":")[0] for c in d.get("compartiments") or []}
        for code in d.get("pays") or []:
            x = a2.get(code)
            if x:
                for e in ecos:
                    out.setdefault(x, {})[e] = out.get(x, {}).get(e, 0) + 1
    return {x: sorted(v.items(), key=lambda t: -t[1]) for x, v in out.items()}


LIEUX_COMMERCE = {   # coordonnées approchées (longitude, latitude)
    "ports": {"bandar_abbas": ("Bandar Abbas", 56.28, 27.18), "jebel_ali": ("Jebel Ali", 55.03, 25.01),
              "los_angeles": ("Los Angeles", -118.26, 33.73), "rotterdam": ("Rotterdam", 4.05, 51.95),
              "shanghai": ("Shanghai", 121.9, 30.63), "singapour": ("Singapour", 103.84, 1.26)},
    "detroits": {"bab_el_mandeb": ("Bab el-Mandeb", 43.33, 12.58), "bonne_esperance": ("Cap de Bonne-Espérance", 18.47, -34.36),
                 "bosphore": ("Bosphore", 29.05, 41.12), "malacca": ("Malacca", 100.5, 3.0),
                 "ormuz": ("Ormuz", 56.45, 26.57), "panama": ("Canal de Panama", -79.68, 9.12),
                 "suez": ("Canal de Suez", 32.35, 30.6), "taiwan": ("Détroit de Taïwan", 119.6, 24.3)},
}


def commerce(bot: Path) -> list[dict]:
    """Ports et détroits (FMI PortWatch) : passages des 7 derniers jours contre les 8 semaines d'avant."""
    out = []
    for genre, fichier, col in (("ports", "portwatch-ports.csv", "escales"), ("detroits", "portwatch-detroits.csv", "navires")):
        S: dict[str, dict[str, float]] = {}
        for r in _csv(bot / "registre" / fichier):
            nom = r.get("port") or r.get("detroit")
            try:
                S.setdefault(nom, {})[r["jour"]] = float(r[col] or 0)
            except (TypeError, ValueError):
                continue
        for nom, d in S.items():
            if nom not in LIEUX_COMMERCE[genre]:
                continue
            jours = sorted(d)
            if len(jours) < 63:
                continue
            rec, avant = jours[-7:], jours[-63:-7]
            m7 = sum(d[j] for j in rec) / 7
            m56 = sum(d[j] for j in avant) / 56
            lib, lon, lat = LIEUX_COMMERCE[genre][nom]
            out.append({"id": nom, "nom": lib, "genre": "port" if genre == "ports" else "détroit", "lon": lon, "lat": lat,
                        "par_jour": round(m7, 1), "ecart": round(m7 / m56 - 1, 3) if m56 else None, "jusquau": jours[-1]})
    return out


NOMS_COURTS = {"KOR": "Corée du Sud", "PRK": "Corée du Nord", "COD": "RD Congo", "COG": "Congo", "VNM": "Viêt Nam",
               "LAO": "Laos", "TWN": "Taïwan", "PSE": "Palestine", "MKD": "Macédoine du Nord", "FSM": "Micronésie",
               "VGB": "Îles Vierges britanniques", "VIR": "Îles Vierges américaines"}


def nom_court(nom: str, a3: str) -> str:
    """« Russie, Fédération de » → « Russie » ; quelques noms ambigus fixés à la main."""
    return NOMS_COURTS.get(a3) or nom.split(",")[0].split(" (")[0]


def cartes_alphabet(x: dict, a3: str, traits: list[dict]) -> list[dict]:
    """Cartes de l'alphabet actives pour un pays, règle mécanique validée par l'auteur (14/12, 6 h 37 « je valide ») ;
    seulement des signaux déjà calculés, aucune lecture par un modèle."""
    out = []
    if x.get("a_venir"):
        e = x["a_venir"][0]
        out.append({"carte": "PÉRIODICITÉ", "pourquoi": f"rendez-vous récurrent : {e['nom']} ({e['date']})"
                    + (f", et {len(x['a_venir']) - 1} autre(s) dans les 30 jours" if len(x["a_venir"]) > 1 else "")})
    sauts = [e for e in x.get("bouge", []) if e.get("mecanisme") == "seuil"]
    if sauts or (x.get("tension") or 0) >= 2:
        out.append({"carte": "SEUIL", "pourquoi": f"série qui vient de sauter : {sauts[0]['nom']}" if sauts
                    else "tension ACLED en hausse marquée ou forte"})
    cens, coup = (x.get("censure") or {}).get("part") or 0, x.get("coupures") or 0
    if cens >= 0.05 or coup >= 5:
        out.append({"carte": "CONTRAINTE", "pourquoi": " ; ".join(t for t in (
            f"{round(100 * cens)} % des tests de connexion bloqués" if cens >= 0.05 else "",
            f"{coup} jours de coupure d'Internet sur 30" if coup >= 5 else "") if t)})
    hausse = [t for t in traits if a3 in (t["a"], t["b"]) and (t.get("rythme") or 0) >= 1.5]
    if hausse:
        t = max(hausse, key=lambda t: t["rythme"])
        autre = t["b"] if t["a"] == a3 else t["a"]
        out.append({"carte": "RÉSEAU", "pourquoi": f"lien avec {autre} en hausse (×{t['rythme']:.1f} en volume)".replace(".", ","), "avec": autre})
    nouv = [e for e in x.get("prepare", []) + x.get("bouge", []) if e.get("nouveau")]
    if nouv:
        out.append({"carte": "ÉMERGENCE", "pourquoi": f"question nouvelle : {nouv[0]['nom']}"})
    return out


def principal(bot: Path) -> dict:
    pays = lire(PAYS, {})
    a3_nom = {v["a3"]: nom_court(v["fr"], v["a3"]) for v in pays.values()}
    a2 = {v["a2"]: v["a3"] for v in pays.values() if v.get("a2")}
    a2["UK"] = "GBR"
    auj = datetime.now(timezone.utc).date()
    motifs = motif_pays(pays)
    noeuds = (lire(DONNEES, {}) or {}).get("noeuds", [])
    comp_pays = {n["id"]: n.get("pays") or [] for n in noeuds if n.get("sorte") == "compartiment"}
    ecos = {n["fiche"]: n.get("fiche_nom") or n["fiche"] for n in noeuds if n.get("sorte") == "compartiment" and n.get("fiche")}
    P = {}

    def fiche(a3):
        return P.setdefault(a3, {"nom": a3_nom.get(a3, a3), "conflit": None, "prepare": [], "bouge": [], "a_venir": [],
                                 "coupures": None, "censure": None, "feux": None, "tension": None,
                                 "couverture": 0, "relations": None, "militaire": None, "manifs": None,
                                 "alimentaire": None, "sujets": [], "risque": None, "fond": None})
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
    traits, rel = liens(bot, a2, auj)
    for a3, x in rel.items():
        fiche(a3)["relations"] = x
    for a3, x in force_et_cooperation(bot, a2, auj).items():
        fiche(a3)["militaire"] = x
    M = manifestations(bot, a2, fips_iso(bot))
    for a3, x in M.items():
        fiche(a3)["manifs"] = x["cran"]
    for a3, x in inflation_alimentaire(bot, a2).items():
        fiche(a3)["alimentaire"] = x
    fonds_pays, fonds_info = fond_structurel(bot)
    for a3, x in fonds_pays.items():
        fiche(a3)["fond"] = x
    for a3, x in sujets(bot, a2, auj).items():
        fiche(a3)["sujets"] = x[:6]
    for a3, x in P.items():
        x["cartes"] = cartes_alphabet(x, a3, traits)
    c2 = lire(bot / "registre" / "brique-conflit-c2" / "carte.json", {}) or {}
    if c2.get("verdict_partie_a") != "ne tient pas":    # retrait prévu par c2-confirmation-2026.md
        for x in c2.get("pays", []):
            fiche(x["iso3"])["risque"] = x["p"]
    V = verdicts(bot)
    out = {"genere": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "conflit": {"mois_info": c.get("mois_info"), "mois_cible": c.get("mois_cible"), "modele": c.get("modele"),
                       "titre": c.get("titre")},
           "possibles": {"date": (L or {}).get("date"), "total": len((L or {}).get("possibles", [])),
                         "sans_pays": sum(1 for p in (L or {}).get("possibles", [])
                                          if not (set(comp_pays.get(p.get("compartiment"), [])) | pays_du_texte(p.get("nom", ""), motifs)))},
           "tension": {k: T.get(k) for k in ("titre", "citation", "acces", "semaine_fin", "filtres", "transformation", "crans")}
                      | {"inconnus": t_inconnus} if T else None,
           "risque": {k: c2.get(k) for k in ("titre", "mois_info", "mois_cible", "modele", "verdict_partie_a")}
                     if c2 and c2.get("verdict_partie_a") != "ne tient pas" else None,
           "fond": fonds_info or None,
           "liens": traits,
           "ecosystemes": ecos,
           "manifs_semaine_fin": next(iter(M.values()))["semaine_fin"] if M else None,
           "commerce": commerce(bot),
           "pays": P,
           "tests": {"total": len(V), "gagnes": sum(v["gagne"] is True for v in V), "perdus": sum(v["gagne"] is False for v in V),
                     "liste": V}}
    SORTIE.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


if __name__ == "__main__":
    r = principal(Path(sys.argv[1]))
    print(f"atlas : {len(r['pays'])} pays, {r['tests']['total']} tests ({r['tests']['gagnes']} gagnés, {r['tests']['perdus']} perdus)")
