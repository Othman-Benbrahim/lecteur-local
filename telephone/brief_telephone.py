"""Brief sur le téléphone (préenregistrement metac-bot-template/preenregistrements/brief-telephone.md, 2026-12-09).

Pour chacun des 20 articles tirés (registre/brief-telephone-echantillon.json du dépôt du bot) : relit la page en
mémoire (robots.txt lu avec notre identifiant), envoie au modèle local la consigne et le message de brief.py MOT POUR
MOT, applique les contrôles de brief.py (repris tels quels du fichier publié, sans copie à la main), puis compare à la
référence du serveur. Le texte des articles n'est jamais écrit ; seuls les briefs contrôlés et les mesures le sont.

    python brief_telephone.py ECHANTILLON.json brief.py MODELE.gguf
"""
from __future__ import annotations

import ast
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlparse

UA = "alphabet-situationnel/0.10 (recherche non commerciale ; https://github.com/Othman-Benbrahim/metac-bot-template)"
PORT = 8089
NOMS = {"CONSIGNE", "TEXTE_MAX", "MOTS_MAX_CHANGE", "MEDIAS_ETAT", "texte_page", "extraire_json", "_norm_nombre",
        "chiffre_present", "recopie", "_plat", "_meme_media", "controler"}


def charger_brief(chemin: str, noms: set[str] | None = None) -> dict:
    """Exécute seulement les définitions utiles de brief.py (le reste importe des modules absents du téléphone)."""
    NOMS_ = noms or NOMS
    arbre = ast.parse(open(chemin, encoding="utf-8").read())
    garde = []
    for n in arbre.body:
        if isinstance(n, ast.FunctionDef) and n.name in NOMS_:
            garde.append(n)
        elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in NOMS_ for t in n.targets):
            garde.append(n)
    ns = {"__name__": "brief_extrait"}
    exec("import re, html, json\n", ns)
    exec(compile(ast.Module(body=garde, type_ignores=[]), chemin, "exec"), ns)
    manque = NOMS_ - set(ns)
    if manque:
        raise SystemExit(f"brief.py : éléments introuvables {sorted(manque)}")
    return ns


_ROBOTS: dict = {}


def autorise_robots(url: str) -> bool:
    """robots.txt lu avec notre identifiant ; absent ou illisible = autorisé, refus explicite = non."""
    base = "{0.scheme}://{0.netloc}".format(urlparse(url))
    if base not in _ROBOTS:
        try:
            with urllib.request.urlopen(urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA}),
                                        timeout=30) as r:
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
                _ROBOTS[base] = rp
        except (urllib.error.URLError, OSError):
            _ROBOTS[base] = None
    rp = _ROBOTS[base]
    return rp is None or rp.can_fetch(UA, url)


def lire(url: str) -> str | None:
    if not autorise_robots(url):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            return r.read(2_000_000).decode("utf-8", "replace")
    except Exception:
        return None


