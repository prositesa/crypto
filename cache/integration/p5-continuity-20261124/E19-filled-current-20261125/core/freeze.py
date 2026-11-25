"""Freeze the exact five new E19 tests and finite static evidence; never run product code."""

import ast
import datetime
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
OUT = Path(__file__).resolve().parent
AUTHOR = json.loads((OUT / "AUTHORING.json").read_text(encoding="utf-8"))
PATHS = AUTHOR["paths"]
BASE = AUTHOR["baseline"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, document):
    (OUT / name).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


head = git("rev-parse", "HEAD").decode().strip()
assert not git("status", "--porcelain")
checks = json.loads((OUT / "static-03/results.json").read_text(encoding="utf-8"))
assert checks["mypy"] == 0 and checks["owned_fresh_cache_removed"]
before = []
patch = []
inverse = []
new_trees = {}
for relative in PATHS:
    assert not (ROOT / relative).exists()
    listing = git("ls-tree", BASE, "--", relative)
    current = git("ls-tree", head, "--", relative)
    assert listing == current == b""
    data = (OUT / "candidate" / relative).read_bytes()
    tree = ast.parse(data)
    new_trees[relative] = tree
    assert checks["files"][relative] == {
        "sha256": sha(data), "ast": 0, "ruff": 0, "format": 0,
    }
    before.append({"path": relative, "baseline_absent": True, "current_absent": True,
                   "candidate_sha256": sha(data), "candidate_bytes": len(data)})
    lines = data.decode("utf-8").splitlines(keepends=True)
    patch.append("".join(difflib.unified_diff([], lines, fromfile="/dev/null", tofile="b/" + relative)))
    inverse.append("".join(difflib.unified_diff(lines, [], fromfile="a/" + relative, tofile="/dev/null")))
write("BEFORE-ABSENCE.json", before)
(OUT / "E19_FILLED.patch").write_text("".join(patch), encoding="utf-8", newline="")
(OUT / "E19_FILLED.inverse.patch").write_text("".join(inverse), encoding="utf-8", newline="")

# Apply and invert only the five verified-owned CACHE additions, never tracked paths.
proof = OUT / "inverse-proof"
proof.mkdir(exist_ok=False)
assert proof.resolve().parent == OUT.resolve()
for name in ("E19_FILLED.patch", "E19_FILLED.inverse.patch"):
    command = ["git", "apply", "--directory=" + proof.relative_to(ROOT).as_posix(), str(OUT / name)]
    for check in (True, False):
        completed = subprocess.run(
            [*command[:2], "--check", *command[2:]] if check else command,
            cwd=ROOT, capture_output=True,
        )
        assert completed.returncode == 0, completed.stderr
    for relative in PATHS:
        target = proof / relative
        if name == "E19_FILLED.patch":
            assert target.read_bytes() == (OUT / "candidate" / relative).read_bytes()
        else:
            assert not target.exists()

