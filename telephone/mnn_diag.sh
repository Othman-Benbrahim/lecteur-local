#!/data/data/com.termux/files/usr/bin/bash
# 2026-12-13 : le diagnostic est fait (llm_demo marche mais n'affiche pas ses vitesses) ; cette ligne de la page
# lance désormais la mesure de vitesse chronométrée, MNN contre llama.cpp (telephone/vitesse_mnn.py).
python "$(dirname "$0")/vitesse_mnn.py" "$@"
