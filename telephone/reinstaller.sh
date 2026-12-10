#!/data/data/com.termux/files/usr/bin/bash
# Réinstallation complète du téléphone après la remise à zéro de Termux (2026-12-10, 18 h 40). Une seule commande
# (docs/tel.html) ; relançable sans risque. Elle enchaîne :
#   1. l'installation de base (installer.sh : outils, scripts, clé Hugging Face en lecture, réveil, sauvegarde) ;
#   2. la clé de dépôt des briefs (nouvelle : l'ancienne a disparu avec Termux) et son envoi à ntfy (partie publique) ;
#   3. llama.cpp et le modèle Qwen3 14B Q4_0 (≈ 8,5 Go, en Wi-Fi) pour le relais des briefs ;
#   4. le bilan : ce qui marche, ce qui reste à faire sur le PC.
# La partie privée de la clé ne quitte jamais le téléphone. Aucun secret dans ce fichier.
set -u
dire() { printf '\n\033[1;35m#### %s\033[0m\n' "$*"; }
BRUT="https://raw.githubusercontent.com/Othman-Benbrahim/lecteur-local/main/telephone"

dire "A. Installation de base (outils, scripts, clé Hugging Face, réveil, sauvegarde)"
curl -sL "$BRUT/installer.sh" | bash

dire "B. Clé de dépôt des briefs"
pkg install -y openssh >/dev/null 2>&1 || pkg install -y openssh
mkdir -p ~/.ssh && chmod 700 ~/.ssh
[ -f ~/.ssh/cle_briefs ] || ssh-keygen -q -t ed25519 -N "" -C honor-briefs -f ~/.ssh/cle_briefs
printf 'Host github-briefs\n  HostName github.com\n  User git\n  IdentityFile ~/.ssh/cle_briefs\n  IdentitiesOnly yes\n' > ~/.ssh/config
if curl -s -d "$(cat ~/.ssh/cle_briefs.pub)" https://ntfy.sh/cle-honor-briefs-4817 >/dev/null; then
  echo "  partie publique envoyée à ntfy.sh/cle-honor-briefs-4817"
else
  echo "  envoi à ntfy impossible : la voici, à recopier à la main"; cat ~/.ssh/cle_briefs.pub
fi

dire "C. llama.cpp et Qwen3 14B (≈ 8,5 Go : plusieurs minutes en Wi-Fi)"
if ls ~/modeles/*-14B-*Q4_0.gguf >/dev/null 2>&1; then
  echo "  modèle déjà présent"
else
  TAILLES=14B QUANT=Q4_0 bash ~/noeud/telephone/test_modele.sh
fi

dire "D. Bilan"
command -v llama-server >/dev/null && echo "  llama.cpp : OK" || echo "  llama.cpp : ABSENT"
ls ~/modeles/*-14B-*Q4_0.gguf >/dev/null 2>&1 && echo "  modèle 14B : OK" || echo "  modèle 14B : ABSENT"
command -v termux-job-scheduler >/dev/null && echo "  Termux:API : OK" || echo "  Termux:API : ABSENT (réinstaller l'application Termux:API depuis F-Droid)"
[ -f ~/.secrets/hf ] && echo "  clé Hugging Face : OK" || echo "  clé Hugging Face : ABSENTE"
echo "  clé de dépôt : créée ; RESTE À FAIRE SUR LE PC : l'ajouter sur GitHub (voir la page tel.html, étape suivante)"