contracts = {
    "tests/unit/execution/e11_support.py": ["CrashPoint", "RowOrders", "Vacant"],
    "tests/unit/execution/face_support.py": ["fake_binance"],
    "tests/unit/execution/test_engine.py": ["NativeAdmission", "NativeAdmitted", "NativePlans"],
    "tests/unit/execution/test_reservations_handoff.py": ["live_world", "clock_config", "HandoffSource", "handoff_rig"],
    "tests/unit/execution/test_native_tx1.py": ["publication"],
    "tests/unit/execution/oms_normal_inputs.py": ["order"],
    "tests/unit/store/support.py": ["ProcessHandle", "PipeReader", "Child", "spawn"],
    "tests/contract/venue/venue_server.py": ["VenueServer"],
    "tests/contract/venue/binance_venue.py": ["FakeBinance"],
    "tests/contract/venue/wire_facts.py": ["RequestLog", "WireRequest", "SyntheticSettings"],
    "tests/contract/transport/fake_server.py": ["Conn", "LoopbackServer"],
    "tests/contract/transport/tls_material.py": ["make_ca", "make_server_certificate"],
    "src/trader/execution/engine.py": ["ExecEngine", "ExecStatus"],
    "src/trader/execution/dispatch.py": ["dispatch", "DispatchJournal"],
    "src/trader/execution/oms.py": ["OMS"],
    "src/trader/store/journal_db.py": ["DbJournal"],
    "src/trader/store/runtime.py": ["ExecutionStoreRuntime"],
    "src/trader/store/writer_lock.py": ["lock_path_for"],
    "src/trader/sys/service/entry_publication.py": ["NativeEntryPublication"],
    "src/trader/sys/service/risk_wiring.py": ["DurableRiskPublication"],
    "src/trader/sys/service/oms_publication.py": ["NativeOmsPublication"],
    "src/trader/sys/service/production_ports.py": ["StoreDispatchContexts"],
    "src/trader/adapters/binance/recon_reads.py": ["BinanceReconReads"],
    "src/trader/adapters/binance/trade_face.py": ["BinanceTradeFace"],
    "src/trader_domain/exec_machine.py": ["OrderEvidence", "apply_evidence"],
    "src/trader_domain/venue_models.py": ["VenueOrder"],
    "src/trader_safebox/gate/http.py": ["rehearsal_origins", "Connector", "Connection"],
    "src/trader_safebox/gate/server.py": ["Delivered"],
    "src/trader_safebox/sign/__init__.py": ["SignedRequest"],
}
contracts.update({
    "src/trader/adapters/binance/user_stream.py": ["decode_user_frame", "Attribution"],
    "src/trader/sys/service/recon_runtime.py": ["NativeLocalStateSource"],
    "src/trader/sys/service/order_records.py": ["NativeOrderRecords"],
    "src/trader/sys/service/sbox_channel.py": ["NativeImageChannelProfile", "NativeReadOpener"],
    "scripts/linux_uid_peer_fixture.py": [],
})
inventory = []
for relative, names in contracts.items():
    data = git("show", head + ":" + relative)
    assert (ROOT / relative).read_bytes() == data
    target = OUT / "source-contracts" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    tree = ast.parse(data)
    anchors = []
    for name in names:
        found = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
        assert len(found) == 1, (relative, name)
        node = found[0]
        anchors.append({"name": name, "line": node.lineno, "end_line": node.end_lineno})
    inventory.append({"path": relative, "sha256": sha(data), "anchors": anchors,
                      "same_as_claim_baseline": data == git("show", BASE + ":" + relative)})
write("SOURCE-CONTRACTS.json", {"read_current_head": head, "contracts": inventory,
    "source_changed_by_worker": False, "no_runtime_from_source_reading": True})

plan = Path("C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md")
plan_bytes = plan.read_bytes()
plan_lines = plan_bytes.decode("utf-8").splitlines(keepends=True)
(OUT / "ORIGINAL-E19-H2-PLAN.txt").write_text("".join(plan_lines[1736:1812]), encoding="utf-8")
write("PLAN-ANCHOR.json", {"path": str(plan), "sha256": sha(plan_bytes), "start_line": 1737,
    "coverage_authority": "Original E19/H2; subset is never phase acceptance"})

assertions = []
for relative, tree in new_trees.items():
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            assertions.append({"path": relative, "line": node.lineno, "oracle": ast.unparse(node.test)})
write("ASSERTION-INVENTORY.json", {"new_assertions": assertions,
    "existing_assertions_removed": 0, "existing_test_or_helper_edits": 0,
    "classifications": {
        "external_producer": "parent fills only an actual already-posted E6 order through FakeBinance.fill; exact generated stream bytes fsynced and decoded by production decode_user_frame",
        "commit": "actual original OMS ACK observed without changing callback return/error, then NativeOmsPublication.fill performs actual FULL financial/fill/order/outbox transaction",
        "process": "owned fresh sessions, pidfd SIGKILL after committed fill/before protection, stale holder record and distinct restarted child",
        "durability": "exact table/financial bytes, same DB and parent-log inode, original audit prefix plus exactly one native startup-grade row, FULL/WAL/integrity",
        "recheck": "two original resume calls and duplicate submit issue no extra POST; actual BinanceReconReads confirms parent FILLED quantity/client ID; no durable mutation",
        "not_claimed": "this is not NativeOrderRecords/Guard/checkpoint/stop recovery; parent open position has no native stop in this slice",
    }})

