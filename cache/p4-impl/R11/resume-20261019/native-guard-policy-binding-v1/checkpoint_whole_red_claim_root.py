"""After both exact RED audits: update original records and claim only the observed repair."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == '2c60f302057233557032ed53651d1e42e0efdd94'
assert git('status', '--porcelain') == ''
proofs = {
    'whole-root-RED-audit-01a16039-v1.json': '15d359fc0b4760caf272a7d29dd27600ddad42b4ca5b8bf1ad2de6be54cc101d',
    'whole-independent-completed-red-audit-01a16039-v20.json': '45f054beb78a56f3f88d1710895707b699e88ba9214400dd1c90e4f380acf800',
}
assert all(sha(here / p) == digest for p, digest in proofs.items())
freeze = json.loads((here / 'whole-before-01a16039.json').read_bytes())
assert all(sha(root / p) == digest for p, digest in freeze['pins'].items())
assert all(sha(Path(p)) == digest for p, digest in freeze['shared_memory_pins'].items())
quality = root / '.cache/brain-design/quality-uplift-20261022'
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
hf, answers, dq = (root / p for p in ('docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'docs/spec/decision-quality-requirements-2026-10-19.md'))
index, note = memory / 'MEMORY.md', memory / 'project_ai-trader-desktop.md'
old = {p: p.read_bytes() for p in (hf, answers, dq, index, note)}
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
entry = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039; continue all independent work
  top-down AND bottom-up until usage exhaustion. Whole R11-GUARD-BINDING/run0001
  at2c60 CLOSED RED, host2430.688s; EACH A/B24164PASS/6FAIL/3collect/115skip,
  0deselected. Original8 failure identities/fingerprints, skipceilings,6mypy and
  other tools unchanged. Sole NEW HYG-1: paper_guard.py2461 bare metadata binder
  call runs at import. No ledger waiver or guardcomponent/fullR11 acceptance.
  Root15d359fc+independent45f054be CLOSED all969/SAME2/snapshot970/hashonly setting
  BEFORE this checkpoint; freeze dcd5cdd6. Original RED/raws and unexecuted GREEN
  auditors retained. Prior configured whole24109 accepted; actual guard211 remains
  bounded focused evidence, not whole acceptance.
  CLAIM EXACT3 repair paths under SAME R11 owner: src/trader/risk/paper_guard.py,
  src/trader/risk/memory_store.py, tests/unit/ctl/test_native_guard_policy_binding.py.
  Cache candidate import-runtime-v19/candidate60006550 proposes runtime owner
  construction binding after original positive-composition check, before native
  source callbacks. Same3 metadata identities idempotent; different tuple/preseed
  still refuses without donor invocation. No hiding importcall in assignment or
  relaxing architecture scan. Existing preseed control moves its refusal point
  from module import to genuine owner construction; add pure-import+repeated
  actualPAPER/SIM controls3. NEXT commit/sync this exact claim BEFORE actual edits;
  peer review, statics+focused/architecture and originalsource causal, then actual
  adoption and justified whole recheck. No candidate acceptance yet.
  Parallel bottom-up native-quality candidate scope5+2/root5a4bdbf2 remains CACHE:
  genuine actualSystemClock/nonempty2rows/secondwinner/reset probe2GREEN2 only,
  v3 da93418e/resultdff18cdd. Frozen raw/history before M0/U/M1 and sameRoot
  publication/history CAS; statics/adverse/source review pending. No nativeUTC or
  fullquality acceptance, actual source not adopted. LegacyNone/financial limits
  and reset semantics retained; full69/effective18P/evaluate-recheck/nonflat/
  durable owned orders/protection/economic evidence remain unfinished.
  Provider dispatch v2 CACHE independently CLOSED root7a67c7aa/packet249089ad:
  87/EACH A/B x64+ARM/statics3, actual oldb39+new4 RED4 and fresh4 causal controls.
  Concrete foreign-metaclass hash effect corrected; no arbitraryPython/proxybacking
  isolation/READY/time claim. All8 providerIDs are hypothetical fake transports.
  B2 next cache composition granted fef64291 after actual API/source review and
  installedPydantic2.13.5 probe9711cd8f: exact existing EvidencePack/parse_output,
  pure transportoutput validation only; source/test/runtime pending. Future owner
  must hold precall context. Existing parserAbstain message is internal repairdata,
  not public secret-free log; no actual provider/model/account/network calls.
  Quality request recorded in existing answers/DQ, no duplicate179 registry.
  Rolecards revision3 b2c7140a +pairedcontract2862d896 independently CLOSED peer
  2d4a73b5 after QP01unseenBull inference and QP02 exactrole-visible/non-card bytes
  fixes. Prose candidate/evaluation contract only, no benchmark or actual adoption.
  Calibration B3/scoring kernels exist, runtime recorder/autopsy/lessons/activation
  absent. Codecurrentgap70c6a7b8 and offlinecohortproposal08b29677: label ready_ms
  is not known-at time, no invented exchange/UTC mapping or fitted authority.
  Linux vault composition133/EACH A/B x64+ARM/statics3+13functionalmutants CACHE
  accepted rootbbb0e939/packet1452ef2c; oldlocals oracleRED retained, oneguardfix
  wholeAST checked. No FileIO/atomicwriter/flock/rotation/runtime/SI3 acceptance.
  FileIO nextscope5d7311d8 reviewed as design only, no implementation granted.
  Core mail budget CACHE55unique=prior53+new2 disjoint EACHleg/arch, finalstatics3,
  fresh8functionalmutants; packetb10fac25/peer30a22db1. Shared core+sictl10hour/
  100rollingday,30reservedurgent/normal70; repeatpair6h. Not a sender, queue,
  reservation/SMTP/template authority or heartbeat implementation.
  Provider v6 remains FAILED/source6c/result01858dfd/root9879766c+peer93423ef9;
  SSH returned, actual causeUNKNOWN. No low-value rerun/deploy/tuning/account/model.
  Prior selected additive publication116/116 exact main2c60/state d083c444,
  receiptb98bac07; prior410/422 plus2publicfixture recovery recipe unchanged.
  NEXT normal sync and selected ADDITIVE newproof readback, no fullcache claim.

### تقدم دمج العقول — الخطة الحالية، لا مراحل جديدة

M§84 الأصلي تبعته قرارات المستخدم وخطة B13/B14/B15؛ العقول التالية موجودة
بالخطة قبل GO LIVE بالفعل. خطأ الملخص السابق كان في حصر التقدم، لا غيابها من الخطة.
وجود الملف التنفيذي لا يثبت دمج المزوّد أو صلاحية حسابه الحالية.

| العقل | المهمة الموجودة | ما ثبت | المتبقي |
|---|---|---|---|
| Claude | B5/B6 ثم B10–12 | spec/parser موجودان؛ أداة ضمن الست المحفوظة | runner/isolation/lifecycle/current account/gates |
| Gemini/agy | B5/B6 ثم B10–12 | spec/parser موجودان؛ أداة ضمن الست | runner/isolation/schema/account/gates؛ توثيق شروط الاستعمال منفصل |
| ChatGPT/Codex | B13 | معرّف وأداة؛ SPECS لا تضمّه بعد | spec/parser/prep/fixtures/lockdown/account/gate |
| Grok | B13 | معرّف وأداة؛ enable مقفول حتى adapter | إتمام B13 وفحص الحساب والنموذج |
| Copilot | B13 | معرّف وأداة؛ enable مقفول | EXTRACT/lockdown/budgets/model identity/portal/gate |
| Kimi | B14 | معرّف وأداة؛ enable مقفول | deny rules/EXTRACT/lockdown/account/gate |
| DeepSeek | B15 مع تعديل FREE-only | v6 فشل VERSION15s؛ installedfalse | feasibility/free-only entitlement/login/isolated adapter/gate |
| Local/Ollama | B14 وO3/BR6 | موجود بالخطة؛ الملف التنفيذي ليس قياس قدرة | throughput/memory/localHTTP/supervisor/gates |

المراجع المدققة: provider-plan-reconciliation-01a16039.json SHA8f786440؛
brain PLAN B13:1233/B14:1252/B15:1268/addendum:1580. نصوص Gemini DISABLED-v1
وDeepSeek PREPAID القديمة ديون مصدر لتوفيقها في مهامها، وليست القرارات النافذة.
السؤال عن الحصر ليس قرار منتج جديدًا؛ لم ننشئ مرحلة أو معرّفًا بديلًا.

'''
text = old[hf].decode('utf-8')
anchor = re.search(r'(?m)^## Now .*\n', text)
assert anchor
text = text[:anchor.end()] + entry + text[anchor.end():]
summary = '  اعتُمد تعديل حارس المخاطر فعليًا ونجحت211 حالة مركزة بعد المراجعتين؛\n  الاعتماد النهائي لهذا الجزء ينتظر البوابة الشاملة. خزنة Linux تتقدم داخل cache:\n 82 حالة لتشفير القيم و171 لترميز الفهرس على x64 وARM، وربطهما جارٍ.'
assert text.count(summary) == 1
text = text.replace(summary, '  نجحت211 حالة مركزة للحارس، لكن البوابة الشاملة RED بسبب استدعاء وقت الاستيراد؛\n  إصلاحه محدد في ثلاثة ملفات، ولا اعتماد شامل بعد. خزنة Linux داخل cache:\n 82 لتشفير القيم و171 للفهرس و133 لربطهما؛ كلها فحوص مركزة، والتخزين الدائم باقٍ.')
lines = text.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('| P4 chunk B (R8-R14'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME R11. Guard whole run0001 RED24164/6fail3collect115skip perleg; soleNEW HYG-1 binder importcall. Root15d359fc+peer45f054be closed969/SAME2/970. CLAIM EXACT3 paper_guard.py+memory_store.py+existing native_guard_policy test for runtime constructor binding/idempotent original metadata. Cache60006550 review pending; commit/sync claim BEFORE actual edits, focused+architecture+causal then whole recheck. Native-quality5+2 CACHE probe2 only; fullR11/ENTRY/durable/economic incomplete. '
        lines[i] = '|'.join(cells)
    elif line.startswith('| Official provider account/subscription login'):
        cells = line.split('|')
        cells[3] = ' ACTIVE SAME. Formal plan already B13Codex/Grok/Copilot,B14Kimi/local,B15DeepSeekFREE-only; 8-provider progress table above. Fake dispatchv2 CACHE87x4/root7a67c7aa accepted; pure B2 composition cache fef64291 in progress. Actual v6FAILED/version15s/0output/no install/causeUNKNOWN; no retry/deploy/tuning/account/model. '
        lines[i] = '|'.join(cells)

answer_append = '''

## 2026-10-22 — Practical AI decision-quality uplift in the same build

المستخدم طلب رفع جودة Evidence Pack والأدوار والتعليمات، ثم Opportunity Engine
وAutopsy/Lessons وChampion/Challenger، مع بحث النماذج المخصصة والتحليل الكمي
وorder flow/microstructure في العمل الأبعد. طلب كذلك العمل من أعلى لأسفل ومن أسفل
لأعلى بالتوازي؛ تبقى التبعيات وملكية الملفات والبوابات مرتبة داخل المشروع نفسه.

Adopt the normalized eight-row follow-up in the existing decision-quality requirements
file, reusing its179 groups and existing brain/data/learning owners. Ground material
facts in the role-visible original evidence, show missing/unknown data honestly,
reduce irrelevant context, strengthen independent Risk/dissent/self-critique, and
require an ENTER explanation of why supported entry is preferable to NO_TRADE.
NO_TRADE remains valid and explains unmet evidence/feasibility rather than inventing
a trade. Test prompt variants on the same eligible as-of inputs and separated later
labels, with exact role-visible input provenance and honest failures/uncertainty/costs.

Review winners and losers, extract and validate specific reusable lessons, retrieve
them for similar decisions and fix identified recurring defects with measured
controls. This is no guarantee that a stochastic error can never recur. FINAL and
RISK require STRONG-qualified capability; secondary screening may use lighter
models. Qualification/diversity and measured per-task routing need their existing
runtime owners; a provider name, binary or raw confidence cannot supply qualification.
Record forecast confidence against resolved outcomes, use valid calibration and
sample support, and admit any confidence-based refusal only through a validated
policy inside human limits. Do not invent an automatic numeric threshold.

Existing risk ceilings, independent veto, gates, Linux-only runtime and first
real-money GO LIVE choice remain. No paid training/data subscription/API route,
account login, model call, new mandatory PAPER wait, trade quota or extra routine
approval is performed or created by this requirements update. Fine-tuning and
additional datasets remain explicit research/integration work with their own evidence.
'''
draft = (quality / 'latest-user-quality-traceability-root.md').read_text(encoding='utf-8')
start = draft.index('| Requested work |')
end = draft.index('\nPrepared code-current artifacts')
dq_append = '\n\n## 2026-10-22 — Practical evidence, roles, learning and calibration follow-up\n\n'
dq_append += 'This continues the existing179 requirements and phase owners; no group is re-counted complete. The latest user request adds the following explicit acceptance cases and priorities. Current source/plan distinctions below are code-current at2c60; cache candidates are not runtime acceptance.\n\n'
dq_append += draft[start:end] + '\n'
index_text = old[index].decode('utf-8')
first = index_text.splitlines()[0]
index_text = index_text.replace(first, '- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: guard whole RED24164/leg, exact3 runtime-bind repair claimed; quality uplift recorded, rolecards reviewed; vault133/mail55/dispatch87 cache verified; nativequality+B2 active; v6 FAILED/causeUNKNOWN (2026-10-22)', 1)
note_text = old[note].decode('utf-8')
ends = list(re.finditer(r'(?m)^---\r*$', note_text))
assert len(ends) >= 2
at = ends[1].end()
memory_entry = f'''

CURRENT {stamp} SAME win-naji/Codex01a16039, ACTIVE all-independent parallel work.
Guard whole2c60 R11-GUARD-BINDING/run0001 RED: EACH24164PASS/6FAIL/3collect/115skip,
0deselect; soleNEW HYG-1 paper_guard2461 bare import binder. Root15d359fc and peer
45f054be CLOSED original969/SAME2/970 before this edit; ledger unchanged. Guard211
focused remains bounded; configured whole24109 previously accepted. EXACT3 repair
claimed in HF: paper_guard/memory_store/native_guard_policy test. Cache60006550:
move binding to real owner constructor after original guard check, exact3identity
idempotence only; preserve preseed/no-donor refusal at runtime, add pureimport and
repeatedPAPER/SIM3controls. Commit/sync claim BEFORE actual edits. Peer/statics/
focused/causal and whole recheck pending; no import-assignment disguise or waiver.
User practicalquality request recorded SAME answers/DQ179: groundedrolevisible
evidence, actual debate/selfcritique/whyENTERoverNO_TRADE, pairedprompts, validated
autopsylessons, STRONG FINAL/RISK, measuredrouting/calibration/CC; research later.
Rolecardsb2c7140a/eval2862d896 peer2d4a73b5 CLEAR prose only; no measuredgain.
All8providers alreadyplanned B13/B14/B15; explicit tableHF corrects prior summary.
Dispatchv2 cache87/EACHx4 statics3 root7a67c7aa/packet249089ad; B2 pure actual
parse_output composition grantfef64291 active, no provider/model/account call.
Nativequality cache5+2 grant5a4bdbf2 genuineSystemClock/nonempty/reset probe2 only,
candidate review/statics/adverse pending. B3 kernels exist; actual recorder/learning
activation absent, labelready_ms is notknown-at; calibrationproposal08b29677 only.
Vaultcomposition cache133x4/statics3/mutants13 rootbbb0e939; coremail55unique53+2
x4/statics3/mutants8 peer30a22db1. NoFileIO/SI3/sender/queue/outsideheartbeat.
v6 FAILED/01858dfd/causeUNKNOWN, SSHreturned, no newretry/tuning/deploy. AllfullR11/
ENTRY/effective18P/durableprotection/economic claims unfinished. Prior selected
additive116/116 b98bac07 main2c60/state d083; nextnormalSYNC+additivenewreadback.
Exact next/evidence/current claims in existing docs/HANDOFF.md, same memory in place.
'''
note_text = note_text[:at] + memory_entry + note_text[at:]
updates = {hf: ''.join(lines).encode('utf-8'), answers: old[answers] + answer_append.encode('utf-8'),
           dq: old[dq] + dq_append.encode('utf-8'), index: index_text.encode('utf-8'), note: note_text.encode('utf-8')}
assert all(p.read_bytes() == data for p, data in old.items())
backup = here / 'whole-red-claim-preimages'
backup.mkdir(exist_ok=False)
for i, (p, data) in enumerate(old.items()):
    (backup / f'{i}-{p.name}').write_bytes(data)
for p, data in updates.items():
    p.write_bytes(data)
receipt = here / 'whole-red-claim-checkpoint-root.json'
assert not receipt.exists()
receipt.write_text(json.dumps({'stamp': stamp, 'head_before': freeze['head'], 'audit_pins': proofs,
    'before': {str(p): hashlib.sha256(data).hexdigest() for p, data in old.items()},
    'after': {str(p): sha(p) for p in updates}, 'actual_source_edited': False,
    'whole_acceptance': False, 'same_memory_frontmatter_preserved': True,
    'claimed_repair_paths': ['src/trader/risk/paper_guard.py','src/trader/risk/memory_store.py','tests/unit/ctl/test_native_guard_policy_binding.py']}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'stamp': stamp}))
