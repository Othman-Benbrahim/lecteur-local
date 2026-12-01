"""Petit modèle pour le tri des termes (preenregistrements/petit-modele-tri-termes.md, 2026-12-01).

Compare un repère simple, un repère lexical (TF-IDF caractères + k voisins) et un encodeur multilingue
(intfloat/multilingual-e5-small + k voisins) sur les décisions de l'auteur dans listes/valides.txt. Un seul passage.

    python petit_modele_tri.py [--sans-encodeur]
Sortie : resultats/petit-modele-tri-termes.json
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

GRAINE = 20261201
K = 10
FICHIER = Path("listes/valides.txt")
SORTIE = Path("resultats/petit-modele-tri-termes.json")
SORTIE_CONTEXTE = Path("resultats/petit-modele-tri-termes-contexte.json")   # essai 2 (2026-12-01, 11 h 45)


def contexte(puits: str | None) -> dict[str, list[str]]:
    """Titres des articles où le collecteur a relevé chaque terme (5 plus récents), via le puits du bot."""
    import glob
    import gzip
    titres: dict[str, str] = {}
    for f in sorted(glob.glob(f"{puits}/*.jsonl.gz")) if puits else []:
        for ligne in gzip.open(f, "rt", encoding="utf-8"):
            try:
                d = json.loads(ligne)
            except ValueError:
                continue
            if d.get("u") and d.get("t"):
                titres[d["u"]] = d["t"]
    par_terme: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for ligne in Path("comptes/situations.jsonl").open(encoding="utf-8"):
        s = json.loads(ligne)
        t = titres.get(s.get("lien"))
        if t:
            for terme in s.get("termes") or []:
                par_terme[terme].append((s.get("jour") or "", t))
    return {k: [t for _, t in sorted(set(v), reverse=True)[:5]] for k, v in par_terme.items()}


def lire() -> list[dict]:
    out = []
    for ligne in FICHIER.open(encoding="utf-8"):
        if ligne[:2] not in ("+ ", "- "):
            continue
        c = [x.strip() for x in ligne.rstrip("\n").split(" | ")]
        ratt = [r.strip() for r in (c[3] if len(c) > 3 else "").split(";") if r.strip()]
        import re
        wd = re.search(r"wikidata:Q\d+ \(([^)]*)\)", c[4] if len(c) > 4 else "")
        out.append({"decision": c[0], "terme": c[1], "langue": c[2] if len(c) > 2 else "",
                    "wikidata": wd.group(1) if wd else "", "emetteurs": c[5] if len(c) > 5 else "",
                    "compartiments": [r for r in ratt if not r.startswith("espace:")]})
    return out


def fiche(c: str) -> str:
    return c.split(":", 1)[0]


def top3_knn(sim: np.ndarray, etiquettes_app: list[list[str]]) -> list[list[str]]:
    """Vote pondéré par la similarité des k plus proches voisins ; renvoie 3 étiquettes par ligne de test."""
    out = []
    for ligne in sim:
        idx = np.argsort(-ligne)[:K]
        score: dict[str, float] = defaultdict(float)
        for i in idx:
            for e in etiquettes_app[i]:
                score[e] += float(max(ligne[i], 0.0))
        out.append([e for e, _ in sorted(score.items(), key=lambda kv: -kv[1])[:3]])
    return out


def mesures(props: list[list[str]], vrais: list[set[str]]) -> dict:
    n = len(vrais)
    return {"n": n, "top3": round(sum(bool(set(p) & v) for p, v in zip(props, vrais)) / n, 4) if n else None,
            "top1": round(sum(bool(p[:1] and p[0] in v) for p, v in zip(props, vrais)) / n, 4) if n else None}


def rattachement(donnees: list[dict], vecteurs: dict[str, np.ndarray]) -> dict:
    plus = [d for d in donnees if d["decision"] == "+" and d["compartiments"]]
    coupe = int(len(plus) * 0.8)
    app, test = plus[:coupe], plus[coupe:]
    res: dict = {"n_apprentissage": len(app), "n_test_total": len(test)}
    for niveau, f in (("fiche", fiche), ("compartiment", lambda c: c)):
        et_app = [sorted({f(c) for c in d["compartiments"]}) for d in app]
        connus = {e for es in et_app for e in es}
        vrais_tous = [{f(c) for c in d["compartiments"]} for d in test]
        garde = [i for i, v in enumerate(vrais_tous) if v & connus]
        vrais = [vrais_tous[i] for i in garde]
        r: dict = {"test_dans_critere": len(garde), "test_a_fiche_nouvelle": len(test) - len(garde)}
        freq = [e for e, _ in Counter(e for es in et_app for e in es).most_common(3)]
        r["repere_simple"] = mesures([freq] * len(vrais), vrais)
        for nom, (va, vt) in vecteurs.items():
            sim = vt[coupe:][garde] @ va[:coupe].T
            props = top3_knn(sim, et_app)
            r[nom] = mesures(props, vrais)
            par_langue = defaultdict(list)
            for j, i in enumerate(garde):
                par_langue[test[i]["langue"]].append((props[j], vrais[j]))
            r[nom]["par_langue"] = {lg: mesures([p for p, _ in v], [t for _, t in v]) for lg, v in par_langue.items()}
        res[niveau] = r
    return res


def avec_sans_titre(donnees: list[dict], vecteurs: dict, titres: dict) -> dict:
    """Top-3 au niveau fiche, séparé selon que le terme de test a au moins un titre ou non."""
    plus = [d for d in donnees if d["decision"] == "+" and d["compartiments"]]
    coupe = int(len(plus) * 0.8)
    app, test = plus[:coupe], plus[coupe:]
    et_app = [sorted({fiche(c) for c in d["compartiments"]}) for d in app]
    connus = {e for es in et_app for e in es}
    out = {}
    for nom, (va, vt) in vecteurs.items():
        props = top3_knn(vt[coupe:] @ va[:coupe].T, et_app)
        for cle, cond in (("avec_titre", True), ("sans_titre", False)):
            idx = [i for i, d in enumerate(test) if bool(titres.get(d["terme"])) == cond
                   and {fiche(c) for c in d["compartiments"]} & connus]
            out.setdefault(cle, {})[nom] = mesures([props[i] for i in idx],
                                                   [{fiche(c) for c in test[i]["compartiments"]} for i in idx])
    return out


def refus(donnees: list[dict], matrices: dict) -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold
    y = np.array([d["decision"] == "-" for d in donnees], dtype=int)
    res = {"n": len(y), "refuses": int(y.sum())}
    for nom, X in matrices.items():
        pred = np.zeros_like(y)
        for app, test in StratifiedKFold(5, shuffle=True, random_state=GRAINE).split(np.zeros(len(y)), y):
            if isinstance(X, list):          # repère lexical : TF-IDF appris sur le pli d'apprentissage seulement
                from sklearn.feature_extraction.text import TfidfVectorizer
                tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
                xa = tf.fit_transform([X[i] for i in app])
                xt = tf.transform([X[i] for i in test])
            else:
                xa, xt = X[app], X[test]
            m = LogisticRegression(class_weight="balanced", max_iter=2000).fit(xa, y[app])
            pred[test] = (m.predict_proba(xt)[:, 1] >= 0.5).astype(int)
        vp = int(((pred == 1) & (y == 1)).sum())
        res[nom] = {"rappel": round(vp / max(y.sum(), 1), 4), "precision": round(vp / max(pred.sum(), 1), 4),
                    "predits_refus": int(pred.sum())}
    return res


def principal() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--sans-encodeur", action="store_true")
    p.add_argument("--contexte", metavar="DOSSIER_PUITS", help="essai 2 : entrée enrichie (dossier registre/puits)")
    a = p.parse_args()
    t0 = time.time()
    donnees = lire()
    titres = contexte(a.contexte) if a.contexte else {}

    def entree(d: dict) -> str:
        if not a.contexte:
            return d["terme"]
        morceaux = [d["terme"], d["wikidata"], d["emetteurs"], " ; ".join(titres.get(d["terme"], []))]
        return " | ".join(m for m in morceaux if m)
    termes = [entree(d) for d in donnees]
    plus = [d for d in donnees if d["decision"] == "+" and d["compartiments"]]
    termes_plus = [entree(d) for d in plus]

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize
    # TF-IDF appris sur la part d'apprentissage seulement (aucune statistique tirée du test)
    coupe = int(len(plus) * 0.8)
    tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True).fit(termes_plus[:coupe])
    tf_plus = normalize(tf.transform(termes_plus)).toarray()
    vecteurs = {"repere_lexical": (tf_plus, tf_plus)}
    matrices = {"repere_lexical": termes}          # TF-IDF réappris dans chaque pli (voir refus)

    if not a.sans_encodeur:
        from sentence_transformers import SentenceTransformer
        enc = SentenceTransformer("intfloat/multilingual-e5-small", device="cpu")
        e_tous = enc.encode([f"query: {t}" for t in termes], normalize_embeddings=True, batch_size=64)
        index = {id(d): i for i, d in enumerate(donnees)}
        e_plus = np.array([e_tous[index[id(d)]] for d in plus])
        vecteurs["encodeur"] = (e_plus, e_plus)
        matrices["encodeur"] = e_tous

    res = {"preenregistrement": "preenregistrements/petit-modele-tri-termes.md", "graine": GRAINE, "k": K,
           "rattachement": rattachement(donnees, vecteurs), "refus": refus(donnees, matrices)}
    if "encodeur" in vecteurs:
        f = res["rattachement"]["fiche"]
        r = res["refus"]["encodeur"]
        res["critere"] = {
            "top3_fiche_encodeur": f["encodeur"]["top3"], "top3_fiche_lexical": f["repere_lexical"]["top3"],
            "rattachement_atteint": bool(f["encodeur"]["top3"] >= 0.70
                                         and f["encodeur"]["top3"] - f["repere_lexical"]["top3"] >= 0.05),
            "refus_atteint": bool(r["rappel"] >= 0.80 and r["precision"] >= 0.50)}
    if a.contexte:
        res["essai"] = 2
        res["couverture"] = {"termes_avec_titre": sum(1 for d in donnees if titres.get(d["terme"])),
                             "termes_avec_wikidata": sum(1 for d in donnees if d["wikidata"]),
                             "termes_avec_emetteurs": sum(1 for d in donnees if d["emetteurs"])}
        res["rattachement"]["avec_sans_titre"] = avec_sans_titre(donnees, vecteurs, titres)
    res["duree_s"] = round(time.time() - t0, 1)
    sortie = SORTIE_CONTEXTE if a.contexte else SORTIE
    sortie.parent.mkdir(exist_ok=True)
    sortie.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
