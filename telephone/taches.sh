#!/data/data/com.termux/files/usr/bin/bash
# Liste FIXE des tâches du téléphone serveur (2026-12-07). Rien d'autre n'est exécuté.
#   1. sauvegarde : copie de la dernière sauvegarde du serveur (dépôt privé Hugging Face, clé en lecture seule) ;
#      le dossier ~/sauvegarde/courante est mis à jour (seuls les fichiers changés sont téléchargés) ; chaque
#      dimanche, une copie datée est gardée (4 au plus, liens durs : les fichiers identiques ne prennent pas de place) ;
#   2. état : ~/noeud-etat.txt (dernière réussite, taille, batterie, place libre).
# À venir (même liste, après accord) : lecture des pages sans RSS depuis la connexion domestique.
set -u
CLE="${CLE:-$HOME/.secrets/hf}"
ETAT="${ETAT:-$HOME/noeud-etat.txt}"
SAUV="${SAUV:-$HOME/sauvegarde}"
GARDER=4

[ -f "$CLE" ] || { echo "pas de clé : relancer l'installation"; exit 1; }
. "$CLE"
mkdir -p "$SAUV/courante"

echo "sauvegarde : téléchargement de ${HF_SAUVEGARDE:-?}"
if ! ${PYTHON:-python} - "$SAUV/courante" <<'PY'
import os, sys, time
# Téléphone et Wi-Fi modestes, ~1 200 fichiers : peu de téléchargements en parallèle, délais longs, et reprises
# (les fichiers déjà là ne sont pas retéléchargés, chaque essai reprend où le précédent s'est arrêté).
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "60")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
from huggingface_hub import snapshot_download
dest = sys.argv[1]
for essai in range(1, 7):
    try:
        snapshot_download(os.environ["HF_SAUVEGARDE"], repo_type="dataset", local_dir=dest,
                          token=os.environ["HF_TOKEN"], max_workers=2)
        print("sauvegarde : à jour")
        break
    except Exception as e:
        print(f"sauvegarde : essai {essai} interrompu ({type(e).__name__}), reprise dans {30 * essai} s", flush=True)
        if essai == 6:
            raise
        time.sleep(30 * essai)
PY
then
  echo "sauvegarde : ÉCHEC"
  termux-notification --id 51 --priority high --title "Téléphone serveur" --content "Sauvegarde de la nuit : échec (voir ~/noeud-journal.txt)" 2>/dev/null || true
  sed -i 's/^dernier_echec=.*//' "$ETAT" 2>/dev/null
  echo "dernier_echec=$(date '+%Y-%m-%d %H:%M')" >> "$ETAT"
  exit 1
fi

if [ "$(date +%u)" = 7 ] || [ ! -d "$SAUV/copies" ]; then
  jour=$(date +%Y-%m-%d)
  mkdir -p "$SAUV/copies"
  [ -d "$SAUV/copies/$jour" ] || cp -al "$SAUV/courante" "$SAUV/copies/$jour" 2>/dev/null || cp -a "$SAUV/courante" "$SAUV/copies/$jour"
  ls -1d "$SAUV"/copies/*/ 2>/dev/null | sort | head -n -"$GARDER" | while read -r vieux; do rm -rf "$vieux"; done
  echo "copie datée : $jour"
fi

taille=$(du -sh "$SAUV/courante" 2>/dev/null | cut -f1)
libre=$(df -h "$HOME" 2>/dev/null | awk 'NR==2 {print $4}')
batterie=$(timeout 15 termux-battery-status 2>/dev/null | python -c "import json,sys; d=json.load(sys.stdin); print(f\"{d['percentage']} % ({d['status'].lower()})\")" 2>/dev/null || echo "?")
cat > "$ETAT" <<EOF
derniere_reussite=$(date '+%Y-%m-%d %H:%M')
derniere_reussite_epoch=$(date +%s)
taille_sauvegarde=${taille:-?}
copies_datees=$(ls -1 "$SAUV/copies" 2>/dev/null | tr '\n' ' ')
place_libre=${libre:-?}
batterie=$batterie
EOF
echo "état écrit"
