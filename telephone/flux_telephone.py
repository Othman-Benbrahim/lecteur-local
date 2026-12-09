"""Flux refusés au serveur, relus depuis la connexion domestique (2026-12-09 ; décision de l'auteur à 19 h 37 : un refus
d'adresse cloud peut être contourné quand on n'a pas d'autre moyen ; robots.txt toujours respecté).

Lit registre/rss-sante.csv du dépôt du bot, prend les flux en « erreur HTTP 403 » (ou 401, 429), les relit depuis le
téléphone et dépose dans telephone-donnees/flux/ du dépôt une copie RÉDUITE de chaque flux : titre, lien, guid et date
de chaque article, jamais le texte. collecte_rss.py (serveur, 22 h 05) s'en sert quand le flux lui est refusé.

Lancé par nuit.sh une fois par soir, entre 20 h et 22 h (heure locale) ; FORCER=1 pour le lancer à la main.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brief_relais as br  # noqa: E402  (dépôt partiel et clé de déploiement)
import brief_telephone as bt  # noqa: E402  (robots.txt lu avec notre identifiant)

SANTE = "https://raw.githubusercontent.com/Othman-Benbrahim/metac-bot-template/main/registre/rss-sante.csv"
NAVIGATEUR = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"   # comme collecte_rss.py
DOSSIER = "telephone-donnees/flux"


def refuses() -> list[str]:
    with urllib.request.urlopen(urllib.request.Request(SANTE, headers={"User-Agent": bt.UA}), timeout=60) as r:
        lignes = csv.DictReader(io.StringIO(r.read().decode("utf-8")))
        return sorted({l["url"] for l in lignes
                       if l["url"].startswith("http") and any(c in l.get("statut", "") for c in ("401", "403", "429"))})


def telecharger(url: str) -> bytes | None:
    if not bt.autorise_robots(url):
        print(f"robots.txt refuse : {url}")
        return None
    for ua in (bt.UA, NAVIGATEUR):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=60) as r:
                return r.read(5_000_000)
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403, 406, 429):
                break
        except Exception:
            break
    return None


def reduire(xml: bytes) -> tuple[str, int]:
    """Flux RSS 2.0 minimal : titre, lien, guid, date de chaque article (aucun résumé ni texte)."""
    racine = ET.fromstring(xml)
    ns = lambda t: t.split("}", 1)[-1]
    items = []
    for e in racine.iter():
        if ns(e.tag) not in ("item", "entry"):
            continue
        ch = {}
        for f in e:
            t = ns(f.tag)
            if t == "link" and f.get("href"):
                ch.setdefault("link", f.get("href"))
            elif f.text and t in ("title", "link", "guid", "id", "pubDate", "updated", "published", "date"):
                ch.setdefault(t, f.text.strip())
        date = ch.get("pubDate") or ch.get("updated") or ch.get("published") or ch.get("date") or ""
        guid = ch.get("guid") or ch.get("id") or ""
        items.append("<item>" + "".join(f"<{k}>{escape(v)}</{k}>" for k, v in
                                        (("title", ch.get("title", "")), ("link", ch.get("link", "")),
                                         ("guid", guid), ("pubDate", date)) if v) + "</item>")
    return '<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>' + "".join(items) + \
        "</channel></rss>\n", len(items)


def principal() -> int:
    br.preparer_depot()
    br.git("sparse-checkout", "add", "telephone-donnees")
    urls = refuses()
    print(f"=== {dt.datetime.now():%Y-%m-%d %H:%M} flux refusés au serveur : {len(urls)}", flush=True)
    copies = {}
    for u in urls:
        brut = telecharger(u)
        if brut is None:
            print(f"illisible aussi depuis le téléphone : {u}", flush=True)
            continue
        try:
            xml, n = reduire(brut)
        except ET.ParseError:
            print(f"pas un flux XML : {u}", flush=True)
            continue
        copies[u] = xml
        print(f"lu : {u} ({n} articles)", flush=True)
        time.sleep(2)
    if not copies:
        return 0
    for essai in range(3):
        br.actualiser()
        d = br.DEPOT / DOSSIER
        d.mkdir(parents=True, exist_ok=True)
        f_idx = d / "index.json"
        idx = json.loads(f_idx.read_text(encoding="utf-8")) if f_idx.exists() else {}
        maintenant = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        for u, xml in copies.items():
            nom = hashlib.sha1(u.encode()).hexdigest()[:12] + ".xml"
            (d / nom).write_text(xml, encoding="utf-8")
            idx[u] = {"fichier": nom, "releve": maintenant}
        f_idx.write_text(json.dumps(idx, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        br.git("add", "telephone-donnees")
        if br.git("diff", "--cached", "--quiet", ok_echec=True).returncode == 0:
            return 0
        br.git("commit", "-q", "-m", f"flux relus par le téléphone : {len(copies)}")
        if br.git("push", "-q", "origin", "HEAD:main", ok_echec=True).returncode == 0:
            print(f"déposés : {len(copies)} flux", flush=True)
            Path.home().joinpath(f"flux-fait-{dt.date.today()}").write_text("ok\n")
            return 0
        time.sleep(20 * (essai + 1))
    print("dépôt impossible pour l'instant", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(principal())
