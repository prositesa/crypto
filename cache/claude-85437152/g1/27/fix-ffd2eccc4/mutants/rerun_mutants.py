"""Re-run the PR #27 scanner mutants (and new ones) against the fixed scanner.

Each mutant is applied to a scratch copy of the worktree's src/ (never to the tracked file) and
tests/security/test_secret_sinks.py runs with PYTHONPATH on that copy. A probe first proves the
mutated module is the one imported. Results go to the canonical evidence directory.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-20")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
# Inside the worktree's own git-ignored .cache (the sandbox refuses the OS temp directory).
HERE = WT / ".cache" / "p27-mut"
SCRATCH = HERE / "src"
BASETEMP = HERE / "basetemp"
LOGS = Path(sys.argv[1])
REL = Path("trader/obs/sink_scanner.py")

MUTANTS = [
    ("S04-truncated-pem-not-redacted",
     r'            r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",',
     r'            r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----)",'),
    ("S08-smtp-unspaced-16-letters-dropped",
     r'r"\s*[:=]\s*(?:[a-z]{16}|[a-z]{4}(?:[ -][a-z]{4}){3})(?![a-z])"',
     r'r"\s*[:=]\s*(?:[a-z]{4}(?:[ -][a-z]{4}){3})(?![a-z])"'),
    ("S09-token-keyword-dropped",
     r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase|token)",
     r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase)"),
    ("S10-password-keyword-dropped",
     r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase|token)",
     r"(?:api[_-]?key|secret(?:[_-]?key)?|passphrase|token)"),
    ("S11-token-negotiate-schemes-dropped",
     "(?:bearer|basic|digest|token|negotiate)",
     "(?:bearer|basic|digest)"),
    ("S12-bearer-span-cut-to-8-chars",
     r'[a-z0-9._~+/=-]{8,}"),',
     r'[a-z0-9._~+/=-]{8}"),'),
    ("S13-signature-span-cut-to-16-chars",
     r"""signature=[^&\s\"']*"), 20)""",
     r"""signature=[^&\s\"']{0,16}"), 20)"""),
    ("S14-sort-by-priority-before-start",
     "candidates.sort(key=lambda row: (row.start, row.priority, -row.end, row.kind.value))",
     "candidates.sort(key=lambda row: (row.priority, row.start, -row.end, row.kind.value))"),
    ("N01-tvk1-check-suffix-dropped",
     r'            r"(?:\.[A-Za-z0-9_=-]+)*(?![A-Za-z0-9_=-])"',
     r'            r"(?![A-Za-z0-9_=-])"'),
    ("N02-name-start-back-to-word-boundary",
     '_NAME_START: Final = r"(?<![A-Za-z0-9])"',
     '_NAME_START: Final = r"\\b"'),
    ("N03-passphrase-keyword-dropped",
     r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase|token)",
     r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|token)"),
    ("N04-okx-passphrase-header-dropped",
     '    "ok-access-passphrase",\n',
     ""),
    ("N05-bybit-sign-header-dropped",
     '    "x-bapi-sign",\n',
     ""),
    ("N06-quoted-value-alternatives-dropped",
     '    r"(?P<value>\\"(?:[^\\"\\\\\\n]|\\\\.)*\\"?"\n    r"|\'(?:[^\'\\\\\\n]|\\\\.)*\'?"\n    r"|\\\\*',
     '    r"(?P<value>"\n    r"\\\\*'),
    ("N07-name-end-closing-quote-dropped",
     '_NAME_END: Final = r"\\\\*[\\"\']?\\s*[:=]\\s*"',
     '_NAME_END: Final = r"\\s*[:=]\\s*"'),
    ("N08-quoted-pair-comma-form-dropped",
     r'+ r")(?:\\*[\"' + "'" + r']?\s*[:=]|\\*[\"' + "'" + r']\s*,)\s*"',
     r'+ r")(?:\\*[\"' + "'" + r']?\s*[:=])\s*"'),
    ("N09-secret-key-suffix-dropped",
     r"secret(?:[_-]?key)?|", r"secret|"),
    ("N10-json-null-bracket-strip-dropped",
     """value.strip("\\\\\\"' }])")""",
     """value.strip("\\\\\\"' ")"""),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def env() -> dict[str, str]:
    out = dict(os.environ)
    out["PYTHONPATH"] = str(SCRATCH)
    out["PYTHONDONTWRITEBYTECODE"] = "1"
    return out


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    shutil.copytree(WT / "src", SCRATCH, ignore=shutil.ignore_patterns("__pycache__"))
    target = SCRATCH / REL
    original = target.read_bytes()
    assert sha(original) == sha((WT / "src" / REL).read_bytes())
    head = subprocess.run(
        ["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    rows = []
    for mid, old, new in MUTANTS:
        count = original.count(old.encode())
        if count != 1:
            rows.append({"id": mid, "status": "BAD-ANCHOR", "count": count})
            print(mid, "BAD-ANCHOR", count, flush=True)
            continue
        try:
            target.write_bytes(original.replace(old.encode(), new.encode()))
            probe = subprocess.run(
                [PY, "-c", "import trader.obs.sink_scanner as m; print(m.__file__)"],
                cwd=str(HERE), env=env(), capture_output=True, text=True, timeout=120,
            )
            assert str(SCRATCH) in probe.stdout, probe.stdout + probe.stderr
            start = time.monotonic()
            proc = subprocess.run(
                [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                 f"--basetemp={BASETEMP}", "tests/security/test_secret_sinks.py"],
                cwd=str(WT), env=env(), capture_output=True, text=True, timeout=1200,
            )
            secs = time.monotonic() - start
        finally:
            target.write_bytes(original)
        assert sha(target.read_bytes()) == sha(original)
        status = "SURVIVED" if proc.returncode == 0 else (
            "KILLED" if proc.returncode == 1 else f"ERROR-rc{proc.returncode}")
        tail = "\n".join(proc.stdout.strip().splitlines()[-12:])
        failed = [line for line in proc.stdout.splitlines() if line.startswith("FAILED ")]
        (LOGS / f"{mid}.log").write_text(
            f"mutant {mid} on head {head}\n--- old\n{old}\n+++ new\n{new}\n\n"
            f"module {probe.stdout.strip()}\npytest rc={proc.returncode} ({secs:.1f}s)\n"
            + "\n".join(failed) + "\n" + tail + "\n",
            encoding="utf-8",
        )
        rows.append({"id": mid, "status": status, "rc": proc.returncode,
                     "failed_tests": len(failed), "summary": tail.splitlines()[-1] if tail else ""})
        print(mid, status, len(failed), flush=True)
    (LOGS / "mutants-rerun-summary.json").write_text(
        json.dumps({"head": head, "results": rows}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
