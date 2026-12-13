#!/data/data/com.termux/files/usr/bin/bash
# 2026-12-13 (demande de l'auteur : « il faut s'occuper de la mise en veille ») : empêcher MagicOS de fermer Termux,
# Termux:API et ntfy, sans root, par ADB depuis le téléphone lui-même (débogage sans fil, comme adb_auto.sh).
# Ne remplace pas le réglage manuel « Lancement des applications » (电池 → 应用启动管理), qu'ADB ne peut pas faire.
# Tout est réversible ; rien n'est désactivé.
set -u
bash "$(dirname "$0")/adb_auto.sh" >/dev/null 2>&1 || true
S=$(cat ~/.adb-port 2>/dev/null)
if [ -z "$S" ] || ! adb -s "$S" get-state >/dev/null 2>&1; then
  echo "ADB non connecté : active le débogage sans fil (Options pour les développeurs), puis relance. Photo pour Claude."
  exit 1
fi
echo "connecté à $S"
for p in com.termux com.termux.api io.heckel.ntfy; do
  if ! adb -s "$S" shell pm list packages | grep -q "^package:$p$"; then
    echo "-- $p : pas installé"; continue
  fi
  adb -s "$S" shell dumpsys deviceidle whitelist +"$p" >/dev/null 2>&1
  adb -s "$S" shell cmd appops set "$p" RUN_IN_BACKGROUND allow >/dev/null 2>&1
  adb -s "$S" shell cmd appops set "$p" RUN_ANY_IN_BACKGROUND allow >/dev/null 2>&1
  adb -s "$S" shell cmd appops set "$p" WAKE_LOCK allow >/dev/null 2>&1
  adb -s "$S" shell am set-standby-bucket "$p" active >/dev/null 2>&1
  liste=$(adb -s "$S" shell dumpsys deviceidle whitelist | grep -c "$p")
  seau=$(adb -s "$S" shell am get-standby-bucket "$p" 2>/dev/null | tr -d '\r')
  fond=$(adb -s "$S" shell cmd appops get "$p" RUN_ANY_IN_BACKGROUND 2>/dev/null | tr -d '\r')
  echo "-- $p : liste blanche $([ "$liste" -gt 0 ] && echo oui || echo NON) · seau $seau (10 = actif) · $fond"
done
echo
echo "Reste à faire à la main (ADB ne peut pas) : Réglages → 电池 → 应用启动管理 → Termux et ntfy → désactiver la gestion"
echo "automatique → activer les trois interrupteurs ; puis verrouiller Termux dans les applications récentes (cadenas)."
echo "== Terminé. Photo de cet écran pour Claude."
