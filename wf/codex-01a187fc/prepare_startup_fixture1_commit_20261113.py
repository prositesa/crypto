"""Reuse the held author's one-literal fixture packet and prepare its source/docs commit."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
F = B / "core-runner-author-v1/checkpoint-007-final-current10/actualfailed-fixture-repair-v1"
E = B / "root-homes-pin-repair-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_raw, proof_raw, static_raw = [(F / name).read_bytes() for name in ("CHECKPOINT.json", "SOURCE_PROOF.json", "STATIC_RESULT.json")]
assert sha(cp_raw) == "33feb2393906cce756e25769f89f46319730f7a13d09f74d84fcd7809ce8f12b"
assert sha(proof_raw) == "8c4c703e1851dcab7052872cee436249b1db4befd83b3790b44d77071cdd36d7"
assert sha(static_raw) == "aa25421b6185ce95ae9cf97fec9a04451c3c17ab37c670dc4cfb845e1645f5b0"
cp, proof, static = map(json.loads, (cp_raw, proof_raw, static_raw))
name = "tests/unit/service/test_brain_current_status.py"
assert set(cp["sources"]) == {name}
assert proof["whole_byte_inverse_exact"] and proof["whole_module_AST_inverse_exact"] and proof["all32_test_function_bodies_payloads_assertions_AST_exact"]
assert static["source_before_after_held"] and all(row["exit"] == 0 for row in static["checks"].values())
assert (W / name).read_bytes() == (F / "SOURCE" / name).read_bytes()
assert sha((W / name).read_bytes()) == cp["sources"][name]["sha256"]
review = json.loads((B / "integrated-review-v1/DELTA_HOMES_PIN_SOURCE_REVIEW.json").read_bytes())
pins = dict(review["composed_source_pins_sha256"])
pins[name] = cp["sources"][name]["sha256"]
assert len(pins) == 33 and all(sha((W / path).read_bytes()) == value for path, value in pins.items())
rule = "2026-11-13 native fixture basenames: before first healthy integration execution, validate concrete constructor literals against their defining source contract. Synthetic fixture path labels keep required production basenames. Correct fixture-only contract errors without weakening guards, preserve original actual results, and rerun only failed/unexecuted/concretely affected scope."
ledger = "### Current STATUS fixture basename refused before its subject (2026-11-13)\n\nOriginal845 HEALTHY6 on681dfb was actual1FAIL+5PASS/CLEAN: startup_data passed startup-brain.sock to the original BrainServer, which requires brain.sock, so its constructor refused before the tested startup path. Original raw1a6cae9a/receipt1b821804/resulta7acbc83 and all five successes remain retained. The original author corrected that single helper basename; production server8e791a1a, all32 test bodies/assertions/payloads and other9 Core sources remain exact. Fixture packet33feb239/proof8c4c703e proves byte/moduleAST inverse; own Ruff/format/strictMypy1 PASSaa25421b is reused. Fresh original pre-gate then only the original failed selector are next; no passed5 replay, freshwhole6 claim or default/native/phase acceptance. The matching AGENTS rule binds fixture constructor literals to the actual defining contract.\n"
for path_name, addition in {"AGENTS.md": rule, "docs/spec/mistakes-ledger.md": ledger}.items():
    path = W / path_name
    raw = path.read_bytes()
    assert addition.split("\n", 1)[0] not in raw.decode("utf-8") and b"\r\n" not in raw
    saved = F / "ROOT_DOCS_BEFORE" / path_name
    saved.parent.mkdir(parents=True, exist_ok=True)
    assert not saved.exists()
    saved.write_bytes(raw)
    assert path.read_bytes() == raw
    path.write_bytes(raw.rstrip(b"\n") + b"\n\n" + addition.encode("utf-8") + b"\n")
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT preserves original author fixture-only "
    "packet33feb239/proof8c4c703e/static1aa25421b PASS. Only startup_data literal startup-brain.sock→brain.sock line228 in already-owned "
    "tests/unit/service/test_brain_current_status.py, SHA7df7f952→9afe2d9a; byte/moduleAST inverse and all32 test bodies/assertions/payloads exact, "
    "other9 original007 +all production/source32 unchanged. No constructor/BrainServer8e791a1a guard relaxation. Existing current claim/source assignment "
    "recorded79976000 before source repair; same author source1/HOLD, delegated Root p6_gate_orchestrator exclusive W Git/index/HF. "
    "Rule+ledger samecommit; no repeated own static33, own static1 reused on exact held dependency inputs. Original29+pin4 reviewed source33 changes "
    "only this fixture leaf; RootPolicycd702/MFe43/policyfunctions/grants/ABI/limits/kinds fixed. Original ONE review7fd4+pin-delta71fa reused, "
    "Root bounded fixture-delta source review pending/sourceonly and not diagnostic blocking. Prior source681 originalPG54GREENbc3b retained "
    "historical at that source. Actual original845 HEALTHY6 remains RED1FAIL+5PASS/CLEAN/receipt1b821804/resulta7acbc83; five actualPASS never replayed "
    "and no fabricated freshwhole6GREEN. NEXT sealed current H/T/count2513, fresh original3da defaultPG→original845 diagnostic ONLY failedCore1 selector "
    "on dedicated detached worktrees; archive actualPASS/FAIL, stop/report nonzero, formal54/unrunremaining not released. Core87/SBox100/Root62 "
    "census249 unchanged; no native/default/provider/cohort approval. Own workflow unexecuted post-PASS skips mapping assertion corrected105108 "
    "with preserved0b52/proof4286e93d; originalRED unaffected/no tests replayed/canonicaltools unchanged. Latest sync/status99892LOCK_HELD "
    "cachemirrorUNCONFIRMED/no break. DraftPR193 OPEN/DRAFT/noautoMerge. STARTUP/version/canary/default/Homes/cohort/portal/release/finaltrain/"
    "verifiedmerge/deploy/full6 OPEN; no formal/native/LIVE/paid/deploy operations."
)
event = {"expected_head": "79976000a439cb0bfae910a66a8caa374a60ca49", "evidence_leaf": "fixture1-source-commit-v1",
         "stage_files": [name, "AGENTS.md", "docs/spec/mistakes-ledger.md"], "source_pins": pins, "now": now,
         "summary_prefix": "- نجح الفحص المجمّع وخمس حالات لمسارSTATUS عند الإقلاع",
         "summary": "- حُفظ تصحيح اسم المقبس في تجهيز الحالة الفاشلة فقط، وفحوص ملفه الثابتة ناجحة مع ثبات الشروط والتأكيدات. الإخفاق الأصلي وخمس النجاحات محفوظة؛ التالي فحص المصدر ثم الحالة الفاشلة وحدها. باقي المتأثر والراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / Coreauthor fixture1 +delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | THISCOMMIT fixture1 literal basename repair packet33feb239/source9afe2d9a/proof8c4c703e/static1aa254PASS reused. All32testbodies/assertions+production+other32 sourcepins held; rule+ledger samecommit. PriorPG54GREENbc3b historical681; actualHEALTHY6 RED1F5P/CLEAN1b821 retained/passed5neverreplay. Originalreview7fd4+pin71fa sourceC0 retained/Rootfixture-deltapending. NEXT freshcanonicalPG→failedCore1ONLY/archive; no formal54/native/default/portal/VERSION/release/finaltrain/merge/deploy/full6acceptance. Toolskips105108/4286metadataonly/no rerun; sync99892LOCK_HELD/mirrorunconfirmed. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |",
         "commit_message": "test: retain required native brain socket basename in startup fixture",
         "scope": "ONE_FIXTURE_LITERAL_AND_RULE_LEDGER_NO_PRODUCT_CHANGE_OR_RUNTIME_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_fixture1_source_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes()), "source33_pins": len(pins)}))
