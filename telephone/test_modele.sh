#!/data/data/com.termux/files/usr/bin/bash
# Test de vitesse d'un petit modèle de langue sur le téléphone (2026-12-08, demande de l'auteur).
# Rien n'est installé en tâche de fond, rien n'est envoyé nulle part : on mesure seulement.
#   1. installe llama.cpp (paquet officiel de Termux) ;
#   2. télécharge deux modèles publics (Qwen3 1,7 et 4 milliards de paramètres, compressés en 4 bits, dépôts
#      ggml-org de Hugging Face, sans clé) dans ~/modeles : environ 1,1 Go et 2,5 Go ;
#   3. mesure, pour chacun, la vitesse de lecture d'un texte (« pp ») et d'écriture (« tg »), en mots-unités par
#      seconde, avec 4 puis 6 cœurs ; note la température de la batterie avant et après.
# Résultat : à l'écran et dans ~/test-modele.txt.
set -u
SORTIE="$HOME/test-modele.txt"
mkdir -p "$HOME/modeles"
termux-wake-lock 2>/dev/null || true
exec > >(tee "$SORTIE") 2>&1

echo "== 1. llama.cpp"
pkg install -y llama-cpp >/dev/null 2>&1 || pkg install -y llama-cpp
command -v llama-bench >/dev/null || { echo "llama-bench introuvable après installation : envoie cette page à Claude"; exit 1; }

echo "== 2. modèles"
python - "$HOME/modeles" <<'PY'
import sys
from huggingface_hub import HfApi, hf_hub_download
dest = sys.argv[1]
api = HfApi()
for depot in ("ggml-org/Qwen3-1.7B-GGUF", "ggml-org/Qwen3-4B-GGUF"):
    fichiers = [f for f in api.list_repo_files(depot, token=False) if f.endswith(".gguf")]
    choix = next((f for q in ("Q4_K_M", "Q4_0", "Q8_0") for f in fichiers if q in f), None)
    if not choix:
        print(f"{depot} : aucun fichier trouvé ({fichiers})")
        continue
    print(f"{depot} : {choix}", flush=True)
    hf_hub_download(depot, choix, local_dir=dest, token=False)
PY

temp() { termux-battery-status 2>/dev/null | python -c "import sys,json; d=json.load(sys.stdin); print(f\"{d.get('temperature', '?'):.1f} °C, batterie {d.get('percentage', '?')} %\")" 2>/dev/null || echo "?"; }

echo "== 3. mesures (quelques minutes ; le téléphone va chauffer un peu, c'est normal)"
echo "température avant : $(temp)"
for m in "$HOME"/modeles/*.gguf; do
  echo
  echo "-- $(basename "$m") ($(du -h "$m" | cut -f1))"
  llama-bench -m "$m" -p 256 -n 64 -t 4,6 -r 2 2>&1 | grep -E '^\|' || echo "échec de la mesure"
done
echo
echo "température après : $(temp)"
echo "mémoire : $(free -h 2>/dev/null | awk '/Mem/{print $3" utilisés sur "$2}')"
echo "== Terminé. Envoie une photo de cet écran à Claude (résultat aussi dans ~/test-modele.txt)."
