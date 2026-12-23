from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

MakeRepo = Callable[[dict[str, str | bytes]], Path]


@pytest.fixture
def make_repo(tmp_path: Path) -> MakeRepo:
    """Create files under a fresh directory and return it."""

    def make(files: dict[str, str | bytes]) -> Path:
        root = tmp_path / "repo"
        root.mkdir(exist_ok=True)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            data = content if isinstance(content, bytes) else content.encode("utf-8")
            path.write_bytes(data)
        return root

    return make


@pytest.fixture
def auth_repo(make_repo: MakeRepo) -> Path:
    """A small project with one obviously relevant module for authentication tasks."""
    return make_repo({
        "README.md": "# Demo\n\nA demo project.\n",
        "pyproject.toml": '[project]\nname = "demo"\n',
        "src/demo/__init__.py": "",
        "src/demo/main.py": "from demo.auth.tokens import verify_token\n\nprint(verify_token)\n",
        "src/demo/auth/__init__.py": "",
        "src/demo/auth/tokens.py": (
            "from demo.clock import now\n\n\n"
            "def verify_token(token):\n    return token.expires > now()\n"
        ),
        "src/demo/clock.py": "import time\n\n\ndef now():\n    return time.time()\n",
        "src/demo/billing.py": "def invoice(amount):\n    return amount * 2\n",
        "tests/test_tokens.py": "from demo.auth.tokens import verify_token\n",
    })  # fmt: skip


@pytest.fixture(autouse=True)
def plain_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep output independent of the terminal that runs the tests."""
    for name in ("COLUMNS", "FORCE_COLOR", "NO_COLOR", "TTY_COMPATIBLE"):
        monkeypatch.delenv(name, raising=False)
