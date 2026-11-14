"""Integrate the claimed factory WIP and release its disjoint original-owner repair."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
F = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-native-paper-default-factory-r17-v1"
TA = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113"
xp = lambda p: Path("\\\\?\\" + str(p))
digest = lambda b: hashlib.sha256(b).hexdigest()
def packet(p, expected):
    raw = xp(p).read_bytes()
    assert digest(raw) == expected, str(p)
    return json.loads(raw)

join = packet(F / "r8-current-2b764-join-proof-v1/CURRENT_2B764_R8_JOIN_PROOF.json", "c42ca43e9fd9e56cf01d6caec963baabec86e72780cfdfe5152c2e60587f54ba")
freeze = packet(F / "SOURCE_FREEZE_GENUINE_NATIVE_PAPER_FACTORY_R8.json", "dcf817edcb34ddd00853ab8976c1a60a7b71e92f7f878876567d6ed10a06720c")
actual = packet(R / ".cache/p5-factory-r5-type4/r8-failed2-v1/MYPY2_RESULT.json", "a29f3099089b1f7b70ad26ab9759f07a26460288e7ad923e832f00950db0f218")
assert actual["process_exit"] == 0 and actual["all_input_identity"]
proposal = packet(F / "actual-ah-hyg2-owned-state-preflight-v1/READ_ONLY_OWNER_TABLE_PROPOSAL.json", "aca7626a0bc7050091ed5552b7aef37e267a0c16a901e820fb3bb674f0883988")
for name, expected in join["held_lower3_RAW"].items():
    assert digest((W / name).read_bytes()) == expected
changes = []
for row in join["source4_inverses"]:
    name = row["path"]
    p = W / name
    assert p.exists() is row["current_exists"], name
    before = p.read_bytes() if p.exists() else None
    assert (None if before is None else digest(before)) == row["current_sha256"], name
    after = xp(Path(join["delivery_folder"]) / name).read_bytes()
    assert digest(after) == row["R8_sha256"], name
    tree = ast.parse(after.decode("utf-8"), filename=name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert "request" not in [item.strip() for item in node.args[0].value.split(",")]
    changes.append((p, before, after))

at = datetime.now(timezone.utc).isoformat()
owned_pins = {name: info["sha256"] for name, info in proposal["original_source_pins"].items()}
for name, expected in owned_pins.items():
    assert digest((W / name).read_bytes()) == expected
owned_pins["src/trader/sys/service/paper_service.py"] = "e35c38e5bcbaff565a7a978a83efdfee423be067b446166f0510f707cd5a24c6"
claim = {"at": at, "owner": "RootCodex01a1d35d / native_quote_integrated_review / win-naji / samePR181", "parent_claim_sha256": "0d8b6441c27ff68e0e79c7351dc5d3202265065050fa7bb01388bc8e61dd287f", "proposal_sha256": "aca7626a0bc7050091ed5552b7aef37e267a0c16a901e820fb3bb674f0883988", "phase_plan_sha256": proposal["phase_plan_sha256"], "effective_owner": proposal["effective_scope"], "cache_write_paths_before_sha256": owned_pins, "scope": "Genuine Source-owned primary captures, existing binding-owned origins/stages, original issued-key active receiver slot; immutable Funding defining map + exact Service consumer; real PFS retained segment guard with original lazy refusal/order. Exact two existing tests plus minimal genuine causal controls. Existing Source5/journal4/economic5/Native9-10-4-8/public callback shapes held.", "VEN_correction": "Do not replace compared operand with a guard call or alter scanner. Preserve original early nonpool short-circuit; real retained guard must precede comparison on SAME pool.segment; catch only guard rejection to original fixed refusal. No eager scan, fake duplicate guard or altered original limits.", "limits": ["Cache-only authoring until Root source review/integration", "No new issuer/registry, method relocation, operational-state disguise or weak-GC cleanup", "All actual admission/retirement/failure debt retained", "No product imports/Mypy/runtime/PG/Docker by author", "Source4 type evidence stays bounded to old Source8eff; joint MappingProxy dependency needs actual affected qualification", "Candle/scanner/RootDomain/VEN files excluded", "Original tests/payload/oracles held except precise old-world-table to real owned-ledger observations and new genuine causal controls"], "phase5": "OPEN"}
raw = json.dumps(claim, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
claim_path = TA / "P5_OWNED_QUERY_PROTECTION_STATE5_CACHE_WRITE_LEASE.json"
with claim_path.open("xb") as f:
    f.write(raw)
claim_sha = digest(raw)
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    idx = next(i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s)
    text = lines[idx]
    text = text.replace("Physical SOURCE3 delivery onPR181 parent51d58: endpoint8b9accd9/Domain e3a8d4cf/VEN16f32a4b.", "Physical SOURCE3 f77511ae endpoint8b9accd9/Domain e3a8d4cf/VEN16f32a4b plus factoryR8 SOURCE4 inthisdelivery(2NEWfiles/currentpublic2592/static2112).")
    start, end = text.index("ActualR7 failed2 MypyRED41"), text.index("Original candle producer")
    text = text[:start] + "FactoryR8 actualfailed2 strictMypy PASS0 a29f3099/inputs2112+longshort+tool/configheld; actual35/25/41/readexit2 preserved. Same-object typedlocals retain exactrefusals; cleanad20/23bc boundedprior evidence reused, no freshwhole4pass. Physicalfactory4 176df597/e35c38e5/ad20/23bc nowWIP integrated afterfinitecurrent2b76joinc42ca43e; originallower3RAWheld. SameactualService.start ownsoriginalcollector/RiskEngine/cache/fundingloan/fullcollectScopeFuture; nofinancialpublish incollect. IndependentwholeR5+deltaR6-R8 reviewOPEN, actual16casesUNRUN; fullcurrentdependency/architecture/runtimequalification remainsOPEN. Completenessconsumer stillhonestlyUNKNOWN pendingoriginalpublisher-timeCandlejoin; defaultCoreOMS/admin/fullPAPER acceptance notdone. Original-owner-state5 cachewritelease " + claim_sha + " to native_quote_integrated_review afterproposalaca7626a: sameSourcecaptures/samebindingorigins-stages/samePrimaryKeyreceiverscope +immutableFunding/exactServiceconsumer +realretainedpoolguard; two originaltests, nooperationalstateconcealment or ABIrelaxation. " + text[end:]
    text = text.replace("NEXT finish exactfailed2 types, independent factory+Root3/candle review, implement genuine HYG/owner repairs then current affectedLinux.", "NEXT authorleasedowner5, finishconservativeHYG2/Candlefreeze+consumerjoin, currentstatic/affectedLinux andindependentintegratedbatchreview. P6Native155boundedPASSb612/freeDockerwindow, notP5/fullphasecredit.")
    lines[idx] = text
    for i, value in enumerate(lines):
        if value.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | PHYSICALR8 source4 176d/e35c/ad20/23bc WIP; current2b76joinc42c/lower3RAWheld. Actualstrictfailed2PASSa29f on2112frozenSource8effcontext; old35/25/41REDpreserved. Actual16cases/currentdependency+AHqualification/batchreview/consumerCandlejoin/CoreOMS/admin/default/fullphaseOPEN, no freshwhole4pass. |"
        elif value.startswith("| Phase 5 full closure |"):
            lines[i] = "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. PhysicalRoot3f775+factory4R8WIP, actualfactoryfailed2typesPASSa29f; no runtime/fullgatecredit. HYGpartialsource2/candleproducer+consumerjoin/genuineowner5/defaultCoreOMS-admin underway. ActualAH2835P4F126c retained; firstPAPER/full17exits/gates/ARM/review/merges/release-deployOPEN. |"
    row = "| P5 owned PAPER query/protection state | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | CLAIMED cachewrite5 " + claim_sha + "/proposalaca7626a aftercurrentR8factoryintegration. PFS8eff/PPS8ddd/Servicee35c/protectiontesta4c9/receivertest7ee3; actualSource/binding/issued-key lifetime, originaldebt/ABIs preserved, Fundingimmutable+exactconsumerjoin, realpoolguardbeforeunchangedoperand. No sourceauthored/type/runtime/review/acceptanceyet. |"
    assert not any(s.startswith("| P5 owned PAPER query/protection state |") for s in lines)
    index = next(i for i, s in enumerate(lines) if s.startswith("| P5 genuine native PAPER input factory |"))
    lines.insert(index + 1, row)
    changes.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    old = "لم تدمج الوصلة أو تختبر تشغيليا بعد."
    assert old in text
    text = text.replace(old, "اجتازR8 فحص الأنواع الفعلي للملفين (a29f3099، ثبات2112مدخلا والأدوات والأصل والنسخ)، دون إعادة الملفين السليمين. طُبّقت الوصلة بأربعة ملفات على فرعPR181 بعد إثباتc42c لحفظ إصلاحServiceالسابق؛ النواة القديمة وثلاثة ملفاتها محفوظة. الدمج في فرع العمل WIP: المراجعة المجمعة والتأهيل الحالي و16حالة تشغيلية باقية؛ اكتمال الشموع مازالUNKNOWN حتى وصلة وقتالنشر الأصلي، وربطCore/OMS/admin والقبول الكامل باقٍ. أُسند إصلاح ملكية الحالة الأصلي في خمسة ملفات محددة تحت " + claim_sha[:12] + "؛ لا تمويه لجداول عامة ولا استثناء للفحص أو تغيير للحدود.", 1)
    text = text.replace("الفحص التالي للملفين الفاشلين فقط والمراجعة المستقلة مفتوحان.", "فحصR8 التالي نجح فعليا كماهو مبين؛ نتائج الإخفاق لا يعاد تصنيفها، والمراجعة المجمعة والتشغيل الحالي باقية.")
    changes.append((p, before, text.encode("utf-8")))
for p, before, after in changes:
    assert (p.read_bytes() if p.exists() else None) == before, str(p)
for p, before, after in changes:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(after)
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
source_paths = [row["path"] for row in join["source4_inverses"]]
new_paths = [row["path"] for row in join["source4_inverses"] if not row["current_exists"]]
subprocess.run(["git", "-c", "core.fsmonitor=false", "add", "--", *new_paths], cwd=W, env=env, check=True)
heads = {}
for root in (W, R):
    paths = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"] + (source_paths if root == W else [])
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "feat: wire genuine native PAPER inputs into owned service lifetime", "--", *paths], cwd=root, env=env, check=True)
    heads[str(root)] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    print("COMMIT", str(root), heads[str(root)])
proof = {"at": at, "status": "SOURCE4_WIP_PHYSICALLY_INTEGRATED_TYPES_BOUNDED_PASS_REVIEW_RUNTIME_OPEN", "heads": heads, "factory_freeze_sha256": "dcf817edcb34ddd00853ab8976c1a60a7b71e92f7f878876567d6ed10a06720c", "current_join_sha256": "c42ca43e9fd9e56cf01d6caec963baabec86e72780cfdfe5152c2e60587f54ba", "actual_type2_result_sha256": "a29f3099089b1f7b70ad26ab9759f07a26460288e7ad923e832f00950db0f218", "source4": join["source4_inverses"], "owner5_lease_sha256": claim_sha, "independent_integrated_review": "OPEN", "runtime16": "UNRUN", "current_dependency_qualification": "OPEN", "phase5": "OPEN"}
raw = json.dumps(proof, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
with (TA / "ROOT_FACTORY_R8_PHYSICAL_INTEGRATION.json").open("xb") as f:
    f.write(raw)
with (TA / "ACTIONS_01A1D35D.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": at, "action": "factory4_WIP_physical_type2PASS_and_ownedstate5_cacheclaim", "proof_sha256": digest(raw), "lease_sha256": claim_sha, "source_commit": heads[str(W)], "phase5": "OPEN"}, ensure_ascii=False) + "\n")
print("INTEGRATION_SHA256", digest(raw), "LEASE_SHA256", claim_sha)
