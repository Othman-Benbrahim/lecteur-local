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

import json
import re
import sys
from datetime import datetime, timezone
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


def principal(bot: Path) -> dict:
    pays = lire(PAYS, {})
    a3_nom = {v["a3"]: (v.get("commun") or v["fr"]) for v in pays.values()}
    motifs = motif_pays(pays)
    comp_pays = {n["id"]: n.get("pays") or [] for n in (lire(DONNEES, {}) or {}).get("noeuds", []) if n.get("sorte") == "compartiment"}
    P = {}

    def fiche(a3):
        return P.setdefault(a3, {"nom": a3_nom.get(a3, a3), "conflit": None, "prepare": [], "bouge": []})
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
    V = verdicts(bot)
    out = {"genere": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "conflit": {"mois_info": c.get("mois_info"), "mois_cible": c.get("mois_cible"), "modele": c.get("modele"),
                       "titre": c.get("titre")},
           "possibles": {"date": (L or {}).get("date"), "total": len((L or {}).get("possibles", [])),
                         "sans_pays": sum(1 for p in (L or {}).get("possibles", [])
                                          if not (set(comp_pays.get(p.get("compartiment"), [])) | pays_du_texte(p.get("nom", ""), motifs)))},
           "pays": P,
           "tests": {"total": len(V), "gagnes": sum(v["gagne"] is True for v in V), "perdus": sum(v["gagne"] is False for v in V),
                     "liste": V}}
    SORTIE.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


if __name__ == "__main__":
    r = principal(Path(sys.argv[1]))
    print(f"atlas : {len(r['pays'])} pays, {r['tests']['total']} tests ({r['tests']['gagnes']} gagnés, {r['tests']['perdus']} perdus)")
