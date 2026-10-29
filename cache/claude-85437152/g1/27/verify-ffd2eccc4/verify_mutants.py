"""Independent re-check of the PR #27 review findings at ffd2eccc4 (read-only verification).

Mutants are applied IN PLACE to a scratch copy of the tree (git archive of ffd2eccc4 under
<worktree>/.tmp-p27v/tip), never to a tracked file, and restored byte-exact (sha256 checked).
Each mutant re-creates the defect a finding named; KILLED means the PR's tests now catch it.
Only synthetic canaries are used. Run: venv python -I verify_mutants.py [ids...]
"""

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIP = HERE.parent / "tip"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
LOGS = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\g1\27\verify-ffd2eccc4\mutants")
SCANNER = "src/trader/obs/sink_scanner.py"
PYPROJECT = "pyproject.toml"
CONTRACTS = "tests/architecture/rules/contracts.py"
SCANNER_TESTS = ["tests/security/test_secret_sinks.py"]
ARCH_TESTS = [
    "tests/architecture/test_import_contracts.py",
    "tests/architecture/test_import_contracts_sb.py",
    "-k",
    "P18 or phase_18 or risk_contract_forbids or primitive_contract_has_exact"
    " or observability or contract_options_match",
]
KEYWORDS = r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase|token)"

