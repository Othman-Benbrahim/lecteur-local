#!/data/data/com.termux/files/usr/bin/bash
# 2026-12-13 : diagnostic de llm_demo (MNN) quand test_mnn.sh affiche « échec de la mesure ».
D="$HOME/modeles/mnn/Qwen3-1.7B-MNN"
for c in config-banc.json config.json; do
  echo "== avec $c"
  "$HOME/MNN/build/llm_demo" "$D/$c" "$HOME/modeles/mnn/prompt-256.txt" 2>&1 | tail -15
done
echo "== Terminé. Photo de cet écran pour Claude."
