#!/data/data/com.termux/files/usr/bin/bash
# Test de vitesse d'un petit modèle de langue sur le téléphone (2026-12-08, demande de l'auteur).
# Rien n'est installé en tâche de fond, rien n'est envoyé nulle part : on mesure seulement.
#   1. installe llama.cpp (paquet officiel de Termux) ;
#   2. télécharge deux modèles publics (Qwen3 1,7 et 4 milliards de paramètres) dans ~/modeles, dans la compression
#      choisie : QUANT=Q4_K_M (par défaut) ou QUANT=Q4_0 (chemin de calcul accéléré des puces ARM, à vérifier) ;
#      dépôts essayés dans l'ordre : ggml-org, unsloth, bartowski (Hugging Face, sans clé) ;
#   3. mesure la vitesse de lecture d'un texte (« pp ») et d'écriture (« tg »), en mots-unités par seconde
#      (4 cœurs ; avec Q4_K_M, 4 puis 6 cœurs) ; note la température de la batterie avant et après.
# Résultat : à l'écran et dans ~/test-modele-<QUANT>.txt.
set -u
QUANT="${QUANT:-Q4_K_M}"
TAILLES="${TAILLES:-1.7B 4B}"      # 2026-12-09 : TAILLES="8B 14B" pour les modèles plus gros (16 Go de mémoire)
SORTIE="$HOME/test-modele-$QUANT.txt"
mkdir -p "$HOME/modeles"
termux-wake-lock 2>/dev/null || true
exec > >(tee "$SORTIE") 2>&1

echo "== 1. llama.cpp"
command -v llama-bench >/dev/null || pkg install -y llama-cpp >/dev/null 2>&1 || pkg install -y llama-cpp
command -v llama-bench >/dev/null || { echo "llama-bench introuvable après installation : envoie cette page à Claude"; exit 1; }

echo "== 2. modèles ($QUANT)"
QUANT="$QUANT" TAILLES="$TAILLES" python - "$HOME/modeles" <<'PY'
import os, re, sys
from huggingface_hub import HfApi, hf_hub_download
dest, q = sys.argv[1], os.environ["QUANT"]
api = HfApi()
motif = re.compile(rf"[-_.]{re.escape(q)}\.gguf$", re.I)       # Q4_0 exactement, pas Q4_0_4_8 ni Q4_K_M
for taille in os.environ["TAILLES"].split():
    trouve = False
    for depot in (f"ggml-org/Qwen3-{taille}-GGUF", f"unsloth/Qwen3-{taille}-GGUF", f"bartowski/Qwen_Qwen3-{taille}-GGUF"):
        try:
            fichiers = [f for f in api.list_repo_files(depot, token=False) if motif.search(f)]
        except Exception as e:
            print(f"{depot} : inaccessible ({type(e).__name__})")
            continue
        if fichiers:
            f = sorted(fichiers, key=len)[0]
            print(f"{depot} : {f}", flush=True)
            hf_hub_download(depot, f, local_dir=dest, token=False)
            trouve = True
            break
    if not trouve:
        print(f"Qwen3 {taille} : aucun fichier {q} trouvé")
PY

temp() { termux-battery-status 2>/dev/null | python -c "import sys,json; d=json.load(sys.stdin); print(f\"{d.get('temperature', '?'):.1f} °C, batterie {d.get('percentage', '?')} %\")" 2>/dev/null || echo "?"; }
COEURS=4; [ "$QUANT" = "Q4_K_M" ] && COEURS=4,6

echo "== 3. mesures (quelques minutes ; le téléphone va chauffer un peu, c'est normal)"
echo "température avant : $(temp)"
shopt -s nullglob nocaseglob
n=0
for t in $TAILLES; do for m in "$HOME"/modeles/*-"$t"-*"$QUANT".gguf; do
  n=$((n + 1))
  echo
  echo "-- $(basename "$m") ($(du -h "$m" | cut -f1))"
  llama-bench -m "$m" -p 256 -n 64 -t "$COEURS" -r 2 2>&1 | grep -E '^\|' || echo "échec de la mesure"
done; done
[ "$n" -eq 0 ] && echo "aucun modèle $QUANT téléchargé : rien à mesurer"
echo
echo "température après : $(temp)"
echo "mémoire : $(free -h 2>/dev/null | awk '/Mem/{print $3" utilisés sur "$2}')"
echo "== Terminé. Envoie une photo de cet écran à Claude (résultat aussi dans $SORTIE)."
