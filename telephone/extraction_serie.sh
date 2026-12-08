#!/data/data/com.termux/files/usr/bin/bash
# Série préenregistrée (2026-12-08) : 20 communiqués tirés au sort (Fed, BCE, Banque d'Angleterre, Banque du Canada).
# Voir extraction_serie.py. Qwen3 4 B d'abord (modèle jugé), puis 1,7 B. Résultat à l'écran, dans
# ~/extraction-serie.txt et ~/extraction-serie.json (fiches et scores, jamais le texte des communiqués).
set -u
termux-wake-lock 2>/dev/null || true
command -v llama-server >/dev/null || pkg install -y llama-cpp
shopt -s nullglob nocaseglob
M=("$HOME"/modeles/*4B*Q4_0.gguf "$HOME"/modeles/*1.7B*Q4_0.gguf)
[ ${#M[@]} -gt 0 ] || { echo "aucun modèle Q4_0 dans ~/modeles : lance d'abord le test de vitesse Q4_0"; exit 1; }
D="$(mktemp -d)"
B=https://raw.githubusercontent.com/Othman-Benbrahim
curl -sfL "$B/lecteur-local/main/telephone/extraction_serie.py" -o "$D/e.py" || { echo "script introuvable"; exit 1; }
curl -sfL "$B/metac-bot-template/main/registre/extraction-tirage.csv" -o "$D/tirage.csv" || { echo "tirage pas encore publié"; exit 1; }
cd "$HOME"
python "$D/e.py" "$D/tirage.csv" "${M[@]}" 2>&1 | tee "$HOME/extraction-serie.txt"
rm -rf "$D"
echo "== Terminé. Envoie des photos de cet écran à Claude (ou : cat ~/extraction-serie.json)."
