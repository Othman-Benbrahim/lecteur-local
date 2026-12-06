#!/data/data/com.termux/files/usr/bin/bash
# Tâche de nuit du téléphone serveur (2026-12-07). Appelée toutes les heures par le planificateur d'Android
# (termux-job-scheduler) ; ne travaille vraiment qu'une fois par nuit :
#   - entre 1 h et 5 h du matin si la dernière réussite date de plus de 18 heures ;
#   - à toute heure si elle date de plus de 36 heures (téléphone resté éteint, panne) ;
#   - toujours si FORCER=1.
# D'abord il met à jour ses propres scripts depuis le dépôt public, puis il lance taches.sh (liste fixe de tâches).
set -u
NOEUD="${NOEUD:-$HOME/noeud}"
ETAT="${ETAT:-$HOME/noeud-etat.txt}"
VERROU="${VERROU:-$HOME/.noeud-verrou}"
JOURNAL="${JOURNAL:-$HOME/noeud-journal.txt}"

derniere=$(sed -n 's/^derniere_reussite_epoch=//p' "$ETAT" 2>/dev/null)
maintenant=$(date +%s)
age=$(( maintenant - ${derniere:-0} ))
heure=$(date +%H)
if [ "${FORCER:-0}" != 1 ]; then
  if ! { [ "$age" -gt $((36 * 3600)) ] || { [ "$age" -gt $((18 * 3600)) ] && [ "$heure" -ge 1 ] && [ "$heure" -lt 5 ]; }; }; then
    exit 0
  fi
fi
mkdir "$VERROU" 2>/dev/null || exit 0                 # une seule tâche à la fois
trap 'rmdir "$VERROU" 2>/dev/null' EXIT
termux-wake-lock 2>/dev/null || true                  # garder le téléphone éveillé pendant le travail
trap 'termux-wake-unlock 2>/dev/null; rmdir "$VERROU" 2>/dev/null' EXIT

travail() {
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="
  if [ -d "$NOEUD/.git" ] && [ "${SANS_MAJ:-0}" != 1 ]; then
    git -C "$NOEUD" pull -q --ff-only && echo "scripts à jour ($(git -C "$NOEUD" log -1 --format=%h))" || echo "mise à jour des scripts impossible (on garde l'ancienne version)"
  fi
  bash "$NOEUD/telephone/taches.sh"
}
# JOURNAL=- : affichage à l'écran (installation) ; Android interdit d'écrire dans /dev/stdout.
if [ "$JOURNAL" = "-" ] || [ "$JOURNAL" = /dev/stdout ]; then
  travail 2>&1
else
  travail >> "$JOURNAL" 2>&1
fi
code=$?
[ -f "$JOURNAL" ] && tail -c 200000 "$JOURNAL" > "$JOURNAL.tmp" 2>/dev/null && mv "$JOURNAL.tmp" "$JOURNAL"
exit $code
