"""Claim necessary earlier callers/producer and the read-only candle consumer join."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
F = C / "genuine-native-paper-default-factory-r17-v1"
D = C / "genuine-quote-statistics-producer-r14-v1/default-native-consumer-v1/source-r14-v1/fresh-canonical-type6-r2-v1/actual-ah-i-failed4-triage-r17-v1"
TA = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113"
xp = lambda p: Path(str(p) if str(p).startswith("\\\\?\\") else "\\\\?\\" + str(p))
digest = lambda b: hashlib.sha256(b).hexdigest()
def packet(path, expected):
    raw = xp(path).read_bytes()
    assert digest(raw) == expected, str(path)
    return json.loads(raw)
contract = packet(F / "factory-f17-earlier-caller-design-r9-v1/CORE_CALLER_PRODUCER_CONTRACT_OPEN.json", "61ad13969f66474e106b4a8a0bbbcc6227f66863cee66017b766cfedfd16fe9c")
peer = packet(F / "independent-integrated-factory-review-v1/r8-root3-source7-v1/INDEPENDENT_FACTORY_R8_ROOT3_SOURCE_REVIEW_OPEN2.json", "e9bcf060de321cd1fda53b21cc2bcb7132b3a6c1adbdfd942c5f6999c3fba6fe")
types = packet(R / ".cache/p5-root-source3-current-type/RESULT.json", "9c08b850351888fcf8507be0ac0cc83d6cc454b1f017822a22ee84fead7f42d4")
assert types["process_exit"] == 0 and types["all_static2112_tools_metadata_identity"]
hyg = packet(D / "local-definition-proof-r2-v1/SOURCE_FREEZE_LOCAL_DEFINITION_SUBSET_R2.json", "11b4b68aaeb4f3052c4f7f21b16d1d15f4020d862ab6447c52dcbc653bd81270")
packet(D / "local-definition-proof-r2-v1/independent-source-review-r2-v1/INDEPENDENT_LOCAL_DEFINITION_R2_REVIEW.json", "0e45e1f5c32ddbfb8d39068154645a0d05188d666f2669a4bf92087628f57960")
cf = C / "candle-completeness-observation-producer-preflight-v1/source-r1-v1"
candle = packet(cf / "SOURCE_FREEZE_R1.json", "69b687bd142a396a06361c94c3b2ec247447b38fa4b892b645951ae1fa6a6eb8")
accessor = packet(cf / "READONLY_CONSUMER_ACCESSOR_AND_METADATA_EFFECTS_PROPOSAL.json", "0b0ae35b789cdb53f197d734fffc61363338bb369e5905027d88383b0919d034")
for name, row in contract["current_pins"].items():
    assert digest((W / name).read_bytes()) == row["sha256"], name
assert digest((W / "tests/unit/service/test_native_paper_service.py").read_bytes()) == "23bce4e818f30f06a6fffe704607dc91e82d3c678d54a8a203b3abdd3c542fdb"
prior_claim = TA / "P5_F17_EARLIER_CALLER_PRODUCER9_CACHE_LEASE.json"
at = json.loads(prior_claim.read_text(encoding="utf-8"))["at"] if prior_claim.exists() else datetime.now(timezone.utc).isoformat()
paths9 = {name: row["sha256"] for name, row in contract["current_pins"].items()}
paths9["tests/unit/service/test_native_paper_service.py"] = "23bce4e818f30f06a6fffe704607dc91e82d3c678d54a8a203b3abdd3c542fdb"
claim = {"at": at, "owner": "RootCodex01a1d35d / native_quote_integrated_review / win-naji / samePR181", "effective_plan": "P5 d89 AMENDMENT5 E17/E19 original producer/caller prerequisite; Root's former four-file assumption cannot prove first lookup custody, not a product capability expansion", "contract_sha256": "61ad13969f66474e106b4a8a0bbbcc6227f66863cee66017b766cfedfd16fe9c", "independent_review_sha256": "e9bcf060de321cd1fda53b21cc2bcb7132b3a6c1adbdfd942c5f6999c3fba6fe", "cache_write_paths_before_sha256": paths9, "scope": "Engine pre-lookup collection routes -> original issued Engine/RuntimeMetadata storage CORE-only -> original Runtime Store constructor witness -> original Store canonical and actual completed SERVICE_BRIDGE -> existing Service origins retaining actual RiskEngine and original Source -> held original operation. Exact actual callbacks only, no data/financial authority or new issuer/registry.", "callers": contract["exact_callers_to_cover"], "requirements": ["Authenticate before FIRST candidate getter, descriptor, function Code or role.values length/iteration", "Actual issued Engine identity retained in SAME Service origin/state; source swap cannot downgrade to generic fallback", "Full Fn7/default/closure and consumed native primitive operands before callback", "CORE-only before classification; never whole runtime_capture/horizon/Clock/ENTRY check for reducing path", "Reauthenticate original Funding and entry callbacks after real awaits before dependent dispatch", "Generic legitimate nonfactory paths retain prior behavior; preserve INV20 and original first failure/retirement", "No old body relocation, kernel/math/limits/journal algorithm or Source5/journal4/economic5/Native9-10-4-8 ABI change", "Native3932 still READONLY; no speculative extra file edit. Additional actual producer request needs exact path/hash before authoring", "All source cache-only, no product imports/Mypy/runtime/PG/Docker/Git/physical edits by author", "Existing owner5 safe checkpoint held; rejoin its Service delta only after new factory source freezes"], "authoring_authorized": True, "design_acceptance": "OPEN pending concrete implementation and integrated delta review", "phase5": "OPEN"}
def unique(path, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    if path == prior_claim and path.exists():
        assert path.read_bytes() == raw, "preserved partial claim must remain exact"
        return digest(raw)
    with path.open("xb") as f:
        f.write(raw)
    return digest(raw)
claim_sha = unique(TA / "P5_F17_EARLIER_CALLER_PRODUCER9_CACHE_LEASE.json", claim)
access_paths = ["src/trader/admin/ctl/market_source.py", "tests/unit/ctl/test_stage_a_wiring.py"]
for name in access_paths:
    assert digest((W / name).read_bytes()) == candle["original"][name]["sha256"]
    assert digest(xp(Path(candle["delivery"]) / name).read_bytes()) == candle["files"][name]["sha256"]
addendum = {"at": at, "owner": "RootCodex01a1d35d / postcommit_controls / win-naji / samePR181", "parent_lease_sha256": "e69f42c0bf7a97d6c6a5172917bdadf016d2e638a2383cbd7aa60d4f6dc8074c", "effective_owner": "Accepted Phase3 AR-P-03/T14 + MV a7f9 + P5 d89 E17/E19 original observation consumer prerequisite; preflight unchanged", "proposal_sha256": "0b0ae35b789cdb53f197d734fffc61363338bb369e5905027d88383b0919d034", "cache_write_paths": {name: {"immutable_R1_base_sha256": candle["files"][name]["sha256"], "physical_original_before_sha256": candle["original"][name]["sha256"]} for name in access_paths}, "scope": "New readonly Source-owned series_completeness accessor + genuine completion census and original StageA controls. Reuse SAME governing Root/Frame publication bracket/snapshot/original UTC/history lineage. Return existing SeriesCompleteness, no Clock/HTTP/StageA/financial capture, getter restamp, age policy, new DTO/issuer/registry or public OwnedSeries/terminal2/callback3 change.", "limits": ["Immutable R1 five-file delivery remains untouched; sourceR2 new directory overlays only these two", "CandleStore0901/streama477/PAGE5986 byte-held; PAGE no further edits", "No factory/Native/Store/Runtime/Domain/Engine edits by this author", "Factory completeness tail stays native_quote owner and is joined only after F17 bootstrap repair freeze", "Original Source completion authenticates accessor/constructor/lookup and own-shadow BEFORE candidate reads; no first-seen root", "New causal controls genuine publisher UTC and same-series after Clock/scalar publication, unknown/wrong lineage refuses, donor0+restoration; no fake positive", "Cache AST/Ruff/compile/freeze only, no Mypy/product imports/test runtime/Git or physical edits"], "authoring_authorized": True, "phase5": "OPEN"}
access_sha = unique(TA / "P5_CANDLE_COMPLETENESS_ACCESSOR2_CACHE_ADDENDUM.json", addendum)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    old = p.read_bytes()
    lines = old.decode("utf-8").splitlines()
    idx = next(i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s)
    lines[idx] += " CURRENT bounded actualRoot3strictMypy3PASS9c08 onphysical3db/static2112+tools+Gitmetadataheld; Root3SOURCEC0 inindependent7 e9bcf060, no actualwholeVENpass untilPFSguard. Factoryreviewe9 OPENF01/F03; four-onlyselfbootstrap cannotauthenticatefirstEngineSource lookup. EarlierCOREcaller/producer9 cachelease " + claim_sha + ": Engineafa52/PaperPreparedab6d/Runtime5d8a/Storea130 +factory4+kerneltest3098; authoriginalStore/Servicecarrier/actualEngineSource beforegetter, no newRoot/registry/limits/clockENTRYcheck. Authorimplements, designOPEN untilconcrete review. Owner5safecheckpoint5b7d held. HYG-R2partial11b4/source1307-test36f0, independentfiniteC0 0e45 closesRoot2; actual55MODEL+oldunit/native/typeUNRUN, imported82+mutable5remainRED. Candle5R1freeze69b6/static5PASS/22new+oldpositive1UNRUN, privatefactoryarity4 exception+PAGEliteral2 proof recorded; no actualacceptance. Accessor2 Source30b2/test2176 cacheaddendum " + access_sha + " postcommit_controls implementsreadonlysamepublisherUTCconsumer, R1immutable. FactorycompletenesstailjoinafterF17freeze. PR181bodyreadbackee66/head3dbDRAFT/OPEN/noautomergeverified. NEXT concreteF17producer9 +Candleaccessor2, RootCandle5review/type/actualLinux; HYG2partialqualificationthenfiniteactualcross-sourceeffectsproof; no skips/newissuer/falsefullGREEN."
    for i, s in enumerate(lines):
        if s.startswith("| P5 Native-owned PAPER quote consumer |"):
            lines[i] = s[:-2] + " ActualRoot3strictMypy3PASS9c08/current2112held+independentSourceC0e9; wholeVEN/HYG/runtimeOPEN. |"
        elif s.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | R8physicalc113/type2PASSa29f bounded8eff; integratede9 OPENF01/F03. NecessaryearlierCOREcaller/producer9 lease " + claim_sha + "/contract61ad; Engine/Prepared/Runtime/Store+factory4+kerneltest, actualEngineSource identity beforelookup, no newRoot/registry/ENTRYhorizon. Owner5safecheckpoint5b7d held. Concretecode/review/types/runtime/fullacceptanceOPEN. |"
        elif s.startswith("| P5 original candle observation producer |"):
            lines[i] = "| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; samePR181 prerequisite | R1five-sourcefreeze69b6/staticRuffformat5PASS/22new+old1UNRUN, Rootreview/types/runtimeOPEN. Privateconstructionarity4/publicrole3-terminal2 held; PAGEonly2measuredlinepins. NewreadonlySourceaccessor2addendum " + access_sha + " onSource30b2/test2176, R1fiveimmutable; actualpublisherUTC/sameRoot-Frame-lineage/no restamp/newDTO. FactorytailjoinsafterF17freeze. |"
        elif s.startswith("| P5 import hygiene current closed boundaries |"):
            lines[i] = "| P5 import hygiene current closed boundaries | RootCodex01a1d35d / recovery_source author +postcommit_controls review / win-naji; PR181 | ActualAH_IHYG87RED126c/e7d retained. R1e03bUNQUAL/RootOPEN2; R2partial11b4 fixedbranchfacts/stringbinders andfiniteindependentC0 0e45, exact55MODEL/request0/Ruffformat2PASS, types/nativeUNRUN. No actual82sitepass/importedcross-sourceproof ormutable5closure; no blanketwhitelist/stateconcealment. |"
    updates.append((p, old, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    old = p.read_bytes()
    text = old.decode("utf-8")
    checkpoint = text.index("\n\n", text.index("Current checkpoint"))
    addition = " تحقق لاحق مثبت: إصلاحاتRootالثلاثة اجتازتMypyفعليا9c08 على2112مدخلا، والمراجعة المستقلةe9 أغلقت مصدرها فقط. الوصلة بقيتOPENبعائلتيF01/F03؛ نُقل الإصلاح إلى المستدعي والمنتج الأصليين في نطاق9ملفات " + claim_sha[:12] + "، لأن حراسة الدالة بعدlookupلا تمنع getterقبلها. يبقى الأصل المالي والحدود والساعة وSource5دون توسعةسلطة. مصنفHYGالجزئيR2 اجتاز مراجعةالمصدر0e45بعد إصلاح ملاحظتيRoot، لكن تشغيله وإثبات الاستدعاءات الحقيقية العابرة للملفات وإزالة5جداولمتغيرة باقية. منتج الشموعR1 مجمد69b6 بفحصRuffوالتنسيق، ولم يفحصأنواعا أو تشغيلا؛ أُسند accessorلوقت النشر الأصلي بملفين " + access_sha[:12] + "، دون قراءة ساعة جديدة أو StageAإضافي. لا قبولPAPER أو إغلاقمرحلة من هذه النتائج."
    text = text[:checkpoint] + addition + text[checkpoint:]
    updates.append((p, old, text.encode("utf-8")))
for p, old, new in updates:
    assert p.read_bytes() == old
for p, old, new in updates:
    p.write_bytes(new)
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: claim original caller authentication and candle consumer join", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=env, check=True)
    print("COMMIT", str(root), subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
with (TA / "ACTIONS_01A1D35D.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": at, "action": "actualRoot3typePASS_reviewe9_claimF17caller9_CandleAccessor2", "type_result_sha256": "9c08b850351888fcf8507be0ac0cc83d6cc454b1f017822a22ee84fead7f42d4", "caller9_lease_sha256": claim_sha, "accessor2_addendum_sha256": access_sha, "HYG_independent_review_sha256": "0e45e1f5c32ddbfb8d39068154645a0d05188d666f2669a4bf92087628f57960", "PR181_body_readback_sha256": "ee66e68f3933f88755dc0a2dda0f04804ac6cda7cc11587f029eeebe79b2b226", "phase5": "OPEN"}, ensure_ascii=False) + "\n")
print("CALLER9_LEASE", claim_sha, "ACCESSOR2_ADDENDUM", access_sha)
