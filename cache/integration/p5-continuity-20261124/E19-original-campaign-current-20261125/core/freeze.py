"""Freeze only original E19 campaign additions; no product imports or runtime."""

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
BASE, PATHS = AUTHOR["baseline"], AUTHOR["paths"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def write(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def segment(text, node):
    start = min([node.lineno] + [n.lineno for n in node.decorator_list]) - 1
    return "".join(text.splitlines(keepends=True)[start:node.end_lineno])


assert not git("status", "--porcelain")
head = git("rev-parse", "HEAD").decode().strip()
checks = json.loads((OUT / "static-01/results.json").read_text(encoding="utf-8"))
assert checks["mypy"] == 0 and checks["owned_fresh_cache_removed"]
forward, inverse, rows, held, added = [], [], [], [], []
for rel in PATHS:
    before = (OUT / "before" / rel).read_bytes()
    after = (OUT / "candidate" / rel).read_bytes()
    assert before == git("show", BASE + ":" + rel) == (ROOT / rel).read_bytes()
    assert checks["files"][rel] == {"sha256": sha(after), "ast": 0, "ruff": 0, "format": 0}
    old, new = before.decode("utf-8"), after.decode("utf-8")
    ot, nt = ast.parse(old), ast.parse(new)
    old_defs = [n for n in ot.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    new_defs = [n for n in nt.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    for node in old_defs:
        selected = [n for n in new_defs if n.name == node.name]
        assert len(selected) == 1
        assert segment(old, node) == segment(new, selected[0]), (rel, node.name)
        assert ast.dump(node, include_attributes=False) == ast.dump(selected[0], include_attributes=False)
        held.append({"path": rel, "name": node.name, "sha256": sha(segment(old, node).encode("utf-8"))})
    original = {n.name for n in old_defs}
    for node in new_defs:
        if node.name not in original:
            added.append({"path": rel, "name": node.name, "line": node.lineno, "end_line": node.end_lineno})
    rows.append({"path": rel, "before_sha256": sha(before), "candidate_sha256": sha(after)})
    forward.append("".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile="a/"+rel, tofile="b/"+rel)))
    inverse.append("".join(difflib.unified_diff(new.splitlines(keepends=True), old.splitlines(keepends=True), fromfile="a/"+rel, tofile="b/"+rel)))
(OUT / "ORIGINAL_CAMPAIGNS.patch").write_text("".join(forward), encoding="utf-8", newline="")
(OUT / "ORIGINAL_CAMPAIGNS.inverse.patch").write_text("".join(inverse), encoding="utf-8", newline="")
proof = OUT / "inverse-proof"
proof.mkdir(exist_ok=False)
assert proof.resolve().parent == OUT.resolve()
for rel in PATHS:
    p = proof / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((OUT / "before" / rel).read_bytes())
for filename, expected in (("ORIGINAL_CAMPAIGNS.patch", "candidate"), ("ORIGINAL_CAMPAIGNS.inverse.patch", "before")):
    command = ["git", "apply", "--directory="+proof.relative_to(ROOT).as_posix(), str(OUT / filename)]
    for check in (True, False):
        done = subprocess.run([*command[:2], "--check", *command[2:]] if check else command, cwd=ROOT, capture_output=True)
        assert done.returncode == 0, done.stderr
    assert all((proof/rel).read_bytes() == (OUT/expected/rel).read_bytes() for rel in PATHS)
write("DELTA-PROOF.json", {"baseline": BASE, "root_head_at_freeze": head, "path_hashes": rows,
    "every_original_function_and_class_byte_and_AST_exact": held, "added_blocks": added,
    "all3_original_test_bodies_and_Root_Environment_exchange_and_old_oracles_held": True,
    "no_product_or_other_test_path_edits": True, "runtime": "UNRUN",
    "forward_inverse_verified_only_owned_CACHE": True})

contracts = {
    "docs/RECONCILIATION.md": (397, 432),
    "docs/EXECUTION.md": (502, 525),
    "tests/unit/service/test_default_paper_execution.py": (407, 418),
    "tests/unit/service/test_default_paper_full_path.py": (118, 313),
    "tests/unit/service/test_native_paper_order_records.py": (715, 1142),
    "src/trader/sys/service/paper_execution.py": (420, 548),
    "src/trader_domain/risk_evaluate.py": (1485, 1530),
    "src/trader_domain/market_quality.py": (445, 470),
    "src/trader_domain/order_book.py": (114, 136),
    "src/trader_domain/exec_plan.py": (304, 325),
    "src/trader/marketdata/events.py": (45, 215),
    "tests/sim/test_exit_keys.py": (1, 60),
}
index = []
for rel, (first, last) in contracts.items():
    data = git("show", BASE + ":" + rel)
    assert (ROOT / rel).read_bytes() == data
    target = OUT / "source-contracts" / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    index.append({"path": rel, "sha256": sha(data), "start_line": first, "end_line": last})
plan_path = Path("C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md")
plan = plan_path.read_bytes()
(OUT / "ORIGINAL-E19-PLAN.txt").write_text("".join(plan.decode("utf-8").splitlines(keepends=True)[1736:1767]), encoding="utf-8")
(OUT / "ORIGINAL-C06-AND-E11.txt").write_text("".join(plan.decode("utf-8").splitlines(keepends=True)[123:133]) + "\n" + "".join(plan.decode("utf-8").splitlines(keepends=True)[1491:1504]), encoding="utf-8")
write("CONTRACTS.json", {"source_contracts": index, "canonical_plan": {"path": str(plan_path), "sha256": sha(plan)},
    "new_case_mapping": [
        {"id": "RC-FT20", "test": "test_rc_ft20_twenty_fresh_concurrent_submits_create_one_physical_primary", "authority": "RC-FT20 + PLAN E11 twenty identical concurrent intents", "expected": "one actual accepted PRIMARY,19 DUPLICATE_INTENT, exact same cid/terminal FULL records, no other order, audit/flat/debts/physical cleanup"},
        {"id": "RC-FT28", "test": "test_rc_ft28_external_depth_gap_refuses_entry_without_any_dispatch", "authority": "RC-FT28 book-gap and5XX clause + RC-U04/M§55", "expected": "native Hub sees missing book after actual external pu-gap/503, Risk refuses MISSING_ORDER_BOOK, no dispatch/order/fill or financial exposure; other FT28 variants remain OPEN"},
        {"id": "EX-T18", "test": "test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id", "authority": "EX-T18 original any NTC entry-gate closure + EX-77/RC-FT31 cancellation rule", "expected": "actual default working zero-fill entry canceled by same cid, exactly one safety CANCEL_ENTRY dispatch, no second primary/no fill; other EX18 variants remain OPEN"},
    ]})
write("INJECTION-AND-PROTECTION.json", {
    "only_fault_writes": ["declared external exchange BTC book baseline monotonically increases", "real loopback /fapi/v1/depth GET returns synthetic503 while fault context active"],
    "native_states_never_written": ["Store", "Root", "receipt", "Clock", "financial ledger", "order state", "Guard receipt", "capability", "native IMAGE"],
    "functional_wait": "FUNCTIONAL_JOURNAL_WAIT_MS only; same original caller deadline covers race/settings/submit/terminal; actual Hub subscription awaits, no sleep, busy spin or matching advance",
    "REST_restore": "restore original route, preserve advanced external IDs; no rollback/resync helper manufactures healthy receipts",
    "real_protection_oracles": "actual zero exposure/fills, same primary cid, risk refusal, actual cancel-by-id, immutable original record, audited FULL histories, empty retained debts and physical cleanup",
    "known_source_read_limit": "_market_events currently visibly observes market; no explicit entry-gate cancel scheduling found there. This is a source-read concern only; Root runtime is authoritative. EX18 has no skip/xfail/waived expectation.",
})
required_rc = [f"RC-FT{n:02d}" for n in [*range(1, 16), *range(17, 27), *range(28, 32)]]
required_ex = [f"EX-T{n:02d}" for n in [1,2,3,4,5,7,8,9,12,15,16,18]]
write("ORIGINAL-OBLIGATIONS-OPEN.json", {
    "original_E19_required_RC": required_rc, "original_E19_required_EX": required_ex,
    "all_row_acceptance": "OPEN; new3 are prepared subcases only, runtime UNRUN",
    "partial_new_coverage": {"RC-FT20": "fresh20 race only; leak/excess repair remains", "RC-FT28": "external book-gap/503 no-entry only; other original variants remain", "EX-T18": "zero-fill NTC gate-close cancel only; other originals remain"},
    "all_other_original_requirements_remain": ["every original switch variant", "RC-U01..U08 after every applicable campaign", "full real-child crash matrix and sharedDB20/200", "RC-FT01 full golden/hash", "clock/power/midnight", "filled protect-first/repair/emergency", "mutations/whole workflow/native/container/release"],
    "no_added_product_requirement_or_new_acceptance_list": True,
})

members = [p for p in OUT.rglob("*") if p.is_file() and not any(part in {"start-sync", "end-sync", "inverse-proof"} for part in p.relative_to(OUT).parts) and p.name not in {"MANIFEST.json", "DELIVERY.json", "ORIGINAL-CAMPAIGNS.zip"}]
write("MANIFEST.json", {"created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "baseline": BASE,
    "root_head_at_freeze": head, "paths": PATHS, "runtime": "UNRUN", "all_acceptance_rows": "OPEN",
    "members": [{"path": p.relative_to(OUT).as_posix(), "sha256": sha(p.read_bytes()), "bytes": p.stat().st_size} for p in sorted(members)]})
members.append(OUT / "MANIFEST.json")
archive = OUT / "ORIGINAL-CAMPAIGNS.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for p in members:
        z.write(p, p.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist())) == len(members)
    assert all(z.read(p.relative_to(OUT).as_posix()) == p.read_bytes() for p in members)
assert not git("status", "--porcelain")
delivery = {"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), "patch_sha256": sha((OUT / "ORIGINAL_CAMPAIGNS.patch").read_bytes()),
    "inverse_sha256": sha((OUT / "ORIGINAL_CAMPAIGNS.inverse.patch").read_bytes()), "archive_sha256": sha(archive.read_bytes()),
    "archive_members": len(members), "all_CRC_member_bytes_inverse_verified": True,
    "AST_Ruff_format_strict_Mypy": {"files": 3, "exit": 0}, "tracked_worktree_clean": True,
    "original3_case_bodies_Root_exchange_and_old_helpers_held": True, "new_original_subcases": 3, "runtime": "UNRUN", "all_row_acceptance": "OPEN"}
write("DELIVERY.json", delivery)
print(json.dumps(delivery))
