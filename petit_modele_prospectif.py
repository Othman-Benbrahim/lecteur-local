"""Petit modèle de tri, essai 5 : test prospectif (preenregistrements/petit-modele-tri-termes.md, 2026-12-01).

Modèle figé : encodeur multilingual-e5-small non ajusté + une régression logistique par fiche, appris sur les seules
données simulées par Claude (listes/simules-claude.jsonl et listes/simules-claude-v2.jsonl), entrée = le terme seul.

    python petit_modele_prospectif.py predire   # propose 3 fiches pour chaque terme candidat encore non décidé
    python petit_modele_prospectif.py evaluer   # compare aux décisions de l'auteur prises APRÈS la proposition
    python petit_modele_prospectif.py tirer     # amendements 1 et 3 : 20 termes au hasard par jour (docs/semaine.html)

Journal append-only : resultats/petit-modele-prospectif.jsonl (une ligne par terme, à sa première apparition).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

DONNEES = [Path("listes/simules-claude.jsonl"), Path("listes/simules-claude-v2.jsonl")]
JOURNAL = Path("resultats/petit-modele-prospectif.jsonl")
BILAN = Path("resultats/petit-modele-prospectif-bilan.json")
PAGE = Path("docs/petit-modele.json")   # page publique : seulement les termes déjà décidés (pas d'influence)
VALIDES = Path("listes/valides.txt")
MODELE = "intfloat/multilingual-e5-small"
# 2026-12-01, avant toute prédiction : seulement les fichiers de TERMES candidats (fondements-proposes.txt contient
# des relations, pas des termes)
FICHIERS_CANDIDATS = ("candidats.txt", "termes-proposes.txt", "tri-propose.txt")
LIGNE_CANDIDAT = re.compile(r"^\?\s*\|\s*([^|]+?)\s*\|")
ECHANTILLON = Path("listes/echantillon.json")
MARQUE_HASARD = "au hasard"   # « échantillon quotidien au hasard » (amendement 3)
DECHET = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-|^/|\s>\s|^[a-z-]+\.[A-Z]{2,3}$|^[\w-]+/[\w-]+$")


def empreinte() -> str:
    h = hashlib.sha256()
    for p in DONNEES:
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def decisions() -> dict[str, dict]:
    """terme (minuscules) → {decision, fiches} pour toutes les lignes décidées de valides.txt."""
    out = {}
    for rang, l in enumerate(VALIDES.open(encoding="utf-8")):
        if l[:2] not in ("+ ", "- "):
            continue
        c = [x.strip() for x in l.rstrip("\n").split(" | ")]
        ratt = c[3] if len(c) > 3 else ""
        fiches = sorted({r.strip().split(":", 1)[0] for r in ratt.split(";")
                         if r.strip() and not r.strip().startswith("espace:")})
        # 2026-12-01 : les décisions prises par Claude (tri délégué) ne comptent pas pour le test
        # amendement 2 : une décision prise en voyant la proposition du modèle ne le mesure plus (exclue comme Claude)
        if "décision de Claude" in (c[4] if len(c) > 4 else "") or "proposition du petit modèle visible" in (c[4] if len(c) > 4 else ""):
            out[c[1].lower()] = {"decision": c[0], "fiches": fiches, "claude": True}
            continue
        note = c[4] if len(c) > 4 else ""
        m = re.search(r"fiche de l'auteur : ([\w-]+)", note)
        if m and not fiches:
            fiches = [m.group(1)]
        out[c[1].lower()] = {"decision": c[0], "fiches": fiches, "hasard": "échantillon" in note and MARQUE_HASARD in note,
                             "rang": rang}
    return out


def candidats() -> list[str]:
    vus, out = set(), []
    for p in [Path("listes") / n for n in FICHIERS_CANDIDATS if (Path("listes") / n).exists()]:
        for l in p.open(encoding="utf-8"):
            m = LIGNE_CANDIDAT.match(l)
            if m and m.group(1).lower() not in vus:
                vus.add(m.group(1).lower())
                out.append(m.group(1))
    return out


def deja_predits() -> set[str]:
    if not JOURNAL.exists():
        return set()
    return {json.loads(l)["terme"].lower() for l in JOURNAL.open(encoding="utf-8") if l.strip()}


def predire() -> int:
    decides = decisions()
    nouveaux = [t for t in candidats() if t.lower() not in decides and t.lower() not in deja_predits()]
    print(f"{len(nouveaux)} termes candidats nouveaux, non encore décidés", flush=True)
    if not nouveaux:
        return 0
    import numpy as np
    from sentence_transformers import SentenceTransformer
    from sklearn.linear_model import LogisticRegression
    app = [json.loads(l) for p in DONNEES for l in p.open(encoding="utf-8") if l.strip()]
    enc = SentenceTransformer(MODELE, device="cpu")
    ea = enc.encode([f"query: {o['terme']}" for o in app], normalize_embeddings=True, batch_size=64)
    et = enc.encode([f"query: {t}" for t in nouveaux], normalize_embeddings=True, batch_size=64)
    fiches = sorted({o["fiche"] for o in app})
    probas = np.zeros((len(nouveaux), len(fiches)))
    for k, f in enumerate(fiches):
        y = np.array([o["fiche"] == f for o in app], dtype=int)
        probas[:, k] = LogisticRegression(max_iter=2000, class_weight="balanced").fit(ea, y).predict_proba(et)[:, 1]
    quand = datetime.now(timezone.utc).isoformat(timespec="seconds")
    emp = empreinte()
    JOURNAL.parent.mkdir(exist_ok=True)
    with JOURNAL.open("a", encoding="utf-8") as g:
        for t, p in zip(nouveaux, probas):
            top = [(fiches[k], round(float(p[k]), 3)) for k in np.argsort(-p)[:3]]
            g.write(json.dumps({"terme": t, "predit_le": quand, "donnees": emp, "top3": top}, ensure_ascii=False) + "\n")
    return 0


FRACTIONS = (0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9)


def suivi_continu(succes: list[bool], seuil: float = 0.70, alpha: float = 0.05) -> dict:
    """Amendement 4 (2026-12-02) : test « valide à tout moment » par paris (martingales de capital mélangées sur une
    grille de fractions, inégalité de Ville ; Waudby-Smith et Ramdas 2023 ; idée relevée dans BranchCert, arXiv
    2611.41181). On peut le regarder après chaque décision sans gonfler le risque d'erreur. Deux paris à α/2 chacun :
    « le taux dépasse le seuil » et « le taux est sous le seuil ». Verdict dès qu'un capital moyen atteint 2/α."""
    import math
    log_haut = [0.0] * len(FRACTIONS)
    log_bas = [0.0] * len(FRACTIONS)
    limite = 2 / alpha
    verdict, apres = None, None
    for n, x in enumerate(succes, 1):
        x = 1.0 if x else 0.0
        for k, f in enumerate(FRACTIONS):
            log_haut[k] += math.log1p((f / seuil) * (x - seuil))
            log_bas[k] += math.log1p((f / (1 - seuil)) * (seuil - x))
        haut = sum(math.exp(v) for v in log_haut) / len(FRACTIONS)
        bas = sum(math.exp(v) for v in log_bas) / len(FRACTIONS)
        if verdict is None and haut >= limite:
            verdict, apres = "au-dessus du seuil", n
        elif verdict is None and bas >= limite:
            verdict, apres = "sous le seuil", n
    return {"seuil": seuil, "alpha": alpha, "n": len(succes),
            "capital_haut": round(sum(math.exp(v) for v in log_haut) / len(FRACTIONS), 3),
            "capital_bas": round(sum(math.exp(v) for v in log_bas) / len(FRACTIONS), 3),
            "verdict": verdict, "apres_n_decisions": apres}


