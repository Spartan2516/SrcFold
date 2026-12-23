"""Tests of the sample shop. Adds the source directory to the import path."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