write("COVERAGE-GAPS.json", {
    "status": "PREPARED_ONLY_RUNTIME_UNRUN_NO_E19_GUARD_PHASE_CREDIT",
    "new_control": "Original RC CP4 fill committed before protection: actual parent E6 fill -> production stream decoder -> native OMS FULL -> actual kill/new process same DB -> actual venue query",
    "known_runtime_prerequisite": "Root actual03 CP-C FAILED UNKNOWN instead of durable ACKED. This new control intentionally requires actual RECORDED/ACKED first and must not bypass that failure; separate causal producer repair follows.",
    "OPEN": [
        "Root Linux DIAG/whole qualification/native load/container acceptance",
        "stop-reached/reply-unread CP4, stop SENT/pre-byte CP4s and kill during actual repair",
        "actual NativeOrderRecords/AsyncOmsRuntime/native Recon checkpoint and durable Guard receipt",
        "protected native read IMAGE policy publisher + real UID1010 listener through the actual test broker/toolchain",
        "existing protection-image replay into fresh native desk with original deadline, boot, fill/decision/economic lineage",
        "actual recovery protection; unprotected_after_recovery is NOT zero in this intentionally pre-protection persistence slice",
        "full RC/EX switch/campaign/golden/exit keys, shared-DB20/200, full mutations, power cut/clock jump/midnight obligations",
    ], "all_acceptance_rows": "OPEN",
})

write("DELTA-PROOF.json", {
    "claim_baseline": BASE, "frozen_read_head": head, "leased_new_paths_only": PATHS,
    "all_three_before_absent_at_baseline_and_current": True,
    "all_existing_product_tests_helpers_docs_hardening_byte_held_by_worker": True,
    "tracked_worktree_clean_at_freeze": True,
    "new_package_static_view": "unchanged pyproject + original ancestor __init__ files; no lint/scanner exemption",
    "forward_and_inverse_applied_only_owned_cache": True,
    "inverse_restored_absence_for_every_new_path": True,
    "product_import_tests_or_runtime_on_windows": False,
    "static01": "Ruff RED typing-only import; strict Mypy GREEN; retained",
    "static02": "Ruff RED import grouping only; strict Mypy GREEN; retained",
    "static03": "three AST/Ruff/format and strict Mypy GREEN; reused unchanged parent/test lint",
})

tracked = list(AUTHOR["context_held"]) + ["tests/hardening/h2/test_kill_loop.py", "tests/hardening/h2/cp_pwr_child.py",
           "pyproject.toml", "tests/__init__.py", "tests/integration/__init__.py",
           "tests/hardening/__init__.py", "tests/hardening/h2/__init__.py"]
held = []
for relative in tracked:
    data = git("show", head + ":" + relative)
    assert (ROOT / relative).read_bytes() == data
    held.append({"path": relative, "sha256": sha(data), "existing_file_unchanged": True})
write("HELD-EXISTING-PATHS.json", held)

members = [p for p in OUT.rglob("*") if p.is_file()
           and not any(part in {"start-sync", "start-sync-host", "end-sync", "inverse-proof"} for part in p.relative_to(OUT).parts)
           and p.name not in {"MANIFEST.json", "E19-FILLED.zip", "DELIVERY.json"}]
rows = [{"path": p.relative_to(OUT).as_posix(), "sha256": sha(p.read_bytes()), "bytes": p.stat().st_size}
        for p in sorted(members)]
write("MANIFEST.json", {"created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "claim_baseline": BASE, "frozen_read_head": head, "path_count": len(PATHS), "paths": PATHS,
    "scope": "CACHE_NEW_TESTS_E19_FILLED_SLICE_ONLY", "runtime": "UNRUN", "members": rows})
members.append(OUT / "MANIFEST.json")
archive = OUT / "E19-FILLED.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as target:
    for path in members:
        target.write(path, path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    assert len(saved.namelist()) == len(set(saved.namelist())) == len(members)
    for path in members:
        assert saved.read(path.relative_to(OUT).as_posix()) == path.read_bytes()
assert not git("status", "--porcelain")
delivery = {
    "manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()),
    "patch_sha256": sha((OUT / "E19_FILLED.patch").read_bytes()),
    "inverse_sha256": sha((OUT / "E19_FILLED.inverse.patch").read_bytes()),
    "archive_sha256": sha(archive.read_bytes()), "archive_members": len(members),
    "CRC_and_all_member_bytes_verified": True,
    "AST_Ruff_format_strict_Mypy": {"files": len(PATHS), "exit": 0},
    "tracked_worktree_clean": True, "runtime": "UNRUN", "all_acceptance_rows": "OPEN",
}
write("DELIVERY.json", delivery)
print(json.dumps(delivery))
