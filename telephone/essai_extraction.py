"""Essai d'extraction « à la LangExtract » sur le téléphone (2026-12-08, accord de l'auteur à 19 h 10).

Cinq communiqués du FOMC dont la décision est connue (liste CAS : baisses de 1/4 et 1/2 point, statu quo unanime,
statu quo avec deux votes contre ; deux sont postérieurs à l'entraînement des modèles). On demande à chaque modèle local (llama-server) une fiche
JSON : décision, variation, fourchette, votes contre, et, comme LangExtract, la PHRASE EXACTE du texte qui appuie la
décision et les votes. On vérifie ensuite : (1) les valeurs contre la vérité connue ; (2) que chaque citation se trouve
mot pour mot dans la page (sinon : inventée) ; (3) le temps.

La bibliothèque langextract elle-même n'est pas installée : ses dépendances (pandas, pydantic, google-genai…) sont lourdes
à compiler sous Termux. On reproduit sa méthode : exemple écrit à la main, sortie structurée, rattachement au texte.
Le texte de la page n'est gardé qu'en mémoire, jamais écrit sur le disque.

    python essai_extraction.py MODELE.gguf [MODELE2.gguf …]
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

BASE = "https://www.federalreserve.gov/newsevents/pressreleases/monetary{}a.htm"
# 2026-12-08, 19 h 41 (demande de l'auteur : plusieurs cas, dont des cas plus durs) : vérités vérifiées sur les
# communiqués officiels. Juillet et septembre 2025 sont postérieurs à l'entraînement de Qwen3 (avril 2025).
CAS = [
    ("20241218", {"decision": "baisse", "variation_points": 0.25, "fourchette_basse": 4.25, "fourchette_haute": 4.5,
                  "votes_contre": 1, "noms_contre": ["hammack"]}),
    ("20240918", {"decision": "baisse", "variation_points": 0.5, "fourchette_basse": 4.75, "fourchette_haute": 5.0,
                  "votes_contre": 1, "noms_contre": ["bowman"]}),
    ("20250129", {"decision": "maintien", "variation_points": 0.0, "fourchette_basse": 4.25, "fourchette_haute": 4.5,
                  "votes_contre": 0, "noms_contre": []}),
    ("20250730", {"decision": "maintien", "variation_points": 0.0, "fourchette_basse": 4.25, "fourchette_haute": 4.5,
                  "votes_contre": 2, "noms_contre": ["bowman", "waller"]}),
    ("20250917", {"decision": "baisse", "variation_points": 0.25, "fourchette_basse": 4.0, "fourchette_haute": 4.25,
                  "votes_contre": 1, "noms_contre": ["miran"]}),
]
UA = "alphabet-situationnel/0.10 (recherche non commerciale ; https://github.com/Othman-Benbrahim/metac-bot-template)"
PORT = 8089

SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["hausse", "baisse", "maintien"]},
        "variation_points": {"type": "number"},
        "fourchette_basse": {"type": "number"},
        "fourchette_haute": {"type": "number"},
        "votes_contre": {"type": "integer"},
        "noms_contre": {"type": "array", "items": {"type": "string"}},
        "citation_decision": {"type": "string"},
        "citation_votes_contre": {"type": "string"},
    },
    "required": ["decision", "variation_points", "fourchette_basse", "fourchette_haute", "votes_contre",
                 "noms_contre", "citation_decision", "citation_votes_contre"],
}

CONSIGNE = """You extract a central bank decision from an official statement.
Return JSON only. Numbers as decimals (1/4 = 0.25, 4-3/4 = 4.75). "decision" is "hausse" (raise), "baisse" (lower) or
"maintien" (unchanged). "variation_points" is the size of the move in percentage points (0 if unchanged).
"citation_decision" and "citation_votes_contre" must be COPIED WORD FOR WORD from the statement: the sentence that states
the decision, and the sentence that names who voted against (empty string if nobody voted against)."""

EXEMPLE_TEXTE = """In support of its goals, the Committee decided to raise the target range for the federal funds rate by
1/2 percentage point to 2-3/4 to 3 percent. Voting for the monetary policy action were Jane Doe, Chair; and John Roe.
Voting against the action were Ann Smith and Bob Brown, who preferred to raise the target range by 3/4 percentage point."""
EXEMPLE_FICHE = {"decision": "hausse", "variation_points": 0.5, "fourchette_basse": 2.75, "fourchette_haute": 3.0,
                 "votes_contre": 2, "noms_contre": ["Ann Smith", "Bob Brown"],
                 "citation_decision": "the Committee decided to raise the target range for the federal funds rate by "
                                      "1/2 percentage point to 2-3/4 to 3 percent.",
                 "citation_votes_contre": "Voting against the action were Ann Smith and Bob Brown, who preferred to "
                                          "raise the target range by 3/4 percentage point."}


class Texte(HTMLParser):
    """Texte du bloc <div id="article"> (le communiqué), sinon de tous les paragraphes."""

    def __init__(self):
        super().__init__()
        self.prof, self.dans, self.article, self.p, self.dans_p = 0, False, [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            if self.dans:
                self.prof += 1
            elif dict(attrs).get("id") == "article":
                self.dans, self.prof = True, 1
        if tag == "p":
            self.dans_p += 1

    def handle_endtag(self, tag):
        if tag == "div" and self.dans:
            self.prof -= 1
            if self.prof == 0:
                self.dans = False
        if tag == "p" and self.dans_p:
            self.dans_p -= 1

    def handle_data(self, data):
        if self.dans:
            self.article.append(data)
        if self.dans_p:
            self.p.append(data)


def norme(t: str) -> str:
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip().lower()


def texte_page(html: str) -> str:
    p = Texte()
    p.feed(html)
    t = " ".join(p.article) if len(" ".join(p.article).split()) > 100 else " ".join(p.p)
    return re.sub(r"\s+", " ", t).strip()


def lire_page(url: str) -> str:
    # robots.txt lu AVEC notre identifiant (le lecteur standard de Python se présente sous un nom générique, que
    # certains sites refusent : il conclut alors à tort que tout est interdit). Absent ou illisible = autorisé,
    # refus explicite = arrêt (même règle que politesse.autorise sur le serveur).
    try:
        req = urllib.request.Request("https://www.federalreserve.gov/robots.txt", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(r.read().decode("utf-8", "replace").splitlines())
            if not rp.can_fetch(UA, url):
                sys.exit("robots.txt de la Fed refuse cette page : essai arrêté")
    except (urllib.error.URLError, OSError):
        pass
    for u in (url, url.replace("/newsevents/pressreleases/", "/monetarypolicy/")):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return texte_page(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    raise RuntimeError(f"page introuvable : {url}")


def cite(citation: str, texte: str) -> bool:
    c = norme(citation)
    return len(c) >= 20 and c in norme(texte)


def noter(fiche: dict, texte: str, v: dict) -> dict:
    noms = [str(n).lower() for n in fiche.get("noms_contre", []) if str(n).strip()]
    cv = fiche.get("citation_votes_contre", "") or ""
    return {
        "décision": fiche.get("decision") == v["decision"],
        "variation": abs(float(fiche.get("variation_points", -1)) - v["variation_points"]) < 1e-6,
        "fourchette": (abs(float(fiche.get("fourchette_basse", -1)) - v["fourchette_basse"]) < 1e-6 and
                       abs(float(fiche.get("fourchette_haute", -1)) - v["fourchette_haute"]) < 1e-6),
        "votes contre": int(fiche.get("votes_contre", -1)) == v["votes_contre"],
        "noms": (len(noms) == len(v["noms_contre"]) and
                 all(any(x in n for n in noms) for x in v["noms_contre"])),
        "citation décision trouvée": cite(fiche.get("citation_decision", ""), texte),
        # aucun vote contre : la citation doit être vide ; sinon, retrouvée mot pour mot
        "citation votes": (not cv.strip()) if v["votes_contre"] == 0 else cite(cv, texte),
    }


def demander(texte: str, port: int = PORT) -> tuple[dict, float]:
    corps = {
        "messages": [
            {"role": "system", "content": CONSIGNE},
            {"role": "user", "content": "Statement:\n" + EXEMPLE_TEXTE},
            {"role": "assistant", "content": json.dumps(EXEMPLE_FICHE)},
            {"role": "user", "content": "Statement:\n" + texte + "\n/no_think"},
        ],
        "temperature": 0, "max_tokens": 500,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "decision", "schema": SCHEMA}},
    }
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            rep = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        # version de llama-server sans sortie structurée : même demande, sans le schéma imposé
        print("   (schéma JSON refusé par llama-server : demande sans schéma)", flush=True)
        del corps["response_format"]
        req = urllib.request.Request(req.full_url, data=json.dumps(corps).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            rep = json.loads(r.read())
    duree = time.time() - t0
    contenu = rep["choices"][0]["message"]["content"]
    contenu = re.sub(r"<think>.*?</think>", "", contenu, flags=re.S).strip()
    return json.loads(contenu[contenu.find("{"):contenu.rfind("}") + 1]), duree


def attendre(port: int, maxi: float = 300) -> bool:
    t0 = time.time()
    while time.time() - t0 < maxi:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def principal(modeles: list[str]) -> int:
    pages = {}
    for d, _ in CAS:
        try:
            pages[d] = lire_page(BASE.format(d))
            print(f"communiqué du {d} : {len(pages[d].split())} mots", flush=True)
        except Exception as e:
            print(f"communiqué du {d} : illisible ({type(e).__name__})", flush=True)
        time.sleep(2)
    print("(textes gardés en mémoire seulement)\n", flush=True)
    for m in modeles:
        nom = m.rsplit("/", 1)[-1]
        print(f"== {nom}", flush=True)
        srv = subprocess.Popen(["llama-server", "-m", m, "--jinja", "-t", "4", "-c", "8192", "--port", str(PORT)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        total, maxi, temps = 0, 0, 0.0
        try:
            if not attendre(PORT):
                print("   le modèle n'a pas démarré\n")
                continue
            for d, v in CAS:
                if d not in pages:
                    continue
                try:
                    fiche, duree = demander(pages[d])
                except Exception as e:
                    print(f"   {d} : échec ({type(e).__name__})", flush=True)
                    maxi += 7
                    continue
                ok = noter(fiche, pages[d], v)
                total, maxi, temps = total + sum(ok.values()), maxi + len(ok), temps + duree
                rates = [k for k, x in ok.items() if not x]
                print(f"   {d} : {sum(ok.values())}/{len(ok)} en {duree:.0f} s"
                      + (f"  — raté : {', '.join(rates)}" if rates else ""), flush=True)
                if rates:
                    print(f"      fiche : {fiche.get('decision')} {fiche.get('variation_points')} "
                          f"{fiche.get('fourchette_basse')}-{fiche.get('fourchette_haute')} "
                          f"contre={fiche.get('votes_contre')} {fiche.get('noms_contre')}", flush=True)
            print(f"   TOTAL : {total}/{maxi}, {temps:.0f} s en tout\n", flush=True)
        finally:
            srv.terminate()
            try:
                srv.wait(timeout=20)
            except Exception:
                srv.kill()
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
