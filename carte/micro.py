"""Page de suivi des micro-hypothèses de la carte (préenregistrement micro-hypotheses.md du bot, validé par l'auteur le
2026-12-11 à 14 h 40) : relations vérifiées ou contestées par l'automate, angles morts ajoutés en « ombre » avec l'avis
du relecteur, mesures manquantes proposées par le chercheur, historique des lots. Lecture seule du registre du bot ;
écrit docs/micro-hypotheses.json (dépôt public : noms de compartiments, codes de séries, avis des agents ; aucun texte
d'article, aucune clé).

    python carte/micro.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "micro-hypotheses.json"


def principal(bot: Path) -> dict:
    d = bot / "registre" / "micro-hypotheses"
    lire = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else None   # noqa: E731
    A = lire(d / "carte-auto.json") or {"statuts": {}, "ombre": []}
    lots = [lire(f) for f in sorted(d.glob("lot-*.json"))]
    mm = []
    f = d / "mesures-manquantes.jsonl"
    if f.exists():
        mm = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    statuts = [{"relation": k, "statut": v["statut"], "date": v.get("date"), "note": v.get("note", "")}
               for k, v in sorted(A["statuts"].items(), key=lambda kv: kv[1].get("date", ""), reverse=True)]
    return {"genere": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "dernier": lire(d / "dernier.json"),
            "statuts": statuts, "ombre": sorted(A["ombre"], key=lambda o: o.get("date", ""), reverse=True),
            "mesures": [m for m in mm if m.get("identifiant") and m.get("certitude") in ("haute", "moyenne")
                        and not m.get("rejetee")],
            "mesures_sans_proposition": sum(1 for m in mm if not m.get("identifiant") or m.get("certitude") == "faible"),
            "mesures_rejetees": sum(1 for m in mm if m.get("rejetee")),     # 2026-12-14 : adresse qui ne répond pas
            "historique": [{"date": l["date"], "lot1": l["lot1"], "chaines": l["lot2_chaines"], "verifiees": l["verifiees"],
                            "contestees": l["contestees"], "angles_morts": l["angles_morts_nouveaux"]} for l in lots if l]}


if __name__ == "__main__":
    D = principal(Path(sys.argv[1] if len(sys.argv) > 1 else "bot"))
    SORTIE.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"micro-hypothèses : {len(D['statuts'])} statuts, {len(D['ombre'])} angles morts, {len(D['mesures'])} mesures proposées")
