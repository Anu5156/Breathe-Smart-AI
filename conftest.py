"""
Root-level conftest: ensures pytest discovers backend/tests from any working directory.
All actual fixtures live in backend/tests/conftest.py.
"""
import sys
from pathlib import Path

# Make `import app` work when running pytest from the repo root
sys.path.insert(0, str(Path(__file__).parent / "backend"))
