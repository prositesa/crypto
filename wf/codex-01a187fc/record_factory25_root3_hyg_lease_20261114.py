"""Record actual failed checks/source repair and extend one existing test lease."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
TA = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113"
digest = lambda raw: hashlib.sha256(raw).hexdigest()
results = {
    "factory_R6_long_shadow_read_failure": (R / ".cache/p5-factory-r5-type4/r6-failed3-v1/MYPY3_RESULT.json", "b42d97f9b705fd10c9601e08aa8632a4d98ff98d8fe4d65e3c1f30c97e6e679c"),
    "factory_R6_short_shadow_actual_RED25": (R / ".cache/p5-factory-r5-type4/r6-failed3-short-v2/MYPY3_RESULT.json", "b7d0754f5dc046c4de62ada961c8a12dd38cde85e5a8ca2b74e30543b28c75ac"),
    "Root_AH_URL_Domain_VEN_source3": (R / ".cache/p5-ah-r17j-root3-r2/ROOT_SOURCE3_R2_FREEZE.json", "aefccb2c8da48d39ae0447150126758c5df3c39f6e57e3ca87f172664a32de03"),
}
for p, expected in results.values():
    assert digest(p.read_bytes()) == expected
lease = {"at": datetime.now(timezone.utc).isoformat(), "parent_claim_sha256": "0d8b6441c27ff68e0e79c7351dc5d3202265065050fa7bb01388bc8e61dd287f", "owner": "RootCodex01a1d35d / recovery_source / win-naji / samePR181", "extra_cache_only_test_path": "tests/unit/boundary/test_hygiene_rule.py", "before_sha256": digest((W / "tests/unit/boundary/test_hygiene_rule.py").read_bytes()), "scope": "Append definition-seal causal MODEL cases; original VIOLATING/CLEAN/SUPPRESSIONS and tests retained exactly. Existing scanner/tripwires lease retained. Conservative AST effect proof, unknown effects remain RED; cross-source public AST context only, no product import/execution or broad whitelist.", "evidence": {key: expected for key, (_p, expected) in results.items()}, "phase5": "OPEN"}
raw = json.dumps(lease, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
path = TA / "ACTUAL_AH_HYG_CAUSAL_TEST_LEASE_EXTENSION.json"
with path.open("xb") as f:
    f.write(raw)
lease_sha = digest(raw)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    index = next(i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s)
    lines[index] = "ANSWER " + lease["at"] + " TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. Frozen physical sourcecdae8ce6/tree72d4; docs-only current commits. ACTUAL AH_I 2835PASS4FAIL/2202.9s, result126c97d2/log0e18939d, all2591metadata2590RAWheld/CLEAN/labelabsent. Failed four = URL provenance(two tests), VEN3 unguarded branches, HYG82 statements+5 mutabletables. Disjoint repairclaim0d8b: Root cache3 URL true module doc +real Domain guards +exactVEN17rows frozenaefccb2c/configuredRuff3PASS; PFSguard stillseparate, independentreview/types/runtimeOPEN. Initial sparsepath/config+formatrefusals preserved. Recovery_source cacheHYG scanner/tripwires +boundary causaltest extension " + lease_sha + "; only proven definition initialization allowed, unknown callbacks stayRED, no blanket whitelist/operational-state concealment. FactoryR5 actualMypy35RED da8964df retained. R6 retry b42d exit2/longpathreadFAIL beforetypes; shortbytecopies yield actualMypy3 RED25 in2files b7d0754f, all2112/base2110/long+short/tool/config beforeafter held. Newtestad20 nowtypeclean, unchangedserviceTest23bc reused. Author fixes only actualfailed2 R7 using truthful narrowing/definingimports; no castevasion/ignore, no physical integration. IndependentwholeR5+deltaR6/R7reviewOPEN. Original candle producer authoring cache-only e69 lease: publisher-time genuine Clock mapping/sameFrame lineage, no getter restamp or new registry; finalfreeze/types/review/runtimepending. Current strict9/statictool0 remains original1185impactmapRED, originalAH4RED neverupgraded. Corrected affectedAH+current input qualification precede runtime19(14quote+4financial+originalE2storeV2commit). No firstapprovedPAPER. Source4realfirst-flatMARKET/FULL/strictrestore reviewed8f5d+e06ef; Engine-only54PASS8868/source866c bounded, preserved no replay. EffectiveP5d89 AMENDMENT5/E17/E19; all17exits/CoreOMS/admin/oldformatclock/peer7926/filledprotection/recovery/performance/laptopoff/H1-H5/V/fullLinuxARM/batchreview/verifiedmerges/requiredrelease-deployOPEN. Queue173->188->181 DRAFT/unready. P6 reviewedsource9 branch-onlyhandoverf289 retained inadjacentNow; no runtime/router/deploy/LIVE release. Sync60393/6232 terminalLOCK_HELD1/livewatch4920 neveroverride; ordinary8c03/d1ff pushesverified. Remote ignoredcache/sharedmemorymirrorpartialfixedtarget6c01202 atsync-statea425 only; newartifactsUNCONFIRMED. Existing sharedmemory04ac durable note, HANDOFF currentstatus. ProtectedbootstrapNAME/OID007 metadataonly. NEXT finish exactfailed2 types, independent factory+Root3/candle review, implement genuine HYG/owner repairs then current affectedLinux."
    for i, value in enumerate(lines):
        if value.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | R4OPEN4/9e639700; R5 actual35RED da8964df. R6 longshadowreadexit2 b42d retained, shortactual25RED2files b7d0754f/source2112held. Fix onlyfailed2 R7 then actualMypy2; newtestad20 typeclean/ServiceTest23bc held. Independentwhole+delta review/defaultCoreOMS/admin/multikey/fullphaseOPEN, no physicalfactoryintegration. |"
        elif value.startswith("| P5 import hygiene current closed boundaries |"):
            lines[i] = "| P5 import hygiene current closed boundaries | RootCodex01a1d35d / recovery_source / win-naji; PR181 | Current actualAH_I HYG87 RED126c/e7d:82 definingstatements+5 mutabletables. Cacheclaim0d8b +existingboundarytestextension " + lease_sha[:12] + "; prove finite definitioneffects/causalmutants, unknowncallsstayRED; genuinePFS/PPS owner-tablepreflight stillpending. OriginalboundedflatSource5PASS4b12/review3d494/type daf40/inverse4e710/Clock11+QUERYcold preserved historical. No blanketwhitelist/disguisedstate/fullacceptance. |"
        elif value.startswith("| P5 Native-owned PAPER quote consumer |"):
            lines[i] = value[:-2] + " RootcacheURL/Domain/VEN3aefccb2c/Ruff3PASS, review+PFSguard/types/runtime pending. |"
        elif value.startswith("| Phase 5 full closure |"):
            lines[i] = "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. AH_I2835PASS4FAIL126c/CLEAN; Rootcache3repair aefc/sourceonly. Factoryactual35RED then25RED2files b7d, exactfailed2repairnext; candle/HYG/genuineowner/default wiring pending. FirstPAPER/full17exits/gates/ARM/review/merges/release-deploy OPEN. |"
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    old = "R6 أصلحت الأنواع داخل الملفات نفسها وحفظت المنطق؛ Ruffوالتنسيق ناجحان للثلاثة، وإعادةMypy للملفات الفاشلة والمراجعة المستقلة لم تنتهيا."
    assert old in text
    text = text.replace(old, "R6 أبقت المنطق ونجح فحص Ruffوالتنسيق. إعادةMypy الأولى توقفت بخطأ قراءة المسار الطويل (b42d، خروج2، لا نتيجة أنواع). مع نسخ مطابقة بمسار أقصر، سجل التشغيل الفعلي25خطأ في ملفين (b7d0754f)، مع ثبات2112مدخلا والأصل والنسخة والأدوات والإعدادات؛ ملف الاختبار الثالث سليم. يُصلح المؤلف الملفين فقط فيR7، ثم يفحصان وتراجع الوصلة مستقلا. نسخة إصلاح الرابط وحراسةDomainوسجلVENالثلاثية محفوظةaefccb2c وRuffناجح؛ مراجعتها وحراسةPFS وفحصها التشغيلي باقية. أُضيف ملف اختباراتHYGالأصلي إلى نطاق الإصلاح المحدد " + lease_sha[:12] + "، مع إبقاء الاختبارات القديمة والآثار المجهولة مرفوضة.", 1)
    updates.append((p, before, text.encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before, str(p)
for p, before, after in updates:
    p.write_bytes(after)
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: preserve actual type failures and bounded source repairs", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=env, check=True)
    print("COMMIT", str(root), subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
with (TA / "ACTIONS_01A1D35D.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": lease["at"], "action": "actual_factory_read_refusal_and_type25_root3_repair_HYG_test_claim", "lease_sha256": lease_sha, "evidence": lease["evidence"], "sync6232": "LOCK_HELD1_no_override", "phase5": "OPEN"}, ensure_ascii=False) + "\n")
print("LEASE_SHA256", lease_sha)
