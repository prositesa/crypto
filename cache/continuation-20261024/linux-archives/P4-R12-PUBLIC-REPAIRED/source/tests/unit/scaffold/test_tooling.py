"""The tool configuration of pyproject.toml actually enforces the Step 1b code rules.

Each test writes a small file, runs the project's own ruff or mypy with the project's
configuration and checks the verdict, so a weakened rule makes these tests fail.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT

CONFIG = PROJECT_ROOT / "pyproject.toml"


def _ruff_codes(source: Path) -> set[str]:
    done = subprocess.run(
        [
            sys.executable, "-m", "ruff", "check", "--config", str(CONFIG), "--no-cache",
            "--output-format", "json", str(source),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )  # fmt: skip
    assert done.returncode in {0, 1}, done.stderr
    return {finding["code"] for finding in json.loads(done.stdout)}


@pytest.mark.parametrize(
    ("snippet", "code"),
    [
        ("import time\n\nvalue = time.time()\n", "TID251"),
        ("import time\n\nvalue = time.time_ns()\n", "TID251"),
        ("import time\n\nvalue = time.monotonic()\n", "TID251"),
        ("import time\n\ntime.sleep(1)\n", "TID251"),
        ("from datetime import UTC, datetime\n\nvalue = datetime.now(tz=UTC)\n", "TID251"),
        ("from datetime import datetime\n\nvalue = datetime.utcnow()\n", "TID251"),
        ("from datetime import datetime\n\nvalue = datetime.now()\n", "DTZ005"),
        ("from datetime import datetime\n\nvalue = datetime(2026, 1, 1)\n", "DTZ001"),
        ("with open('x') as handle:\n    text = handle.read()\n", "PLW1514"),
        ("from pathlib import Path\n\ntext = Path('x').read_text()\n", "PLW1514"),
        ("from pathlib import Path\n\nPath('x').write_text('y')\n", "PLW1514"),
    ],
)
def test_ruff_flags_the_forbidden_pattern(tmp_path: Path, snippet: str, code: str) -> None:
    source = tmp_path / "case.py"
    source.write_text(snippet, encoding="utf-8")
    assert code in _ruff_codes(source)


def test_ruff_accepts_explicit_encoding_and_injected_clock(tmp_path: Path) -> None:
    source = tmp_path / "case.py"
    source.write_text(
        "from pathlib import Path\n\n"
        "from trader_domain.clock import Clock\n\n\n"
        "def stamp(clock: Clock, path: Path) -> int:\n"
        "    path.write_text('x', encoding='utf-8')\n"
        "    return clock.now_utc_ns()\n",
        encoding="utf-8",
    )
    codes = _ruff_codes(source)
    assert not {c for c in codes if c in {"TID251", "PLW1514"} or c.startswith("DTZ")}


def test_mypy_runs_in_strict_mode(tmp_path: Path) -> None:
    source = tmp_path / "case.py"
    source.write_text("def untyped(value):\n    return value\n", encoding="utf-8")
    done = subprocess.run(
        [
            sys.executable, "-m", "mypy", "--config-file", str(CONFIG),
            "--cache-dir", str(tmp_path / "mypy-cache"), str(source),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=PROJECT_ROOT,
    )  # fmt: skip
    assert done.returncode == 1, done.stdout
    assert "no-untyped-def" in done.stdout