# (id, finding, target, tests, old, new)
MUTANTS = [
    # Finding 1: trader.obs left out of contracts built from CORE_PACKAGES.
    (
        "C1-obs-dropped-from-AR-R-01-SQL",
        "F1",
        PYPROJECT,
        ARCH_TESTS,
        '"trader.admin", "trader.plans", "trader.obs"]\nforbidden_modules = ["sqlite3"',
        '"trader.admin", "trader.plans"]\nforbidden_modules = ["sqlite3"',
    ),
    (
        "C2-obs-dropped-from-CORE_PACKAGES",
        "F1",
        CONTRACTS,
        ARCH_TESTS,
        '        "trader.obs",\n    }\n)  # fmt: skip\n# AR-D-08-MD',
        "    }\n)  # fmt: skip\n# AR-D-08-MD",
    ),
    (
        "C3-obs-dropped-from-AR-P-04-RISK",
        "F1",
        PYPROJECT,
        ARCH_TESTS,
        '"trader_lab", "trader.plans", "trader.obs"]',
        '"trader_lab", "trader.plans"]',
    ),
    (
        "C4-obs-dropped-from-AR-P-10-PLANS",
        "F1",
        PYPROJECT,
        ARCH_TESTS,
        '"trader.learn", "trader.marketdata", "trader.obs", "trader.recon"',
        '"trader.learn", "trader.marketdata", "trader.recon"',
    ),
    # Finding 2: the TVK1 check suffix is left visible.
    (
        "V01-tvk1-check-suffix-not-redacted",
        "F2",
        SCANNER,
        SCANNER_TESTS,
        r'r"(?:\.[A-Za-z0-9_=-]+)*(?![A-Za-z0-9_=-])"',
        r'r"(?![A-Za-z0-9_=-])"',
    ),
    # Finding 3: venue secret shapes.
    ("V04-okx-passphrase-header-dropped", "F3", SCANNER, SCANNER_TESTS,
     '    "ok-access-passphrase",\n', ""),
    ("V05-passphrase-keyword-dropped", "F3", SCANNER, SCANNER_TESTS,
     KEYWORDS, KEYWORDS.replace("|passphrase", "")),
    ("V06-okx-key-header-dropped", "F3", SCANNER, SCANNER_TESTS, '    "ok-access-key",\n', ""),
    ("V07-bybit-key-header-dropped", "F3", SCANNER, SCANNER_TESTS, '    "x-bapi-api-key",\n', ""),
    (
        "V09-repr-pair-comma-form-dropped",
        "F3",
        SCANNER,
        SCANNER_TESTS,
        r'''+ r")(?:\\*[\"']?\s*[:=]|\\*[\"']\s*,)\s*"''',
        r'''+ r")(?:\\*[\"']?\s*[:=])\s*"''',
    ),
    # Finding 4: prefixed names and the JSON form.
    (
        "V02-name-start-back-to-word-boundary",
        "F4",
        SCANNER,
        SCANNER_TESTS,
        '_NAME_START: Final = r"(?<![A-Za-z0-9])"',
        '_NAME_START: Final = r"\\b"',
    ),
    (
        "V03-name-end-closing-quote-dropped",
        "F4",
        SCANNER,
        SCANNER_TESTS,
        r'''_NAME_END: Final = r"\\*[\"']?\s*[:=]\s*"''',
        r'''_NAME_END: Final = r"\s*[:=]\s*"''',
    ),
    (
        "V08-quoted-value-alternatives-dropped",
        "F4",
        SCANNER,
        SCANNER_TESTS,
        "    r\"(?P<value>\\\"(?:[^\\\"\\\\\\n]|\\\\.)*\\\"?\"\n"
        "    r\"|'(?:[^'\\\\\\n]|\\\\.)*'?\"\n"
        "    r\"|\\\\*[\\\"']?[^&\\s\\\"',;]+)\"\n",
        "    r\"(?P<value>\\\\*[\\\"']?[^&\\s\\\"',;]+)\"\n",
    ),
    # Findings 5-12: the surviving mutants of the first review, re-applied to the new source.
    (
        "S04-truncated-pem-not-redacted",
        "F11",
        SCANNER,
        SCANNER_TESTS,
        r'r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",',
        r'r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----)",',
    ),
    (
        "S08-smtp-unspaced-16-letters-dropped",
        "F10",
        SCANNER,
        SCANNER_TESTS,
        r'r"\s*[:=]\s*(?:[a-z]{16}|[a-z]{4}(?:[ -][a-z]{4}){3})(?![a-z])"',
        r'r"\s*[:=]\s*(?:[a-z]{4}(?:[ -][a-z]{4}){3})(?![a-z])"',
    ),
    ("S09-token-keyword-dropped", "F7", SCANNER, SCANNER_TESTS,
     KEYWORDS, KEYWORDS.replace("|token", "")),
    ("S10-password-keyword-dropped", "F8", SCANNER, SCANNER_TESTS,
     KEYWORDS, KEYWORDS.replace("passw(?:or)?d|", "")),
    (
        "S11-token-negotiate-schemes-dropped",
        "F9",
        SCANNER,
        SCANNER_TESTS,
        "(?:bearer|basic|digest|token|negotiate)",
        "(?:bearer|basic|digest)",
    ),
    (
        "S12-bearer-span-cut-to-8-chars",
        "F5",
        SCANNER,
        SCANNER_TESTS,
        r'r"(?i)\bbearer\s+[a-z0-9._~+/=-]{8,}"',
        r'r"(?i)\bbearer\s+[a-z0-9._~+/=-]{8}"',
    ),
    (
        "S13-signature-span-cut-to-16-chars",
        "F6",
        SCANNER,
        SCANNER_TESTS,
        r"""signature=[^&\s\"']*"), 20),""",
        r"""signature=[^&\s\"']{0,16}"), 20),""",
    ),
    (
        "S14-sort-by-priority-before-start",
        "F12",
        SCANNER,
        SCANNER_TESTS,
        "candidates.sort(key=lambda row: (row.start, row.priority, -row.end, row.kind.value))",
        "candidates.sort(key=lambda row: (row.priority, row.start, -row.end, row.kind.value))",
    ),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_pytest(tests: list[str]) -> tuple[int, str, float]:
    start = time.monotonic()
    proc = subprocess.run(
        [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "pythonpath=src .", *tests],
        cwd=TIP,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - start


def failed_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith("FAILED")][:40]


def main() -> None:
    wanted = set(sys.argv[1:])
    LOGS.mkdir(parents=True, exist_ok=True)
    rows = []
    for mid, finding, target, tests, old, new in MUTANTS:
        if wanted and mid not in wanted:
            continue
        path = TIP / target
        original = path.read_bytes()
        digest = sha(original)
        count = original.count(old.encode())
        if count != 1:
            rows.append({"id": mid, "finding": finding, "status": "BAD-ANCHOR", "count": count})
            print(mid, "BAD-ANCHOR", count, flush=True)
            continue
        try:
            path.write_bytes(original.replace(old.encode(), new.encode()))
            rc, out, secs = run_pytest(tests)
        finally:
            path.write_bytes(original)
        if sha(path.read_bytes()) != digest:
            raise SystemExit(f"RESTORE FAILED {mid}")
        status = "SURVIVED" if rc == 0 else ("KILLED" if rc == 1 else f"ERROR-rc{rc}")
        summary = out.strip().splitlines()[-1] if out.strip() else ""
        row = {
            "id": mid,
            "finding": finding,
            "target": target,
            "status": status,
            "pytest_rc": rc,
            "seconds": round(secs, 1),
            "summary": summary,
            "failed": failed_lines(out),
            "restored_sha256": digest,
        }
        rows.append(row)
        (LOGS / f"{mid}.log").write_text(
            f"mutant {mid} (finding {finding})\ntarget {target} at ffd2eccc4 (scratch copy)\n"
            f"--- old\n{old}\n+++ new\n{new}\n\npytest {' '.join(tests)}\n"
            f"rc={rc} ({secs:.1f}s) -> {status}\n\n{out}\n",
            encoding="utf-8",
        )
        print(mid, finding, status, summary, flush=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    (LOGS / f"summary-{stamp}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print("summary", LOGS / f"summary-{stamp}.json")


if __name__ == "__main__":
    main()
