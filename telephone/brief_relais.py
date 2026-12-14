"""Relais des briefs sur le téléphone (2026-12-09 ; essai préenregistré réussi : metac-bot-template,
preenregistrements/brief-telephone.md, registre/brief-telephone-resultat.json).

Chaque matin, après les briefs du serveur, le téléphone prend la file briefs/file-telephone.json du dépôt du bot
(articles choisis au-delà du plafond du serveur), écrit les briefs avec le modèle local (Qwen3 14 B, sinon 8 B) en
reprenant la consigne, les contrôles et le rendu de brief.py tels quels, puis les dépose dans le dépôt (clé de
déploiement ~/.ssh/cle_briefs, hôte « github-briefs »). Les pages illisibles depuis le téléphone sont laissées au
serveur. Le texte des articles n'est jamais écrit sur le disque.

Lancé par nuit.sh (toutes les 15 minutes) entre 5 h et 10 h ; une seule fois par jour (fichier ~/relais-fait-<jour>).
    python brief_relais.py            # FORCER=1 : ignore l'heure et la batterie
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brief_telephone as bt  # noqa: E402  (lecture des pages, appel du modèle, extraction de brief.py)

HOME = Path.home()
DEPOT = HOME / "depot-bot"
DISTANT = "git@github-briefs:Othman-Benbrahim/metac-bot-template.git"
ATTENTE = HOME / "relais-attente.jsonl"       # briefs faits mais pas encore déposés (survit à une coupure)
MAX = int(os.environ.get("RELAIS_MAX", "30"))
FIN_H = int(os.environ.get("RELAIS_FIN_H", "10"))   # plus de nouveau brief après cette heure (locale)
NOMS = bt.NOMS | {"rendre"}


def git(*args: str, ok_echec: bool = False) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(DEPOT), *args], capture_output=True, text=True)
    if r.returncode and not ok_echec:
        raise RuntimeError(f"git {' '.join(args[:2])} : {r.stderr.strip()[:300]}")
    return r


def preparer_depot() -> None:
    if not (DEPOT / ".git").exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", DISTANT, str(DEPOT)],
                       check=True)
        git("sparse-checkout", "set", "briefs")
        git("config", "user.name", "Téléphone (briefs)")
        git("config", "user.email", "telephone-briefs@users.noreply.github.com")
    actualiser()


def actualiser() -> None:
    git("fetch", "-q", "--depth", "1", "origin", "main")
    git("reset", "-q", "--hard", "origin/main")


def journal() -> list[dict]:
    f = DEPOT / "briefs" / "journal.jsonl"
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []


def nom_fichier(titre: str, url: str) -> str:
    base = unicodedata.normalize("NFKD", titre.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base)[:60].strip("-") or hashlib.sha1(url.encode()).hexdigest()[:10]


def deposer() -> int:
    """Ajoute les briefs en attente au dépôt (sur la dernière version), réécrit l'index du jour, pousse. 3 essais."""
    if not ATTENTE.exists():
        return 0
    attente = [json.loads(l) for l in ATTENTE.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not attente:
        return 0
    for essai in range(3):
        actualiser()
        deja = {l["url"] for l in journal()}
        nouveaux = [a for a in attente if a["ligne"]["url"] not in deja]
        if not nouveaux:
            ATTENTE.unlink()
            return 0
        for a in nouveaux:
            f = DEPOT / "briefs" / a["ligne"]["fichier"]
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(a["md"], encoding="utf-8")
        with (DEPOT / "briefs" / "journal.jsonl").open("a", encoding="utf-8") as h:
            for a in nouveaux:
                h.write(json.dumps(a["ligne"], ensure_ascii=False) + "\n")
        for jour in {a["ligne"]["jour"] for a in nouveaux}:
            ok = [l for l in journal() if l.get("jour") == jour and l.get("statut") == "ok"]
            (DEPOT / "briefs" / jour / "index.md").write_text(
                f"# Briefs du {jour}\n\n" + "\n".join(f"- [{Path(l['fichier']).stem}]({Path(l['fichier']).name}) "
                                                      f"({l['modele']})" for l in ok) + "\n", encoding="utf-8")
        git("add", "briefs")
        git("commit", "-q", "-m", f"briefs : {len(nouveaux)} du téléphone ({nouveaux[0]['ligne']['jour']})")
        if git("push", "-q", "origin", "HEAD:main", ok_echec=True).returncode == 0:
            ATTENTE.unlink()
            print(f"déposés : {len(nouveaux)}", flush=True)
            return len(nouveaux)
        time.sleep(20 * (essai + 1))
    print("dépôt impossible pour l'instant (gardés en attente)", flush=True)
    return 0


def batterie_ok() -> bool:
    try:
        d = json.loads(subprocess.run(["termux-battery-status"], capture_output=True, text=True, timeout=20).stdout)
        return d.get("plugged", "UNPLUGGED") != "UNPLUGGED" or d.get("percentage", 0) >= 60
    except Exception:
        return True


def modele() -> Path | None:
    for t in ("14B", "8B"):
        m = sorted((HOME / "modeles").glob(f"*-{t}-*Q4_0.gguf"))
        if m:
            return m[0]
    return None


def en_ligne() -> bool:
    """Internet répond-il ? Deux sites indépendants, comme nuit.sh (2026-12-14 : coupures de nuit de l'opérateur)."""
    import urllib.request
    for u in ("https://cloudflare.com/cdn-cgi/trace", "https://www.google.com/generate_204"):
        try:
            urllib.request.urlopen(u, timeout=10).close()
            return True
        except Exception:
            continue
    return False


def principal() -> int:
    forcer = os.environ.get("FORCER") == "1"
    preparer_depot()
    deposer()                                           # restes d'une coupure précédente
    fichier = DEPOT / "briefs" / "file-telephone.json"
    if not fichier.exists():
        print("pas de file du téléphone")
        return 0
    file = json.loads(fichier.read_text(encoding="utf-8"))
    jour = file["jour"]
    fait = HOME / f"relais-fait-{jour}"
    if fait.exists() and not forcer:
        return 0
    if jour != dt.datetime.now(dt.timezone.utc).date().isoformat() and not forcer:
        print(f"file du {jour} : pas celle d'aujourd'hui, rien à faire")
        return 0
    if not batterie_ok() and not forcer:
        print("batterie trop basse et téléphone débranché : relais remis à plus tard")
        return 0
    m = modele()
    if m is None:
        print("aucun modèle 14B ou 8B Q4_0 dans ~/modeles")
        return 1
    b = bt.charger_brief(str(DEPOT / "brief.py"), NOMS)      # fichier à la racine : toujours présent (clone partiel)
    deja = {l["url"] for l in journal()}
    a_faire = [a for a in file["articles"] if a["url"] not in deja][:MAX]
    print(f"=== {dt.datetime.now():%Y-%m-%d %H:%M} relais : {len(a_faire)} articles, modèle {m.name}", flush=True)
    nom_modele = f"telephone/{m.stem}"
    subprocess.run(["termux-wake-lock"], capture_output=True)
    srv = subprocess.Popen(["llama-server", "-m", str(m), "--jinja", "-t", "4", "-c", "8192", "--port", str(bt.PORT)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    faits = 0
    coupe = False   # 2026-12-14 : réseau coupé pendant le relais → on s'arrête sans marquer le jour comme fait
    try:
        if not bt.attendre():
            print("le modèle n'a pas démarré")
            return 1
        for a in a_faire:
            if dt.datetime.now().hour >= FIN_H and not forcer:
                print("heure limite atteinte")
                break
            brut = bt.lire(a["url"])
            if not brut and not en_ligne():
                print("réseau coupé : relais interrompu, repris au prochain réveil (toutes les 15 minutes)", flush=True)
                coupe = True
                break
            if not brut:
                print(f"illisible (laissé au serveur) : {a['media']}", flush=True)
                continue
            texte = b["texte_page"](brut)
            liste = "\n".join(f"- {c} : {nom}" for c, nom in a["permis"])
            msgs = [{"role": "system", "content": b["CONSIGNE"]},
                    {"role": "user", "content": f"Média : {a['media']}\nTitre : {a['titre']}\nCompartiments permis :\n"
                                                f"{liste}\n\nDocument :\n{texte}"}]
            try:
                rep, duree = bt.demander(msgs)
            except Exception as e:
                print(f"échec du modèle ({type(e).__name__}) : {a['media']}", flush=True)
                continue
            d = b["extraire_json"](rep)
            if d is None:
                print(f"grille illisible (laissé au serveur) : {a['media']}", flush=True)
                continue
            noms = dict(a["permis"])
            br = b["controler"](d, texte, a["media"], list(noms), True)
            md = b["rendre"](br, a["url"], a["media"], a["classe"], jour, nom_modele, True, noms)
            nom = nom_fichier(br["titre"] or a["titre"], a["url"])
            ligne = {"url": a["url"], "statut": "ok", "fichier": f"{jour}/{nom}.md", "modele": nom_modele,
                     "page_lue": True, "media": a["media"], "classe": a["classe"], "titre_source": a["titre"],
                     "brief": br, "compartiments": br["compartiments"], "mots": len(md.split()), "echecs_relais": [],
                     "pays": a["pays"], "publie": a.get("publie"), "jour": jour, "famille": a.get("famille"),
                     "score": a.get("score"), "duree_s": round(duree)}
            with ATTENTE.open("a", encoding="utf-8") as h:
                h.write(json.dumps({"ligne": ligne, "md": md}, ensure_ascii=False) + "\n")
            faits += 1
            print(f"brief {faits} : {a['media']} ({duree:.0f} s, {len(br['faits'])} faits)", flush=True)
            if faits % 5 == 0:
                deposer()
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=30)
        except Exception:
            srv.kill()
        deposer()
        subprocess.run(["termux-wake-unlock"], capture_output=True)
    if coupe:
        return 0                                        # pas de « fait » : les articles restants seront repris
    fait.write_text(f"{faits} briefs\n", encoding="utf-8")
    print(f"=== fin du relais : {faits} briefs", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
