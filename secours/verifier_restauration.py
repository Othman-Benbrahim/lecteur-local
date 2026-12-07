"""Essai de restauration du serveur (2026-12-07, accord de l'auteur à 1 h 36 : dans lecteur-local, données effacées
juste après).

Sur une machine GitHub vierge, après l'installation du code du bot et le téléchargement de la sauvegarde Hugging Face
(voir .github/workflows/essai_restauration.yaml), vérifie en quatre niveaux :
  1. complète : fichiers téléchargés = fichiers du dépôt de sauvegarde ;
  2. récente  : dernière sauvegarde < 36 h ; copie de l'index < 8 jours ;
  3. lisible  : fichiers privés ouverts sans erreur ; index décompressé, intégrité SQLite, au moins 95 % des
                articles du vrai serveur ;
  4. utilisable : moteur de recherche démarré sur les données restaurées ; une recherche répond ; apports, moments,
                questions probables servis.
DÉPÔT PUBLIC : n'écrit que des COMPTES et des statuts (journal, bilan, docs/restauration.json), jamais un contenu.
    python secours/verifier_restauration.py <dossier sauvegarde> <dossier du bot>
"""
from __future__ import annotations

import gzip
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = os.environ.get("HF_SAUVEGARDE", "othman-benbrahim/alphabet-sauvegarde")
SERVEUR = "https://recherche.visiondufutur.com"
PRIVES = ["apports-carte.jsonl", "propositions-auteur.json", "lettres.json", "moments-auteur.json",
          "releves-carte.json", "jugements.jsonl", "notes-sources.jsonl"]
R: list[dict] = []


def noter(niveau: str, quoi: str, ok: bool | None, detail: str) -> None:
    R.append({"niveau": niveau, "verification": quoi, "ok": ok, "detail": detail})
    print(f"[{'OK' if ok else ('—' if ok is None else 'ÉCHEC')}] {niveau} · {quoi} : {detail}", flush=True)


def _get(url: str, cle: str | None = None, delai: int = 30):
    req = urllib.request.Request(url, headers={"X-Cle": cle} if cle else {})
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.loads(r.read().decode("utf-8"))


def niveau1_2(sauv: Path) -> None:
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ.get("HF_TOKEN"))
    distants = [f for f in api.list_repo_files(REPO, repo_type="dataset") if not f.startswith(".")]
    locaux = [p for p in sauv.rglob("*") if p.is_file() and ".cache" not in p.parts]
    manque = [f for f in distants if not (sauv / f).is_file()]
    noter("1 complète", "fichiers téléchargés", not manque, f"{len(locaux)} fichiers locaux, {len(distants)} au dépôt, "
          f"{len(manque)} manquant(s)")
    maintenant = datetime.now(timezone.utc)
    info = api.repo_info(REPO, repo_type="dataset")
    age = (maintenant - info.last_modified).total_seconds() / 3600
    noter("2 récente", "dernière sauvegarde", age < 36, f"il y a {age:.0f} h")
    try:
        p = api.get_paths_info(REPO, ["serveur/recherche/index.sqlite.gz"], repo_type="dataset", expand=True)
        if p and getattr(p[0], "last_commit", None):
            j = (maintenant - p[0].last_commit.date).total_seconds() / 86400
            noter("2 récente", "copie de l'index", j < 8, f"il y a {j:.1f} jour(s)")
        else:
            noter("2 récente", "copie de l'index", False, "absente de la sauvegarde (première copie le dimanche)")
    except Exception as e:                                   # noqa: BLE001
        noter("2 récente", "copie de l'index", None, f"date illisible ({type(e).__name__})")