def evaluer() -> int:
    """Compare chaque proposition à la décision de l'auteur, quand elle existe (« + » avec rattachement hors espace)."""
    decides = decisions()
    lignes = [json.loads(l) for l in JOURNAL.open(encoding="utf-8")] if JOURNAL.exists() else []
    juges, affiches, en_attente = [], [], 0
    for l in lignes:
        d = decides.get(l["terme"].lower())
        if not d:
            en_attente += 1
            continue
        if d.get("claude"):
            continue
        top = [f for f, _ in l["top3"]]
        ligne = {"terme": l["terme"], "predit_le": l["predit_le"][:10], "decision": d["decision"],
                 "fiches_auteur": d["fiches"], "top3": l["top3"], "hasard": d.get("hasard", False),
                 "rang": d.get("rang", 0)}
        if d["decision"] == "+" and d["fiches"]:
            ligne["top3_ok"] = bool(set(top) & set(d["fiches"]))
            ligne["top1_ok"] = top[0] in d["fiches"]
            juges.append(ligne)
        affiches.append(ligne)
    n = len(juges)
    bilan = {"propositions": len(lignes), "jugees": n,
             "top3": round(sum(j["top3_ok"] for j in juges) / n, 4) if n else None,
             "top1": round(sum(j["top1_ok"] for j in juges) / n, 4) if n else None,
             "refuses_parmi_proposes": sum(1 for l in lignes if decides.get(l["terme"].lower(), {}).get("decision") == "-"
                                          and not decides.get(l["terme"].lower(), {}).get("claude")),
             "critere": "top-3 ≥ 0,70 sur les 100 premiers termes jugés",
             "atteint": (sum(j["top3_ok"] for j in juges[:100]) / 100 >= 0.70) if n >= 100 else None}
    h = sorted((j for j in juges if j["hasard"]), key=lambda j: j["rang"])   # ordre des décisions (amendement 4)
    bilan["hasard"] = {"jugees": len(h),
                       "top3": round(sum(j["top3_ok"] for j in h) / len(h), 4) if h else None,
                       "top1": round(sum(j["top1_ok"] for j in h) / len(h), 4) if h else None,
                       "atteint": (sum(j["top3_ok"] for j in h[:100]) / 100 >= 0.70) if len(h) >= 100 else None,
                       "suivi_continu": suivi_continu([j["top3_ok"] for j in h])}
    BILAN.write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(json.dumps({"mis_a_jour": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                                "bilan": bilan, "en_attente": en_attente, "termes": affiches[::-1]},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False, indent=1))
    return 0


