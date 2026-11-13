"""Frozen AST census/subtraction and existing-task claim; no test imports or runs."""
from pathlib import Path
import ast
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-remaining243-v1"
P = B / "root-fixture1-failed1-orchestration-v1/pregate"
H, TREE = "6022deb708bd66cd6e354048e1de45047edcab47", "b2098f9a7b0535c08485cfd54bbcf538952bbb34"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pg_raw = (P / "RESULT.json").read_bytes()
assert sha(pg_raw) == "2bda6a7b4556d21da7616de167c5b9f8aac36804a503acfade598f51e5e7c408"
pg = json.loads(pg_raw)
assert pg["head"] == H and pg["tree"] == TREE and pg["exit"] == 0 and len(pg["actual_affected_paths"]) == 54
after_raw = (P / "AFTER.json").read_bytes()
assert sha(after_raw) == pg["after_sha256"]
after = json.loads(after_raw)
assert after["git_metadata_count"] == after["physical_included_count"] == 2513
assert "deploy/router/bootstrap.toml" not in after["files"]
source_receipt = json.loads((B / "root-homes-pin-repair-v1/fixture1-source-commit-v1/RESULT.json").read_bytes())
pins = source_receipt["source_pins"]
assert len(pins) == 33 and all(after["files"][name]["sha256"] == value for name, value in pins.items())
helper = R / "_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py"
helper_raw = helper.read_bytes()
assert sha(helper_raw) == "1051081e6ff89eee04b395658c15af4deb437bb03d35b81ac450a9bbfc5a335f"
definitions = [node for node in ast.parse(helper_raw.decode("utf-8")).body if isinstance(node, ast.FunctionDef) and node.name in {"literal_names", "census"}]
assert len(definitions) == 2
namespace = {"ast": ast, "sha": sha}
exec(compile(ast.Module(body=definitions, type_ignores=[]), "<pinned-pure-AST-census>", "exec"), namespace)
files = ["tests/unit/service/test_brain_current_status.py", "tests/unit/brain/test_current_status_control_worker.py",
         "tests/safebox/attestd/test_current_status_context.py", "tests/safebox/attestd/test_current_status_native_execution.py",
         "tests/unit/deploy/test_brain_current_status_root.py"]
rows = []
for name in files:
    raw = (Path(pg["worktree"]) / name).read_bytes()
    assert sha(raw) == after["files"][name]["sha256"] == pins[name]
    rows.extend(namespace["census"](name, raw))
assert len(rows) == 75 and sum(row["literal_cases"] for row in rows) == 249
excluded_raw = (B / "root-pin-repair-healthy6-orchestration-v1/healthy6/SELECTORS.json").read_bytes()
assert sha(excluded_raw) == "4e2b371759421b35c829b714ed3f5983ebfae208052841725fff605bc696dc62"
excluded = json.loads(excluded_raw)
assert len(excluded) == len(set(excluded)) == 5
by_selector = {row["selector"]: row for row in rows}
assert sum(by_selector[name]["literal_cases"] for name in excluded) == 6
remaining = [row for row in rows if row["selector"] not in excluded]
assert len(remaining) == 70 and sum(row["literal_cases"] for row in remaining) == 243
assert sha(helper.read_bytes()) == sha(helper_raw)
assert not E.exists()
E.mkdir()
for name, value in {"SELECTORS.json": [row["selector"] for row in remaining], "ALL_NEW249_AST.json": rows,
                    "EXCLUDED6_AST.json": [by_selector[name] for name in excluded]}.items():
    (E / name).write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
preflight = {"head": H, "tree": TREE, "git_metadata_count": 2513, "new5_functions": 75, "new5_literal_cases": 249,
             "excluded_functions": 5, "excluded_literal_cases": 6, "remaining_functions": 70, "remaining_literal_cases": 243,
             "source33_pins": pins, "frozen_new5_pins": {name: pins[name] for name in files},
             "selectors_sha256": sha((E / "SELECTORS.json").read_bytes()), "pregate_sha256": sha(pg_raw),
             "pure_AST_helper_sha256": sha(helper_raw), "no_reserved_literal_request": True,
             "required_formal_scope_from_actual_pregate": pg["actual_affected_paths"],
             "prior6": "Original681 HEALTHY6 5PASS1FAIL +current6022 failed1PASS; exclude exact five functions/six literal cases, never freshwhole6 credit.",
             "status": "FROZEN_AST_PREPARATION_ONLY_NO_IMPORTS_OR_EXECUTION"}
