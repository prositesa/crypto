"""CACHE-only bounded metadata-clock/official-interpreter proposal over exact bf5."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "bf5a53f5c4c49368203296eec7c5d4f1e86b4d9d"
SOURCE = OUT / "source"
NAMES = ("scripts/linux_cli_incident_retire.py", "scripts/linux_gate.py")
rows = []
for name in NAMES:
    data = subprocess.run(["git", "show", BASE + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout
    for folder in ("before", "source"):
        path = OUT / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    rows.append({"path": name, "before_sha256": hashlib.sha256(data).hexdigest()})
assert rows[0]["before_sha256"] == "eab404e238b4a3d0db66ac2b388b177f5f1eec970aff5095914bc76fff5d878e"

path = SOURCE / NAMES[0]
text = path.read_text(encoding="utf-8")
changes = (
    ('from datetime import UTC, datetime\n', ''),
    ('    from typing import NoReturn\n', '    from typing import NoReturn\n\n    from trader_domain.clock import Clock\n'),
    ('            "/usr/local/bin/python3",\n', '            "/usr/local/bin/python3.14",\n'),
    ('        started_utc = datetime.now(UTC).isoformat()  # noqa: TID251 -- Root-required outside-product-horizon read metadata.\n', '        clock: Clock = gate.source_clock(gate.ROOT)\n        started_utc = clock.now_utc().isoformat()\n'),
    ('            ended_utc = datetime.now(UTC).isoformat()  # noqa: TID251 -- Root-required outside-product-horizon read metadata.\n', '            ended_utc = clock.now_utc().isoformat()\n'),
)
for old, new in changes:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")

path = SOURCE / NAMES[1]
text = path.read_text(encoding="utf-8")
old = 'from typing import IO, Any, Final, Protocol, Self, cast\n'
assert text.count(old) == 1
text = text.replace(old, 'from typing import IO, TYPE_CHECKING, Any, Final, Protocol, Self, cast\n\nif TYPE_CHECKING:\n    from trader_domain.clock import Clock\n')
old = '''# the placeholder never matches.
'''
# Extract only the existing real SystemClock constructor; no replacement clock engine.
old = '''class _Stopwatch:
    """Durations and the start time from trader_domain.clock, the one module that reads the host
    clock (GLOSSARY 0.5). Imported from the read-only tree; runs only inside the container."""

    def __init__(self, source: Path) -> None:
        sys.path.insert(0, str(source / "src"))
        from trader_domain.clock import SystemClock  # noqa: PLC0415 - container only

        self._clock = SystemClock()
'''
new = '''def source_clock(source: Path) -> "Clock":
    """Compose the original central Clock from the selected source, only when needed.

    Container statistics retain their original dependency. The closed CLI incident
    command also uses this Clock solely for development-tool read metadata; on the
    laptop that one command requires the existing repository .venv interpreter
    (including Pydantic), not the plain stdlib interpreter. It is not product runtime.
    """
    sys.path.insert(0, str(source / "src"))
    from trader_domain.clock import SystemClock  # noqa: PLC0415 - lazy central clock composition

    return SystemClock()


class _Stopwatch:
    """Original container durations/start time from the shared central Clock."""

    def __init__(self, source: Path) -> None:
        self._clock = source_clock(source)
'''
assert text.count(old) == 1
text = text.replace(old, new)
old = '''from ``trader_domain.clock`` inside the container.
'''
new = '''from ``trader_domain.clock`` inside the container. The closed CLI incident
census/retire command separately uses the same central Clock for before/finally-after
remote-read development metadata; invoke that one qualified command with the existing
repository .venv interpreter. It never runs the trading product or tests on Windows.
'''
assert text.count(old) == 1
text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
(OUT / "BASE.json").write_text(json.dumps({"base": BASE, "paths": rows, "changes": "one original central clock constructor reused lazily at actual read; official outer RouterPython3.14; no tests/native payload/guards changed", "runtime": "UNRUN_STATIC_ONLY"}, indent=2) + "\n", encoding="utf-8")
for name in NAMES:
    ast.parse((SOURCE / name).read_bytes())
print("PREPARED_CACHE_SOURCE_ONLY")
