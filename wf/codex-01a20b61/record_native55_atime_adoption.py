"""Record exact source reuse and the actual static result without upgrading unrun Linux controls."""

import json
from pathlib import Path


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
result = json.loads((CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-atime-adoption-v1/result.json").read_text(encoding="utf-8"))
if any(row["exit"] for row in result["reports"]) or not all(row["p7_byte_exact"] for row in result["rows"].values()):
    raise RuntimeError("Atime source adoption/static checks are incomplete")
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
if "P6-NATIVE55-ATIME-ADOPTED" in text:
    raise RuntimeError("Preserve the existing actual-source result")
line = "\n- **P6-NATIVE55-ATIME-ADOPTED-20261124:** exact P7 two-file patch a5dd99fe/source-package d07a4780 is now adopted after claim efe58b28 and normal sync LOCK_HELD (preserved). Actual source/test bytes match candidates8bcc23e8/c8954c0e; Ruff/format/strictMypy2 GREEN. fresh_artifacts validates real wheel bytes/hash/ZIP once, then compares nine stable OS custody/write-change fields; legitimate access-time movement alone is excluded. No root source/wheel/inode/mode/content/link/UID/size/mtime/ctime protection is removed. Source b915 changed-input x86B2552 and A_NOT_REQUIRED receipts remain exact historical evidence; the new atime code/direct5 Linux controls and integrated review are UNRUN at this commit, P7 owns their execution. Before native, require exact reviewed source and official changed-input x86 GREEN/fresh load/locks, P7 component on test2, P6 actual Root/default on test, globalmax2/P5 priority. Never retry the known-bad b915 reader or claim that its local pre-freeze refusal reached native.\n"
text = text.replace("# HANDOFF: current work\n", "# HANDOFF: current work\n" + line, 1)
ledger_path = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger_path.read_bytes()
ledger = ledger_before.decode("utf-8")
title = "### A whole-stat comparison rejected a valid wheel after its own hash read (P6/P7,2026-11-24)"
if title in ledger:
    raise RuntimeError("Preserve prior artifact-boundary lesson")
ledger += "\n\n" + title + "\n\nP7 native55 preparation on b915 stopped locally before any freeze, SSH or native receipt: all5 pinned wheel hashes matched, but reading them moved st_atime_ns while nine stable custody/write fields remained unchanged (first proof c2d1dd584029). The original fresh_artifacts source also compared whole os.stat_result. Reused exact P7 patch a5dd99fe: one named nine-field device/inode/mode/link/UID/GID/size/mtime_ns/ctime_ns comparison, preserving real ZIP/hash/source checks and rejecting physical inode/mode/content changes. P7 glue successor removes redundant wheel reads and delegates validation once to the original courier. Direct5 Linux physical-file cases are prepared, not run at this commit; actual adopted Ruff/format/strictMypy2 GREEN. Lesson: a legitimate read can update access time; do not use it as a content or custody version. Preserve actual stable fields and content validation, rather than bypassing the refusal or refreshing pins from unverified bytes. No native execution or phase acceptance is inferred from this host-boundary repair.\n"
if path.read_bytes() != before or ledger_path.read_bytes() != ledger_before:
    raise RuntimeError("Concurrent VERSION evidence write")
path.write_bytes(text.replace("\r\n", "\n").encode())
ledger_path.write_bytes(ledger.replace("\r\n", "\n").encode())
