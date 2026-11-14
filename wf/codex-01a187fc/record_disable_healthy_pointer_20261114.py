"""Reconcile canonical current pointers after the separately archived healthy1."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
H = B / "portal-http-runtime-next-v1"
claim_dir = H / "actual2-repair-claim-v1"
now = datetime.now(UTC).isoformat()
sync_path = claim_dir / "SYNC_RESULT.json"
assert not sync_path.exists()
sync_path.write_text(json.dumps({"at": now, "original_session": 59083, "original_sync_invoked_after_claims": True, "terminal": True, "exit_code": 1, "status": "LOCK_HELD", "tool_chunk": "b88217", "mirror_credit": "UNCONFIRMED", "lock_broken": False, "deletion_waiver": False}, indent=2) + "\n", encoding="utf-8", newline="\n")
release_path = claim_dir / "SOURCE_RELEASE.json"
assert not release_path.exists()
release_path.write_text(json.dumps({"at": now, "pushed_claims": "af80ee922acc796a57f4035ee9ef889bd8469c7f/main56c3c9a0840b1ffd044c1414916c5e9b19add407", "claim_sha256": "2806f1edde77951a328d6eb6d2d86f4a515060aa2b81d8853d07d3278f8f3331", "author": "p6_safebox_failure", "task": "SAME_HTTP195_ACTUAL2_REPAIR", "allowed_source": ["src/trader_dash/__init__.py", "src/trader_dash/app.py"], "semantics": "Declarative immutable safe response bytes EXACT to prior canonical policy; original declaring guard and original header equality checks in actual factory before FastAPI/native effects, retain same safe operands and source seals. No import-time-call disguise, current-global recapture or authority flag.", "all_other_source7_paths": "HOLD unless measured Root amendment before edit", "old52_and_safeoperand2": "UNCHANGED", "gates_native_or_main_edits_by_author": False}, indent=2) + "\n", encoding="utf-8", newline="\n")
actual_path = H / "disable-healthy1-preparation-v1/DIAG-P6-DISABLE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json"
assert hashlib.sha256(actual_path.read_bytes()).hexdigest() == "fae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8"


def run(*args):
    return subprocess.run(args, cwd=R, check=True, capture_output=True, encoding="utf-8").stdout.strip()


assert run("git", "diff", "--cached", "--name-only") == ""
head = run("git", "rev-parse", "HEAD")
hf = R / "docs/HANDOFF.md"
before = hf.read_bytes()
lines = before.decode("utf-8").splitlines(keepends=True)
nl = "\r\n" if b"\r\n" in before else "\n"
for i, line in enumerate(lines):
    if line.startswith("ANSWER ") and "PORTALDISABLE7 " in line:
        lines[i] = f"ANSWER {now} TO ROOT / CODEX-P5: PORTALDISABLE7 HEALTHY1 ACTUAL PASS; Draft197 source666535/Tb2ca/all2543 exact, actual canonicalROOTfae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8 =1PASS/CLEAN5.57s/step7.4s, raw31ba42b5/receipt4ddbd81a held and actualownedlabelabsence saved. Tests actual original HUMAN disable/journal plus CURRENT no-op, no native1001/1002/1003/wholephase credit. CurrentdefaultPG67GREEN5f63/static7PASS245/CP024f/sourceC0d580 retained onoriginalHEAD; terminalHF7b5f8f3781aef7f4093ae1fe3a604a2908e9c81c pushed/remoteverified/cleanreleasedfromGatetoRoot, source7HOLD. Remaining new/changed/affected selectors being qualified read-only byGate, expected139literalcases aftersubtractinghealthy1 only; runtimeHOLD until sharedHTTPactual2 app/init repair qualified/integrated into197 with newidentity, avoid immediate-invalidated replays. HTTPoldNORMAL66RED12608P2F retained/sourceownerSBoxactual2claim2806; no B/wholeGREENupgrade. Native/default/cohort/earlyconsumers/VERSION/requiredgates/finalintegratedreview/verifiedmerges/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8/P5appIMAGE.3held/no paidLIVErouteract. Originalsync59083TERMINALLOCKHELD1 retained underactual2claim, no lockbreak/deletionwaiver/fullmirrorcredit. Root owns onlyDisabletaskGitHF+maincoord; SBoxownsHTTPtask/source2 only." + nl
    elif line.startswith("| P6 paired provider disable consumer |"):
        lines[i] = "| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / source7HOLD +RootTaskGitHF / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | Healthy1actualPASS/CLEANfae9308f on666/all2543 exact; terminalHF7b5f8f3/cleanreleased. PG67GREEN5f63/static7PASS245/CP024f/sourceC0d580 retained. Remaining selectorqualification READONLY; runtimeHOLD pending sharedHTTPactual2repair/newsource integration. Native/default/full67/phaseIR/merge/release/full6 OPEN. |" + nl
    elif line.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in line:
        lines[i] = line.replace("ALLnew54UNRUN", "newhealthy1PASS/CLEANfae9308f; remaining139HOLDpendingHTTPsharedinputrepair/newidentity")
    elif line.startswith("| Phase 6 full closure (then 7, then 8) |"):
        lines[i] = line.replace("new54UNRUN", "healthy1PASSfae/remainingHOLD")
after = "".join(lines).encode("utf-8")
assert after != before and run("git", "rev-parse", "HEAD") == head and hf.read_bytes() == before
hf.write_bytes(after)
run("git", "diff", "--check", "--", "docs/HANDOFF.md")
run("git", "add", "--", "docs/HANDOFF.md")
assert run("git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
run("git", "commit", "-m", "docs: record actual disable healthy pass and shared input repair debt")
run("git", "push", "origin", "main")
print(json.dumps({"main": run("git", "rev-parse", "HEAD"), "sync_result": str(sync_path), "source_release": str(release_path)}))
