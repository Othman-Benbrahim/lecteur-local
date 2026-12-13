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
    L = sorted(M.glob(f"*{taille}*Q4_0.gguf"))
    return L[0] if L else None


def llama(taille: str, prompt: Path, n: int) -> tuple[float, str]:
    return chrono(["llama-cli", "-m", str(gguf(taille)), "-f", str(prompt), "-n", str(n), "-t", "4", "-no-cnv",
                   "--no-warmup", "-c", "1024", "--temp", "0"])


def jetons(sortie: str) -> tuple[int | None, int | None]:
    """Mots-unités lus et écrits, d'après les temps affichés par llama.cpp."""
    lu = re.search(r"prompt eval time\s*=.*?/\s*(\d+)\s*tokens", sortie)
    ecrit = re.search(r"\beval time\s*=.*?/\s*(\d+)\s*runs", sortie)
    return (int(lu.group(1)) if lu else None), (int(ecrit.group(1)) if ecrit else None)


def mesure(nom, f, taille) -> dict:
    t0, _ = f(taille, COURT, 1)
    t1, _ = f(taille, LONG, 1)
    t2, s2 = f(taille, LONG, N)
    return {"moteur": nom, "t0": t0, "t1": t1, "t2": t2, "sortie": s2}


def principal() -> int:
    COURT.write_text("Bonjour\n", encoding="utf-8")
    if not DEMO.exists():
        print("llm_demo absent : lancer d'abord test_mnn.sh")
        return 1
    for taille in sys.argv[1:] or ["1.7B", "4B"]:
        if not gguf(taille) or not (M / f"mnn/Qwen3-{taille}-MNN/config.json").exists():
            print(f"Qwen3 {taille} : un des deux modèles manque, sauté")
            continue
        print(f"\n== Qwen3 {taille} (4 cœurs) — quelques minutes", flush=True)
        L = mesure("llama.cpp Q4_0", llama, taille)
        lu, ecrit = jetons(L["sortie"])
        if not lu:
            print("llama.cpp n'a pas affiché ses temps : photo pour Claude")
            print(L["sortie"][-800:])
            continue
        R = [L, mesure("MNN 4 bits", mnn, taille)]
        for x in R:
            lecture = lu / max(x["t1"] - x["t0"], 1e-6)
            ecriture = (ecrit or N - 1) / max(x["t2"] - x["t1"], 1e-6)
            print(f"{x['moteur']:16s} chargement {x['t0']:5.1f} s · lecture {lecture:6.1f} · écriture {ecriture:5.1f} "
                  f"mots-unités/s", flush=True)
        print(f"(texte : {lu} mots-unités ; écrits : {ecrit})")
    print("\n== Terminé. Photo de cet écran pour Claude.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
