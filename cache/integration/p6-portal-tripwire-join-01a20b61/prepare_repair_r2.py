"""Preserve refused preparation and correct its one exact Portal anchor."""

import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-portal-tripwire-join-01a20b61")
original = (ROOT / "repair_contexts.py").read_text(encoding="utf-8")
target = ROOT / "repair_contexts_r2.py"
if target.exists():
    raise RuntimeError("Preserve prior repaired preparation")
original = original.replace('OUT = ROOT / "context-repair"', 'OUT = ROOT / "context-repair-r2"', 1)
if original.count('_assert_portal_disable_methods') != 2:
    raise RuntimeError("Expected only the refused old/new anchor pair")
original = original.replace('_assert_portal_disable_methods', '_assert_portal_core_network_context')
target.write_text(original, encoding="utf-8", newline="\n")
(ROOT / "context-repair/preparation-refusal.json").write_text(json.dumps({"status": "PREPARATION_REFUSED_BEFORE_ANY_TRACKED_WRITE", "cause": "Exact following helper is _assert_portal_core_network_context, not _assert_portal_disable_methods", "source_remained_sha256": "216b15128e91234527aa647f1a8b9bcefbeda4a4d4ad8ea8352ae414c34163f0", "dependent_static_commit_run": False}, indent=2) + "\n", encoding="utf-8")
print("Original refused preparation preserved; exact context anchor repaired in a successor")
