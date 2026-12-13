"""Vitesse de MNN contre llama.cpp sur le même texte, mesurée de la même façon (2026-12-13). Le llm_demo de MNN
compilé sur le Honor n'affiche pas ses vitesses : on chronomètre donc les deux moteurs nous-mêmes.

Pour chaque modèle (Qwen3 1,7 B et 4 B) et chaque moteur, trois passages chronométrés :
  t0 = chargement + mot « Bonjour », 1 mot-unité écrit ;
  t1 = chargement + texte long, 1 mot-unité écrit ;
  t2 = chargement + texte long, 65 mots-unités écrits.
Lecture = mots-unités du texte / (t1 − t0) ; écriture = mots-unités écrits / (t2 − t1). Le nombre de mots-unités du
texte et du texte écrit est celui que compte llama.cpp (même famille de modèle, même découpage).
4 cœurs, sans « réflexion ». Rien n'est envoyé nulle part.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

H = Path.home()
DEMO = H / "MNN/build/llm_demo"
M = H / "modeles"
LONG = M / "mnn/prompt-256.txt"
COURT = M / "mnn/prompt-court.txt"
N = 65


def chrono(cmd: list[str]) -> tuple[float, str]:
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    return time.time() - t, r.stdout + r.stderr


def mnn(taille: str, prompt: Path, n: int) -> tuple[float, str]:
    d = M / f"mnn/Qwen3-{taille}-MNN"
    c = json.loads((d / "config.json").read_text(encoding="utf-8"))
    c.update({"thread_num": 4, "max_new_tokens": n, "precision": "low", "memory": "low"})
    c.setdefault("jinja", {}).setdefault("context", {})["enable_thinking"] = False
    f = d / "config-vitesse.json"
    f.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return chrono([str(DEMO), str(f), str(prompt)])


def gguf(taille: str) -> Path | None:
    L = sorted(M.glob(f"*-{taille}-*Q4_0.gguf"))     # « -4B- » : ne pas prendre le 14B
    return L[0] if L else None


def llama_serveur(taille: str) -> dict:
    """llama.cpp (llama-server, comme essai_extraction) : le serveur donne lui-même le nombre de mots-unités et ses
    vitesses (le llama-cli récent n'accepte plus le mode non interactif)."""
    import urllib.request
    p = subprocess.Popen(["llama-server", "-m", str(gguf(taille)), "-t", "4", "-c", "2048", "--port", "8099",
                          "--host", "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def post(chemin, d):
        r = urllib.request.Request("http://127.0.0.1:8099" + chemin, data=json.dumps(d).encode(),
                                   headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(r, timeout=900).read())
    try:
        t = time.time()
        while time.time() - t < 300:
            try:
                urllib.request.urlopen("http://127.0.0.1:8099/health", timeout=5)
                break
            except Exception:
                time.sleep(2)
        charge = time.time() - t
        texte = LONG.read_text(encoding="utf-8")
        lu = len(post("/tokenize", {"content": texte})["tokens"])
        post("/completion", {"prompt": "Bonjour", "n_predict": 1})                       # échauffement
        r = post("/completion", {"prompt": texte, "n_predict": N - 1, "cache_prompt": False, "temperature": 0,
                                 "ignore_eos": True})
        tm = r.get("timings") or {}
        return {"lu": lu, "chargement": charge, "lecture": tm.get("prompt_per_second"),
                "ecriture": tm.get("predicted_per_second"), "ecrit": tm.get("predicted_n")}
    finally:
        p.terminate()
        try:
            p.wait(timeout=20)
        except Exception:
            p.kill()


def mesure(nom, f, taille) -> dict:
    t0, _ = f(taille, COURT, 1)
    t1, _ = f(taille, LONG, 1)
    t2, s2 = f(taille, LONG, N)
    return {"moteur": nom, "t0": t0, "t1": t1, "t2": t2, "sortie": s2}


def principal() -> int:
    COURT.write_text("Bonjour\n", encoding="utf-8")
    if LONG.exists():          # consigne qui fait écrire longtemps (sinon MNN s'arrête tôt et l'écriture est faussée)
        LONG.write_text(LONG.read_text(encoding="utf-8").replace("Résume ce texte en une phrase.",
                                                                   "Recopie ce texte mot pour mot, en entier."),
                        encoding="utf-8")
    if not DEMO.exists():
        print("llm_demo absent : lancer d'abord test_mnn.sh")
        return 1
    for taille in sys.argv[1:] or ["1.7B", "4B"]:
        if not gguf(taille) or not (M / f"mnn/Qwen3-{taille}-MNN/config.json").exists():
            print(f"Qwen3 {taille} : un des deux modèles manque, sauté")
            continue
        print(f"\n== Qwen3 {taille} (4 cœurs) — quelques minutes", flush=True)
        L = llama_serveur(taille)
        if not L.get("lecture"):
            print("llama.cpp n'a pas donné ses vitesses : photo pour Claude")
            continue
        lu = L["lu"]
        print(f"{'llama.cpp Q4_0':16s} chargement {L['chargement']:5.1f} s · lecture {L['lecture']:6.1f} · écriture "
              f"{L['ecriture']:5.1f} mots-unités/s", flush=True)
        x = mesure("MNN 4 bits", mnn, taille)
        lecture = lu / max(x["t1"] - x["t0"], 1e-6)
        ecriture = (N - 1) / max(x["t2"] - x["t1"], 1e-6)
        print(f"{'MNN 4 bits':16s} chargement {x['t0']:5.1f} s · lecture {lecture:6.1f} · écriture {ecriture:5.1f} "
              f"mots-unités/s (chronométré ; si MNN s'arrête avant {N} mots-unités, l'écriture est sous-estimée)", flush=True)
        ecrit = L["ecrit"]
        print(f"(texte : {lu} mots-unités ; écrits : {ecrit})")
    print("\n== Terminé. Photo de cet écran pour Claude.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
