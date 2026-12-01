"""Liste des compartiments (fiche:compartiment et leurs noms) pour la page de validation (docs/compartiments.json)."""
import csv
import json
from pathlib import Path

vus = {}
for r in csv.DictReader(Path("listes/inventaire-fiches.csv").open(encoding="utf-8")):
    vus.setdefault(f"{r['fiche']}:{r['compartiment']}", f"{r['fiche_nom']} — {r['compartiment_nom']}")
Path("docs/compartiments.json").write_text(json.dumps([{"id": k, "nom": v} for k, v in vus.items()], ensure_ascii=False),
                                          encoding="utf-8")
print(len(vus), "compartiments")
