"""Petit modèle, tâche 2 : le refus (preenregistrements/petit-modele-refus.md, 2026-12-01, 17 h 30).

Apprentissage sur les décisions de Claude, test sur celles de l'auteur ; entrée = le terme seul. Un seul passage.

    python petit_modele_refus.py [--essai 2]   # essai 2 : après la reprise « étiquette seule » (2026-12-01, 17 h 45)
Sortie : resultats/petit-modele-refus.json
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

FICHIER = Path("listes/valides.txt")
SIMULES = [Path("listes/simules-claude.jsonl"), Path("listes/simules-claude-v2.jsonl")]
import sys
ESSAI = sys.argv[sys.argv.index("--essai") + 1] if "--essai" in sys.argv else "1"
SORTIE = Path("resultats/petit-modele-refus.json" if ESSAI == "1" else f"resultats/petit-modele-refus-{ESSAI}.json")
MODELE = "intfloat/multilingual-e5-small"
# règle fixe de l'amendement 1 (copiée telle quelle de petit_modele_prospectif.py)
DECHET = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-|^/|\s>\s|^[a-z-]+\.[A-Z]{2,3}$|^[\w-]+/[\w-]+$")


def lire():
    app, test = {}, {}
    for l in FICHIER.open(encoding="utf-8"):
        if l[:2] not in ("+ ", "- "):
            continue
        c = [x.strip() for x in l.rstrip("\n").split(" | ")]
        note = c[4] if len(c) > 4 else ""
        if "proposition du petit modèle visible" in note:
            continue
        cible = app if "décision de Claude" in note else test
        cible[c[1].lower()] = (c[1], int(c[0] == "-"))   # dernière décision retenue
    commun = set(app) & set(test)
    test = {k: v for k, v in test.items() if k not in commun}
    return list(app.values()), list(test.values()), len(commun)


def mesures(y, p, seuil):
    from sklearn.metrics import precision_score, recall_score
    yp = (p >= seuil).astype(int)
    return {"seuil": seuil, "signales": int(yp.sum()),
            "rappel": round(float(recall_score(y, yp, zero_division=0)), 4),
            "precision": round(float(precision_score(y, yp, zero_division=0)), 4)}


def bilan(nom, y, p, termes):
    from sklearn.metrics import roc_auc_score
    o = {"auc": round(float(roc_auc_score(y, p)), 4) if len(set(p)) > 1 else None,
         "seuil_0_5": mesures(y, p, 0.5), "seuil_0_9": mesures(y, p, 0.9)}
    ordre = np.argsort(p)
    o["refus_manques"] = [termes[i] for i in ordre if y[i] == 1][:20]            # refusés jugés « + » avec assurance
    o["faux_refus"] = [termes[i] for i in ordre[::-1] if y[i] == 0][:20]         # gardés jugés « − » avec assurance
    print(nom, json.dumps({k: v for k, v in o.items() if k in ("auc", "seuil_0_5", "seuil_0_9")}, ensure_ascii=False),
          flush=True)
    return o


def main() -> int:
    t0 = time.time()
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    app, test, commun = lire()
    ta, ya = [t for t, _ in app], np.array([y for _, y in app])
    tt, yt = [t for t, _ in test], np.array([y for _, y in test])
    out = {"apprentissage": {"termes": len(ta), "refus": int(ya.sum())},
           "test": {"termes": len(tt), "refus": int(yt.sum()), "retires_communs": commun}}

    out["regle"] = bilan("règle", yt, np.array([float(bool(DECHET.search(t))) for t in tt]), tt)

    tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
    lr = LogisticRegression(max_iter=2000, class_weight="balanced").fit(tf.fit_transform(ta), ya)
    out["lexical"] = bilan("lexical", yt, lr.predict_proba(tf.transform(tt))[:, 1], tt)

    from sentence_transformers import SentenceTransformer
    enc = SentenceTransformer(MODELE, device="cpu")
    e = lambda ts: enc.encode([f"query: {t}" for t in ts], normalize_embeddings=True, batch_size=64)
    ea, et = e(ta), e(tt)
    lr = LogisticRegression(max_iter=2000, class_weight="balanced").fit(ea, ya)
    out["encodeur"] = bilan("encodeur", yt, lr.predict_proba(et)[:, 1], tt)

    sim = [json.loads(l)["terme"] for p in SIMULES for l in p.open(encoding="utf-8") if l.strip()]
    sim = sorted({s for s in sim if s.lower() not in {t.lower() for t in tt}})
    lr = LogisticRegression(max_iter=2000, class_weight="balanced").fit(
        np.vstack([ea, e(sim)]), np.concatenate([ya, np.zeros(len(sim), dtype=int)]))
    out["encodeur_plus_simules"] = bilan("encodeur + simulés", yt, lr.predict_proba(et)[:, 1], tt)
    out["encodeur_plus_simules"]["simules_ajoutes"] = len(sim)

    enc5, lex5 = out["encodeur"]["seuil_0_5"], out["lexical"]
    out["critere"] = "encodeur rappel ≥ 0,80, précision ≥ 0,50 (seuil 0,5) et AUC ≥ AUC lexical + 0,05"
    out["atteint"] = bool(enc5["rappel"] >= 0.80 and enc5["precision"] >= 0.50
                          and out["encodeur"]["auc"] >= lex5["auc"] + 0.05)
    out["duree_s"] = round(time.time() - t0)
    SORTIE.parent.mkdir(exist_ok=True)
    SORTIE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("critère atteint :", out["atteint"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
