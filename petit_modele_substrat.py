"""Petit modèle de tri, essai 4 : substrat élargi (preenregistrements/petit-modele-tri-termes.md, 2026-12-01, 13 h 45).

Entrée : le terme seul. Substrats : S1 décisions de l'auteur (apprentissage) ; S2 = S1 + inventaire des fiches ;
S3 = S2 + données simulées par Claude ; S4 = données simulées seules. Test : les 20 % les plus récents des décisions
de l'auteur (niveau fiche, top-3), comme aux essais 1 à 3. Un seul passage.

    python petit_modele_substrat.py [--modele intfloat/multilingual-e5-small]
Sortie : resultats/petit-modele-tri-termes-substrat.json
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np

import petit_modele_tri as pm

SORTIE = Path("resultats/petit-modele-tri-termes-substrat.json")
INVENTAIRE = Path("listes/inventaire-fiches.csv")
SIMULES = Path("listes/simules-claude.jsonl")


def logistique_top3(ea: np.ndarray, et_app: list[list[str]], et: np.ndarray) -> tuple[list[list[str]], list[str]]:
    from sklearn.linear_model import LogisticRegression
    fiches = sorted({e for es in et_app for e in es})
    probas = np.zeros((len(et), len(fiches)))
    for k, f in enumerate(fiches):
        yk = np.array([f in es for es in et_app], dtype=int)
        if 0 < yk.sum() < len(yk):
            m = LogisticRegression(max_iter=2000, class_weight="balanced").fit(ea, yk)
            probas[:, k] = m.predict_proba(et)[:, 1]
    return [[fiches[k] for k in np.argsort(-p)[:3]] for p in probas], fiches


def principal() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--modele", default="intfloat/multilingual-e5-small")
    a = p.parse_args()
    t0 = time.time()
    pm_aj = __import__("petit_modele_ajuste")
    pm_aj.graine(pm.GRAINE)

    donnees = pm.lire()
    plus = [d for d in donnees if d["decision"] == "+" and d["compartiments"]]
    coupe = int(len(plus) * 0.8)
    app, test = plus[:coupe], plus[coupe:]
    s1 = [(d["terme"], sorted({pm.fiche(c) for c in d["compartiments"]})) for d in app]
    inv = [((r["texte"] or "")[:200], [r["fiche"]]) for r in csv.DictReader(INVENTAIRE.open(encoding="utf-8"))
           if (r["texte"] or "").strip()]
    sim = [(o["terme"], [o["fiche"]]) for o in map(json.loads, SIMULES.open(encoding="utf-8"))]
    substrats = {"S1_decisions": s1, "S2_plus_inventaire": s1 + inv, "S3_plus_simules": s1 + inv + sim,
                 "S4_simules_seuls": sim}

    x_test = [d["terme"] for d in test]
    vrais_tous = [{pm.fiche(c) for c in d["compartiments"]} for d in test]
    # même population de test qu'aux essais 1 à 3 : fiches connues de S1
    connus = {e for _, es in s1 for e in es}
    garde = [i for i, v in enumerate(vrais_tous) if v & connus]
    vrais = [vrais_tous[i] for i in garde]
    res: dict = {"essai": 4, "modele": a.modele, "n_test_dans_critere": len(garde),
                 "tailles": {k: len(v) for k, v in substrats.items()}}

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize
    tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True).fit([t for t, _ in s1])
    ta = normalize(tf.transform([t for t, _ in s1])).toarray()
    tt = normalize(tf.transform(x_test)).toarray()
    res["repere_lexical_S1"] = pm.mesures(pm.top3_knn((tt @ ta.T)[garde], [es for _, es in s1]), vrais)

    base = pm_aj.Modele(a.modele, 1)
    e_test = base.plonger([x_test[i] for i in garde])
    for nom, sub in substrats.items():
        ea = base.plonger([t for t, _ in sub])
        props, _ = logistique_top3(ea, [es for _, es in sub], e_test)
        res[f"non_ajuste_logistique_{nom}"] = pm.mesures(props, vrais)
        print(nom, res[f"non_ajuste_logistique_{nom}"], round(time.time() - t0), flush=True)

    # Encodeur ajusté sur S3, avec diagnostics (précision sur l'apprentissage, probabilités du test gardées)
    pm_aj.graine(pm.GRAINE)
    s3 = substrats["S3_plus_simules"]
    fiches = sorted({e for _, es in s3 for e in es})
    Y = np.array([[f in es for f in fiches] for _, es in s3], dtype=np.float32)
    mod = pm_aj.Modele(a.modele, len(fiches))
    mod.entrainer([t for t, _ in s3], Y, epoques=4)
    pr = mod.predire([x_test[i] for i in garde])
    res["ajuste_S3"] = pm.mesures([[fiches[k] for k in np.argsort(-q)[:3]] for q in pr], vrais)
    echant = list(range(0, len(s3), max(1, len(s3) // 500)))
    pa = mod.predire([s3[i][0] for i in echant])
    res["ajuste_S3"]["top3_sur_apprentissage"] = round(float(np.mean(
        [bool({fiches[k] for k in np.argsort(-q)[:3]} & set(s3[i][1])) for q, i in zip(pa, echant)])), 4)
    res["ajuste_S3"]["ecart_type_moyen_des_probas_test"] = round(float(pr.std(axis=0).mean()), 5)
    Path("resultats").mkdir(exist_ok=True)
    np.save("resultats/petit-modele-tri-termes-substrat-probas.npy", pr.astype(np.float16))

    bras = {k: v["top3"] for k, v in res.items() if isinstance(v, dict) and "top3" in v and k != "repere_lexical_S1"}
    meilleur = max(bras, key=bras.get)
    res["critere"] = {"meilleur_bras": meilleur, "top3_meilleur": bras[meilleur],
                      "top3_lexical_S1": res["repere_lexical_S1"]["top3"],
                      "gain_S2_moins_S1": round(bras["non_ajuste_logistique_S2_plus_inventaire"]
                                                - bras["non_ajuste_logistique_S1_decisions"], 4),
                      "gain_S3_moins_S2": round(bras["non_ajuste_logistique_S3_plus_simules"]
                                                - bras["non_ajuste_logistique_S2_plus_inventaire"], 4),
                      "atteint": bool(bras[meilleur] >= 0.70
                                      and bras[meilleur] - res["repere_lexical_S1"]["top3"] >= 0.05)}
    res["duree_s"] = round(time.time() - t0, 1)
    SORTIE.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["critere"], ensure_ascii=False, indent=1), res["duree_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
