"""Série préenregistrée : extraction des décisions de quatre banques centrales (2026-12-08 ;
metac-bot-template/preenregistrements/extraction-communiques.md et son ajout de 20 h 40).

Lit les 20 communiqués tirés au sort (registre/extraction-tirage.csv, avec la vérité tirée des tableaux officiels de
taux), demande à chaque modèle local une fiche (décision, variation, taux, phrase exacte de la décision), applique les
quatre vérifications automatiques, puis compare à la vérité. Méthode figée AVANT le tirage. Textes en mémoire seulement.

    python extraction_serie.py TIRAGE.csv MODELE.gguf [MODELE2.gguf …]
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urlparse

UA = "alphabet-situationnel/0.10 (recherche non commerciale ; https://github.com/Othman-Benbrahim/metac-bot-template)"
PORT = 8089

TAUX = {
    "fed": "the UPPER bound of the target range for the federal funds rate",
    "bce": "the deposit facility rate",
    "boe": "Bank Rate",
    "boc": "the target for the overnight rate (the policy rate)",
}
NOMS = {"fed": "Federal Reserve (FOMC)", "bce": "European Central Bank", "boe": "Bank of England (MPC)",
        "boc": "Bank of Canada"}

SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["hausse", "baisse", "maintien"]},
        "variation_points": {"type": "number"},
        "taux": {"type": "number"},
        "citation_decision": {"type": "string"},
        "citation_taux": {"type": "string"},
    },
    "required": ["decision", "variation_points", "taux", "citation_decision", "citation_taux"],
}

CONSIGNE = """You extract a central bank's monetary policy decision from its official statement.
Return JSON only. "decision": "hausse" (rate raised), "baisse" (rate lowered) or "maintien" (unchanged).
"variation_points": size of the move in percentage points, always positive (0.25 for 25 basis points or 1/4 point;
0 if unchanged). "taux": the level of {taux} AFTER the decision, as a decimal (4-1/4 = 4.25).
"citation_decision": the sentence of the statement that states the decision, COPIED WORD FOR WORD.
"citation_taux": the sentence that states the level of {taux} after the decision, COPIED WORD FOR WORD (it may be
the same sentence as citation_decision)."""

EXEMPLE_TEXTE = """The Monetary Committee today decided to raise its policy rate by 50 basis points to 3.75%, citing
persistent price pressures. The next decision is scheduled for 12 March."""
_PHRASE = "The Monetary Committee today decided to raise its policy rate by 50 basis points to 3.75%, citing " \
          "persistent price pressures."
EXEMPLE_FICHE = {"decision": "hausse", "variation_points": 0.5, "taux": 3.75, "citation_decision": _PHRASE,
                 "citation_taux": _PHRASE}


class Texte(HTMLParser):
    """Texte de <div id="article"> (Fed), sinon de <main>, sinon de tous les paragraphes."""

    def __init__(self):
        super().__init__()
        self.zones = {"article": [], "main": [], "p": []}
        self.pile = []          # zones ouvertes : (nom, profondeur de div/main)
        self.prof = {"article": 0, "main": 0}
        self.dans_p = 0
        self.ignore = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "header", "footer"):
            self.ignore += 1
        if tag == "div":
            for z in ("article", "main"):
                if self.prof[z]:
                    self.prof[z] += 1
            if dict(attrs).get("id") == "article" and not self.prof["article"]:
                self.prof["article"] = 1
        if tag == "main" and not self.prof["main"]:
            self.prof["main"] = 1
        if tag == "p":
            self.dans_p += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "header", "footer") and self.ignore:
            self.ignore -= 1
        if tag == "div":
            for z in ("article", "main"):
                if self.prof[z] > 1 or (z == "article" and self.prof[z] == 1):
                    self.prof[z] -= 1
        if tag == "main" and self.prof["main"]:
            self.prof["main"] = 0
        if tag == "p" and self.dans_p:
            self.dans_p -= 1

    def handle_data(self, data):
        if self.ignore:
            return
        if self.prof["article"]:
            self.zones["article"].append(data)
        if self.prof["main"]:
            self.zones["main"].append(data)
        if self.dans_p:
            self.zones["p"].append(data)


def texte_page(html: str) -> str:
    p = Texte()
    p.feed(html)
    for z in ("article", "main", "p"):
        t = re.sub(r"\s+", " ", " ".join(p.zones[z])).strip()
        if len(t.split()) > 100:
            return t
    return re.sub(r"\s+", " ", " ".join(p.zones["p"])).strip()


_ROBOTS: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def autorise(url: str) -> bool:
    """robots.txt lu avec notre identifiant ; absent ou illisible = autorisé, refus explicite = non."""
    base = "{0.scheme}://{0.netloc}".format(urlparse(url))
    if base not in _ROBOTS:
        try:
            req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
                _ROBOTS[base] = rp
        except (urllib.error.URLError, OSError):
            _ROBOTS[base] = None
    rp = _ROBOTS[base]
    return rp is None or rp.can_fetch(UA, url)


def lire_page(url: str) -> str:
    if not autorise(url):
        raise PermissionError("robots.txt")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return texte_page(r.read().decode("utf-8", "replace"))


def norme(t: str) -> str:
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-").replace("−", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip().lower()


FRACTIONS = {0.25: "1/4", 0.5: "1/2", 0.75: "3/4"}


def formes_taux(x: float) -> set[str]:
    f = {f"{x:g}", f"{x:.2f}", f"{x:.1f}"}
    entier, reste = int(x), round(x - int(x), 2)
    if reste in FRACTIONS:
        f.add(f"{entier}-{FRACTIONS[reste]}" if entier else FRACTIONS[reste])
    return f


def formes_variation(v: float) -> set[str]:
    v = abs(v)
    pb = int(round(v * 100))
    f = {f"{pb} basis point", f"{pb} bp", f"{v:g} percentage point", f"{v:.2f} percentage point",
         f"{v:g} per cent", f"{v:g}%"}
    if round(v, 2) in FRACTIONS:
        f.add(f"{FRACTIONS[round(v, 2)]} percentage point")
        f.add(f"{FRACTIONS[round(v, 2)]} point")
    if round(v, 2) == 0.25:
        f.add("quarter")
    return f


def present(forme: str, texte: str) -> bool:
    """La forme figure comme nombre entier (pas collée à d'autres chiffres)."""
    return re.search(r"(?<![\d./])" + re.escape(forme) + r"(?![\d/]|\.\d|-\d+/)", texte) is not None


def verifier(fiche: dict, texte: str) -> dict:
    cd = norme(fiche.get("citation_decision", "") or "")
    ct = norme(fiche.get("citation_taux", "") or "")
    t = norme(texte)
    taux = float(fiche.get("taux", -99))
    var = abs(float(fiche.get("variation_points", -99)))
    dec = fiche.get("decision")
    return {
        "citations trouvées": len(cd) >= 20 and len(ct) >= 20 and cd in t and ct in t,
        "taux dans la citation": any(present(f, ct) for f in formes_taux(taux)),
        "variation dans la citation": var < 1e-9 or any(present(f, c) for c in (cd, ct)
                                                         for f in formes_variation(var)),
        "décision cohérente": (dec == "maintien") == (var < 1e-9),
    }


def juste(fiche: dict, v: dict) -> bool:
    try:
        return (fiche.get("decision") == v["decision"]
                and abs(abs(float(fiche["variation_points"])) - abs(float(v["variation"]))) < 1e-6
                and abs(float(fiche["taux"]) - float(v["taux_apres"])) < 1e-6)
    except (KeyError, TypeError, ValueError):
        return False


def demander(texte: str, banque: str, port: int = PORT) -> tuple[dict, float]:
    corps = {
        "messages": [
            {"role": "system", "content": CONSIGNE.replace("{taux}", TAUX[banque])},
            {"role": "user", "content": "Statement:\n" + EXEMPLE_TEXTE},
            {"role": "assistant", "content": json.dumps(EXEMPLE_FICHE)},
            {"role": "user", "content": f"Statement of the {NOMS[banque]}:\n{texte}\n/no_think"},
        ],
        "temperature": 0, "max_tokens": 400,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "decision", "schema": SCHEMA}},
    }
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1200) as r:
        rep = json.loads(r.read())
    contenu = re.sub(r"<think>.*?</think>", "", rep["choices"][0]["message"]["content"], flags=re.S)
    return json.loads(contenu[contenu.find("{"):contenu.rfind("}") + 1]), time.time() - t0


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