def tirer(n: int = 20, plafond: int = 40) -> int:
    """Amendements 1 et 3 : 20 termes au hasard par jour (UTC), parmi les termes proposés et non décidés.
    Pas de nouveau tirage tant que `plafond` termes tirés ou plus attendent la décision de l'auteur."""
    import random
    jour = datetime.now(timezone.utc).date().isoformat()
    ech = json.loads(ECHANTILLON.read_text(encoding="utf-8")) if ECHANTILLON.exists() else {"lots": []}
    if any(l["jour"] == jour for l in ech["lots"]):
        print(f"échantillon du {jour} déjà tiré")
        return 0
    decides, predits = decisions(), deja_predits()
    tires_avant = {t["terme"].lower() for l in ech["lots"] for t in l["termes"]}
    en_attente = sum(1 for k in tires_avant if k not in decides)
    if en_attente >= plafond:
        print(f"{en_attente} termes tirés encore en attente (plafond {plafond}) : pas de tirage le {jour}")
        return 0
    lignes = {}
    for p in [Path("listes") / f for f in FICHIERS_CANDIDATS if (Path("listes") / f).exists()]:
        for l in p.open(encoding="utf-8"):
            m = LIGNE_CANDIDAT.match(l)
            if m and m.group(1).lower() not in lignes:
                lignes[m.group(1).lower()] = [x.strip() for x in l.rstrip("\n").split(" | ")]
    vivier = sorted(k for k in lignes if k in predits and k not in decides and k not in tires_avant
                    and not DECHET.search(lignes[k][1]))
    if len(vivier) < n:
        print(f"{jour} : vivier de {len(vivier)} termes, moins de {n} ; tirage remis au prochain passage")
        return 0
    tires = random.Random(jour).sample(vivier, n)
    c = lambda k, i: lignes[k][i] if len(lignes[k]) > i else ""
    ech["lots"].append({"jour": jour, "tire_le": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                        "vivier": len(vivier),
                        "termes": [{"terme": c(k, 1), "langue": c(k, 2), "source": c(k, 4), "emetteurs": c(k, 7)}
                                   for k in tires]})
    ECHANTILLON.write_text(json.dumps(ech, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{jour} : {len(tires)} termes tirés sur {len(vivier)}")
    return 0


if __name__ == "__main__":
    commande = sys.argv[1] if sys.argv[1:] else "evaluer"
    sys.exit({"predire": predire, "tirer": tirer}.get(commande, evaluer)())
