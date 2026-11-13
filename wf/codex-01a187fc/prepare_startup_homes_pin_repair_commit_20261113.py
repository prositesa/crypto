"""Attach the exact repair's rule/ledger and prepare its current HANDOFF event."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-homes-pin-repair-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
proof_raw = (E / "REPAIR_PROOF.json").read_bytes()
assert sha(proof_raw) == "540f78beae6960545aa67c48de66781e1db0266f14941a57ed729c42707695da"
p = json.loads(proof_raw)
assert p["total_literal_changes"] == 6 and set(p["static"]) == {"ruff", "format", "mypy"}
assert all(row["exit"] == 0 for row in p["static"].values()) and p["source_before_after_static_held"] is True
original29 = json.loads((B / "root-final007-preservation-preflight-v1/SOURCE29.json").read_bytes())
pins = {**{name: row["sha256"] for name, row in original29.items()}, **p["after_pins"]}
assert len(pins) == 33 and all(sha((W / name).read_bytes()) == expected for name, expected in pins.items())
rule = (
    "2026-11-13 IMAGE identity-pin propagation: a reviewed helper's changed whole-file identity must reach every actual consumer pin, "
    "including test pins of the policy that pins that helper, in the same delivery. Trace and compute that finite transitive hash chain before editing; "
    "preserve original bytes and prove only the declared identity literals changed. Existing pre-gate stale-pin guards remain authoritative. "
    "This never changes a frozen file's kind/binding, policy logic, permissions, limits or assertions, and grants no native/deployment acceptance."
)
ledger = (
    "### Startup Homes identity-pin propagation (2026-11-13)\n\n"
    "Root's current-STATUS Homes grammar changed its physical identity from e17a5a6c to c0ede44b while the Root policy and three retained deploy tests still pinned the old file. "
    "Original canonical pre-gate on source8c752f/T25f538 refused with seven diagnostics across four files, source2513 before/after exact; no HEALTHY6 runtime case started. "
    "The original RED and originals remain in startup-vertical-source-lease-v1/root-final007-healthy6-orchestration-v1 and root-homes-pin-repair-v1/BEFORE.\n\n"
    "Claimcd42cdd4 was committed before edits as1597c977. The measured repair changes four Homes identity literals and the two existing test literals for the resulting RootPolicy identity, "
    "23f70ffa to cd702836. No other source byte changes: whole-byte inverse, normalized whole AST, all native policy function ASTs and all assertion ASTs are exact. "
    "The four files have no MANIFEST rows or FROZEN headers; MF321e43 and every kind/binding remain unchanged. Ruff/format/strictMypy4 passed on held bytes, proof540f78be. "
    "The existing automated pre-gate pin checks are reused; no flag, scope, classifier or grant is relaxed. Fresh composed pre-gate and actual healthy/affected/native acceptance remain required. "
    "The matching AGENTS rule requires tracing the finite transitive identity chain rather than updating only its first pin.\n"
)
docs = {"AGENTS.md": rule, "docs/spec/mistakes-ledger.md": ledger}
for name, addition in docs.items():
    path = W / name
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    assert addition.split("\n", 1)[0] not in text and b"\r\n" not in raw
    saved = E / "DOCS_BEFORE" / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    assert not saved.exists()
    saved.write_bytes(raw)
    assert path.read_bytes() == raw
    path.write_bytes(raw.rstrip(b"\n") + b"\n\n" + addition.encode("utf-8") + b"\n")
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT repairs EXACT six identity SHA literals/four companion files "
    "under prior tracked CLAIMcd42cdd4/claimcommit1597c977. Four Homes e17a5a6c→reviewedc0ede44b plus two test RootPolicy23f70→cd702836; "
    "explicit Root_FIXED baseline exception ONLY _PRODUCTION_HOME_SHA identity value. All other bytes inverse-exact; normalized whole AST/all native "
    "policy functions/all assertions unchanged, no RootABI/argv/grant/payload/limit/kind/binding change. Actual source4 Ruff/format/strictMypy PASS, "
    "beforeafter held, REPAIR_PROOF540f78beae6960545aa67c48de66781e1db0266f14941a57ed729c42707695da. Original4 preserved BEFORE/<repo-path>; "
    "new frozen AFTER/<repo-path> pins: policycd702836, relay70554f43, status-cancelfe9539c8, image-context81a6e0e6. Rule+ledger samecommit "
    "records missed transitive pin propagation; existing canonical stale-pin guard reused unchanged. Original29 source pins/own statics/source-review7fd4600b "
    "retained exact, added4 separate dependency set/composed33/count2513, MF321e43/kinds/PIN bindings unchanged. Bounded SAME integrated-batch delta review "
    "pending finalH/T; no native/default/phase inference. Original3da pre-gate source8c752f remains actualRED1/7diagnostics4files/source2513exact, "
    "never relabelled; HEALTHY6 never launched. NEXT freeze this repair H/T/count2513, same original3da default pre-gate on fresh detached tree, "
    "then only on actualGREEN original845 HEALTHY6 plain5/sixcases and archive actualPASS/FAIL; stop/report further cascade or nonzero. "
    "New5 AST75functions249cases retained/no repeated original29 checks; Root alone releases later formal affected/whole scope. "
    "Current paired Core0073dc5/SBox06a45/RootHomes c0ed source held, original all failures/historical baselines preserved. "
    "Same delegated Root p6_gate_orchestrator exclusive W Git/index/HF, Root no concurrent edits. DraftPR193 OPEN/DRAFT/noautoMerge. "
    "STARTUP/default/native/Homes/cohort/portal/VERSION/release/finaltrain/verifiedmerge/deploy/full6 OPEN; syncLOCK_HELD/cachemirrorUNCONFIRMED."
)
event = {"expected_head": "1597c977c9b4e3bc68423a7449c43c58a1410973", "evidence_leaf": "repair-commit-v1",
         "stage_files": [*p["after_pins"], "AGENTS.md", "docs/spec/mistakes-ledger.md"], "source_pins": pins,
         "now": now, "summary_prefix": "- حُجز تصحيح ست بصمات في أربعة ملفات",
         "summary": "- صُححت ست بصمات في أربعة ملفات لمسارSTATUS عند الإقلاع، وثبت بقاء السياسة والتأكيدات مطابقة فيما عدا قيم الهوية. فحوص المصدر الأربعة ناجحة، والإخفاق الأصلي محفوظ؛ التالي الفحص المجمّع ثم الحالات الست السليمة. التشغيل والراوتر والبوابة والنشر والقبول الكامل للمرحلة٦ باقية.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator same task / win-naji; codex/p6-current-status-startup | THISCOMMIT exact6literal/4companion repair CLAIMcd42/claim1597; Homes4e17a→c0ed/RootPolicy2test23f→cd702, no other bytes/functions/assertions/ABI/grants/kinds changed. Inverse/wholeAST/source4 Ruff-format-strictMypyPASS/proof540f78be. Original29 held+dependency4/composed33/count2513/MFe43fixed; rule+ledger samecommit. OriginalPGRED1 preserved/healthy6NOTRUN. NEXT same source frozenH/T→original defaultPG→healthy6onlyGREEN; bounded batch deltaC0pending, no formal/native/default/portal/VERSION/finaltrain/release/merge/deploy/full6acceptance. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |",
         "commit_message": "fix: propagate reviewed Homes identity through Root policy and deploy pins",
         "scope": "EXACT_SIX_LITERAL_FOUR_FILE_REPAIR_STATIC_ONLY_NO_RUNTIME_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_homes_pin_repair_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes()), "proof_sha256": sha(proof_raw),
                  "source33_pins": len(pins)}))
