#!/data/data/com.termux/files/usr/bin/bash
# Installation du téléphone serveur (second nœud hors du cloud), 2026-12-07, accord de l'auteur à 0 h 44.
# Une seule commande à coller dans Termux (voir docs/tel.html). Ce script :
#   1. installe les outils (Python, git, Termux:API) ;
#   2. récupère les scripts du téléphone (ce dossier du dépôt public lecteur-local, rien d'autre) ;
#   3. demande UNE fois la clé Hugging Face en lecture seule, la range dans ~/.secrets/hf (lisible par Termux seul)
#      et vérifie qu'elle marche ;
#   4. programme le réveil (toutes les heures ; le travail réel ne se fait qu'une fois par nuit, voir nuit.sh) ;
#   5. lance une première fois la tâche de nuit.
# Aucun secret dans ce fichier ni dans le dépôt. Relançable sans risque.
set -u
DEPOT="https://github.com/Othman-Benbrahim/lecteur-local"
NOEUD="$HOME/noeud"
CLE="$HOME/.secrets/hf"
SAUVEGARDE_HF="othman-benbrahim/alphabet-sauvegarde"

dire() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }

case "${PREFIX:-}" in *com.termux*) ;; *) echo "Ce script est fait pour Termux sur Android."; exit 1 ;; esac

dire "1/5 Outils (quelques minutes)"
apt-get update -y >/dev/null 2>&1 || pkg update -y
apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade >/dev/null 2>&1 || true
pkg install -y python git termux-api >/dev/null 2>&1 || pkg install -y python git termux-api
python -c "import huggingface_hub" 2>/dev/null || pip install -q huggingface_hub==0.26.2
python -c "import huggingface_hub; print('huggingface_hub', huggingface_hub.__version__)" || { echo "Échec de l'installation de huggingface_hub : envoie une photo de l'écran à Claude."; exit 1; }

dire "2/5 Scripts du téléphone"
if [ -d "$NOEUD/.git" ]; then
  git -C "$NOEUD" pull -q --ff-only || true
else
  git clone -q --depth 1 --filter=blob:none --sparse "$DEPOT" "$NOEUD" && git -C "$NOEUD" sparse-checkout set telephone
fi
[ -f "$NOEUD/telephone/nuit.sh" ] || { echo "Scripts introuvables : envoie une photo de l'écran à Claude."; exit 1; }
git -C "$NOEUD" config core.fileMode false   # 2026-12-10 : le chmod ci-dessous ne doit plus bloquer les « git pull »
chmod +x "$NOEUD"/telephone/*.sh

dire "3/5 Clé Hugging Face (lecture seule)"
mkdir -p "$HOME/.secrets" && chmod 700 "$HOME/.secrets"
cle_ok() { [ -f "$CLE" ] && (. "$CLE" && python - <<'PY' 2>/dev/null
from huggingface_hub import whoami
print("  clé acceptée pour :", whoami()["name"])
PY
); }
essais=0
until cle_ok; do
  essais=$((essais + 1))
  [ "$essais" -gt 3 ] && { echo "Clé refusée trois fois : crée une nouvelle clé (type Read) et relance cette commande."; exit 1; }
  echo "Colle ta clé Hugging Face (elle commence par hf_), puis Entrée. Rien ne s'affiche pendant la saisie."
  IFS= read -rs -p "Clé : " T </dev/tty; echo
  T=$(printf '%s' "$T" | tr -d '[:space:]')
  case "$T" in hf_*) printf 'export HF_TOKEN=%s\nexport HF_SAUVEGARDE=%s\n' "$T" "$SAUVEGARDE_HF" > "$CLE"; chmod 600 "$CLE" ;;
               *) echo "  Ce n'est pas une clé Hugging Face (elle doit commencer par hf_)." ;; esac
  unset T
done

dire "4/5 Réveil programmé"
termux-job-scheduler --cancel-all >/dev/null 2>&1 || true
if termux-job-scheduler --job-id 1 --script "$NOEUD/telephone/nuit.sh" --period-ms 900000 --persisted true \
     >/dev/null 2>&1; then
  # 2026-12-09 : sans « --network any » (le réveil doit aussi avoir lieu quand le Wi-Fi a décroché, pour le rebrancher)
  echo "  Réveil toutes les 15 minutes (Wi-Fi vérifié à chaque fois ; le travail ne se fait qu'une fois par nuit)."
else
  echo "  Le réveil n'a pas pu être programmé : vérifie que l'application Termux:API est installée (F-Droid)."
fi

dire "5/5 Première sauvegarde (environ 500 Mo, quelques minutes)"
if FORCER=1 JOURNAL=- bash "$NOEUD/telephone/nuit.sh"; then
  echo
  cat "$HOME/noeud-etat.txt" 2>/dev/null
  dire "Terminé. Le téléphone se débrouille seul désormais."
else
  dire "La première sauvegarde a échoué : envoie une photo de l'écran à Claude (relancer cette commande ne pose aucun problème)."
fi
