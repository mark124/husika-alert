"""Husika Alert - turn early-warning information into last-mile action.

Pipeline: ICPAC data -> risk detector -> historical analog -> nudge composer
-> officer review -> delivery preview. See docs/DESIGN.md.
"""
__version__ = "0.1.0"

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