def principal(argv: list[str]) -> int:
    with open(argv[1], encoding="utf-8") as h:
        cas = list(csv.DictReader(h, delimiter="|"))
    pages = {}
    for c in cas:
        cle = (c["banque"], c["date"])
        try:
            pages[cle] = lire_page(c["url"])
            print(f"{c['banque']} {c['date']} : {len(pages[cle].split())} mots", flush=True)
        except Exception as e:
            print(f"{c['banque']} {c['date']} : illisible ({type(e).__name__})", flush=True)
        time.sleep(2)
    print("(textes gardés en mémoire seulement)\n", flush=True)
    resultats = {}
    for m in argv[2:]:
        nom = m.rsplit("/", 1)[-1]
        print(f"== {nom}", flush=True)
        srv = subprocess.Popen(["llama-server", "-m", m, "--jinja", "-t", "4", "-c", "8192", "--port", str(PORT)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        bilan = {"acceptees_justes": 0, "acceptees_fausses": 0, "rejetees": 0, "echecs": 0, "secondes": 0.0}
        fiches = []
        try:
            if not attendre(PORT):
                print("   le modèle n'a pas démarré\n")
                continue
            for c in cas:
                cle = (c["banque"], c["date"])
                if cle not in pages:
                    bilan["echecs"] += 1
                    continue
                try:
                    fiche, duree = demander(pages[cle], c["banque"])
                except Exception as e:
                    print(f"   {c['banque']} {c['date']} : échec ({type(e).__name__})", flush=True)
                    bilan["echecs"] += 1
                    continue
                ver = verifier(fiche, pages[cle])
                ok, bon = all(ver.values()), juste(fiche, c)
                bilan["secondes"] += duree
                k = ("acceptees_justes" if bon else "acceptees_fausses") if ok else "rejetees"
                bilan[k] += 1
                etiquette = {"acceptees_justes": "ACCEPTÉE, juste", "acceptees_fausses": "ACCEPTÉE, FAUSSE",
                             "rejetees": "rejetée" + (" (juste)" if bon else " (fausse)")}[k]
                print(f"   {c['banque']} {c['date']} : {etiquette}, {duree:.0f} s"
                      + ("" if ok else "  — " + ", ".join(n for n, x in ver.items() if not x)), flush=True)
                if not (ok and bon):
                    print(f"      fiche : {fiche.get('decision')} {fiche.get('variation_points')} {fiche.get('taux')}"
                          f" | vérité : {c['decision']} {c['variation']} {c['taux_apres']}", flush=True)
                fiches.append({"banque": c["banque"], "date": c["date"], "fiche": fiche, "verifications": ver,
                               "juste": bon})
            print(f"   BILAN : {bilan['acceptees_justes']} acceptées justes, {bilan['acceptees_fausses']} acceptées "
                  f"FAUSSES, {bilan['rejetees']} rejetées, {bilan['echecs']} échecs ; {bilan['secondes']:.0f} s\n",
                  flush=True)
            resultats[nom] = {"bilan": bilan, "fiches": fiches}
        finally:
            srv.terminate()
            try:
                srv.wait(timeout=20)
            except Exception:
                srv.kill()
    with open("extraction-serie.json", "w", encoding="utf-8") as h:
        json.dump(resultats, h, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv))
