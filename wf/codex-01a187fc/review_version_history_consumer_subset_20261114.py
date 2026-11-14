"""Independent frozen-source review of history and current-status consumption."""
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-version-durable-status"
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
C = V / "author-v1/checkpoint-004-source28-frozen"
out = V / "integrated-review-v1/HISTORY_CURRENT_STATUS_SOURCE28_REVIEW.json"
assert not out.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((C / "CHECKPOINT.json").read_bytes()) == "16e4fbbcd20f63c532821d1a03cd06eb5cecdcfe82bb1b996f3653a9195613a1"
cp = json.loads((C / "CHECKPOINT.json").read_text(encoding="utf-8"))
assert sha((C / "SOURCE_PROOF.json").read_bytes()) == cp["source_proof_sha256"]
assert sha((C / "SELECTORS.json").read_bytes()) == cp["selectors_sha256"]
subset = (
    "src/trader/sys/service/brain_installation_history.py",
    "src/trader/sys/service/brain_current_status.py",
    "src/trader/sys/service/brain_status_current.py",
    "src/trader/sys/service/brain_account_context.py",
)
sources = {}
for name in subset:
    raw = (W / name).read_bytes()
    assert sha(raw) == cp["sources29"][name]
    sources[name] = raw.decode("utf-8")
    ast.parse(sources[name])

def declaration(tree, name):
    return next(node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)

owner = ast.parse(sources[subset[1]])
poll = declaration(declaration(owner, "CurrentStatusOwner"), "poll")
calls = [(node.lineno, ast.unparse(node.func)) for node in ast.walk(poll) if isinstance(node, ast.Call)]
ordered = [next(line for line, function in calls if function == name) for name in (
    "AccountContextPublisher.publish_current_status", "CoreStatusCurrentProducer.bind_startup",
    "CurrentStatusOwner._consume_version", "BrainRuntime.admit_current_status",
)]
assert ordered == sorted(ordered)
history = ast.parse(sources[subset[0]])
transition = declaration(history, "_transition")
assert "candidate.record_hash in prefix.retired" in ast.unparse(transition)
assert "entry.record_hash not in prefix.retired" in ast.unparse(transition)
assert "candidate = previous" in ast.unparse(transition)
assert "old.cli_version == stable.cli_version" in ast.unparse(transition)
publisher_old = subprocess.check_output(["git", "show", "0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120:src/trader/sys/service/brain_account_context.py"], cwd=W).decode("utf-8")
publisher_now = sources[subset[3]]
assert publisher_now.replace('row["purpose"] in ("STARTUP", "VERIFIED_VERSION")', 'row["purpose"] == "STARTUP"').replace('operation.purpose in {"STARTUP", "VERIFIED_VERSION"}', 'operation.purpose == "STARTUP"') == publisher_old
result = {
    "at": datetime.now(UTC).isoformat(), "reviewer": "RootCodex01a1d35d-6f16/win-naji",
    "source_head": "72f4985dd6407086e76069b5bfa096630cccd2ba", "checkpoint_sha256": sha((C / "CHECKPOINT.json").read_bytes()),
    "status": "CLOSED0_SOURCE_ONLY_HISTORY_CURRENT_CONSUMER_SUBSET",
    "reviewed_sources": {name: cp["sources29"][name] for name in subset},
    "source_semantic_dispositions": [
        "Latest retired acceptance cannot produce a transition or consumption; any earlier same-provider unretired acceptance blocks the full transition chain.",
        "Only contiguous clean same-stable previous links walk backwards; the first different genuine CLI version selects the original oldACCEPTED/itsRETIRED/firstnewACCEPTED witnesses. Same-version release/tree metadata alone creates no VERSION.",
        "Historical replay never populates active native ownership. Current history must be the constructor-bound same Runtime/Server/installation owner/Journal/Clock by identity; checks precede helper replay and append.",
        "A consumed event remains denied across clean same-stable baselines; genuine repeated stable-pair transitions have different original3refs. Quota/backoff/runtime budget rules are unchanged.",
        "Actual original publisher context returns first, then seed/intent binds, then Journal consumption append/fsync, then post-fsync source/intent/event rechecks, then unchanged original Runtime admission. No dispatcher/outbox/send before this barrier.",
        "Append/unknown failure latches history HOLD and precludes clean retirement marker through current-prefix guard; no new empty process adopts or retires the prior lifetime's orphan.",
        "Native current installation is reobserved before/after context binding and later current/completed checks; old journal facts or event hash alone do not create READY or current authority.",
        "Publisher diff inverse is exactly two purpose predicates only, preserving original context16/identity/Root/current file/retirement behavior.",
    ],
    "early_findings": {"older_orphan": "CORRECTED_SOURCE", "retired_latest_consume": "CORRECTED_SOURCE", "strict_historical_parser": "Current semantic parser read; strict record/native model/legacy subset independently pending"},
    "scope_exclusions_and_open_integrated_edges": [
        "Gate independently reviews actual factory/native acceptance/physical retirement/close and original Clock property descriptor/fget/code edge; no closure claimed here.",
        "Independent record/native-purpose reviewer owns exact domain grammar/schema/legacy/ABI and related controls; no full Source28 verdict claimed here.",
        "All150 new cases UNRUN; this is source reasoning/AST/inverse qualification, not runtime proof or whole gate.",
        "Installed reader8/cohort/installer/rollback/actual canary/default/native acceptance STOP remains.",
    ],
    "source_tests_or_product_imports_executed": False, "full_integrated_review_closed": False,
    "phase_acceptance": False,
}
for name, pin in result["reviewed_sources"].items():
    assert sha((W / name).read_bytes()) == pin
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"path": str(out), "sha256": sha(out.read_bytes()), "status": result["status"]}))
