"""Shared pytest setup.

Ensures the project root is importable (so `from src import ...` works no matter
where pytest is launched from) and provides a fresh temporary database per test
so tests never touch the real data/engine.db.
"""

import sys
from pathlib import Path

import pytest

# Put the project root on sys.path so `import src` resolves during tests.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db  # noqa: E402  (import after sys.path tweak)


@pytest.fixture
def temp_db(tmp_path):
    """A throwaway SQLite file with the schema created. Isolated per test."""
    path = tmp_path / "test_engine.db"
    db.init_db(path)
    return path
