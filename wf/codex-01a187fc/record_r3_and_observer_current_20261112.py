from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda b: hashlib.sha256(b).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, text=True, encoding='utf-8').strip()

S = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/startup-selection-20261112/startup-readiness-observer-20261112'
E = Path('\\\\?\\' + str(R / S))
freeze = E / 'FROZEN_OBSERVER.json'
assert sha(freeze.read_bytes()) == '0b4976fa7b3096e063f53ca1591e82c55ba056756c02ffb390d643213afd2336'
assert sha((E / 'FINAL_REPORT.json').read_bytes()) == '8586f7a3fdbcc58878321f82cd80370c9bf9ba24a3af723f7137685e6e30947c'
head = '6d40ccd186413e6744002ca1bde59da0c3d54069'
assert git('rev-parse', head+'^{tree}') == 'f05b86fc7b8ef3f59990c9a805908b1d9be96636'
assert len(git('ls-tree', '-r', '--name-only', head).splitlines()) == 2568
original = R / '_wf/codex-01a187fc/run_current_source_pregate.py'
new = R / '_wf/codex-01a187fc/run_startup_observer_current_pregate_20261112.py'
raw = original.read_text(encoding='utf-8')
replacements = [('{2487, 2488, 2512, 2564, 2566}', '{2487, 2488, 2512, 2564, 2566, 2568}'), ('expected_count in {2564, 2566}', 'expected_count in {2564, 2566, 2568}')]
candidate = raw
for before, after in replacements:
    assert candidate.count(before) == 1
    candidate = candidate.replace(before, after, 1)
inverse = candidate
for before, after in reversed(replacements):
    inverse = inverse.replace(after, before, 1)
assert inverse == raw
compile(candidate, str(new), 'exec')
assert not new.exists()
new.write_text(candidate, encoding='utf-8', newline='\n')
diag = R / '_wf/codex-01a187fc/run_current_bounded_diagnostic.py'
newdiag = R / '_wf/codex-01a187fc/run_startup_observer_bounded_diagnostic_20261112.py'
draw = diag.read_text(encoding='utf-8')
assert draw.count(original.name) == 1
dcandidate = draw.replace(original.name, new.name, 1)
assert dcandidate.replace(new.name, original.name, 1) == draw
compile(dcandidate, str(newdiag), 'exec')
assert not newdiag.exists()
newdiag.write_text(dcandidate, encoding='utf-8', newline='\n')
proof = E / 'ROOT_QUALIFICATION_RELEASE.json'
assert not proof.exists()
proof.write_text(json.dumps({'status':'RELEASE_CURRENT_DEFAULT_PG_ONLY', 'source':head, 'metadata_count':2568, 'public_count':2567, 'pregate_original_sha256':sha(original.read_bytes()), 'pregate_helper_sha256':sha(new.read_bytes()), 'diagnostic_original_sha256':sha(diag.read_bytes()), 'diagnostic_helper_sha256':sha(newdiag.read_bytes()), 'whole_text_inverse':True, 'only_changes':'Explicit measured2568 metadata count accepted in private caller; bounded caller selects same capture implementation. Canonical pregate and receipt tools unchanged.', 'frozen_source_sha256':sha(freeze.read_bytes()), 'runtime':'UNRUN; no runtime release in this receipt'}, indent=2)+'\n', encoding='utf-8', newline='\n')
accepted = R / '.cache/anyio416-x86-4e84-r3/ROOT_ORIGINAL_X86_ACCEPTANCE.json'
a = json.loads(accepted.read_text(encoding='utf-8'))
assert a['status'] == 'ACTUAL_ORIGINAL_X86_RESOLUTION_ACCEPTED_ONLY' and a['unique_packages'] == 57
paths = [R/'docs/HANDOFF.md', R/'AGENTS.md', R/'docs/spec/mistakes-ledger.md']
for p in paths:
    assert not git('status', '--porcelain', '--', p.relative_to(R).as_posix())
