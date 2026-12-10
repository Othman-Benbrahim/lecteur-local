#!/data/data/com.termux/files/usr/bin/bash
# 2026-12-10 : connexion ADB au téléphone lui-même SANS recopier de port (l'auteur est sur le même téléphone).
# Débogage sans fil activé ; téléphone déjà associé (9 décembre). Cherche le port d'abord par mDNS, sinon en
# testant les ports ouverts de 127.0.0.1 (30000-49999), puis liste les navigateurs installés.
pkg install -y android-tools nmap >/dev/null 2>&1
P=$(adb mdns services 2>/dev/null | grep -m1 _adb-tls-connect | grep -oE '[0-9]+$')
if [ -z "$P" ]; then
  for p in $(nmap -p 30000-49999 --open -T4 127.0.0.1 2>/dev/null | grep -oE '^[0-9]+/tcp' | cut -d/ -f1); do
    adb connect "127.0.0.1:$p" 2>&1 | grep -q "connected to" && { P=$p; break; }
  done
else
  adb connect "127.0.0.1:$P" >/dev/null 2>&1
fi
if [ -z "$P" ] || ! adb -s "127.0.0.1:$P" get-state >/dev/null 2>&1; then
  echo "Connexion impossible : vérifie que « Débogage sans fil » est activé, puis relance. Sinon, photo pour Claude."
  exit 1
fi
echo "connecté (port $P)"
echo "$P" > ~/.adb-port
echo "== navigateurs installés :"
adb -s "127.0.0.1:$P" shell pm list packages | grep -i -E "browser|baidu|hihonor.*web|quark|uc" | sed 's/^package://'
