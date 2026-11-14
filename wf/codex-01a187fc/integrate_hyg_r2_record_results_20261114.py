"""Integrate the reviewed partial hygiene grammar; record actual bounded results."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
C = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
D = C / 'genuine-quote-statistics-producer-r14-v1/default-native-consumer-v1/source-r14-v1/fresh-canonical-type6-r2-v1/actual-ah-i-failed4-triage-r17-v1/local-definition-proof-r2-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda b: hashlib.sha256(b).hexdigest()
def xp(p):
    return Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\' + str(p))
def packet(p, expected):
    raw = xp(p).read_bytes()
    assert sha(raw) == expected, str(p)
    return json.loads(raw)
def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env).decode('utf-8').strip()

assert git(W, 'branch', '--show-current') == 'claude/p5-primary-receiver'
assert not git(W, 'status', '--porcelain')
before_head = git(W, 'rev-parse', 'HEAD')
assert before_head == '63eb5e0f51d8343c95f31022b6a99b69bbd5c846'
freeze = packet(D / 'SOURCE_FREEZE_LOCAL_DEFINITION_SUBSET_R2.json', '11b4b68aaeb4f3052c4f7f21b16d1d15f4020d862ab6447c52dcbc653bd81270')
packet(D / 'independent-source-review-r2-v1/INDEPENDENT_LOCAL_DEFINITION_R2_REVIEW.json', '0e45e1f5c32ddbfb8d39068154645a0d05188d666f2669a4bf92087628f57960')
typed = packet(R / '.cache/p5-hyg-r2-first-type2/RESULT.json', 'fc2b3ff23ebefac3073f2a214fa37a0202a431970256ae0719ae4803ff085c35')
assert typed['process_exit'] == 0 and typed['all_static2112_long_short_tools_metadata_identity']
job = json.loads((R / '.cache/p5-hyg-r2-first-type2/JOB.json').read_text(encoding='utf-8'))
packet(R / '.cache/p5-candle-r1-first-type2/RESULT.json', 'b2998f3e6612ef3679c644bd6ecab2181db688dec380d490cd27bb6a3b50fdbd')
packet(R / '.cache/p5-candle-store-failed1-type-r2/RESULT.json', 'd0e2aed5de8eeb30382d723bd5e3f28ced7b5ec2bfdb688e13b68bb4137943ff')
at = datetime.now(timezone.utc).isoformat()
out = TA / 'ROOT_HYG_R2_PARTIAL_PHYSICAL_INTEGRATION.json'
assert not out.exists()
sources = {}
for name, row in job['shadows'].items():
    old = (W / name).read_bytes()
    raw = xp(row['original_delivery_path']).read_bytes()
    assert sha(old) == row['before_sha256']
    assert sha(raw) == row['after_sha256']
    assert (Path(row['short_shadow_path'])).read_bytes() == raw
    sources[name] = (old, raw)

now = ('ANSWER ' + at + ' TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. '
    'Current physical: Root3 f775 + factoryR8 c113 WIP + reviewed HYG R2 partial2 in this commit. '
    'HYG1307/test36f0: freeze11b4, independent finite sourceC0 0e45, actual strict2 PASSfc2 on2112 inputs; no runtime yet. '
    'Actual imported82 definition effects and mutable5 remain RED; grammar partial2 is not actual HYG closure. '
    'Root3 strict3 PASS9c08/sourceC0e9; factoryR8 failed2 strictPASSa29f bounded to old8eff input. '
    'Factory CACHE9 e78 actual independent OPEN4 01e70: primitives before auth, carrier before shape, guard Code after await, cold Store canonical first call; author fixes first3, earlier existing producer scope being resolved. '
    'Lease4cad source9 cache-only, Native3932/riskparentdf326 READONLY pending minimal addendum; owner5 checkpoint5b7d held for join. '
    'Candle first type2 b299 actual7 Store-only errors; failedStore1 retry d0e2 PASS, streama477 clean reused. '
    'CND01 source R3 f162/Source4996-test9703 holds actual pre-CAS Root/snapshot and reauths after getter; static-only, source/type/runtime pending. '
    'CND02 forged observation-origin tuple callback concern under actual source review, no runtime finding claimed. '
    'Original AH_I 2835PASS4FAIL126c/CLEAN and static1185 impactmapRED retained; current affected AH and runtime19 UNRUN. '
    'No first accepted PAPER; Source4 first-flat financial/FULL restoration source-reviewed only, 4 runtime cases unrun; Engine54PASS8868 on old866c only. '
    'Default Core/OMS/admin, all17 exits, financial/protection/recovery/performance/laptopoff/H1-H5/V/fullLinux+nativeARM/batchreview/verifiedmerges/release-deploy remain OPEN. '
    'Queue173->188->181 DRAFT/unready; no auto-merge. P6 source9/source10 isolated source handovers recorded in adjacent Now; source3 root-control packing proof under read-only audit, no runtime/root window implied. '
    'Protected bootstrap NAME/OID007 metadata only; live syncwatch4920 never overridden; ignored cache/shared-memory mirror UNCONFIRMED, ordinary tracked pushes verified separately. '
    'NEXT run changed HYG unit module under original Linux diagnostic receipt, then real cross-source effect proof; finish concrete F17 existing-producer/caller repair and Candle consumer, qualify only changed/failed scope. No limits/authority waiver.')
updates = []
for root in (W, R):
    p = root / 'docs/HANDOFF.md'
    old = p.read_bytes()
    lines = old.decode('utf-8').splitlines()
    idx = [i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s]
    assert len(idx) == 1
    lines[idx[0]] = now
    for i,s in enumerate(lines):
        if s.startswith('| P5 import hygiene current closed boundaries |'):
            lines[i] = '| P5 import hygiene current closed boundaries | RootCodex01a1d35d / recovery_source author +postcommit_controls review / win-naji; PR181 | R2 partial2 physically integrated1307/36f0: freeze11b4, finite independentC0 0e45, strict2 actualPASSfc2/all2112held. Runtime unit module NEXT. Actual imported82 effects +mutable5 still RED; originalAH87/126c and R1OPEN2 retained. No whitelist or operational-state concealment. |'
        elif s.startswith('| P5 genuine native PAPER input factory |'):
            lines[i] = '| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | R8 physicalc113/type2PASSa29f bounded8eff; CACHE9 e78 actual independentOPEN4 01e70. Primitive/carrier/postawait repairs underway; cold Store defining first call requires earlier existing producer proof. Lease4cad source9, Native3932/parentdf326 stillREADONLY pending minimal extension. Owner5checkpoint5b7d held. Full review/types/runtime/defaultacceptanceOPEN. |'
        elif s.startswith('| P5 original candle observation producer |'):
            lines[i] = '| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; samePR181 | Frozen joined5 index1986: Store5af8/Source4996/streama477/test9703/PAGE5986. Firsttype2 b299 RED7 Store-only; failedStore1 d0e2 PASS0/stream clean reused. CND01 pre-CAS Root/snapshot remedyf162 static-only, Source2 types/review/runtime pending. CND02 observation-origin callback tuple source review OPEN, no runtime assertion. Original50 targeted cases UNRUN; no restamp/new registry/publicABI change. |'
        elif s.startswith('| Phase 5 full closure |'):
            lines[i] = '| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Root3/factoryR8/HYGpartial2 physical WIP; HYGstrict2PASSfc2, actual82+5 stillRED. FactoryCACHE9OPEN4 01e70, CandleCND01f162/typespartiallyPASSd0e2/CND02review. ActualAH2835P4F126c retained; firstPAPER/defaultCoreOMS-admin/all17exits/gates/ARM/review/merges/release-deployOPEN. NEXT changedHYGunitLinux diagnostic, concreteexistingproducer+consumer fixes. |'
    updates.append((p, old, ('\n'.join(lines)+'\n').encode('utf-8')))
    p = root / 'docs/evidence/phase-5/report.md'
    old = p.read_bytes()
    lines = old.decode('utf-8').splitlines()
    i = next(i for i,s in enumerate(lines) if s.startswith('Current checkpoint'))
    prior = lines[i]
    lines[i:i+1] = [
        'Current checkpoint (2026-11-14, RootCodex01a1d35d): Phase5 and draft PR181 remain OPEN. طُبّق إصلاح HYG الجزئي بملفين1307/36f0 بعد مراجعة مصدر مستقلة مغلقة0e45 وفحص أنواع فعلي ناجحfc2 مع ثبات2112مدخلا. تشغيل وحدة الاختبار هو التالي؛ لا تزال82عبارة تعريف عابرة للملفات و5جداول متغيرة غير مقبولة، ولا يُعد نجاح المصنف الجزئي إغلاقا لها. إصلاحاتRootالثلاثة مصدرها مغلق وفحص أنواعها ناجح9c08. الوصلةR8 مطبقةWIP؛ مراجعة CACHE9 الفعلية01e70 علىe78 أبقت أربع عائلات: الحراسة قبل الأسماء المتغيرة، نوع carrier قبل القراءة، هوية شيفرة الحارس بعد الانتظار، وأصل استدعاءStoreالأول أثناء التعريف. يجري الإصلاح في المستدعي والمنتج الأصليين، دون مخزن سلطة جديد أو تغيير حدود. منتج الشموع سجل7أخطاء أنواع فيStoreفقطb299؛ أُصلحت ونجح فحص الملف وحدهd0e2 مع إعادة استخدام نجاحstreamالسابق. إصلاحCND01المجمدf162 يحتفظ بمرجعRootولقطةالساعة قبل النشر ويعيد الحراسة بعدgetter؛ فحص المصدر والأنواع والتشغيل النهائي باقٍ، وملاحظةCND02مصدرية قيدالفحص. نتيجةAHالأصلية2835نجاحا و4إخفاقات126c محفوظة، وتشغيل19والقبول الأولPAPER وربطCore/OMS/admin والشروط17والبوابات الشاملة وARMوالمراجعة المجمعة والدمج والإصدار والنشر لم تكتمل. الأدلة الكاملة ومسارات الملاك والخطوة التالية فيHANDOFF؛ لا قبول مرحلة من نجاح مكون جزئي.',
        '', 'Historical checkpoint (superseded; failures/evidence retained): ' + prior.removeprefix('Current checkpoint (2026-11-14): ')]
    updates.append((p, old, ('\n'.join(lines)+'\n').encode('utf-8')))

for p,old,new in updates:
    assert p.read_bytes() == old
for name,(old,raw) in sources.items():
    assert (W/name).read_bytes() == old
for name,(_,raw) in sources.items():
    (W/name).write_bytes(raw)
for p,_,new in updates:
    p.write_bytes(new)
for name,row in job['shadows'].items():
    assert sha((W/name).read_bytes()) == row['after_sha256']
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*sources,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=W,env=env,check=True)
proof = {'at':at,'owner':'RootCodex01a1d35d/win-naji','before_head':before_head,'source_freeze_sha256':job['source_freeze_sha256'],'type_result_sha256':'fc2b3ff23ebefac3073f2a214fa37a0202a431970256ae0719ae4803ff085c35','independent_source_review_sha256':'0e45e1f5c32ddbfb8d39068154645a0d05188d666f2669a4bf92087628f57960','paths':job['shadows'],'actual_imported82_mutable5':'OPEN_RED','runtime':'UNRUN','phase5':'OPEN'}
out.write_text(json.dumps(proof,ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')
for root, paths in [(W,[*sources,'docs/HANDOFF.md','docs/evidence/phase-5/report.md']),(R,['docs/HANDOFF.md','docs/evidence/phase-5/report.md'])]:
    subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: qualify partial hygiene grammar and record remaining blockers','--',*paths],cwd=root,env=env,check=True)
    print('COMMIT',str(root),git(root,'rev-parse','HEAD'),flush=True)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:
    f.write(json.dumps({'at':at,'action':'HYG_R2_partial2_physical_integration_actualtypes_Candle7_to0_factory_sourceOPEN4','proof_sha256':sha(out.read_bytes()),'type_fc2':'PASS2','candle_b299':'RED7','candle_d0e2':'PASS_FAILED1','factory_actual_review':'01e70OPEN4','phase5':'OPEN'},ensure_ascii=False)+'\n')
print('INTEGRATION_PROOF',sha(out.read_bytes()),flush=True)
