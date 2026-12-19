"""Refresh the results table in README.md from docs/eval-results.json (run `pgswarm eval` first)."""

import json
from pathlib import Path

from pgswarm.evaluation import render_summary, update_readme

readme = Path("README.md")
state = json.loads(Path("docs/eval-results.json").read_text(encoding="utf-8"))
readme.write_text(
    update_readme(readme.read_text(encoding="utf-8"), render_summary(state)), encoding="utf-8"
)
print("README.md results table updated")
