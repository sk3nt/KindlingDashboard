#!/usr/bin/env python3
r"""Rebuilds every page in order.
  python tools/build_all.py <game repo> <engine repo>
Development first (Home reads its summary), then the image pages and areas (the character and vehicle builders also write
shared/prompts-*.json for the blog), the blog (posts, tag pages; it reads both repos), then the hand pages, then the
old-anchor map, which scans what the others wrote."""
import subprocess, sys
from pathlib import Path

T = Path(__file__).resolve().parent
game = sys.argv[1] if len(sys.argv) > 1 else str(T.parent.parent / "KindlingDiscovery")
engine = sys.argv[2] if len(sys.argv) > 2 else str(T.parent.parent / "Kindling")
steps = [["build_dev_dashboard.py", engine]] + [[f"build_engine_{b}.py", game] for b in
         ("style", "characters", "environment", "assets", "vehicles")] + [["build_areas.py", game], ["persona_stats.py", game, engine], ["build_blog.py", game, engine], ["build_site.py"], ["build_legacy.py"]]
for s in steps:
    subprocess.run([sys.executable, str(T / s[0])] + s[1:], check=True)
