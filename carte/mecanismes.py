"""Carte des mécanismes (2026-12-06, 17 h 16, accord de l'auteur) : écrit docs/mecanismes.json.

La carte des écosystèmes (fiches → compartiments, lus dans docs/donnees.json) dépliable, avec :
- une branche « Méthodes du bot » à la racine (les hypothèses sur le bot lui-même : taux de base, jugement, recherche…) ;
- une branche « Domaines » (hypothèses propres à un domaine), à laquelle renvoient les fiches concernées ;
- les mécanismes déjà notés sur la carte (éléments « mécanisme : … » des compartiments).
Les hypothèses viennent de l'inventaire du bot (registre/hypotheses.json, écrit par hypotheses.py). Les apports de
l'auteur (commentaires, jugements, propositions) sont privés : la page les lit sur le serveur, jamais ici.
    python carte/mecanismes.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "mecanismes.json"
NOMS_METHODES = {
    "methodes/taux-de-base": "Taux de base et classes de référence",
    "methodes/jugement-et-alphabet": "Jugement du modèle et alphabet",
    "methodes/lecture-des-questions": "Lecture des questions",
    "methodes/recherche-et-sources": "Recherche et sources",
    "methodes/signaux-et-ecosysteme": "Signaux, attention et écosystème",
    "methodes/calibration-et-agregation": "Calibration et agrégation",
    "methodes/regles-et-mesures": "Règles et mesures",
    "methodes/autres": "Autres méthodes",
}
# Domaine des hypothèses → fiches de la carte où on les accroche (à corriger par l'auteur).
NOMS_DOMAINES = {"domaine/marches-et-statistiques": "Marchés et statistiques", "domaine/conflits-et-accords": "Conflits et accords",
                 "domaine/elections": "Élections", "domaine/sport-et-competitions": "Sport et compétitions",
                 "domaine/institutions-et-decisions": "Institutions et décisions", "domaine/technologie-et-ia": "Technologie et IA",
                 "domaine/sante": "Santé", "domaine/climat-et-agriculture": "Climat et agriculture"}
DOMAINES = {
    "domaine/marches-et-statistiques": ["inflation-mondiale", "energie-mondiale", "crises-bancaires", "economie-entreprises", "monnaie-pouvoir"],
    "domaine/conflits-et-accords": ["russie-ukraine", "guerre-levant", "soudan", "militaire", "securite-europeenne"],
    "domaine/elections": ["partis-politiques", "politique-interieure", "elections-amerique-latine"],
    "domaine/sport-et-competitions": ["competitions-culture"],
    "domaine/institutions-et-decisions": ["politique-americaine", "organisations-internationales", "dirigeants-elus"],
    "domaine/technologie-et-ia": ["sciences-techniques"],
    "domaine/sante": ["epidemies"],
    "domaine/climat-et-agriculture": ["climat-extremes", "alimentation-mondiale"],
}


def _liste(v) -> list:
    if isinstance(v, list):
        return v
    try:
        x = json.loads(v) if isinstance(v, str) else []
        return x if isinstance(x, list) else []
    except ValueError:
        return []


def _couverture(v) -> str:
    if isinstance(v, dict):
        return v.get("statut") or ""
    m = re.search(r"'statut':\s*'([^']+)'", str(v or ""))
    return m.group(1) if m else ""


def construire(bot: Path) -> dict:
    donnees = json.loads((ICI / "docs" / "donnees.json").read_text(encoding="utf-8"))
    try:
        inv = json.loads((bot / "registre" / "hypotheses.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        inv = {"hypotheses": []}
    H = {h["id"]: h for h in inv.get("hypotheses", [])}
    fiches: dict[str, dict] = {}
    acteurs: dict[str, int] = {}
    for n in donnees.get("noeuds", []):
        if n.get("sorte") == "acteur":
            acteurs[n.get("compartiment") or ""] = acteurs.get(n.get("compartiment") or "", 0) + 1
    for n in donnees.get("noeuds", []):
        if n.get("sorte") != "compartiment":
            continue
        f = fiches.setdefault(n["fiche"], {"id": n["fiche"], "nom": n.get("fiche_nom") or n["fiche"], "domaines": [],
                                           "compartiments": []})
        mecas = [re.sub(r"^\s*m[ée]canismes?\s*:\s*", "", str(e), flags=re.I)[:300] for e in _liste(n.get("elements"))
                 if re.match(r"^\s*m[ée]canismes?\s*:", str(e), re.I)]
        f["compartiments"].append({"id": n["id"], "nom": n.get("nom") or n["id"], "couverture": _couverture(n.get("couverture")),
                                   "mecanismes": mecas[:5], "acteurs": acteurs.get(n["id"], 0)})
    methodes = {k: {"id": k, "nom": v, "hypotheses": []} for k, v in NOMS_METHODES.items()}
    domaines = {k: {"id": k, "nom": v, "hypotheses": [], "fiches": [f for f in DOMAINES[k] if f in fiches]}
                for k, v in NOMS_DOMAINES.items()}
    for k, d in domaines.items():
        for fid in d["fiches"]:
            fiches[fid]["domaines"].append(k)
    for h in H.values():
        b = h.get("branche") or "methodes/autres"
        (methodes.get(b) or domaines.get(b) or methodes["methodes/autres"])["hypotheses"].append(h["id"])
    return {"genere_le": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "inventaire_genere_le": inv.get("genere_le"), "statuts": inv.get("comptes", {}),
            "methodes": [m for m in methodes.values() if m["hypotheses"]],
            "domaines": [d for d in domaines.values() if d["hypotheses"]],
            "fiches": sorted(fiches.values(), key=lambda f: f["nom"]), "hypotheses": H}


def principal() -> int:
    bot = Path(sys.argv[1] if len(sys.argv) > 1 else "../metac-bot-template").resolve()
    d = construire(bot)
    SORTIE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"mécanismes : {len(d['fiches'])} fiches, {sum(len(f['compartiments']) for f in d['fiches'])} compartiments, "
          f"{len(d['hypotheses'])} hypothèses → {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