def demander(messages: list[dict]) -> tuple[str, float]:
    corps = {"messages": messages, "temperature": 0.2, "max_tokens": 4000,
             "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=3600) as r:
        rep = json.loads(r.read())
    return rep["choices"][0]["message"]["content"] or "", time.time() - t0


def mesurer(brut: dict | None, controle: dict | None) -> dict:
    faits = controle["faits"] if controle else []
    chiffres = [f for f in faits if f.get("chiffre")]
    retires = 0
    if brut and controle:
        bruts = [f for f in (brut.get("faits") or [])[:3] if str(f.get("fait", "")).strip()]
        retires = len(bruts) - len(faits)
    return {"valide": bool(controle and faits), "faits": len(faits), "chiffres": len(chiffres),
            "non_retrouves": sum(f["statut"] == "chiffre non retrouvé dans la source" for f in chiffres),
            "retires_recopie": retires}


def attendre() -> bool:
    for _ in range(150):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=5) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def principal(argv: list[str]) -> int:
    ech = json.load(open(argv[1], encoding="utf-8"))
    b = charger_brief(argv[2])
    modele = argv[3].rsplit("/", 1)[-1]
    import os
    depuis = int(os.environ.get("DEPUIS", "1"))    # reprise après coupure : les articles déjà faits gardent leur résultat
    textes = {}
    for c in ech["cas"][depuis - 1:]:
        brut = lire(c["url"])
        if brut:
            textes[c["url"]] = b["texte_page"](brut)
        print(f"{c['media']} : {'lu' if brut else 'ILLISIBLE'}", flush=True)
        time.sleep(2)
    print(f"(textes en mémoire seulement)\n== {modele}", flush=True)
    srv = subprocess.Popen(["llama-server", "-m", argv[3], "--jinja", "-t", "4", "-c", "8192", "--port", str(PORT)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    res = []
    try:
        if not attendre():
            print("le modèle n'a pas démarré")
            return 1
        for i, c in enumerate(ech["cas"], 1):
            if i < depuis:
                continue
            if c["url"] not in textes:
                res.append({"url": c["url"], "illisible": True})
                continue
            texte = textes[c["url"]]
            liste = "\n".join(f"- {cid} : {nom}" for cid, nom in c["permis"])
            msgs = [{"role": "system", "content": b["CONSIGNE"]},
                    {"role": "user", "content": f"Média : {c['media']}\nTitre : {c['titre']}\nCompartiments permis :\n"
                                                f"{liste}\n\nDocument :\n{texte}"}]
            try:
                rep, duree = demander(msgs)
            except Exception as e:
                print(f"{i:2d} {c['media']} : échec ({type(e).__name__})", flush=True)
                res.append({"url": c["url"], "echec": True, "tel": mesurer(None, None)})
                continue
            brut = b["extraire_json"](rep)
            ctl = b["controler"](brut, texte, c["media"], [x[0] for x in c["permis"]], True) if brut else None
            tel = mesurer(brut, ctl)
            ref = c["reference"]["brief"]
            r_ch = [f for f in ref.get("faits", []) if f.get("chiffre")]
            refm = {"valide": bool(ref.get("faits")), "chiffres": len(r_ch),
                    "non_retrouves": sum(f.get("statut") == "chiffre non retrouvé dans la source" for f in r_ch)}
            res.append({"url": c["url"], "duree": round(duree), "tel": tel, "ref": refm, "brief": ctl})
            print(f"{i:2d} {c['media'][:22]:22s} {duree:5.0f} s  grille {'ok' if tel['valide'] else 'NON'}  "
                  f"faits {tel['faits']}  chiffres non retrouvés {tel['non_retrouves']}/{tel['chiffres']}  "
                  f"recopies retirées {tel['retires_recopie']}", flush=True)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=30)
        except Exception:
            srv.kill()
    lus = [r for r in res if not r.get("illisible")]
    tel = [r["tel"] for r in lus]
    ref = [r["ref"] for r in lus if "ref" in r]
    part = lambda L: sum(x["non_retrouves"] for x in L) / max(1, sum(x["chiffres"] for x in L))
    durees = [r["duree"] for r in lus if "duree" in r]
    bilan = {"modele": modele, "articles_lus": len(lus), "illisibles": len(res) - len(lus),
             "grilles_valides": sum(x["valide"] for x in tel), "ref_grilles_valides": sum(x["valide"] for x in ref),
             "part_non_retrouves": round(part(tel), 3), "ref_part_non_retrouves": round(part(ref), 3),
             "retires_recopie": sum(x["retires_recopie"] for x in tel),
             "duree_mediane_s": round(statistics.median(durees)) if durees else None}
    print("\nBILAN : " + json.dumps(bilan, ensure_ascii=False), flush=True)
    with open(f"brief-telephone{'-depuis-' + str(depuis) if depuis > 1 else ''}.json", "w", encoding="utf-8") as h:
        json.dump({"bilan": bilan, "cas": res}, h, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv))
