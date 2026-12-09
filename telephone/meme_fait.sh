#!/data/data/com.termux/files/usr/bin/bash
# « Même fait ? » jugé par le téléphone (préenregistrement du 2026-12-09) : 23 paires, Qwen3 14 B. Environ 5 minutes.
set -u
termux-wake-lock 2>/dev/null || true
shopt -s nullglob nocaseglob
M=("$HOME"/modeles/*-14B-*Q4_0.gguf)
[ ${#M[@]} -gt 0 ] || { echo "modèle 14B Q4_0 absent de ~/modeles"; exit 1; }
D="$(mktemp -d)"; R=https://raw.githubusercontent.com/Othman-Benbrahim
curl -sfL "$R/lecteur-local/main/telephone/meme_fait.py" -o "$D/m.py" \
  && curl -sfL "$R/lecteur-local/main/telephone/brief_telephone.py" -o "$D/brief_telephone.py" \
  && curl -sfL "$R/metac-bot-template/main/registre/evenements-paires.json" -o "$D/p.json" \
  && curl -sfL "$R/metac-bot-template/main/registre/evenements-seuil.json" -o "$D/s.json" || { echo "téléchargement impossible"; exit 1; }
cd "$HOME"; python "$D/m.py" "$D/p.json" "$D/s.json" "${M[0]}" 2>&1 | tee "$HOME/meme-fait.txt"
rm -rf "$D"; echo "== Terminé. Envoie une photo de la ligne BILAN à Claude."
