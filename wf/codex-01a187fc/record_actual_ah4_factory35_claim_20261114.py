"""Record terminal checks and claim disjoint repairs, without changing product source."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
TA = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113"
digest = lambda b: hashlib.sha256(b).hexdigest()
xp = lambda p: Path("\\\\?\\" + str(p))
actual_path = C / "DIAG-NATIVE-GRANT-AH-R17I-A/ROOT_ACTUAL_RESULT.json"
actual = xp(actual_path).read_bytes()
assert digest(actual) == "126c97d2631d916b0fb5b7b8c6276732a494288adb9c4195f35d13245ae3799e"
assert json.loads(actual)["outcomes"] == {"passed": 2835, "failed": 4}
mypy = (R / ".cache/p5-factory-r5-type4/MYPY4_RESULT.json").read_bytes()
assert digest(mypy) == "da8964df169065da428dda51b1fe34471ff13d8de16aff823e222ec432f994be"
claim = {
    "at": datetime.now(timezone.utc).isoformat(),
    "owner": "RootCodex01a1d35d / win-naji / same PR181",
    "source_head": "cdae8ce6922270d5574cba0fad74aa0abee2676d",
    "actual_ah_result_sha256": digest(actual),
    "actual_mypy4_result_sha256": digest(mypy),
    "scope": {
        "root": ["src/trader/adapters/binance/market_endpoints.py", "src/trader_domain/market_models.py", "tests/architecture/test_venue_static.py"],
        "recovery_source_cache_only": ["tests/architecture/rules/hygiene.py", "tests/architecture/test_tripwires.py"],
        "native_quote_integrated_review_readonly_preflight": ["src/trader/sys/service/paper_financial_source.py", "src/trader/sys/service/paper_protection_source.py"],
    },
    "effective_owner": "P5 d89 E17/E19 prerequisite; actual AH_I four failures; no capability expansion",
    "limits": ["No blanket HYG or VEN exemptions", "No concealment of operational mutable state", "HYG metadata recognition must be narrowly proven and mutation-tested", "Source5/journal4/economic5/Native9-10-4-8 ABI fixed", "Original callbacks, limits, guards, ownership and retirement preserved", "No product imports/runtime by authors; no physical source integration before Root review"],
    "phase5": "OPEN",
}
claim_path = TA / "ACTUAL_AH4_FACTORY35_DISJOINT_REPAIR_CLAIM.json"
raw = json.dumps(claim, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
with claim_path.open("xb") as f:
    f.write(raw)
claim_sha = digest(raw)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    idx = next(i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s)
    old = lines[idx]
    start, end = old.index("Nextretry ONLY"), old.index("HistoricalPG35")
    lines[idx] = old[:start] + "ActualAH_I TERMINAL RED1: 2835PASS4FAIL/2202.9s, result126c97d2/log0e18939d, all2591metadata2590RAWheld/CLEAN/correctlabelabsent. Fourfailures are scopeURL provenance(two tests), VEN3 realunguardedbranches, HYG82 definingstatements+5 mutabletables. Readonlycausaltriagee7d21e6a and literal4selectorAST56dd saved. Claimed disjoint repairs " + claim_sha + "; Root URL+DomainVEN+VENdeclarations, recovery_source narrowlyprovenHYGmetadata recognition+causalcontrols cache-only, factoryauthor readonlyPFS/PPS genuineowner preflight. No blanket exemptions/mapdisguise/testwaiver or sourceABI change. Original1185 remainsREDimpactmap; future qualification must join unchanged static0 with genuine corrected affectedAH, new19 BLOCKED. " + old[end:]
    old = lines[idx]
    start, end = old.index("Author native_quote_integrated_review"), old.index("Original candle observation")
    lines[idx] = old[:start] + "Actual factoryR5 Mypy4 RED35 in3files/62.875s da8964df, full5061byte stdoutc804cb00 and all2112/base2110/toolsheld9757. R6 type-only repair freeze fc7b2539/cache4, configuredRuff/format3PASS; failed3-onlyMypy metadata bd1863b5/runner9801bb37 ready, actualMypy3 and independent wholeR5+deltaR6 review pending. No physical factory integration/runtime; original lower inputs/Source5/Native tables RAW/ABI fixed. " + old[end:]
    for i, value in enumerate(lines):
        if value.startswith("| Phase 5 full closure |"):
            lines[i] = "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. ActualAH_I 2835PASS4FAIL/CLEAN/sourceheld126c97d2; actualfactoryR5type35RED da8964df, R6 repair pendingfailed3Mypy/review. DisjointAHrepairclaim " + claim_sha[:12] + ". OriginalEngine54PASS preserved; firstPAPER/default/full17exits/gates/ARM/review/merges/release-deploy OPEN. |"
        elif value.startswith("| P5 Native-owned PAPER quote consumer |"):
            lines[i] = "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source / win-naji; PR181 | Actualstatic9tool0/cdae;1185impactmapRED retained. AH_I actual2835PASS4FAIL/CLEAN126c97d2. URL/VEN3/HYG87 repair underclaim " + claim_sha[:12] + "; no failed result upgraded/no blanket exemption. Runtime19 blocked until current affected qualification. |"
        elif value.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review author / win-naji; PR181 | R4 independentOPEN4/9e639700 retained. ActualR5 Mypy4 RED35 in3files da8964df; R6 cachefreeze fc7b2539 type-onlyrepair/Ruffformat3PASS. Failed3Mypy and independentwhole+delta review NEXT; unchangedcleanServiceTest23bc not replayed. No physical integration/defaultCoreOMS/admin/multi-key/fullphase acceptance. |"
        elif value.startswith("| P5 import hygiene current closed boundaries |"):
            lines[i] = value[:-2] + " CURRENT actualAH_I HYG87 RED:82statements+5 mutabletables; repairclaim " + claim_sha[:12] + ", recovery_source scanner+causalcontrols cache-only, actualowner-maprefactor preflight only. No blanket whitelist/disguisedstate. |"
        elif value.startswith("| P5 original candle observation producer |"):
            lines[i] = value.replace("await Root release after publish/sync attempt", "authoring active: genuine publisher-timeClock mapping, latestsameFrame witness; Source4RuffformatPASS8fbe2809, finalfreeze/tests/types/runtime pending")
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    start, end = text.index("التالي إعادة العمارة"), text.index("دُمج النشر المالي")
    text = text[:start] + "التشغيل الفعلي AH_I انتهى بـ2835نجاحا و4إخفاقات خلال2202.9ثانية (126c97d2، سجل0e18939d)، مع تطابق2591بيانGit و2590ملفا عاما وتنظيف سليم. إخفاقان سببهما رابط مرجعي في قيمة تشغيلية، والثالث ثلاثة فروع تفتقد حراسةوتسجيلVEN، والرابع82عبارةتعريف و5جداولمتغيرةHYG. أُسندت إصلاحات محددة ومتباعدة تحت المطالبة " + claim_sha[:12] + "؛ لا استثناء شامل ولا إخفاء لحالة متغيرة أو تغيير لحدود المنتج. تشغيل19حالة يبقى محجوبا حتى التأهيل الفعلي للإصلاحات. " + text[end:]
    start, end = text.index("R4 غير مؤهلة؛"), text.index("مصدر هويةCoreالأصلي")
    text = text[:start] + "R4 غير مؤهلة؛ R5 أصلحت المصدر لكن فحص Mypy الفعلي سجل35خطأ في3ملفات (da8964df، السجل الكاملc804cb00). R6 أصلحت الأنواع داخل الملفات نفسها وحفظت المنطق؛ Ruffوالتنسيق ناجحان للثلاثة، وإعادةMypy للملفات الفاشلة والمراجعة المستقلة لم تنتهيا. لم تدمج الوصلة أو تختبر تشغيليا بعد. " + text[end:]
    updates.append((p, before, text.encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before, str(p)
for p, before, after in updates:
    p.write_bytes(after)
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: record actual architecture failures and claim disjoint repairs", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=env, check=True)
    print("COMMIT", str(root), subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
with (TA / "ACTIONS_01A1D35D.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": claim["at"], "action": "actual_AH4_factory35_record_and_disjoint_repair_claim", "claim_sha256": claim_sha, "actual_AH_sha256": digest(actual), "actual_Mypy4_sha256": digest(mypy), "preserved_readonly_path_errors": ["wrong tests/architecture/hygiene.py read", "undated workflow filenames read; corrected dated paths", "ignored rg inventory without no-ignore returned no matches; corrected"], "phase5": "OPEN"}, ensure_ascii=False) + "\n")
print("CLAIM_SHA256", claim_sha)