def niveau3(sauv: Path, recherche: Path) -> int | None:
    src = sauv / "serveur" / "recherche"
    recherche.mkdir(parents=True, exist_ok=True)
    for f in src.glob("*") if src.is_dir() else []:
        if f.is_file():
            shutil.copy2(f, recherche / f.name)
    for nom in PRIVES:
        f = recherche / nom
        if not f.exists():
            noter("3 lisible", nom, None, "absent (peut-être jamais créé)")
            continue
        try:
            t = f.read_text(encoding="utf-8")
            n = sum(1 for l in t.splitlines() if l.strip() and json.loads(l)) if nom.endswith(".jsonl") else len(json.loads(t))
            noter("3 lisible", nom, True, f"{n} élément(s)")
        except Exception as e:                               # noqa: BLE001
            noter("3 lisible", nom, False, f"illisible ({type(e).__name__})")
    gz = recherche / "index.sqlite.gz"
    if not gz.exists():
        noter("3 lisible", "index de recherche", False, "pas de copie dans la sauvegarde")
        return None
    with gzip.open(gz, "rb") as e, open(recherche / "index.sqlite", "wb") as s:
        shutil.copyfileobj(e, s)
    gz.unlink()
    c = sqlite3.connect(recherche / "index.sqlite")
    integ = c.execute("PRAGMA integrity_check").fetchone()[0]
    n = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    c.close()
    noter("3 lisible", "intégrité de l'index", integ == "ok", integ)
    try:
        vrai = _get(f"{SERVEUR}/api/etat")["documents"]
        noter("3 lisible", "articles de l'index", n >= 0.95 * vrai, f"{n} restaurés contre {vrai} sur le vrai serveur "
              f"({100 * n / max(vrai, 1):.0f} %)")
    except Exception as e:                                   # noqa: BLE001
        noter("3 lisible", "articles de l'index", None, f"{n} restaurés ; vrai serveur injoignable ({type(e).__name__})")
    return n


def niveau4(bot: Path, recherche: Path) -> None:
    if not (recherche / "index.sqlite").exists():
        noter("4 utilisable", "moteur de recherche", False, "pas d'index à servir")
        return
    cle = secrets.token_urlsafe(24)
    env = {**os.environ, "RECHERCHE_CLE": cle, "ALPHABET_RECHERCHE_INDEX": str(recherche / "index.sqlite"),
           "ALPHABET_RECHERCHE_PORT": "8799"}
    p = subprocess.Popen(["uv", "run", "python", "-u", "serveur/recherche_api.py"], cwd=bot, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:8799"
    try:
        for _ in range(120):
            try:
                n = _get(f"{base}/api/etat", delai=5)["documents"]
                break
            except Exception:                                # noqa: BLE001
                time.sleep(2)
        else:
            noter("4 utilisable", "démarrage du moteur", False, "ne répond pas après 4 minutes")
            return
        noter("4 utilisable", "démarrage du moteur", True, f"{n} documents servis")
        for nom, url, compte in [
                ("recherche « Ukraine »", "/api/recherche?q=Ukraine&mode=mots", lambda d: len(d.get("resultats") or d.get("documents") or [])),
                ("apports de la carte", "/api/apports", lambda d: len(d.get("apports", []))),
                ("calendrier des décisions", "/api/moments", lambda d: len(d.get("moments", []))),
                ("questions probables", "/api/probables", lambda d: len((d.get("liste") or {}).get("sujets", [])))]:
            try:
                k = compte(_get(base + url, cle, delai=120))
                noter("4 utilisable", nom, k > 0 or nom in ("apports de la carte", "questions probables"), f"{k} élément(s)")
            except Exception as e:                           # noqa: BLE001
                noter("4 utilisable", nom, False, f"erreur ({type(e).__name__})")
    finally:
        p.terminate()


def principal() -> int:
    sauv, bot = Path(sys.argv[1]), Path(sys.argv[2])
    recherche = Path(os.environ.get("RESTAURATION_RECHERCHE") or Path.home() / "alphabet" / "recherche")
    for etape, f in (("1-2", lambda: niveau1_2(sauv)), ("3", lambda: niveau3(sauv, recherche)), ("4", lambda: niveau4(bot, recherche))):
        try:
            f()
        except Exception as e:                               # noqa: BLE001
            noter(etape, "étape", False, f"arrêt ({type(e).__name__})")
    echecs = [r for r in R if r["ok"] is False]
    res = {"date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "reussi": not echecs,
           "echecs": len(echecs), "verifications": R}
    Path("docs").mkdir(exist_ok=True)
    Path("docs/restauration.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    resume = os.environ.get("GITHUB_STEP_SUMMARY")
    if resume:
        with open(resume, "a", encoding="utf-8") as s:
            s.write(f"## Essai de restauration : {'RÉUSSI' if not echecs else f'{len(echecs)} ÉCHEC(S)'}\n\n"
                    "| Niveau | Vérification | Résultat | Détail |\n|---|---|---|---|\n")
            for r in R:
                s.write(f"| {r['niveau']} | {r['verification']} | {'✅' if r['ok'] else ('➖' if r['ok'] is None else '❌')} | {r['detail']} |\n")
    print("RÉUSSI" if not echecs else f"{len(echecs)} échec(s)")
    return 0 if not echecs else 1


if __name__ == "__main__":
    sys.exit(principal())
