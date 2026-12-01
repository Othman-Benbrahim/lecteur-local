"""Petit modèle de tri, essai 3 : ajustement fin de l'encodeur (preenregistrements/petit-modele-tri-termes.md).

Entrée : terme | description Wikidata | jusqu'à 5 titres (sans la colonne « émetteurs », étiquette de lot).
Compare l'encodeur ajusté (couche de sortie par fiche) aux témoins non ajustés sur la même entrée. Un seul passage.

    python petit_modele_ajuste.py --puits bot/registre/puits [--modele intfloat/multilingual-e5-small]
Sortie : resultats/petit-modele-tri-termes-ajuste.json
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

import petit_modele_tri as pm

SORTIE = Path("resultats/petit-modele-tri-termes-ajuste.json")
MAX_JETONS = 128
LOT = 16


def graine(g: int) -> None:
    import torch
    random.seed(g)
    np.random.seed(g)
    torch.manual_seed(g)


class Modele:
    """Encodeur + moyenne des jetons + couche linéaire."""

    def __init__(self, nom: str, n_sorties: int):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.tok = AutoTokenizer.from_pretrained(nom)
        self.enc = AutoModel.from_pretrained(nom)
        self.tete = torch.nn.Linear(self.enc.config.hidden_size, n_sorties)

    def vecteurs(self, textes: list[str]):
        import torch
        b = self.tok([f"query: {t}" for t in textes], padding=True, truncation=True, max_length=MAX_JETONS,
                     return_tensors="pt")
        h = self.enc(**b).last_hidden_state
        m = b["attention_mask"].unsqueeze(-1).float()
        return (h * m).sum(1) / m.sum(1).clamp(min=1e-9)

    def sorties(self, textes: list[str]):
        return self.tete(self.vecteurs(textes))

    def entrainer(self, textes: list[str], y: np.ndarray, epoques: int, poids_pos: float | None = None) -> None:
        import torch
        opt = torch.optim.AdamW([{"params": self.enc.parameters(), "lr": 3e-5},
                                 {"params": self.tete.parameters(), "lr": 1e-3}])
        perte = torch.nn.BCEWithLogitsLoss(
            pos_weight=torch.tensor([poids_pos]) if poids_pos else None)
        Y = torch.tensor(y, dtype=torch.float32)
        self.enc.train()
        for _ in range(epoques):
            ordre = np.random.permutation(len(textes))
            for i in range(0, len(ordre), LOT):
                idx = ordre[i:i + LOT]
                opt.zero_grad()
                loss = perte(self.sorties([textes[j] for j in idx]), Y[idx])
                loss.backward()
                opt.step()
        self.enc.eval()

    def predire(self, textes: list[str]) -> np.ndarray:
        import torch
        out = []
        with torch.no_grad():
            for i in range(0, len(textes), 64):
                out.append(torch.sigmoid(self.sorties(textes[i:i + 64])).numpy())
        return np.concatenate(out)

    def plonger(self, textes: list[str]) -> np.ndarray:
        import torch
        out = []
        with torch.no_grad():
            for i in range(0, len(textes), 64):
                v = self.vecteurs(textes[i:i + 64])
                out.append(torch.nn.functional.normalize(v, dim=1).numpy())
        return np.concatenate(out)


def principal() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--puits", required=True)
    p.add_argument("--modele", default="intfloat/multilingual-e5-small")
    a = p.parse_args()
    t0 = time.time()
    graine(pm.GRAINE)
    donnees = pm.lire()
    titres = pm.contexte(a.puits)

    def entree(d: dict) -> str:
        return " | ".join(m for m in (d["terme"], d["wikidata"], " ; ".join(titres.get(d["terme"], []))) if m)

    plus = [d for d in donnees if d["decision"] == "+" and d["compartiments"]]
    coupe = int(len(plus) * 0.8)
    app, test = plus[:coupe], plus[coupe:]
    x_app, x_test = [entree(d) for d in app], [entree(d) for d in test]
    et_app = [sorted({pm.fiche(c) for c in d["compartiments"]}) for d in app]
    fiches = sorted({e for es in et_app for e in es})
    garde = [i for i, d in enumerate(test) if {pm.fiche(c) for c in d["compartiments"]} & set(fiches)]
    vrais = [{pm.fiche(c) for c in test[i]["compartiments"]} for i in garde]
    a_titre = [bool(titres.get(test[i]["terme"])) for i in garde]
    langues = [test[i]["langue"] for i in garde]

    def rapport(props: list[list[str]]) -> dict:
        r = pm.mesures(props, vrais)
        for cle, cond in (("avec_titre", True), ("sans_titre", False)):
            idx = [j for j, t in enumerate(a_titre) if t == cond]
            r[cle] = pm.mesures([props[j] for j in idx], [vrais[j] for j in idx])
        par = defaultdict(list)
        for j, lg in enumerate(langues):
            par[lg].append(j)
        r["par_langue"] = {lg: pm.mesures([props[j] for j in v], [vrais[j] for j in v]) for lg, v in par.items()}
        return r

    res: dict = {"essai": 3, "modele": a.modele, "n_apprentissage": len(app), "n_test_dans_critere": len(garde),
                 "n_fiches": len(fiches)}

    # Témoins non ajustés, même entrée
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import normalize
    tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True).fit(x_app)
    ta, tt = normalize(tf.transform(x_app)).toarray(), normalize(tf.transform(x_test)).toarray()
    res["repere_lexical"] = rapport(pm.top3_knn((tt @ ta.T)[garde], et_app))
    base = Modele(a.modele, 1)
    ea, et = base.plonger(x_app), base.plonger(x_test)
    res["non_ajuste_knn"] = rapport(pm.top3_knn((et @ ea.T)[garde], et_app))
    probas = np.zeros((len(garde), len(fiches)))
    for k, f in enumerate(fiches):
        yk = np.array([f in es for es in et_app], dtype=int)
        if yk.sum() == 0:
            continue
        m = LogisticRegression(max_iter=2000, class_weight="balanced").fit(ea, yk)
        probas[:, k] = m.predict_proba(et[garde])[:, 1]
    res["non_ajuste_logistique"] = rapport([[fiches[k] for k in np.argsort(-p)[:3]] for p in probas])

    # Encodeur ajusté
    graine(pm.GRAINE)
    Y = np.array([[f in es for f in fiches] for es in et_app], dtype=np.float32)
    mod = Modele(a.modele, len(fiches))
    mod.entrainer(x_app, Y, epoques=4)
    pr = mod.predire([x_test[i] for i in garde])
    res["ajuste"] = rapport([[fiches[k] for k in np.argsort(-p)[:3]] for p in pr])

    # Refus : 5 plis, mêmes plis que les essais 1 et 2
    from sklearn.model_selection import StratifiedKFold
    x_tous = [entree(d) for d in donnees]
    y = np.array([d["decision"] == "-" for d in donnees], dtype=int)
    pred = np.zeros_like(y)
    for ia, it in StratifiedKFold(5, shuffle=True, random_state=pm.GRAINE).split(np.zeros(len(y)), y):
        graine(pm.GRAINE)
        m = Modele(a.modele, 1)
        m.entrainer([x_tous[i] for i in ia], y[ia].reshape(-1, 1).astype(np.float32), epoques=2,
                    poids_pos=float((y[ia] == 0).sum() / max((y[ia] == 1).sum(), 1)))
        pred[it] = (m.predire([x_tous[i] for i in it])[:, 0] >= 0.5).astype(int)
    vp = int(((pred == 1) & (y == 1)).sum())
    res["refus_ajuste"] = {"rappel": round(vp / max(y.sum(), 1), 4), "precision": round(vp / max(pred.sum(), 1), 4),
                           "predits_refus": int(pred.sum()), "refuses": int(y.sum())}

    res["critere"] = {"top3_fiche_ajuste": res["ajuste"]["top3"], "top3_fiche_lexical": res["repere_lexical"]["top3"],
                      "apport_ajustement": round(res["ajuste"]["top3"] - res["non_ajuste_knn"]["top3"], 4),
                      "rattachement_atteint": bool(res["ajuste"]["top3"] >= 0.70
                                                   and res["ajuste"]["top3"] - res["repere_lexical"]["top3"] >= 0.05),
                      "refus_atteint": bool(res["refus_ajuste"]["rappel"] >= 0.80
                                            and res["refus_ajuste"]["precision"] >= 0.50)}
    res["duree_s"] = round(time.time() - t0, 1)
    SORTIE.parent.mkdir(exist_ok=True)
    SORTIE.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["critere"], ensure_ascii=False, indent=1), res["duree_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
