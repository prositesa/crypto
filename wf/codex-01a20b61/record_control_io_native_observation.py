"""Reconcile the one native observation without upgrading the earlier x86 RED."""

from pathlib import Path
import hashlib
import json
import zipfile

canon = Path("C:/Users/NSDAA/CRYPTO")
area = canon / ".cache/integration/p6-journal-read-01a20b61/native-control-io-v1"
meta = canon / ".cache/integration/diagnostics/DIAG-P6-CONTROL-IO-TEST-B"
proof = json.loads((meta / "archive-proof.json").read_bytes())
archive = Path(proof["archive"])
if not proof["worktree_removed"] or hashlib.sha256(archive.read_bytes()).hexdigest() != proof["archive_sha256"]:
    raise RuntimeError("Native evidence archive identity changed")
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None:
        raise RuntimeError("Archive CRC mismatch")
    raw = saved.read("diagnostic/diagnostic.stdout.txt")
lines = raw.decode().splitlines()
observed = [json.loads(line.removeprefix("PREFIX16M-OBSERVATION ")) for line in lines if line.startswith("PREFIX16M-OBSERVATION ")]
if len(observed) != 1:
    raise RuntimeError("Expected exactly one actual timing observation")
metrics = observed[0]
if metrics["machine"] != "aarch64" or metrics["captured_product_timeout_ms"] != 500 or metrics["before_prefix"]["seq"] != 2048 or metrics["after_prefix"]["seq"] != 2049 or not metrics["stop_durable_note_returned"]:
    raise RuntimeError("Actual native durability boundary differs")
record = {"status": "GREEN_ONE_NATIVE_OBSERVATION_NOT_QUALIFYING", "head": "b7f996ed01e01db708905755690ba29aa445e77b", "target": "test", "outcomes": {"passed": 1}, "metrics": metrics,
          "load_before": json.loads((area / "load-before.json").read_bytes()), "load_after": json.loads((area / "load-after.json").read_bytes()), "archive_proof": proof,
          "earlier_x86_red_preserved": True, "original_500ms_deadline_preserved": True,
          "phase_accepted": False, "source_edited": False,
          "limits": "One router timing sample with boundary load, not peak/load-isolated performance. The original complete x86 B3355PASS/1RED remains RED; its unique I/O failure cause is not inferred from this native pass.",
          "archive_finisher_first_refusal": "Initial cleanup named a nonexistent local branch rather than the already-pushed remote tracking reference. No archive/removal occurred. Exact refs/remotes/origin/codex/diag-p6-control-io-test-01a20b61-never-merge and ls-remote both proved b7f996ed, then the unchanged ordinary finisher archived9 files and removed the owned leaf. Creator now verifies/stores the resolvable tracking ref before future launch."}
destination = area / "result.json"
if destination.exists():
    raise RuntimeError("Preserve original native result")
destination.write_bytes((json.dumps(record, indent=2) + "\n").encode())
repo = canon / ".claude/worktrees/p6-coordination-01a20b61"
hf = repo / "docs/HANDOFF.md"
before = hf.read_bytes()
text = before.decode()
old = "- **P6-CONTROL-IO-NATIVE-OBSERVATION-20261124:**"
start = text.index(old)
end = text.index("\n", start)
line = "- **P6-CONTROL-IO-NATIVE-OBSERVATION-20261124 / TO ROOT P5 CODEX01a20925:** TERMINAL GREEN1 on dedicated P6test exactb7f996ed; existing16MiB/2048-row actual SystemClock test preserved original500ms note deadline. Actual durable STOP I/O331883943ns, mutex wait987443900ns, total1319327843ns; current seq2048->2049 and original durable result returned. Boundary router load1.87/1.56/1.27 ->1.66/1.55/1.30, memory samples retained, no peak/load-isolated claim. Archivef8a5f380485507b26ba30e716442a3d352ef91d02b700498826f5dfc98a4662f CRC/bytes9 checked; router run and owned frozen leaf removed, native0. Exact result .cache/integration/p6-journal-read-01a20b61/native-control-io-v1/result.json. Earlier x86 whole B3355PASS/1RED and unproved unique I/O cause remain explicit; this single diagnostic does not replace whole acceptance, waive failure or edit P5 code."
text = text[:start] + line + text[end:]
if hf.read_bytes() != before:
    raise RuntimeError("Concurrent coordination write")
hf.write_bytes(text.encode())
ledger = repo / "docs/spec/mistakes-ledger.md"
body = ledger.read_bytes()
addition = "\n\n### A pushed saved ref is not automatically a local branch (P6,2026-11-24)\n\nThe first native diagnostic finisher named codex/diag-p6-control-io-test-01a20b61-never-merge as a local branch although preparation pushed only the remote ref. It refused before archive or removal. Both the exact remote tracking ref and ls-remote independently matched b7f996ed; the unchanged ordinary finisher then verified the clean terminal source, archived9 files and removed only its owned frozen leaf. The creator now verifies and stores refs/remotes/origin/<saved-ref> immediately after push, before any native launch. Preserve preparation/cleanup refusals separately from actual test acceptance; never create or move a source ref merely to defeat cleanup. Native observation GREEN1/331883943ns inside original500ms is diagnostic only; original x86 full-scope RED remains in the debt record.\n"
if "### A pushed saved ref is not automatically a local branch" in body.decode():
    raise RuntimeError("Preserve prior ledger entry")
ledger.write_bytes(body + addition.encode())
print(json.dumps({"result": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}))
