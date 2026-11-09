from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
J = Q / 'native-paper-entry-preflight-v1/machine-journal-v1'
N = Q / 'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
D = N / 'systemclock-seed-observations-v1'
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
HEAD = '974abf8013bd85a28719de1dad112538f04db5e2'
LABEL = 'ROOT-SYSTEMCLOCK-N1-OBS974-ARM'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def save(p, data):
    p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
assert git(W, 'rev-parse', 'HEAD') == HEAD and not git(W, 'status', '--porcelain')
test = 'tests/unit/service/test_native_system_history_real_clock.py'
assert sha(W / test) == '4ef517e05fe3e80861681e2bd44a3ba7d3fa83a84db46ff9cccd70633df76ee1'
pgp = D / 'pg/PG_RECEIPT.json'
assert sha(pgp) == '221fa6243a7cff0a7fa9599b234f943fdfa2efc6851949127ebfffbddcf7278f'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity_exact'] and pg['before'] == pg['after'] and pg['before']['head'] == HEAD
assert sha(D / 'SOURCE_INVERSE.json') == 'bc656b6e6bcc97d86d0d5c2ac0199b52dff4618efcf0173566a5c490fb33f194'
name = 'test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'
assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
save(D / 'ROOT_REVIEW.json', {'grade': 'CLOSED0_SOURCE_ONLY_NEW_POSTSETUP_SYNTHETIC_OBSERVATIONS', 'head': HEAD, 'review': 'Read exact complete diff. After actual compose_records/intake setup, publish NEW same-value synthetic top/mark through original apply ports with actual SystemClockReceipt and new top ID101, preserving oldID100 events. Construct NEW same-numeric typed ceiling/Guard/leverage observations and publish through existing explicit DATA fakes. Assert original immutable observation times/objects remain. Actual original evaluation/recheck/plan path and oldcontext/intent/Root/Clock unchanged; no native receipt time edit, permission flag or originalage/deadline waiver. Whole116function/oldseedasserts/1s3s30s held; currentPG160GREEN/CLEAN exact. Prior failure-only diagnostic remains until firstpositive.', 'limits': 'Fixture provenance DATA only, not native authority; ONLYfailedN1 retry. No Source/B3/scale/hostile/default acceptance before actual result.'})
rp = R / '.cache/integration/receipts/ROOT-MODEL5-CACHE-5FF-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 0 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = Path(rec['worktree']) / '.cache/linux-gate/ROOT-MODEL5-CACHE-5FF-ARM/run-0001/router-pytest-A.log'
copy = R / '.cache/integration/receipts/ROOT-MODEL5-CACHE-5FF-ARM.router.log'
copy.write_bytes(raw.read_bytes())
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and report['steps']['pytest-A']['report']['outcomes'] == {'passed': 5}
save(J / 'ROOT_MODEL_DISTINCT6_RESULT.json', {'grade': 'ACTUAL_REMAINING_MODEL5_PASS_AND_PRIOR_MODEL1_RETAINED_NOT_FRESH6', 'receipt_sha256': sha(rp), 'raw_sha256': sha(copy), 'report': report, 'pytest_seconds': 560.73, 'qualification': 'Five remaining pure E2/O2/replay MODEL controls PASS/CLEAN on5ff, original firstTX2 model1PASS on dbe retained separately. All production bytesdbe, original seed helperbody/all5testoracles exact behind bounded one-entry immutableMODEL data reuse. Originalwholeinterruption541.83s stays interruptedRED; NOT fresh6. Genuine originalP4 receipt calculation retained. No physical actor/ENTRY/JOURNAL/economic/operationalperformance or phase acceptance from model checks.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO CLAUDE/E11/UID/RECON/ROOT: RemainingMODEL5 actualPASS/CLEAN560.73s exact5ff; ROOT_MODEL_DISTINCT6_RESULT SHA{sha(J / "ROOT_MODEL_DISTINCT6_RESULT.json")}. TogetherwithpriorTX2model1dbe these retain6distinct MODEL controls, NOT fresh6; originalinterruption preserved, product/helperbody/oracles exact, no operationalperformance/actor/phasegrant. START ONLY {LABEL} failedrealclockN1 onclean974 now; ROOT_REVIEW SHA{sha(D / "ROOT_REVIEW.json")}, currentPG160GREEN/CLEAN/all116/1s3s30s held. NEW postsetup original-port synthetic topID101/mark/Guard/ceiling/leverage observations, oldID100/events/context/intent/Root/Clock unchanged; no restamp/agerelaxation. Root owns HTTPtransport/loop diagnosis (UID handed back exacttopology; actualinitial/public/PAPER all withinsameasyncscenario so no cross-loop claim). Next bounded originalHTTPstage/fault monitoring+nativeallthreadsdump incontrolledNEWhelper only, productunchangeduntilcauseproved; UIDeconomic4paths/E11price7sources+tests/ClaudeSI9bench source continue. Full5/6/default/actualorders/ACK-fill/reopen/gates/merge/deploy/acceptanceOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, s in enumerate(lines):
    if s.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | RootHTTPdiagnosis+native / UIDeconomic / win-naji; PR164 | MODELremaining5PASS560.73s/CLEAN5ff +prior1dbe retained=6distinct/notfresh6; physicalactor/operationalperformance separate. ActualPAPERf3depthBUFFERING94 but HTTP3TIMEOUT/socketoriginmatched; Root boundedstage/threadtrace next/no productcauseyet. Eightuncollected/service8+producer5 unrun; economic4paths active. ACK/fill/reopen/default/fullgates/merge/deploy/phaseOPEN. |'
    if s.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Reconsource / Rootreview+native / win-naji; PR156DRAFT | Originalapproval/staleplan cause measured with640mscallerbudgetremaining. NEW postsetup same-value synthetic observations974 currentPG160GREEN/CLEAN/Rootreviewclosed0; onlyfailedN1 nativeSTARTING. Oldevents/context/intent/Root/Clock/all116/1s3s30s exact; no restamp/agewaiver or Source/B3/scale/hostile/default/phasepass. |'
    if s.startswith('- ٥ و٦ ما زالتا مفتوحتين:'):
        lines[i] = '- ٥ و٦ ما زالتا مفتوحتين: نجحت٥حالاتنماذجباقية، ومعالأولى٦حالاتمحدودة؛صحةالمتجر٣٨وفحصالدفعة٢٬٨٥٧مؤهلة علىالراوتر. تجربةأمرPAPERتوقفتعندHTTPمنتهيبمهلة؛كوديكسيشخّصه،وفريقهيكملالحفظالاقتصاديوربطالسعر. إعادةفحصالمصالحةبملاحظاتاختبارجديدةبدأت؛كلاودييكملbenchوالخزنةوالبوابةالشاملة. التعبئةوالاسترجاع والتشغيلالافتراضي والدمجوالنشر والقبول باقية.'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify remaining journal model controls and retry fresh-observation seed'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', test + '::' + name], cwd=R, check=True)
