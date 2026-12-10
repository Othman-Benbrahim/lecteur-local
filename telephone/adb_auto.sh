#!/data/data/com.termux/files/usr/bin/bash
# 2026-12-10 : connexion ADB au téléphone lui-même SANS recopier de port (l'auteur est sur le même téléphone).
# Débogage sans fil activé ; téléphone déjà associé (9 décembre). Cherche le port par mDNS, sinon en testant tous
# les ports ouverts de 127.0.0.1, puis liste les navigateurs installés. Affiche ce qu'il voit (diagnostic).
pkg install -y android-tools nmap >/dev/null 2>&1
adb start-server >/dev/null 2>&1
echo "== mDNS :"; adb mdns services 2>&1 | grep -i adb | head -5
P=$(adb mdns services 2>/dev/null | grep -m1 _adb-tls-connect | grep -oE '[0-9]+$')
if [ -n "$P" ]; then
  echo "== connexion au port annoncé $P :"; adb connect "127.0.0.1:$P" 2>&1; H=127.0.0.1
else
  PORTS=$(nmap -p 1024-65535 --open -T4 127.0.0.1 2>/dev/null | grep -oE '^[0-9]+/tcp' | cut -d/ -f1 | tr '\n' ' ')
  echo "== ports ouverts : $PORTS"
  # 2026-12-10 : le débogage sans fil écoute sur l'adresse Wi-Fi ; 127.0.0.1 voit le port mais refuse la connexion
  IPW=$(termux-wifi-connectioninfo 2>/dev/null | python -c "import sys,json; print(json.load(sys.stdin).get('ip',''))" 2>/dev/null)
  echo "== adresse Wi-Fi : ${IPW:-inconnue}"
  for p in $PORTS; do
    [ "$p" = 5037 ] && continue                       # serveur adb local, pas le téléphone
    for h in $IPW 127.0.0.1; do
      r=$(timeout 8 adb connect "$h:$p" 2>&1); echo "  $h:$p : $r"
      echo "$r" | grep -q "connected to" && { P=$p; H=$h; break 2; }
    done
  done
fi
H=${H:-127.0.0.1}
if [ -z "$P" ] || ! adb -s "$H:$P" get-state >/dev/null 2>&1; then
  echo "Connexion impossible. Photo de cet écran pour Claude."
  exit 1
fi
echo "connecté (port $P)"
echo "$H:$P" > ~/.adb-port
echo "== navigateurs installés :"
adb -s "$H:$P" shell pm list packages | grep -i -E "browser|baidu|hihonor.*web|quark|uc" | sed 's/^package://'
