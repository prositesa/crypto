"""Preserve open source findings and release only an isolated reviewed metadata branch."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
TA = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113"
xp = lambda p: Path("\\\\?\\" + str(p))
digest = lambda b: hashlib.sha256(b).hexdigest()
def packet(path, expected):
    raw = xp(path).read_bytes()
    assert digest(raw) == expected, str(path)
    return json.loads(raw)
request = packet(B / "native-market-schema-review-v1/P5_PHYSICAL_SOURCE10_HANDOVER_REQUEST.json", "b488edf1fb1445f5915942bdaf338f69079cd089ea579e30e71f659a3dece665")
joined = packet(B / "native-market-schema-review-v1/CORRECTED10_JOINED_SOURCE_REVIEW.json", "ef9f4e3dac97c84d6ec2c4f24c04d450bd8eb46b08cb43b2d8eea0084a06ee16")
delta = packet(B / "native-market-schema-review-v1/OPEN1_CORRECTED_SOURCE2_DELTA_REVIEW.json", "5635814efa9ad4219669e0f230fab63249e59bade49a4fab742f0c635e78e618")
assert delta["open_findings"] == [] and joined["target10"] == request["target10"]
for name, expected in request["independent_reviews"].items():
    packet(B / "native-market-schema-review-v1" / name, expected)
for name, expected in delta["identity_checks"]["effective_plans_master_before_and_after_exact"].items():
    assert digest((R / name).read_bytes()) == expected, name
candidate = B / "native-market-schema-open1-cache-repair-author-v1/checkpoint-001-final-source2/candidate"
before = {}
branch_before = {}
for name, expected in request["before10"].items():
    assert name != "deploy/router/bootstrap.toml"
    p = R / name
    before[name] = digest(p.read_bytes()) if p.exists() else "ABSENT_NEW_PATH"
    assert before[name] == expected, name
    q = subprocess.run(["git", "-c", "core.fsmonitor=false", "show", request["proposed_base"] + ":" + name], cwd=R, capture_output=True)
    branch_before[name] = digest(q.stdout) if q.returncode == 0 else "ABSENT_NEW_PATH"
    assert branch_before[name] == expected, (name, "branch base")
    assert digest(xp(candidate / name).read_bytes()) == request["target10"][name], name
at = datetime.now(timezone.utc).isoformat()
review = {"at": at, "reviewer": "RootCodex01a1d35d", "source_freeze_sha256": "e03b47e1eca14dd75387a4f516f9ddf6d90ced95a34db62a9173558ccded676b", "status": "OPEN2_SOURCE_ONLY_NO_CHECKER_OR_TEST_EXECUTION", "findings": [{"id": "HYG-R1", "cause": "Unknown If.test executes before branch; Try body executes before except/finally. New proof passes precondition/preTry facts into branches and may suppress a nested Raise after arbitrary eager effects.", "scope": "_statement_findings facts propagation", "minimal_control": "owned function; unknown probe in If.test; nested owned metadata predicate then builtin Raise. Target that exact Raise, not an unrelated finding."}, {"id": "HYG-R2", "cause": "_ModuleBindings ignores ExceptHandler.name and other string binders; exception alias RuntimeError may be a caller callable, while new guard treats it as the unshadowed native exception constructor.", "minimal_control": "two owned functions, unknown RHS in try, except BaseException as RuntimeError, owned is-not predicate then raise RuntimeError. Also MATCH/capture and finally contexts."}], "disposition": "Frozen e03b remains cache-only UNQUALIFIED; author repairs after integrated factory review. Unknown imported production tails and five actual mutable tables remain RED; no actual87 finding removed or pass claimed.", "phase5": "OPEN"}
raw = json.dumps(review, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
with (R / ".cache/p5-hyg-local-review/ROOT_REVIEW_OPEN2.json").open("xb") as f:
    f.write(raw)
review_sha = digest(raw)
grant = {"at": at, "owner": "RootP6Codex01a1d35d-6f16/win-naji; RootP5 coordinator01a1d35d-362d", "status": "PHYSICAL_SOURCE10_ISOLATED_BRANCH_ONLY_HANDOVER", "request_sha256": "b488edf1fb1445f5915942bdaf338f69079cd089ea579e30e71f659a3dece665", "joined_review_sha256": "ef9f4e3dac97c84d6ec2c4f24c04d450bd8eb46b08cb43b2d8eea0084a06ee16", "target10": request["target10"], "canonical_before10": before, "base_before10": branch_before, "branch": request["proposed_branch"], "base": request["proposed_base"], "temporary_review_worktree": request["proposed_worktree"], "condition_before_source": "P6 records exact branch/task claim assistant+session+machine in existing HANDOFF, commits/pushes and invokes normal sync before edits.", "scope": "Only exact ten reviewed metadata producer paths in this isolated claimed branch. Canonical and current P5 working source remain frozen. No whole-file overwrite of P5 Store/app; future ordinary merge must preserve its genuine PAPER/health inputs.", "qualified_now": "Actual canonical7/new3absence, exact base7/new3absence, all candidate10 bytes, original independent reviews+closed delta, current effective six plan/spec inputs verified. FactoryR8 type2 PASSa29f is bounded to explicit8eff context, not Store10 compatibility.", "unmet": "All46 source controls UNRUN; P5 factory review F17 open, Source/Store/health/R17/Candle integration/current architecture/gates outstanding; genuine Core SchemaFact Root export absent/HOLD.", "limits": ["No main/P5-source integration, merge/auto-merge/readiness", "No runtime/Docker/build/SSH/ARM/router/deploy/RouterOS/LIVE permission from this source handover", "No protected bootstrap/credential IO", "Any later meaningful runtime window separately coordinated with frozen-source/static/affected architecture proof", "Metadata-only schema5 actual FULL then NORMAL, exact core.db+market.db, unsupported nonempty refuses unchanged; no fabricated facts/versions/Paper substitution"], "phase5": "OPEN", "phase6": "OPEN"}
raw = json.dumps(grant, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
with (TA / "P6_MARKET_SCHEMA_SOURCE10_PHYSICAL_BRANCH_HANDOVER.json").open("xb") as f:
    f.write(raw)
grant_sha = digest(raw)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    old = p.read_bytes()
    lines = old.decode("utf-8").splitlines()
    for i, text in enumerate(lines):
        if text.startswith("ANSWER ") and "MARKET_SCHEMA_METADATA10 SOURCE_RELEASED_CACHEONLY" in text:
            lines[i] = "ANSWER " + at + " TO ROOT / CODEX-P6: MARKET_SCHEMA_METADATA10 PHYSICAL_SOURCE10_ISOLATED_BRANCH_ONLY handover " + grant_sha + ". Requestb488/joinedef9/delta5635 read+hashed; actualcanonical7/new3absence, c434base7/new3absence, target10+sixplan/specpins verified. Only codex/p6-market-schema-metadata fromc434 inclaimedtemporaryreviewcopy AFTER P6claimcommit/push/syncattempt; no canonical/P5overwrite/mainmerge/runtime/build/native/router/deploy/LIVE release. Oldcache391 grant retainedhistorical. All46UNRUN/CoreSchemaFactRootexportmissing/currentPAPER-Store-factory-Clockhealthqualification/fullL10/P5/P6OPEN. No fresh acceptance from existingstatic6dc6/sourceC0; futuremerge must preserve currentP5Source9/R17/health withoutwholefileoverwrite."
        elif text.startswith("ANSWER ") and "TO ROOTP6 / native-market-schema-owner-request" in text:
            lines[i] = "HISTORICAL cache-only grant superseded only for isolated SOURCE10 branch by " + grant_sha + ": " + text
        elif text.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in text:
            lines[i] = text.replace("IndependentwholeR5+deltaR6-R8 reviewOPEN, actual16casesUNRUN;", "IndependentfactoryR8 reviewOPEN F17: mutableSysprimitive/unissuedrole-values beforeRootauth and FundingCode reauth afterquoteawait. Authorrepairprioritybeforeowner5Servicechange, no new Root/issuer. HYGpartiale03b RootreviewOPEN2 " + review_sha + " forcondition/Try factpropagation+stringbinders, cacheONLYunqualified; noactual87pass. Actual16casesUNRUN;")
        elif text.startswith("| P6 actual market schema metadata producer |"):
            lines[i] = "| P6 actual market schema metadata producer | RootP6Codex01a1d35d-6f16 / isolatedsource10branch released / win-naji | SOURCE10branch-onlyhandover " + grant_sha + "/requestb488/joinedef9. Canonical+basebefore10/target10+sixeffectivepinsverified; claimbranchfromc434 thenexact10only. No canonical/P5overwrite/runtime/mainmerge. All46UNRUN/Coreexport/currentPAPERqualification/fullL10/P5/P6OPEN. |"
        elif text.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = text[:-2] + " CurrentindependentreviewF17OPEN bootstrap-before-get/role-values/Fundingpostawait; authorrepaircachepriority, actualtypea29fnotbehaviouracceptance. |"
        elif text.startswith("| P5 import hygiene current closed boundaries |"):
            lines[i] = text[:-2] + " Partialsourcee03b RootreviewOPEN2 " + review_sha[:12] + ", notintegrated/no87pass; fixbranchfacts/stringbinders thenrealcrosssourceproof. |"
        elif text.startswith("| P5 owned PAPER query/protection state |"):
            lines[i] = text.replace("No sourceauthored/type/runtime/review/acceptanceyet.", "Cacheauthoringunderway/originalbinding-mapidentitytuple retained; safecheckpointthenfactoryF17repairprioritybeforeServicejoin. No physical/type/runtime/review/acceptanceyet.")
    updates.append((p, old, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    old = p.read_bytes()
    text = old.decode("utf-8")
    needle = "الدمج في فرع العمل WIP: المراجعة المجمعة والتأهيل الحالي و16حالة تشغيلية باقية؛"
    assert needle in text
    text = text.replace(needle, "الدمج في فرع العمل WIP: المراجعة المستقلة أبقتF17مفتوحا للتحقق قبل قراءة مرجعsys ومدخلات الأدوار، وإعادة تحقق استدعاء التمويل بعد الانتظار؛ يصلحها المؤلف قبل وصلة الحالة التالية. مراجعة مصنفHYGالجزئيe03b أبقت ملاحظتين " + review_sha[:12] + "؛ لم يدمج ولم يُحسب إزالة للإخفاقات87. التأهيل الحالي و16حالة تشغيلية باقية؛", 1)
    updates.append((p, old, text.encode("utf-8")))
for p, old, new in updates:
    assert p.read_bytes() == old
for p, old, new in updates:
    p.write_bytes(new)
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: preserve open source reviews and scoped metadata handover", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=env, check=True)
    print("COMMIT", str(root), subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
with (TA / "ACTIONS_01A1D35D.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": at, "action": "open_source_reviews_and_P6_source10_isolated_grant", "HYG_review_sha256": review_sha, "grant_sha256": grant_sha, "sync99256": "LOCK_HELD1", "phase5": "OPEN"}, ensure_ascii=False) + "\n")
print("HYG_REVIEW_SHA256", review_sha, "SOURCE10_GRANT_SHA256", grant_sha)
