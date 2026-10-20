"""Mechanically correct review totals and record exact current pre-runtime state."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
readiness = json.loads((HERE / "market-source-tests-readiness.json").read_bytes())
rows = []
for name, proof in readiness["legacy_proof"].items():
    raw = (HERE / "market-source-root-baseline" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == proof["baseline_sha256"]
    tree = ast.parse(raw)
    definitions = sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for node in tree.body)
    assertions = sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
    assert assertions == proof["old_assertions"]
    assert proof["assertions_exact"] and proof["all_old_definitions_exact_after_only_writer_keyword_removal"]
    rows.append({"path": name, "definitions": definitions, "assertions": assertions})
assert len(rows) == 12
totals = {key: sum(row[key] for row in rows) for key in ("definitions", "assertions")}
assert totals == {"definitions": 347, "assertions": 904}
handoff = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before_handoff, before_updater = handoff.read_bytes(), updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-market-source-review.json").read_bytes())
assert hashlib.sha256(before_updater).hexdigest() == prior["updater_sha256"]
old = "447 definitions and1004 assertions"
new = "347 definitions and904 assertions"
text = before_handoff.decode("utf-8").replace("\r\n", "\n")
updated_memory = before_updater.decode("utf-8")
assert text.count(old) == updated_memory.count(old) == 1
text = text.replace(old, new)
updated_memory = updated_memory.replace(old, new)
note = """- ACTIVE pre-runtime freeze readiness: producer12 final0ef7ee63 (bridge4e1c2b11),
  root3 unchanged94e2/ea7f/28d0 and finaltest16 readiness51eaf963 are source-read
  closed by final living review8a32d409/8b85cbf9. No functional run yet. Current
  registered-runner identity is checked before/after copying; native removal control
  records STALE synchronously before cleanup, with no fake completion/Root donor.
  Earlier manually summed legacy totals were wrong; mechanical baseline totals are
  347 definitions and904 assertions across12 unchanged legacy test/support files.
  The earlier review metadata and original source/test REDs are preserved honestly.
  NEXT rootfreeze full933 inputs, first reviewed Linux/Windows component checks;
  preserve results/fix concrete failures. FullR11/ENTRY/deploy remain incomplete.

"""
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
board_old = "ACTIVEnativeMarketSource15source/16test root3/producer12staticsPASS, prefix/producer/runnerreviews; finalhandovercutset+nativepositivecontroltestsfreezePENDING; nofunctionalrun/noENTRYauthority."
board_new = "ACTIVEnativeMarketSource15source/16test staticsPASS+source/testreview8a32d409; final0ef7/51eaf ready forroot933freeze+FIRSTfocusedruntime; nofunctionalrun/noENTRYauthority."
assert text.count(board_old) == 1
text = text.replace(board_old, board_new, 1)
point = updated_memory.index("CURRENT ")
updated_memory = updated_memory[:point] + "CURRENT " + datetime.now(UTC).isoformat() + " ACTIVE pre-runtime readiness.\n" + note + updated_memory[point:]
history = HERE / "market-source-native-history/update-memory-before-market-source-preruntime.py"
assert not history.exists()
assert handoff.read_bytes() == before_handoff and updater.read_bytes() == before_updater
history.write_bytes(before_updater)
handoff.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before_handoff else "\n").encode("utf-8"))
updater.write_bytes(updated_memory.encode("utf-8"))
with (HERE / "market-source-root-legacy-count-correction.json").open("x", encoding="utf-8") as stream:
    json.dump({"rows": rows, "totals": totals, "prior_manual_totals": {"definitions":447,"assertions":1004}, "runtime":False}, stream, indent=2)
print(json.dumps({"corrected_mechanical_totals": totals, "same_existing_handoff_and_memory_updater": True}))
