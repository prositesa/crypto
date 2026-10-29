"""Combine the P78-3 review runs into one table (printed as JSON)."""

import json
import sys
from pathlib import Path

E = Path(sys.argv[1])


def load(name: str) -> dict:
    return json.loads((E / name).read_text(encoding="utf-8"))


eng = load("rerun-engineer-windows.json")
eng_linux = load("killer-check-linux-attempt1.json")
own_w = load("rv-windows.json")
own_l = load("rv-linux.json")
kill_w = load("killer-check-windows-results.json")
kill_l = load("killer-check-linux-results.json")
prep_all = load("rp-prep-all-results.json")

rows = []
for ident, row in own_w.items():
    entry = {"id": ident, "file": row["file"], "desc": row["desc"], "windows": row["status"],
             "windows_tests": row["tests"], "windows_first_failure": row["failed_tests"][:1]}
    if ident in own_l:
        entry["linux"] = own_l[ident]["status"]
    for suffix, table in (("@prep-all", prep_all), ("@prep", kill_w), ("@parsers", kill_w)):
        if ident + suffix in table:
            entry["other_existing_tests" + suffix] = table[ident + suffix]["status"]
            entry["other_existing_failure" + suffix] = table[ident + suffix]["failed_tests"][:1]
    if ident + "@killers" in kill_w:
        entry["proposed_killer_windows"] = kill_w[ident + "@killers"]["status"]
        entry["proposed_killer_failure"] = kill_w[ident + "@killers"]["failed_tests"][:1]
    if ident + "@killers" in kill_l:
        entry["proposed_killer_linux"] = kill_l[ident + "@killers"]["status"]
        entry["proposed_killer_linux_failure"] = kill_l[ident + "@killers"]["failed_tests"][:1]
    rows.append(entry)
for ident, row in own_l.items():
    if ident in own_w:
        continue
    entry = {"id": ident, "file": row["file"], "desc": row["desc"], "linux": row["status"],
             "linux_tests": row["tests"], "linux_first_failure": row["failed_tests"][:1]}
    if ident + "@killers" in kill_l:
        entry["proposed_killer_linux"] = kill_l[ident + "@killers"]["status"]
        entry["proposed_killer_linux_failure"] = kill_l[ident + "@killers"]["failed_tests"][:1]
    rows.append(entry)

print(json.dumps({
    "slice": "P78-3-providers adversarial test-strength review",
    "head": "4f06a5b3d10075709015e3d3fb74287268301033",
    "copies": "git archive of the head extracted to copy (Windows), copy-linux (Linux leg B), "
              "copy-k (head + tests/unit/brain/test_rv_killers.py); each mutant applied alone, "
              "file restored byte-exact (sha256 asserted); copies diffed equal to the head after.",
    "kill_rule": "KILLED only with a FAILED test line; exit != 0 without one is ERROR, gate "
                 "infrastructure failure is INFRA (rv-linux-infra-attempt1.json, not counted)",
    "engineer_rerun": {
        "windows": {k: {"status": v["status"], "first_failure": v["failed_tests"][:1]}
                    for k, v in eng.items()},
        "F3_linux": {"status": eng_linux["F3"]["status"],
                     "first_failure": eng_linux["F3"]["failed_tests"][:1]},
    },
    "own_mutants": rows,
    "proposed_killers_on_head": {
        "windows": "killers-on-head-windows.log: 29 passed, 1 skipped (Linux-only RF2), "
                   "2 failed (test_k_rsc1, pins the module docstring the head contradicts)",
        "linux": "killers-on-head-linux.log: 31 passed, 2 failed (test_k_rsc1)",
    },
}, indent=1, ensure_ascii=False))
