#!/data/data/com.termux/files/usr/bin/bash
# Test de vitesse de MNN (moteur d'Alibaba pour mobiles) sur le Honor 100 (2026-12-13, demande de l'auteur : « le test
# de l'IA sur honor »). Comparaison avec la mesure llama.cpp du 2026-12-08 (Qwen3 4B Q4_0, 4 cœurs : lecture 40,4,
# écriture 7,4 mots-unités par seconde). Rien n'est installé en tâche de fond, rien n'est envoyé nulle part.
#   1. compile MNN avec le module LLM (paquets Termux : git, cmake, clang ; 15 à 40 minutes la première fois) ;
#   2. télécharge les modèles Qwen3 1,7 B et 4 B déjà convertis par l'équipe MNN (Hugging Face, taobao-mnn,
#      compression 4 bits, licence Apache 2.0) dans ~/modeles/mnn ;
#   3. mesure la lecture d'un texte d'environ 256 mots-unités et l'écriture de 64, sur 4 cœurs, 2 fois chacun ;
#      note la température avant et après.
# Résultat : à l'écran et dans ~/test-mnn.txt. Relancer est sans risque : ce qui est déjà fait est sauté.
set -u
TAILLES="${TAILLES:-1.7B 4B}"
SORTIE="$HOME/test-mnn.txt"
MNN="$HOME/MNN"
DEMO="$MNN/build/llm_demo"
mkdir -p "$HOME/modeles/mnn"
termux-wake-lock 2>/dev/null || true
exec > >(tee "$SORTIE") 2>&1

echo "== 1. MNN"
if [ ! -x "$DEMO" ]; then
  pkg install -y git cmake clang python >/dev/null 2>&1 || pkg install -y git cmake clang python
  [ -d "$MNN" ] || git clone --depth 1 https://github.com/alibaba/MNN.git "$MNN" || { echo "clonage impossible : envoie cette page à Claude"; exit 1; }
  (cd "$MNN" && ./schema/generate.sh >/dev/null 2>&1)
  cmake -S "$MNN" -B "$MNN/build" -DCMAKE_BUILD_TYPE=Release -DMNN_BUILD_LLM=ON -DMNN_LOW_MEMORY=ON \
        -DMNN_SUPPORT_TRANSFORMER_FUSE=ON -DMNN_ARM82=ON -DMNN_KLEIDIAI=ON >/dev/null \
    || cmake -S "$MNN" -B "$MNN/build" -DCMAKE_BUILD_TYPE=Release -DMNN_BUILD_LLM=ON -DMNN_LOW_MEMORY=ON \
        -DMNN_SUPPORT_TRANSFORMER_FUSE=ON -DMNN_ARM82=ON >/dev/null
  echo "compilation (longue la première fois)…"
  cmake --build "$MNN/build" --target llm_demo -j4 2>&1 | tail -3
fi
[ -x "$DEMO" ] || { echo "llm_demo introuvable après compilation : envoie cette page à Claude"; exit 1; }

echo "== 2. modèles"
TAILLES="$TAILLES" python - "$HOME/modeles/mnn" <<'PY'
import os, sys
from huggingface_hub import snapshot_download
dest = sys.argv[1]
for t in os.environ["TAILLES"].split():
    depot = f"taobao-mnn/Qwen3-{t}-MNN"
    try:
        p = snapshot_download(depot, local_dir=os.path.join(dest, f"Qwen3-{t}-MNN"), token=False)
        print(f"{depot} : prêt ({p})", flush=True)
    except Exception as e:
        print(f"{depot} : inaccessible ({type(e).__name__})", flush=True)
PY

# texte d'environ 256 mots-unités (extrait de domaine public : la Déclaration des droits de l'homme, 1789)
PROMPT="$HOME/modeles/mnn/prompt-256.txt"
python - "$PROMPT" <<'PY'
import sys
t = ("Les Représentants du Peuple Français, constitués en Assemblée Nationale, considérant que l'ignorance, l'oubli ou "
     "le mépris des droits de l'Homme sont les seules causes des malheurs publics et de la corruption des Gouvernements, "
     "ont résolu d'exposer, dans une Déclaration solennelle, les droits naturels, inaliénables et sacrés de l'Homme, afin "
     "que cette Déclaration, constamment présente à tous les Membres du corps social, leur rappelle sans cesse leurs "
     "droits et leurs devoirs ; afin que les actes du pouvoir législatif, et ceux du pouvoir exécutif, pouvant être à "
     "chaque instant comparés avec le but de toute institution politique, en soient plus respectés ; afin que les "
     "réclamations des citoyens, fondées désormais sur des principes simples et incontestables, tournent toujours au "
     "maintien de la Constitution et au bonheur de tous. Article premier. Les hommes naissent et demeurent libres et "
     "égaux en droits. Les distinctions sociales ne peuvent être fondées que sur l'utilité commune. Article 2. Le but de "
     "toute association politique est la conservation des droits naturels et imprescriptibles de l'Homme. Ces droits "
     "sont la liberté, la propriété, la sûreté, et la résistance à l'oppression. ")
open(sys.argv[1], "w", encoding="utf-8").write(t + "Résume ce texte en une phrase.\n")
PY

temp() { termux-battery-status 2>/dev/null | python -c "import sys,json; d=json.load(sys.stdin); print(f\"{d.get('temperature', '?'):.1f} °C, batterie {d.get('percentage', '?')} %\")" 2>/dev/null || echo "?"; }

echo "== 3. mesures (quelques minutes ; le téléphone va chauffer un peu, c'est normal)"
echo "température avant : $(temp)"
for t in $TAILLES; do
  d="$HOME/modeles/mnn/Qwen3-$t-MNN"
  [ -f "$d/config.json" ] || { echo "Qwen3 $t : modèle absent, sauté"; continue; }
  # copie de la configuration : 4 cœurs, 64 mots-unités écrits au plus, sans « réflexion » (comme llama-bench)
  python - "$d/config.json" "$d/config-banc.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))
c.update({"thread_num": 4, "max_new_tokens": 64, "precision": "low", "memory": "low"})
c.setdefault("jinja", {}).setdefault("context", {})["enable_thinking"] = False
json.dump(c, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
PY
  for r in 1 2; do
    echo
    echo "-- Qwen3 $t (MNN, 4 bits, 4 cœurs), essai $r"
    "$DEMO" "$d/config-banc.json" "$PROMPT" 2>&1 | grep -iE "tokens num|speed|prefill|decode|error|erreur" || echo "échec de la mesure"
  done
done
echo
echo "température après : $(temp)"
echo "mémoire : $(free -h 2>/dev/null | awk '/Mem/{print $3" utilisés sur "$2}')"
echo "Rappel llama.cpp (8/12, Q4_0, 4 cœurs) : Qwen3 1,7 B lecture 102,9 / écriture 15,8 ; Qwen3 4 B lecture 40,4 / écriture 7,4"
echo "== Terminé. Envoie une photo de cet écran à Claude (résultat aussi dans $SORTIE)."
