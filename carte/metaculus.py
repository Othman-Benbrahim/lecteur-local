"""Tableau Metaculus (décision de l'auteur du 2026-11-24, 18 h 43) : questions traitées par le bot, prévisions publiées,
issues à échéance, taux de réussite. Lu dans le registre du bot (lecture seule) ; écrit docs/metaculus.json.

Sources (registre du bot) :
- journal-bot.jsonl (questions binaires) et journal-autres.jsonl (autres types) : prévisions publiées, scellées ;
  lignes d'essai exclues (mode « test_questions » ou publie = false), comme score_registre.py ;
- issues.jsonl (binaires, 0/1) et issues-autres.jsonl (texte de résolution de Metaculus), relevées chaque lundi par le
  workflow « Score du bot alphabet » ;
- journal-<brique>.jsonl : brique mesurée appliquée à la question (dernière application).
Scores des binaires : réussite (prévision du bon côté de 50 %), Brier, score de référence de Metaculus
100 × (log2 p + 1) (0 = pile ou face, 100 = certitude juste).

    python carte/metaculus.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent
SORTIE = ICI / "docs" / "metaculus.json"
BRIQUES = {"journal-seuils.jsonl": "seuils de prix", "journal-evenements.jsonl": "événements comptés",
           "journal-maintien.jsonl": "maintien au pouvoir", "journal-escalade.jsonl": "escalade",
           "journal-competitions.jsonl": "compétitions", "journal-banque-centrale.jsonl": "banque centrale",
           "journal-accords.jsonl": "accords (guerres, rencontres, justice…)"}
TYPES = {"binaire": "binaire", "numerique": "numérique", "choix_multiple": "choix multiple", "date": "date",
         "conditionnelle": "conditionnelle", "discrete": "discrète"}


def _jsonl(f: Path) -> list[dict]:
    if not f.is_file():
        return []
    out = []
    for l in f.read_text(encoding="utf-8").splitlines():
        if l.strip():
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    return out


def _essai(x: dict) -> bool:
    return x.get("publie") is False or x.get("mode") == "test_questions"


def _borne(p: float) -> float:
    return min(max(float(p), 0.001), 0.999)


def _resume_autre(x: dict) -> str:
    p = x.get("prediction") or {}
    if isinstance(p, dict) and p.get("predicted_options"):
        o = max(p["predicted_options"], key=lambda z: z.get("probability", 0))
        return f"{o.get('option_name')} ({o.get('probability', 0):.0%})"
    if isinstance(p, dict) and p.get("declared_percentiles"):
        med = [d for d in p["declared_percentiles"] if abs(d.get("percentile", 0) - 0.5) < 0.11]
        d = (med or p["declared_percentiles"])[len(med or p["declared_percentiles"]) // 2]
        v = d.get("value")
        if isinstance(v, (int, float)):
            t = f"{v:,.0f}".replace(",", " ") if abs(v) >= 1000 else f"{v:.3g}"
            return f"médiane ≈ {t}"
        return f"médiane ≈ {v}"
    return "—"


def _vp(bot: Path):
    """valeur_postee.py du dépôt du bot (None si absent : on retombe sur p_poste de journal-bot)."""
    import importlib.util
    f = bot / "valeur_postee.py"
    if not f.is_file():
        return None
    spec = importlib.util.spec_from_file_location("valeur_postee", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _finales(bot: Path) -> dict:
    """Table des valeurs réellement postées ; en cas d'absence ou d'erreur du module, repli sur journal-bot, SIGNALÉ
    dans stats.source_prevision (relecture indépendante du 2026-12-17)."""
    try:
        m = _vp(bot)
        if m is None:
            return {"_m": None, "t": {}, "cles": set(), "source": "journal-bot (valeur_postee.py absent)"}
        cles = (m.cles_registre(bot / "registre") if hasattr(m, "cles_registre")
                else m.cles_journal(_jsonl(bot / "registre" / "journal-bot.jsonl")))
        return {"_m": m, "t": m.finales(bot / "registre"), "cles": cles,
                "source": "valeur réellement postée (valeur_postee.py)"}
    except Exception as e:                      # le tableau se construit quand même
        return {"_m": None, "t": {}, "cles": set(), "source": f"journal-bot (erreur de valeur_postee : {type(e).__name__})"}


def _p_finale(bot: Path, x: dict, finales: dict) -> float:
    m = finales["_m"]
    return float(m.p_finale(x, finales["t"], finales["cles"])) if m else float(x["p_poste"])


def construire(bot: Path) -> dict:
    reg = bot / "registre"
    auj = date.today().isoformat()
    issues = {x["question_id"]: int(x["issue"]) for x in _jsonl(reg / "issues.jsonl") if "issue" in x}
    issues_autres = {x["question_id"]: x.get("issue") for x in _jsonl(reg / "issues-autres.jsonl")}
    briques = {}
    for f, nom in BRIQUES.items():
        for x in _jsonl(reg / f):
            q = str(x.get("question_id"))
            briques[q] = {"brique": nom, "p_bot": x.get("p_pipeline"), "p_poste": x.get("p_poste"),
                          "le": x.get("date_information")}
    Q: dict[str, dict] = {}
    autopsies = {str(x["question_id"]): {k: x.get(k) for k in ("cause", "explication", "fait_decisif",
                                                                 "fait_dans_la_justification", "qualite_raisonnement",
                                                                 "pistes", "reference", "reference_origine",
                                                                 "gain_sur_reference", "autopsie_le")}
                 for x in _jsonl(reg / "autopsies.jsonl")}
    finales = _finales(bot)
    for x in _jsonl(reg / "journal-bot.jsonl"):
        if _essai(x):
            continue
        q = str(x["question_id"])
        # 2026-12-17 (bot : corrections-score-2026-12-17.md, A2) : probabilité RÉELLEMENT postée (après juge et briques),
        # pas celle de journal-bot, écrite avant ; valeur_postee.py du bot fait foi.
        p = _p_finale(bot, x, finales)
        e = Q.setdefault(q, {"id": q, "type": "binaire", "mises_a_jour": 0, "historique": []})
        e["mises_a_jour"] += 1
        e["historique"].append([x.get("date_information"), round(p, 4)])
        e.update({"titre": x.get("titre"), "url": x.get("url"), "echeance": x.get("resolution_prevue"),
                  "prevision": round(p, 4), "date_prevision": x.get("date_information")})
    for x in _jsonl(reg / "journal-autres.jsonl"):
        if _essai(x):
            continue
        q = str(x["question_id"])
        e = Q.setdefault(q, {"id": q, "type": TYPES.get(x.get("type"), x.get("type") or "?"), "mises_a_jour": 0,
                             "historique": []})
        e["mises_a_jour"] += 1
        e.update({"titre": x.get("titre"), "url": x.get("url"), "echeance": x.get("resolution_prevue"),
                  "prevision_texte": _resume_autre(x), "date_prevision": x.get("date_information")})
    for q, e in Q.items():
        if e["type"] == "binaire" and q in issues:
            y, p = issues[q], _borne(e["prevision"])
            e.update({"statut": "résolue", "issue": "oui" if y else "non", "reussite": (p >= .5) == bool(y),
                      "brier": round((p - y) ** 2, 4),
                      "score_reference": round(100 * (math.log2(p if y else 1 - p) + 1), 1)})
        elif q in issues_autres:
            e.update({"statut": "résolue", "issue": str(issues_autres[q])})
        elif e.get("echeance") and e["echeance"] < auj:
            e["statut"] = "échéance passée, issue à relever"
        else:
            e["statut"] = "ouverte"
        if q in briques:
            e["brique"] = briques[q]
        if q in autopsies:                            # 2026-12-06 : autopsie de la prévision résolue (registre du bot)
            e["autopsie"] = autopsies[q]
    L = sorted(Q.values(), key=lambda z: (z.get("echeance") or "9999", z["id"]))
    R = [e for e in L if e["type"] == "binaire" and e.get("statut") == "résolue"]
    moy = lambda v: round(sum(v) / len(v), 3) if v else None
    stats = {"questions": len(L), "binaires": sum(e["type"] == "binaire" for e in L),
             "ouvertes": sum(e["statut"] == "ouverte" for e in L),
             "a_relever": sum(e["statut"].startswith("échéance") for e in L),
             "resolues": sum(e["statut"] == "résolue" for e in L), "resolues_binaires": len(R),
             "taux_reussite": moy([1.0 if e["reussite"] else 0.0 for e in R]),
             "brier_moyen": moy([e["brier"] for e in R]),
             "score_reference_moyen": moy([e["score_reference"] for e in R]),
             "avec_brique": sum("brique" in e for e in L), "source_prevision": finales["source"],
             "prochaine_echeance": next((e["echeance"] for e in L if e["statut"] == "ouverte" and e.get("echeance")), None)}
    cal = []                                          # calibration des binaires résolues, par tranche de 20 points
    for lo in range(0, 100, 20):
        T = [e for e in R if lo / 100 <= e["prevision"] < (lo + 20) / 100 or (lo == 80 and e["prevision"] == 1)]
        if T:
            cal.append({"tranche": f"{lo}-{lo + 20} %", "n": len(T), "prevision_moyenne": moy([e["prevision"] for e in T]),
                        "part_oui": moy([1.0 if e["issue"] == "oui" else 0.0 for e in T])})
    stats["calibration"] = cal
    try:                                              # 2026-12-06 : ce qui revient dans les autopsies (descriptif)
        stats["autopsies"] = json.loads((reg / "autopsies-bilan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stats["autopsies"] = None
    par_brique = {}
    for e in R:
        b = (e.get("brique") or {}).get("brique", "sans brique (prévision du bot)")
        par_brique.setdefault(b, []).append(e)
    stats["par_brique"] = {b: {"n": len(T), "taux_reussite": moy([1.0 if e["reussite"] else 0.0 for e in T]),
                               "score_reference_moyen": moy([e["score_reference"] for e in T])}
                           for b, T in par_brique.items()}
    # 2026-11-25 (décision de l'auteur, 13 h 01) : questions ouvertes touchées par un brief récent (signal, sans effet
    # sur les prévisions ; registre/briefs-questions.json, écrit par briefs_questions.py dans le bot)
    try:
        bq = {str(x["question_id"]): x for x in json.loads((bot / "registre" / "briefs-questions.json").read_text(encoding="utf-8"))["questions"]}
    except (OSError, ValueError, KeyError):
        bq = {}
    for q in L:
        x = bq.get(str(q.get("question_id") or q.get("id") or ""))
        if x and q.get("statut") == "ouverte":
            q["briefs"] = [{"jour": b.get("jour"), "titre": b.get("titre"), "url": b.get("url")} for b in x.get("briefs", [])]
            q["briefs_compartiments"] = x.get("compartiments", [])
    return {"genere_le": datetime.now(timezone.utc).isoformat(timespec="minutes"), "stats": stats, "questions": L,
            "cheminement": cheminement(reg), "sante_collectes": sante(reg), "suivi": suivi(reg), "bancs": bancs(reg)}


def _lire_json(f: Path):
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except ValueError:
        return None


def bancs(reg: Path) -> dict:
    """2026-12-19 (accord de l'auteur, 11 h 03) : angles morts des briques sur les questions ouvertes et état des bancs
    préenregistrés (scellées, résolues, paliers). Titres des questions Metaculus et nos chiffres seulement."""
    out = {}
    a = _lire_json(reg / "angles-morts-briques.json")
    if a:
        out["angles_morts"] = {
            "genere_le": a.get("genere_le"), "questions_ouvertes": a.get("questions_ouvertes"), "etats": a.get("etats"),
            "pannes": [{"titre": p.get("titre"), "url": p.get("url"), "briques": p.get("briques")}
                       for p in a.get("reconnues_sans_servir") or []],
            "depuis_la_prevision": [{"titre": p.get("titre"), "url": p.get("url"), "briques": p.get("briques"),
                                     "prevue_le": p.get("prevue_le")} for p in a.get("reconnues_depuis_la_prevision") or []],
            "non_couvertes": [{k: c.get(k) for k in ("type", "forme", "questions", "exemples")}
                              for c in (a.get("non_couvertes") or [])[:10]]}
    e = _lire_json(reg / "banc-erreurs-briques" / "lectures.json")
    if e:
        out["erreurs_briques"] = {k: e.get(k) for k in ("mis_a_jour", "questions_vues", "questions_declenchees",
                                                        "issues_non_admissibles", "etat", "echecs")}
        out["erreurs_briques"]["lectures"] = [{k: l.get(k) for k in ("famille", "palier", "n", "alarmes", "couverture_80",
                                                                     "couverture_60", "brier", "domaine_wilson")}
                                              for l in e.get("lectures") or []]
    f = reg / "banc-fait-accompli"
    if f.is_dir():
        m = _lire_json(f / "mesure.json") or {}
        out["fait_accompli"] = {"previsions": len(_jsonl(f / "previsions.jsonl")),
                                "resolutions": len(_jsonl(f / "resolutions.jsonl")),
                                "declenchements_resolus": m.get("declenchements_resolus"), "pret": m.get("pret"),
                                "palier": 30, "lecture_au_plus_tard": "2027-06-30"}
    d = reg / "banc-dossiers"
    if d.is_dir():
        out["dossiers"] = {"previsions": len(_jsonl(d / "previsions.jsonl")),
                           "resolutions": len(_jsonl(d / "resolutions.jsonl")), "palier": "100 à 250 résolutions"}
    return out


def suivi(reg: Path) -> dict | None:
    """2026-12-05 : suivi valide à tout moment des prévisions publiées (registre/suivi-sequentiel.json, écrit par
    suivi_sequentiel.py sur le serveur avec le contrôle de santé) ; recopié tel quel."""
    f = reg / "suivi-sequentiel.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def sante(reg: Path) -> dict | None:
    """2026-12-04 : contrôle de santé des collectes (registre/sante-collectes.json, écrit par sante_collectes.py sur le
    serveur Oracle deux fois par jour) ; recopié tel quel, sans les collectes en bon état détaillées."""
    f = reg / "sante-collectes.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    return {"date": d.get("date"), "compte": d.get("compte", {}), "alertes_bot": d.get("alertes_bot", []),
            "serveur": d.get("serveur"),   # 2026-12-04 : place disque et dernière sauvegarde Hugging Face
            "total": len(d.get("collectes", [])),
            "bot": [{"nom": c["nom"], "etat": c["etat"], "alimente": c["alimente_le_bot"]} for c in d.get("collectes", [])
                    if c.get("alimente_le_bot")],
            "problemes": [{"nom": c["nom"], "lieu": c["lieu"], "etat": c["etat"], "rythme_jours": c["rythme_jours"],
                           "bot": bool(c.get("alimente_le_bot")),
                           "fichiers": [x for x in c["fichiers"] if x["etat"] != "ok"]}
                          for c in d.get("collectes", []) if c["etat"] not in ("ok", "attente")],
            # 2026-12-04 : nouvelles collectes (ou fichiers) dont le premier passage n'a pas encore eu lieu : pas des pannes
            "attente": [{"nom": c["nom"], "lieu": c["lieu"],
                         "fichiers": [x["fichier"] for x in c["fichiers"] if x["etat"] == "attente"]}
                        for c in d.get("collectes", []) if any(x["etat"] == "attente" for x in c["fichiers"])]}


# 2026-12-02 (décision de l'auteur, 15 h 07) : cheminement d'une question dans le bot — coût de chaque étape, part des
# briques et du raisonnement du modèle, moteurs de recherche et puits de données. Lu dans le registre du bot.
ETAPES = [  # (fonction relevée par le traceur du bot, libellé, phase, nature)
    ("alphabet_bot.<module>", "Recherche générale : synthèse du chercheur", "1. Recherche", "modèle"),
    ("alphabet_pipeline._alphabet", "Plan : lecture de la question, strates et cartes", "2. Lecture", "modèle"),
    ("alphabet_pipeline.json_avec_reprise", "Lectures structurées (plan, fidélité, dossier)", "2. Lecture", "modèle"),
    ("alphabet_pipeline.puits", "Choix des séries dans le puits de données", "3. Données", "modèle"),
    ("alphabet_pipeline.definir_classe", "Classe de référence", "4. Taux de base", "modèle"),
    ("alphabet_pipeline.vues_exterieures", "Vues extérieures (taux de base estimés)", "4. Taux de base", "modèle"),
    ("main._binary_prompt_to_forecast", "Bras A : raisonnement et prévision", "5. Prévision", "modèle"),
    ("alphabet_bot._run_forecast_on_binary", "Bras A : essais et négation (ombres)", "5. Prévision", "modèle"),
    ("bras_m._prevoir_m", "Bras M : situations emboîtées (matriochka)", "5. Prévision", "modèle"),
    ("alphabet_bot._critique", "Contradicteur", "6. Contrôle", "modèle"),
    ("alphabet_bot._juge", "Juge de la brique", "6. Contrôle", "modèle"),
]
BRAS = {"A": "modèle seul (bras A)", "M": "modèle guidé par l'alphabet (bras M)", "B": "classe de référence (calcul)",
        "C": "cartes de l'alphabet (bras C)"}


def cheminement(reg: Path) -> dict:
    """Agrégats du traitement des questions : coût par étape (registre/couts-etapes.jsonl, depuis le 1er déc.), coût
    par question (couts.jsonl), bras posté et briques (journal-bot, journal-juge), recherches et puits (journal-bot,
    capture-tournoi)."""
    tous = _jsonl(reg / "couts-etapes.jsonl")
    # seuls les relevés d'après la correction du traceur (2 déc.) attribuent chaque appel à une étape
    relev = [x for x in tous if not any(e.get("etape") == "alphabet_bot.invoke" for e in x.get("etapes") or [])]
    nq = sum(int(x.get("questions") or 0) for x in relev) or 0
    tot: dict[str, dict] = {}
    for x in relev:
        for e in x.get("etapes") or []:
            if str(e.get("etape", "")).startswith("coût direct hors traceur : general_llm"):
                continue                          # 3 déc. : double comptage de forecasting_tools (même appel deux fois)
            t = tot.setdefault(e["etape"], {"cout": 0.0, "appels": 0, "modeles": set()})
            t["cout"] += float(e.get("cout_usd") or 0)
            t["appels"] += int(e.get("appels") or 0)
            t["modeles"].add(str(e.get("modele") or "?").split("/")[-1])
    connus = {k for k, *_ in ETAPES}

    def _classer(k: str):                       # étapes relevées depuis le 2 déc. (origine ← fonction appelante)
        if k.startswith("recherche Exa"):
            return (k, "Recherche Exa (prix catalogue ; offre gratuite tant que le crédit dure) — " + k.split("← ")[-1],
                    "1. Recherche", "moteur")
        if k.startswith("coût direct"):
            return (k, k, "autre", "modèle")
        return (k, k, "autre", "modèle")
    lignes = []
    for k, lib, phase, nature in ETAPES + [_classer(k) for k in tot if k not in connus]:
        if k not in tot:
            continue
        t = tot[k]
        lignes.append({"cle": k, "etape": lib, "phase": phase, "nature": nature, "modeles": sorted(t["modeles"]),
                       "cout_par_question": round(t["cout"] / nq, 5) if nq else None,
                       "appels_par_question": round(t["appels"] / nq, 1) if nq else None,
                       "prix_inconnu": t["cout"] == 0 and t["appels"] > 0})
    somme = sum(l["cout_par_question"] or 0 for l in lignes)
    for l in lignes:
        l["part"] = round((l["cout_par_question"] or 0) / somme, 4) if somme else None
    couts = [x for x in _jsonl(reg / "couts.jsonl") if x.get("cout_usd") is not None]

    def _v(x):
        try:
            return tuple(int(p) for p in str(x.get("version_bot") or "0").split("."))
        except ValueError:
            return (0,)
    # 3 déc. : avant le bot 0.10.411, le compteur de forecasting_tools comptait chaque appel de modèle deux fois
    # (rapport mesuré 2,00) ; ces lignes sont divisées par deux (estimation : la part Exa éventuelle, comptée une fois,
    # est alors sous-estimée).
    corr = [x["cout_usd"] / 2 if _v(x) < (0, 10, 411) else x["cout_usd"] for x in couts]
    J = [x for x in _jsonl(reg / "journal-bot.jsonl") if not _essai(x)]
    bras: dict[str, int] = {}
    for x in J:
        b = BRAS.get(x.get("bras_poste"), x.get("bras_poste") or "?")
        bras[b] = bras.get(b, 0) + 1
    juges = {str(x.get("question_id")) for x in _jsonl(reg / "journal-juge.jsonl")}
    avec_brique = sum(1 for x in J if str(x.get("question_id")) in juges)
    moteurs: dict[str, int] = {}
    for x in _jsonl(reg / "capture-tournoi.jsonl"):
        m = (x.get("trace") or {}).get("moteur") or "?"
        moteurs[m] = moteurs.get(m, 0) + 1
    ref: dict[str, int] = {}
    puits: dict[str, int] = {}
    q_puits = 0
    for x in J:
        B = ((x.get("bras") or {}).get("B") or {})
        for r in B.get("recherches") or []:
            m = r.get("moteur") or "non précisé"
            ref[m] = ref.get(m, 0) + 1
        appels = ((B.get("puits") or {}).get("appels") or [])
        q_puits += bool(appels)
        for a in appels:
            s_ = a.get("source") or "?"
            puits[s_] = puits.get(s_, 0) + 1
    return {"releves": len(relev), "releves_ecartes": len(tous) - len(relev), "questions_relevees": nq,
            "depuis": relev[0]["horodatage"][:16].replace("T", " ") if relev else None,
            "etapes": lignes, "cout_modele_par_question": round(somme, 4) if somme else None,
            "cout_par_question": {"moyenne": round(sum(corr) / len(corr), 4) if corr else None,
                                  "moyenne_comptee_avant_correction": round(sum(x["cout_usd"] for x in couts) / len(couts), 4) if couts else None,
                                  "n": len(couts),
                                  "lignes_corrigees": sum(1 for x in couts if _v(x) < (0, 10, 411))},
            "decision": {"questions": len(J), "bras_poste": bras, "avec_brique": avec_brique},
            "recherche": {"recherche_generale": moteurs, "recherches_classe_reference": ref,
                          "puits_sources": puits, "questions_avec_puits": q_puits}}


def principal() -> int:
    bot = Path(sys.argv[1] if len(sys.argv) > 1 else "../metac-bot-template").resolve()
    d = construire(bot)
    SORTIE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    s = d["stats"]
    print(f"metaculus : {s['questions']} questions, {s['resolues']} résolues, {s['ouvertes']} ouvertes → {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
