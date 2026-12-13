"""Registre des décisions de l'auteur (decisions.json du bot, 2026-12-13) → docs/decisions.json, lu par decisions.html.
    python carte/decisions.py <chemin vers metac-bot-template>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    bot = Path(sys.argv[1] if len(sys.argv) > 1 else "bot")
    f = bot / "decisions.json"
    D = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"decisions": []}
    (ICI / "docs" / "decisions.json").write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"décisions : {len(D['decisions'])}")
