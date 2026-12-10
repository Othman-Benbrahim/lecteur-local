#!/data/data/com.termux/files/usr/bin/bash
# Essai d'extraction « à la LangExtract » (2026-12-08) : voir essai_extraction.py. Modèles Q4_0 déjà téléchargés par le
# test de vitesse (~/modeles). Résultat à l'écran et dans ~/essai-extraction.txt (fiches et scores, pas le texte).
set -u
termux-wake-lock 2>/dev/null || true
command -v llama-server >/dev/null || pkg install -y llama-cpp
shopt -s nullglob nocaseglob
M=("$HOME"/modeles/*Q4_0.gguf)
[ ${#M[@]} -gt 0 ] || { echo "aucun modèle Q4_0 dans ~/modeles : lance d'abord le test de vitesse Q4_0"; exit 1; }
D="$(mktemp -d)"
curl -sL https://raw.githubusercontent.com/Othman-Benbrahim/lecteur-local/main/telephone/essai_extraction.py -o "$D/e.py"
python "$D/e.py" "${M[@]}" 2>&1 | tee "$HOME/essai-extraction.txt"
rm -rf "$D"
echo "== Terminé. Envoie une photo de cet écran à Claude."
