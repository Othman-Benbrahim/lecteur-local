#!/data/data/com.termux/files/usr/bin/bash
# 2026-12-10 : connexion ADB au téléphone lui-même SANS recopier de port (l'auteur est sur le même téléphone).
# Débogage sans fil activé ; téléphone déjà associé (9 décembre). Cherche le port par mDNS, sinon en testant tous
# les ports ouverts de 127.0.0.1, puis liste les navigateurs installés. Affiche ce qu'il voit (diagnostic).
pkg install -y android-tools nmap >/dev/null 2>&1
adb start-server >/dev/null 2>&1
echo "== mDNS :"; adb mdns services 2>&1 | grep -i adb | head -5
P=$(adb mdns services 2>/dev/null | grep -m1 _adb-tls-connect | grep -oE '[0-9]+$')
if [ -n "$P" ]; then
  echo "== connexion au port annoncé $P :"; adb connect "127.0.0.1:$P" 2>&1
else
  PORTS=$(nmap -p 1024-65535 --open -T4 127.0.0.1 2>/dev/null | grep -oE '^[0-9]+/tcp' | cut -d/ -f1 | tr '\n' ' ')
  echo "== ports ouverts : $PORTS"
  for p in $PORTS; do
    [ "$p" = 5037 ] && continue                       # serveur adb local, pas le téléphone
    r=$(timeout 8 adb connect "127.0.0.1:$p" 2>&1); echo "  $p : $r"
    echo "$r" | grep -q "connected to" && { P=$p; break; }
  done
fi
if [ -z "$P" ] || ! adb -s "127.0.0.1:$P" get-state >/dev/null 2>&1; then
  echo "Connexion impossible. Photo de cet écran pour Claude."
  exit 1
fi
echo "connecté (port $P)"
echo "$P" > ~/.adb-port
echo "== navigateurs installés :"
adb -s "127.0.0.1:$P" shell pm list packages | grep -i -E "browser|baidu|hihonor.*web|quark|uc" | sed 's/^package://'
