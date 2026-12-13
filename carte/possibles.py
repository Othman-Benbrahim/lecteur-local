"""Page des questions possibles (proposition n°1 de l'auteur, 2026-12-13, 15 h 01 et 15 h 07 : prévoir les questions
posées à partir des possibles ; page reliée à la carte des écosystèmes ; pistes de réponse mécaniques ; comparaison avec
les questions réellement posées sur Manifold, Polymarket et Kalshi). Lecture seule du registre du bot ; écrit
docs/possibles.json (dépôt public : noms de sujets et de compartiments, mots-clés, codes de séries, comptes, titres de
questions publiques ; aucun titre d'article, aucune cote).

    python carte/possibles.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "possibles.json"
JOURS = 14


def principal(bot: Path) -> dict:
    d = bot / "registre" / "questions-possibles"
    lire = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else None   # noqa: E731
    listes = sorted(d.glob("20*.json"))
    derniere = lire(listes[-1]) if listes else {}
    comp = lire(d / "comparaison.json") or {}
    historique = []
    for f in listes[-JOURS:]:
        L = lire(f) or {}
        historique.append({"date": L.get("date", f.stem), **(L.get("comptes") or {})})
    ext = bot / "registre" / "questions-externes"
    par_jour = []
    for f in sorted(ext.glob("20*.jsonl"))[-JOURS:]:
        n = {}
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip():
                p = json.loads(l).get("plateforme", "?")
                n[p] = n.get(p, 0) + 1
        par_jour.append({"date": f.stem, **n})
    out = {"liste": derniere or {}, "comparaison": comp, "historique": historique, "questions_externes": par_jour,
           "preenregistrement": "https://github.com/Othman-Benbrahim/metac-bot-template/blob/main/preenregistrements/questions-possibles.md"}
    SORTIE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    r = principal(Path(sys.argv[1]))
    print(f"possibles : {len((r['liste'] or {}).get('possibles') or [])} sujets")
