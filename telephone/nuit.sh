#!/data/data/com.termux/files/usr/bin/bash
# Tâche de nuit du téléphone serveur (2026-12-07). Appelée toutes les 15 minutes (2026-12-09) par le planificateur d'Android
# (termux-job-scheduler) ; ne travaille vraiment qu'une fois par nuit :
#   - entre 1 h et 5 h du matin si la dernière réussite date de plus de 18 heures ;
#   - à toute heure si elle date de plus de 36 heures (téléphone resté éteint, panne) ;
#   - à toute heure, dès le retour d'Internet, si la nuit a été manquée pour coupure du réseau (2026-12-14) ;
#   - toujours si FORCER=1.
# D'abord il met à jour ses propres scripts depuis le dépôt public, puis il lance taches.sh (liste fixe de tâches).
set -u
NOEUD="${NOEUD:-$HOME/noeud}"
ETAT="${ETAT:-$HOME/noeud-etat.txt}"
VERROU="${VERROU:-$HOME/.noeud-verrou}"
JOURNAL="${JOURNAL:-$HOME/noeud-journal.txt}"

# 2026-12-09 : le Wi-Fi du Honor décroche pendant la veille (bouton activé, mais plus connecté à la box). À chaque réveil
# (toutes les 15 minutes), on teste Internet ; sans réponse, on éteint puis rallume le Wi-Fi (Termux:API), ce qui le
# fait se reconnecter à la box. Rien n'est fait si Internet répond.
# Deux sites indépendants : un seul qui ne répond pas (incident chez lui) ne suffit pas à couper le Wi-Fi, ce qui
# interromprait pour rien un téléchargement en cours (sauvegarde, modèle).
en_ligne() { curl -s -m 10 -o /dev/null https://cloudflare.com/cdn-cgi/trace || curl -s -m 10 -o /dev/null https://www.google.com/generate_204; }
if ! en_ligne; then
  termux-wake-lock 2>/dev/null || true
  for essai in 1 2 3; do
    termux-wifi-enable false 2>/dev/null; sleep 5; termux-wifi-enable true 2>/dev/null; sleep 40
    en_ligne && break
  done
  if en_ligne; then r="reconnecté (essai $essai)"; else r="toujours hors ligne"; fi
  echo "$(date '+%Y-%m-%d %H:%M:%S') Wi-Fi : $r" >> "$HOME/noeud-wifi.txt"
  tail -n 200 "$HOME/noeud-wifi.txt" > "$HOME/noeud-wifi.tmp" 2>/dev/null && mv "$HOME/noeud-wifi.tmp" "$HOME/noeud-wifi.txt"
  [ -d "$VERROU" ] || termux-wake-unlock 2>/dev/null || true   # pas pendant un travail en cours (verrou)
  # 2026-12-14 : coupures de nuit de l'opérateur (box hors ligne). Sans réseau, aucune tâche ne peut réussir : on
  # n'essaie rien (pas de faux échec ni de notification), et si le travail de la nuit était dû, on le note pour le
  # rattraper au premier réveil où Internet revient, à n'importe quelle heure.
  if ! en_ligne; then
    d=$(sed -n 's/^derniere_reussite_epoch=//p' "$ETAT" 2>/dev/null)
    [ $(( $(date +%s) - ${d:-0} )) -gt $((18 * 3600)) ] && date '+%Y-%m-%d %H:%M' > "$HOME/.rattrapage"
    exit 0
  fi
fi

# 2026-12-09 : relais des briefs (telephone/brief_relais.py), entre 5 h et 10 h, une fois par jour, en arrière-plan
# (il dure plusieurs heures) ; verrou propre, libéré s'il a plus de 7 heures (coupure).
RV="$HOME/.relais-verrou"
[ -d "$RV" ] && [ -n "$(find "$RV" -maxdepth 0 -mmin +420 2>/dev/null)" ] && rmdir "$RV" 2>/dev/null
h=$(date +%H)
if [ -f "$HOME/.ssh/cle_briefs" ] && [ "$h" -ge 5 ] && [ "$h" -lt 10 ] && [ ! -e "$HOME/relais-fait-$(date -u +%Y-%m-%d)" ] \
   && mkdir "$RV" 2>/dev/null; then
  nohup setsid bash -c "python '$NOEUD/telephone/brief_relais.py' >> '$HOME/relais-journal.txt' 2>&1; rmdir '$RV'" \
    >/dev/null 2>&1 &
fi

# 2026-12-09 : flux refusés au serveur, relus depuis la box (telephone/flux_telephone.py), une fois par soir entre
# 20 h et 22 h, avant la collecte RSS du serveur (22 h 05).
if [ -f "$HOME/.ssh/cle_briefs" ] && [ "$h" -ge 20 ] && [ "$h" -lt 22 ] && [ ! -e "$HOME/flux-fait-$(date +%Y-%m-%d)" ] \
   && mkdir "$HOME/.flux-verrou" 2>/dev/null; then
  nohup setsid bash -c "python '$NOEUD/telephone/flux_telephone.py' >> '$HOME/flux-journal.txt' 2>&1; rmdir '$HOME/.flux-verrou'" \
    >/dev/null 2>&1 &
fi

derniere=$(sed -n 's/^derniere_reussite_epoch=//p' "$ETAT" 2>/dev/null)
maintenant=$(date +%s)
age=$(( maintenant - ${derniere:-0} ))
heure=$(date +%H)
if [ "${FORCER:-0}" != 1 ]; then
  if ! { [ "$age" -gt $((36 * 3600)) ] || { [ "$age" -gt $((18 * 3600)) ] && [ "$heure" -ge 1 ] && [ "$heure" -lt 5 ]; } \
         || { [ -e "$HOME/.rattrapage" ] && [ "$age" -gt $((18 * 3600)) ]; }; }; then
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
[ "$code" = 0 ] && rm -f "$HOME/.rattrapage"           # nuit rattrapée
[ -f "$JOURNAL" ] && tail -c 200000 "$JOURNAL" > "$JOURNAL.tmp" 2>/dev/null && mv "$JOURNAL.tmp" "$JOURNAL"
exit $code
