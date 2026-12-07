"""Shared runtime location; installed source is independent of task storage."""
import os
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("A11_ROOT", SOURCE_ROOT.parents[1])).resolve()
