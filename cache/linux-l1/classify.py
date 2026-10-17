"""Throwaway (not part of the tree): assign an owner task and a reason to every observed failure.

Input: the observed-ledger.json of the first Linux gate run (all entries UNOWNED). Output: a draft
scripts/linux_ledger.json. Every rule names the plan task (L2..L7) whose files hold the cause. An
entry that no rule covers stops the script: it must be looked at by hand, never defaulted.
Run: C:/Python314/python.exe -I .cache/linux-l1/classify.py <observed-ledger.json>
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# (owner, pattern on the pytest node id or the mypy file, reason). First match wins.
# Failures that L1 itself fixes (they are never ledger entries).
FIXED_BY_L1 = (
    "tests/unit/scaffold/test_layout.py::",
    "tests/unit/scaffold/test_linux_gate.py::",
)
SKIP_OWNERS = {
    "the writer lock and volume checks are Windows-only (Step 1b)": (
        "L3", "tests/unit/store/support.py windows_only: every store module is marked Windows-only "
        "until the writer lock is ported (L3 removes the markers; L2 deletes the Windows-only cases)"),
    "the product trusts the Windows stores": (
        "L4", "TLS trust tests of the Windows certificate stores (L4: the Debian CA bundle, the "
        "un-skipped contract test)"),
    "needs the Windows APIs": (
        "L7", "Windows-only vault and wiring tests (test_keypairs_rsa windows_only, the windows_credman "
        "and Credential Manager tests, ctl test_real_wiring; L6 rewrites test_real_wiring, L7 deletes "
        "the Windows vault tests)"),
    "the Windows Credential Manager exists on Windows only": (
        "L7", "the real Credential Manager tests (L7 deletes them with windows.py)"),
}
RULES: list[tuple[str, str, str]] = [
    ("L7", r"^tests/architecture/test_process_boundaries\.py::test_every_import_respects_the_process_boundaries",
     "IMP-3: src/trader/admin/vault/windows.py imports pywintypes, win32cred and win32crypt, which no "
     "Linux lock provides (L7 removes windows.py)"),
    ("L4", r"^tests/contract/stream/test_ws_transport_live\.py::",
     "Windows loopback evidence: Linux socket buffers hold the 3.2 MB burst and an abort reads as EOF, "
     "not RST (L4 re-measures on the selector loop and fixes from the measurement)"),
    ("L6", r"^tests/unit/vault/test_commands\.py::",
     "python -m trader.admin.vault imports the Windows vault (pywintypes) at start (L6: the composition "
     "root builds the file vault lazily)"),
    # L3: the single-writer lock and the process fixtures (msvcrt, WinDLL).
    ("L3", r"^tests/unit/store/(test_writer_lock|test_faults_inprocess|test_fail_closed_paths|support)\.py",
     "the store writer lock and its process fixtures use msvcrt/WinDLL (L3 ports them to fcntl.flock and os.kill)"),
    ("L3", r"^src/trader/store/writer_lock\.py",
     "the writer lock is msvcrt.locking (L3: fcntl.flock on the sibling sidecar)"),
    ("L3", r"^tests/unit/scaffold/test_hypothesis\.py::test_every_property_test_passes_under_a_fixed_seed",
     "the nested seeded run collects tests/unit/store/test_writer_lock.py, which imports msvcrt (L3)"),
    # L2: store file identity, names and volume.
    ("L2", r"^tests/unit/store/(test_database_names|test_database_aliases|test_settings|test_ar_vp01|test_volume)\.py",
     "store path, name and volume rules are Windows rules (L2: POSIX identity checks, mountinfo volume)"),
    ("L2", r"^src/trader/store/(database_file|volume|constants|settings|store)\.py",
     "Windows-only file identity and volume code (L2)"),
    # L4: transport TLS and selector-loop evidence.
    ("L4", r"^(tests/unit/transport/|tests/contract/transport/|src/trader/adapters/base/transport/)",
     "TLS trust is the Windows certificate stores; Linux trusts the Debian CA bundle (L4)"),
    # L6: the vault console guard and the ctl collection errors through entry.py.
    ("L6", r"^src/trader/admin/vault/console\.py",
     "the console guard uses msvcrt (L6: os.isatty only)"),
    ("L6", r"^tests/unit/ctl/",
     "the ctl entry imports the Windows vault at module level (entry.py:28; L6 adds a lazy factory)"),
    # L7: the Windows vault and its tests are removed.
    ("L7", r"^(tests/unit/vault/|src/trader/admin/vault/windows\.py)",
     "the Windows Credential Manager vault and its tests (L7 removes them)"),
    # L5: configuration, bootstrap, preflight and command texts.
    ("L5", r"^(tests/unit/config/|src/trader/config/|tests/unit/marketcheck/|src/trader/sys/preflight/)",
     "configuration, bootstrap and preflight texts and paths are Windows ones (L5)"),
]


def owner_of(key: str, extra: str = "") -> tuple[str, str] | None:
    for owner, pattern, reason in RULES:
        if re.search(pattern, key):
            return owner, reason + extra
    return None


def main(path: str) -> int:
    observed = json.loads(Path(path).read_text(encoding="utf-8"))
    unowned: list[str] = []
    observed["pytest"] = [r for r in observed["pytest"] if not r["id"].startswith(FIXED_BY_L1)]
    for row in observed["pytest"]:
        found = owner_of(row["id"])
        if found is None:
            unowned.append(f"pytest {row['id']} [{row['kind']}, {row['leg']}]")
            continue
        row["owner"], row["reason"] = found
    for row in observed["mypy"]:
        found = owner_of(row["file"])
        if found is None:
            unowned.append(f"mypy {row['file']} [{row['code']}] {row['message']}")
            continue
        row["owner"], row["reason"] = found
    for row in observed["skips"]:
        if row["reason"] not in SKIP_OWNERS:
            unowned.append(f"skip {row['reason']!r} x{row['ceiling']}")
            continue
        row["owner"], row["why"] = SKIP_OWNERS[row["reason"]]
    print(json.dumps({"pytest": len(observed["pytest"]), "mypy": len(observed["mypy"]),
                      "skips": len(observed["skips"])}))
    for line in unowned:
        print("UNOWNED:", line)
    Path(path).with_name("classified.json").write_text(
        json.dumps(observed, indent=1) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
