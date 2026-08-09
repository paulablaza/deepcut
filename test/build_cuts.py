"""Legacy entry point. Use scripts/build_hard_cuts.py for new work."""
from pathlib import Path
import runpy

runpy.run_path(
    Path(__file__).resolve().parents[1] / "scripts" / "build_hard_cuts.py",
    run_name="__main__",
)
