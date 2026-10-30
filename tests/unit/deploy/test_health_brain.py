"""The B10 brain-health wrapper is a bounded liveness entry, never readiness."""

import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WRAPPER = ROOT / "deploy/router/health-brain.sh"


def test_brain_health_wrapper_has_valid_shell_syntax() -> None:
    result = subprocess.run(
        ["sh", "-n", str(WRAPPER)],
        check=False,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    assert stat.S_IMODE(WRAPPER.stat().st_mode) & stat.S_IXUSR


def test_brain_health_wrapper_scrubs_environment_and_calls_only_brain_liveness() -> None:
    text = WRAPPER.read_text(encoding="utf-8")
    assert "set -eu" in text
    assert text.count("exec env -i") == 1
    assert "PATH=/usr/local/bin:/usr/bin:/bin" in text
    assert "LANG=C.UTF-8" in text
    assert "TZ=UTC" in text
    assert "PYTHONUTF8=1" in text
    assert "HOME=/" in text
    assert text.count("supervisor_image.py --health-brain") == 1
    assert "--health" not in text.replace("--health-brain", "")
    assert all(
        forbidden not in text
        for forbidden in (
            "curl ",
            "wget ",
            "https://",
            "172.31.",
            "TRADER_VAULT_KEY",
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
            "eval ",
        )
    )


def test_brain_health_wrapper_reuses_the_existing_process_liveness_contract() -> None:
    caller = (ROOT / "deploy/router/supervisor_image.py").read_text(encoding="utf-8")
    assert "def liveness(" in caller
    assert 'run.read("status.json", MAX_META)' in caller
    assert "parent != pid" in caller
    assert "brain and any(name in services for name in (\"core\", \"portal\"))" in caller
    assert "HEALTH_AGE_NS: Final = 30 * 1_000_000_000" in caller
