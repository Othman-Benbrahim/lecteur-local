#!/data/data/com.termux/files/usr/bin/bash
# Brief sur le téléphone (préenregistrement du 2026-12-09) : 20 articles, modèle choisi par la règle préenregistrée.
# TAILLE=8B (ou 14B, 4B) : modèle Qwen3 Q4_0 déjà présent dans ~/modeles (test de vitesse). Résultat à l'écran,
# dans ~/brief-telephone.txt et ~/brief-telephone.json (briefs contrôlés et mesures ; jamais le texte des articles).
set -u
TAILLE="${TAILLE:?indique TAILLE=8B, 14B ou 4B}"
termux-wake-lock 2>/dev/null || true
shopt -s nullglob nocaseglob
M=("$HOME"/modeles/*-"$TAILLE"-*Q4_0.gguf)
[ ${#M[@]} -gt 0 ] || { echo "modèle $TAILLE Q4_0 absent de ~/modeles : lance d'abord le test de vitesse"; exit 1; }
D="$(mktemp -d)"
R=https://raw.githubusercontent.com/Othman-Benbrahim
curl -sfL "$R/lecteur-local/main/telephone/brief_telephone.py" -o "$D/b.py" || { echo "script introuvable"; exit 1; }
curl -sfL "$R/metac-bot-template/main/brief.py" -o "$D/brief.py" || { echo "brief.py introuvable"; exit 1; }
curl -sfL "$R/metac-bot-template/main/registre/brief-telephone-echantillon.json" -o "$D/ech.json" \
  || { echo "échantillon pas encore publié"; exit 1; }
cd "$HOME"
DEPUIS="${DEPUIS:-1}" python "$D/b.py" "$D/ech.json" "$D/brief.py" "${M[0]}" 2>&1 \
  | tee "$HOME/brief-telephone${DEPUIS:+-depuis-$DEPUIS}.txt"
rm -rf "$D"
echo "== Terminé. Envoie une photo de la ligne BILAN à Claude."