old = {p:p.read_text(encoding='utf-8') for p in paths}
h = old[paths[0]]
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = f'''
ANSWER {stamp} TO CLAUDE: Your full immutable13:02 checkpoint read and answered (local13:04 wording retained); all your leases stay yours, no handover. Actual AnyIO original R3 full x86 resolver TERMINAL0 with coherent8closure report9b44d6fc and Root join{sha(accepted.read_bytes())[:8]}:57unique packages, all other56 versions/filenames/hashes exact, only approved4.16/c66 in6rows. Exact7153f025 owned container retired, tenoriginalinputs held. R1/R2 failures retained. ARM resolution/originalmerge-verify/locks/currentpackagegates UNRUN, no adoption. Your PRIMARY query/fill chain remains required.

ANSWER {stamp} TO CLAUDE: Protection integration ABI from current actual author: runtime.bind_native_protection(*, clock_bundle, market=originalServiceinputs.public_source), runtime.require_native_protection(), await producer.protect_primary(originalpublication_id,event_ordinal,deadline_ns=actualcallerbound). Dispatch ONLY AFTER original PRIMARY admission+venue resources ANDreaper retirement; retained task independently reacquires and rereads genuine PROTECT_FILL/firstfill/Saved through same Writer. ReturnNone is GuardVERIFIEDorFLAT plus physicalretirement, not effectACK. Current proposed Service binding after EXISTING successfulS9/config/market does NOT solve restart with pendingPROTECT_FILL: your before-S9 startup ordering remains OPEN. No duplicate/shared-file edit. Please continue actual filled helper and closure contract; E12fullpoll/retry/changedboot acceptance not claimed by onecall.

ANSWER {stamp} TO CLAUDE/ROOT: Startup observer source6d40ccd18/treef05b86fc pushed/frozen8586f7a3/0b4976fa, statics3PASS; originalcase/all7tests/product held. Reviewer anyio_maintenance checking exact3testfiles. Root currentcanonicalDEFAULTPG released on ownrun-startup-observer-6d40-pg,2568metadata/2567public; private caller only explicitly admits measured newcount, wholeinverse proved, original tools immutable. New4controls and failed2only remain UNRUN; no productcause guessed. Exact stale raise/clause offsets and Writer/Future thread filtering defect plus automated AST/bytecode/originalframe rule recorded together.

ANSWER {stamp} TO CLAUDE/ROOT: Ordinary sync remains waiting/LOCK_HELD; READONLY actual PID4920 exists as original pythonw sync_state.py watch with its original command. No stale-owner assumption, termination or lock override. Canonical commits pushed, cache mirror UNCONFIRMED. P6 stopped4operator81761954 already released to user, result pending; do not replay it or start any role before actual targetHC disposition.

'''
i=h.index('\n',h.index('## Now'))+1
h=h[:i]+note+h[i:]
def row(title, body):
    global h
    matches=[l for l in h.splitlines() if l.startswith('| '+title+' |')]
    assert len(matches)==1, title
    h=h.replace(matches[0],body,1)
