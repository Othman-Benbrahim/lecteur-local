"""« Même fait ? » jugé par le téléphone (préenregistrement metac-bot-template/preenregistrements/meme-fait-telephone.md,
2026-12-09). Les 30 paires de titres du 7 déc. et les réponses de l'auteur ; compare le modèle local à l'auteur.

    python meme_fait.py PAIRES.json SEUIL.json MODELE.gguf
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, __import__("os").path.dirname(__file__))
import brief_telephone as bt  # noqa: E402  (attendre, PORT)

CONSIGNE = ("You judge whether two news headlines report the same specific event (the same fact at the same moment), "
            "not merely the same topic or the same actors. Answer with exactly one word: OUI if they report the same "
            "event, NON otherwise.")


def juger(a: str, b: str) -> tuple[str, float]:
    corps = {"messages": [{"role": "system", "content": CONSIGNE},
                          {"role": "user", "content": f"Titre A : {a}\nTitre B : {b}"}],
             "temperature": 0, "max_tokens": 3, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(f"http://127.0.0.1:{bt.PORT}/v1/chat/completions", data=json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        rep = json.loads(r.read())["choices"][0]["message"]["content"] or ""
    mot = (rep.strip().split() or [""])[0].strip(".,:;!*\"'").upper()
    return {"OUI": "O", "NON": "N"}.get(mot, "invalide"), time.time() - t0


def principal(argv: list[str]) -> int:
    paires = json.load(open(argv[1], encoding="utf-8"))["paires"]
    reponses = [c for c in json.load(open(argv[2], encoding="utf-8"))["reponses"].upper() if c in "ON?"]
    srv = subprocess.Popen(["llama-server", "-m", argv[3], "--jinja", "-t", "4", "-c", "2048", "--port", str(bt.PORT)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    res = []
    try:
        if not bt.attendre():
            print("le modèle n'a pas démarré")
            return 1
        for p, v in zip(paires, reponses):
            if v == "?":
                continue
            m, d = juger(p["titre_a"], p["titre_b"])
            ok = m == v
            res.append({"n": p["n"], "auteur": v, "modele": m, "accord": ok, "cos": p["cos"]})
            print(f"{p['n']:2d} cos {p['cos']:.2f}  auteur {v}  modèle {m:8s} {'accord' if ok else 'DÉSACCORD'}  {d:.0f} s",
                  flush=True)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=30)
        except Exception:
            srv.kill()
    acc = sum(r["accord"] for r in res)
    faux_o = sum(r["modele"] == "O" and r["auteur"] == "N" for r in res)
    bilan = {"paires": len(res), "accords": acc, "faux_meme_fait": faux_o,
             "invalides": sum(r["modele"] == "invalide" for r in res),
             "critere_1": acc >= 20, "critere_2": faux_o <= 1}
    print("\nBILAN : " + json.dumps(bilan, ensure_ascii=False), flush=True)
    with open("meme-fait.json", "w", encoding="utf-8") as h:
        json.dump({"bilan": bilan, "paires": res}, h, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv))
