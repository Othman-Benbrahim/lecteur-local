"""Page des hypothèses d'actualité (préenregistrement hypotheses-actualite.md du bot, validé par l'auteur le 2026-12-11
à 16 h 23 ; ajout de 16 h 27 : fichier texte hebdomadaire des hypothèses vertes, téléchargeable, archivé au bout d'un mois
par des liens numérotés en bas de page). Lecture seule du registre du bot ; écrit docs/actualite.json et copie les
fichiers verts-DATE.txt dans docs/actualite-verts/ (dépôt public : noms de sujets et de compartiments, codes de séries ;
aucun texte d'article, aucune clé).

    python carte/actualite.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "actualite.json"
VERTS = ICI / "docs" / "actualite-verts"
JOURS_ARCHIVE = 30


def principal(bot: Path, auj: date | None = None) -> dict:
    auj = auj or datetime.now(timezone.utc).date()
    d = bot / "registre" / "hypotheses-actualite"
    lire = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else None   # noqa: E731
    lots = [x for x in (lire(f) for f in sorted(d.glob("lot-*.json"))) if x]
    VERTS.mkdir(parents=True, exist_ok=True)
    fichiers = []
    for motif, sorte in (("verts-*.txt", "vertes"), ("propositions-*.txt", "propositions"),
                         ("ressources-*.txt", "ressources")):        # 2026-12-13 : puits des hypothèses grises
        for f in sorted(d.glob(motif)):
            shutil.copyfile(f, VERTS / f.name)
            jour = f.stem.split("-", 1)[1]
            n = sum(1 for l in f.read_text(encoding="utf-8").splitlines() if l[:1].isdigit())
            fichiers.append({"date": jour, "sorte": sorte, "fichier": f"actualite-verts/{f.name}", "hypotheses": n})
    fichiers.sort(key=lambda x: (x["date"], x["sorte"]))
    limite = (auj - timedelta(days=JOURS_ARCHIVE)).isoformat()
    recents = [x for x in fichiers if x["date"] >= limite]
    archives = [x for x in fichiers if x["date"] < limite]
    for i, x in enumerate(archives, 1):
        x["numero"] = i
    dernier = lots[-1] if lots else None
    ordre = {"vert": 0, "rouge": 1, "gris": 2}
    return {"genere": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "dernier": {k: v for k, v in dernier.items() if k != "lignes"} if dernier else None,
            "lignes": sorted(dernier["lignes"], key=lambda L: (ordre.get(L["couleur"], 3), -(L.get("rapport") or 0)))
            if dernier else [],
            "historique": [{"date": l["date"], **l["compte"], "nouveaux_verts": l["nouveaux_verts"],
                            "testees": l["testees_cette_semaine"], "gabarits": l["gabarits"]} for l in lots],
            "fichiers_recents": recents[::-1], "archives": archives[::-1]}


if __name__ == "__main__":
    D = principal(Path(sys.argv[1] if len(sys.argv) > 1 else "bot"))
    SORTIE.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"hypothèses d'actualité : {len(D['lignes'])} lignes, {len(D['fichiers_recents'])} fichiers récents, "
          f"{len(D['archives'])} archives")