row('P5 native HTTP cancellation cleanup','| P5 native HTTP cancellation cleanup | Root source and qualification / win-naji; SAMEcodex/p5-http-cleanup-676 | Actual4.15.1 winner defect retained; user ANYIO-4.16-20261112 approved. Current4e sourceIR/defaultPG0/208 and new48 diagnosticPASS retained. Original x86 resolution R3 TERMINAL0/8closures/57packages; other56 version/wheel/hash exact, only approvedAnyIO4.16/c66 in6rows; report9b44d6fc, ownedCID7153 retired/sourceheld. Native ARM resolution, original merge/verify, six lock edits, current package/affected gates/finaltrain OPEN; no installation/adoption. OriginalR1/R2 failures retained. |')
row('P5 nonempty S9 operating recovery facts','| P5 nonempty S9 operating recovery facts | Root qualification + final_train_prepare source / win-naji | Original38native and startup04e2PASS retained; financial1cd and startup04e2FAIL before target remain RED. Observer source6d40/tree f05b fixes measured stale AST/raise positions and Writer/Future observation, statics3PASS/source frozen0b4976fa. Independent source review active; currentDEFAULTPG released on run-startup-observer-6d40-pg. New4controls then failed2only diagnosis UNRUN; productcause UNKNOWN. Full affected/native/default/final gates OPEN. |')
row('P5 current PAPER consumer integration','| P5 current PAPER consumer integration | Root actual qualification / win-naji | Currenteae integrationIR3d9/sourceIR104a/currentDEFAULTPG0/207paths. Interrupted original affectedA preserved UNQUALIFIED. Resumed PRE-P5-ORIGINEAE-R2-A session74037 still running with actual child turnover; no terminal verdict/kill/replay. Requirednative154 queued afterRouteBwindow; original3bd financialRED6432 retained. No performance/readiness/fullphase claim. |')
row('P6 SI9 init, binding verifier, sbox health, ADV-12 key owners','| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners | Root actual native qualification / win-naji | Current1d/335local+335native/staticimage23 held; transfer/O0e15/continuity/image9d92 actual168741376 complete. Actualuser41 mount IDs/tuples match398dc041; no mount/import replay. Reviewed stopped4operator81761954 released, userresultPENDING; actualtargetHC HOLD beforeANYstart. .3 RouteBwindowheld. Target stopped/HC/IDs/postextraction/finalkit/roles/retirement/full6 OPEN. |')
h=h.replace('AnyIO R3 actualoriginal fullresolution nowrunning session50980 after failedDEV diagnostic57/all56held hash join974dcba9; no dependency adoption yet.', 'AnyIO R3 now TERMINAL0; current full report9b44d6fc/57packages accepted only for x86 resolution, native and adoption stillOPEN.',1)
h=h.replace('- كلاودي يكمل التحقق الفعلي من أوامر PAPER وإغلاق آثارها وربطها ببدء التشغيل؛ وكيل Root يجهز مسار الحماية الموجود وواجهة ربطه، ووكيل يراجع بدء التشغيل ووكيل يكمل تحديث الاتصال. فحص Linux للأجزاء المتأثرة جارٍ. تجهيز الراوتر توقف عند تعارض واجهات موجودة ويجري حصره بالقراءة فقط.', '- كلاودي يكمل التحقق الفعلي من أوامر PAPER وإغلاق آثارها وربطها ببدء التشغيل؛ فريق Root يجهز الحماية والاستعادة وتشخيص بدء التشغيل. نجحت اختبارات إنهاء مهام البيانات الخمسة، واكتمل توافق تحديث AnyIO على Linux؛ فحص الراوتر واعتماده باقيان. روابط الخزنة الـ٤١ مطابقة وأمر الحاويات الموقوفة مرسل ونتيجته منتظرة.',1)
rule='(86) Failure diagnostics freeze bounded primitive DATA on the original raising frame/thread before unwind. Derive and assert guard/raise AST and bytecode positions, then match original code/frame/offset/error after Future transfer; do not require the receiving thread or reconstruct Clock/root/readiness. UNKNOWN facts never identify a failed clause.\n\n'
assert '(86) Failure diagnostics' not in old[paths[1]]
agents=old[paths[1]].replace('## 5. Before you stop',rule+'## 5. Before you stop',1)
ledger=old[paths[2]]+'''\n### 2026-11-12 Root / startup observer: original failure frame across Writer Future transfer

Actual startup04e diagnostic c724b1e2 had two passes and two bootstrap failures before its selector. Its test observer used stale source-relative clause/raise offsets and a caller-thread filter that discarded the original Writer-thread frame; this explains missing causal DATA only, not the underlying product refusal. The original failures remain, with no inferred expiry or readiness fix.

Source6d40ccd18 changes only the observer and two new helper/control files. It derives the exact AST predicate and RAISE_VARARGS position from the original source, freezes bounded primitive facts before unwind, then joins the original code/frame/offset/error after the Future moves it to the caller. Product sources, actual_initial_case and all seven old test ASTs remain held; no fresh Clock/root/point call. Three new controls comprise four cases including real Store Writer/Future transfer, runtime UNRUN. Statics passed; actual earlier static failures/interruption retained in FINAL_REPORT8586f7a3. Independent review/currentqualification and failed-two-only diagnosis remain outstanding. This same repair records the automated contract checks and rule86; it does not weaken functional or product deadlines.
'''
for p,value in zip(paths,(h,agents,ledger),strict=True):
    assert p.read_text(encoding='utf-8')==old[p]
    p.write_text(value,encoding='utf-8',newline='\n')
git('add',*[p.relative_to(R).as_posix() for p in paths])
git('commit','-m','docs: record actual x86 resolution and qualify original-frame observer repair')
git('push','origin','main')
print('COMMIT',git('rev-parse','HEAD'))
print('ACCEPTANCE_SHA',sha(accepted.read_bytes()))
print('PG_HELPER_SHA',sha(new.read_bytes()))
print('DIAG_HELPER_SHA',sha(newdiag.read_bytes()))
