"""Entry point for osu! Music Player."""
from __future__ import annotations

import os
import sys

# Ensure src/ is importable when launched directly via python src/main.py
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from osu_player.app import run_app


if __name__ == "__main__":
    raise SystemExit(run_app())