(E / "PREFLIGHT.json").write_bytes((json.dumps(preflight, indent=2) + "\n").encode("utf-8"))
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP Root RELEASES same source H6022deb708bd66cd6e354048e1de45047edcab47/"
    "Tb2098f9a7b0535c08485cfd54bbcf538952bbb34/count2513 to original845 DIAGNOSTIC REMAINING243 ONLY. Existing currentPG2bda6a7b "
    "GREEN54/all2513held reused, no redundantPG. Frozen AST actual new5=75functions249cases minus exactfive prior functionselectors/sixcases "
    "(Core repaired1,RunnerDATA1,nativeclient1,SBslot2,Rootgolden1) =70functions243cases; original6 neverselected/replayed. "
    "Preparation root-remaining243-v1/PREFLIGHT.json SHA" + sha((E / "PREFLIGHT.json").read_bytes()) + "; selectors" + preflight["selectors_sha256"] + ". "
    "Source33 current9afe/CD702/MFe43/pins held, original7fd4+pin71fa+Rootfixture9ef source-only C0 reused; no source edits. "
    "Root CONDITIONALLY also releases original845 NORMAL focused legA complete actual54 pre-gate affectedpaths ONLY IF actual243GREEN/CLEAN "
    "and same source33/reviews/input identity remain exact. Full54 includes original architecture/hardening/SBoxfrozen; no diagnostic/base/delta/"
    "scope override/handpicked17. Each terminal gets currentHF samecommit before nextstage; anyRED stops+actualarchive+ownerreport, no formal fallthrough. "
    "OldHEALTHY6 remains1FAIL5PASS/resulta7ac/receipt1b821 and repaired1PASS9f736/e892; sixdistinct across2receipts, notfreshwhole6. "
    "Source same6022 despite latest docs95a; WGit/HF exclusive delegated p6_gate_orchestrator, RootzeroW edits/isolatedportalwork allowed. "
    "No runtime result for243 or54 yet; expectedformal count is measured actual not guessed. Native/default/cohort/portal/VERSION/release/finaltrain/"
    "verifiedmerge/deploy/full6 OPEN, DraftPR193 OPEN/DRAFT/noautoMerge. Latest sync/status99892LOCK_HELD/cachemirrorUNCONFIRMED/no break."
)
event = {"expected_head": "95a9b0b4ed0695d3cb7a46cfa488056aa95ad4ce", "evidence_leaf": "remaining243-claim-commit-v1",
         "stage_files": [], "source_pins": pins, "now": now,
         "summary_prefix": "- نجحت الحالة المصححة وحدها بعد نجاح فحص المصدر",
         "summary": "- حُجز تشغيل٢٤٣ حالة جديدة متبقية على المصدر الثابت، مع استبعاد الحالات الست الناجحة بدقة. بعد نجاحها فقط يبدأ النطاق المتأثر الكامل الذي حدده الفاحص؛ أي إخفاق يُحفظ ويوقف الانتقال. الراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | RELEASED same6022/Tb2098/2513/source33held; currentPG2bda54GREEN reused. Frozen AST75fn249 -5fn6cases=70fn243remaining; prior6NOTselected. NEXT original845 diagnostic243+archive+terminalHF; onlyactual243GREEN/CLEAN+sameinputs permits normal845 completeactual54A/noflags/overrides. AnyREDstops/ownerreport. Old1F5P+repaired1PASS retained/notfreshwhole6. Originalreview7fd4+71fa+9efC0 sourceonly held; no sourceedit/expectedformalcountguess. Native/default/portal/VERSION/release/finaltrain/merge/deploy/full6OPEN, Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge; sync99892LOCK_HELD. |",
         "commit_message": "docs: release remaining startup controls and conditional full affected qualification",
         "scope": "CLAIM_ONLY_REMAINING243_AND_CONDITIONAL_ORIGINAL_COMPLETE54_NO_RUNTIME_RESULT"}
path = R / "_wf/codex-01a187fc/startup_remaining243_claim_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes()), "functions": 70, "cases": 243,
                  "selectors_sha256": preflight["selectors_sha256"]}))
