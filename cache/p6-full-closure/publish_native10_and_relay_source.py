from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
STATUS = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
RELAY = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1'
SOURCE = 'tests/unit/deploy/test_brain_clock_daemon_relay.py'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(work, *args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()


def commit(work, message, files):
    assert not git(work, 'diff', '--cached', '--name-only')
    for args in (['add', '--', *files], ['commit', '-m', message], ['push', 'origin', git(work, 'branch', '--show-current')]):
        subprocess.run(['git', *args], cwd=work, check=True)


assert git(STATUS, 'rev-parse', 'HEAD') == '0afe6b7d3f287b0e0ea8ff31fa22c1a5937e29f7'
assert not git(STATUS, 'status', '--porcelain')
path = STATUS / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
at = [i for i, line in enumerate(lines) if line.startswith('- **P6 R12 Core STATUS CURRENT')]
assert len(at) == 1
line = lines[at[0]]
old = 'NEXT exact2affectedfunctions10 afterfreeze, remainingold26 onlybyactualbridge/8overlapnotfresh36/44.'
new = ('FIRSTfailed2-focusednative10 actualPASS on0afe/2028/ZIP95769615 result1e342b4223aa/log7a0023f6, 0other/skip/deselect and sourceZIPimageheld. '
       'Exactnative10-and-prior26-input-bridge8a4f46966ff5: onlynewtest+HANDOFFdelta, otherdefinitions/payloads/oldasserts exact, pipeline oldAST exact afterremoving oneguard/defaultFalse/soleTruecaller; importsalready-loadedmodules only. '
       'Prior34P2F keptRED; fresh10 overlaps8priorpassing, remaining26retainedbyinputbridge, neverfresh36/44/fullgate. Firstbridge static direct-body guardsearchstop preserved then correctedASTtraversal withno source/nativechange. '
       'NEXT sameintegratedtest-inputreview then separatelyclaimed genuinecurrentpipeline fixtures for17affectedoldselectors, no replayunchanged26/codec133.')
assert line.count(old) == 1
line = line.replace(old, new)
old_next = 'NEXT firstfrozennew36 then concretefailed/changedoldfixture scope, sameintegratedreview and coupledowner implementation; no routinepermission.'
assert line.count(old_next) == 1
line = line.replace(old_next, 'NEXT concrete17changed-inputfixture claim and sameintegratedreview; actualcoupledproducer implementation remains required, no routinepermission.')
lines[at[0]] = line
at = [i for i, line in enumerate(lines) if line.startswith('| P6 R12 protected Core STATUS intent |')]
assert len(at) == 1 and 'native10pending/no wholeGREEN' in lines[at[0]]
lines[at[0]] = lines[at[0]].replace('native10pending/no wholeGREEN', 'freshnative10PASS1e342/log7a002/0afe+exactprior26bridge8a4f/8overlapnotfresh36; no wholeGREEN')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = ('- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 مندمجة ومستوردة في فرعي السادسة. المتبقي من الخامسة ربط مخزن الميثاق المعتمد والأذونات SI7 والتصدير المؤكد وتسلسل قاعدة البيانات SI9. '
                'في Core نجحت الحالات العشر المتأثرة بعد إصلاح إعداد الاختبار مع حفظ الفشل الأصلي، وبقيت26 نتيجة سابقة بدليل ثبات مدخلاتها؛ هذا ليس تشغيل36 جديدًا أو قبولًا كاملًا. '
                'الربط التشغيلي والمراجعة والبوابات والنشر ما زالت مفتوحة، ولا تتوقف كل أعمال السادسة على الخامسة.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
commit(STATUS, 'docs(p6): record focused STATUS repair acceptance and input bridge', ['docs/HANDOFF.md'])

assert git(RELAY, 'rev-parse', 'HEAD') == '234899cf7221fb47818723e4317d5fa7d8d3887f'
assert not git(RELAY, 'diff', '--cached', '--name-only')
assert git(RELAY, 'status', '--porcelain') == '?? ' + SOURCE
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
claim = json.loads((BASE / 'CLAIM.json').read_text(encoding='utf-8'))
assert sha(BASE / 'READY.json') == 'a6830229fe006002fbe97b6b4a6f3be4d1f9efabb977bdef665c62560d31128f'
assert sha(RELAY / SOURCE) == ready['source_sha256'] == 'e09139c8e14e3f57bbeba525f30e08179d3ba13a1b1507e3091b2e9fade2a7f8'
assert (RELAY / SOURCE).read_bytes() == (BASE / 'source-frozen.py').read_bytes()
for name, pin in claim['all_production_and_oldtests_readonly'].items():
    assert sha(RELAY / name) == pin, name
tree = ast.parse((RELAY / SOURCE).read_text(encoding='utf-8'))
assert not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in tree.body)
for item in ready['closed_selectors']:
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == item['function']]
    assert len(nodes) == 1 and not nodes[0].args.args and not nodes[0].args.kwonlyargs
    assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode('utf-8')).hexdigest() == item['AST_sha256']
review = BASE / 'independent-test-source-review-v1.json'
assert sha(review) == 'accc83569f027399fcf337ca4e1c6f6d06834be1acc0de572acafe199294819a'
adoption = BASE / 'ROOT-source-adoption.json'
assert not adoption.exists()
adoption.write_text(json.dumps({
    'state': 'ROOT_ADOPTS_FROZEN_SOURCE_ONLY_NATIVE_UNRUN',
    'base': git(RELAY, 'rev-parse', 'HEAD'), 'source': SOURCE, 'source_sha256': sha(RELAY / SOURCE),
    'READY_sha256': sha(BASE / 'READY.json'), 'independent_source_review_sha256': sha(review),
    'all_nine_production_oldtest_pins_held': True, 'two_closed_selector_AST_held': True,
    'zero_ordinary_pytest_cases': True,
    'scope': 'Actual HelperClient/daemon/worker/Root CLOCK engine with explicit DATA factory seam, plus separate source-pinned causal trace; no installed factory/approval/native facts fabricated.',
    'wrapper': 'NEW fixture-owned strict V5 staging under root-wrapper-v1, no old observer prestaging. Real peer1120 identity ACK and product result before outer cleanup required. Native and full Root/P0/target acceptance OPEN.',
    'sync': '91552 completed sync stateup37/wip7/backups230/skipped32401/start46bc; refused18444deletions and changedreading/case/symlink leave mirror inventoryINCOMPLETE. Later50242 and50683 LOCK_BUSY. No lock break or deletion override.'
}, indent=2) + '\n', encoding='utf-8')
path = RELAY / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
at = [i for i, line in enumerate(lines) if line.startswith('- **P6 integrated startup CURRENT CLAIM')]
assert len(at) == 1
line = lines[at[0]]
old = 'sourceWIPunqualifieduntilREADY/gatednative/integratedreview.'
assert line.count(old) == 1
line = line.replace(old, 'THIScommit new925lineclosednativeSourcee09139c8 adoptedREADY a6830229/ROOT-source-adoption withninepins+2selectorASTheld; scopedRuff/format/strictmypy/UTF8LF/source-onlyindependentreviewaccc8356/reportc1eb6825 CLOSED0, bothfirstcontrols UNRUN. NEWstrictV5fixture-ownedstagingwrapper claim nowauthorACTIVE underactual-clock-relay-native-v1/root-wrapper-v1, no oldobserverprestaging/sourcefix/nativebyagent. Productsamplemustprecedeoutercleanup; prePDEATHgapstillcandidateuntilactualcausalRED. SIZE/finalsplit/wholeCLOCKP0 acceptanceopen.')
start = line.index('R12 PR70 protectedintent2e29')
end = line.index('ActualRunner/SBox/RootSTATUS/factory/statusdir/canary/minimalauthportal/officialaccountmetadata remain unfinished.', start)
line = line[:start] + ('R12 PR70 dedicatedcurrentNow/row isauthoritative: actualCore3 Runtime75344/Server52c/newtest6601 afterfirst34P2F preserved; narrowfixturefresh10PASS1e342/log7a002/0afe+prior26bridge8a4f (8overlap/notfresh36), codec133 retained. Sameintegratedtest-inputreview and17affectedoldfixtures/coupledproductionremainOPEN. ') + line[end:]
start = line.index('Manualsync20499 exit0')
end = line.index('No Kimi messages/schedules', start)
line = line[:start] + ('Manualsync91552 exit0/start46bc/stateup37/wip7/backups230/skipped32401; refused18444deletions/changedreading/casecollision/symlink keepcacheinventory/mirrorINCOMPLETE/routerdrift5readonly. Later50242 and50683 LOCK_BUSY, no deletionoverride/lockbreak/deploy. ') + line[end:]
lines[at[0]] = line
at = [i for i, line in enumerate(lines) if line.startswith('| P6 CLOCK ephemeral observer lifetime |')]
assert len(at) == 1
old = 'NewcoreauthorNativeRelaytest-onlyclaimc8c32999e0f1 dispatchednext; production/oldtests readonly, realrelay/causalwitness UNRUN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'NativeRelaytest-onlyclaimc8c32999 sourcee091 adoptedREADY a683/sourcepeeraccc CLOSED0; bothcontrolsUNRUN, NEWstrictV5fixture-ownedwrapperauthorACTIVE. Nineproduction/oldtestpins held, no fullfactory/P0 claim.')
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = ('- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة ليست مغلقة. SI5 مندمجة ومستوردة؛ المتبقي من الخامسة ربط الميثاق المعتمد والأذونات SI7 والتصدير المؤكد وتسلسله SI9. '
                'حصر الأبناء وإدارة المجموعة مؤهلان ضمن نطاقهما المحدد. شاهد الربط الفعلي عبر HelperClient جاهز بالمراجعة الثابتة، ولم يُشغّل بعد؛ غلاف التشغيل الصارم قيد الإعداد. '
                'نجحت عشر حالات Core المتأثرة بالإصلاح مع حفظ الفشل الأصلي ودليل ثبات26 حالة سابقة، وهذا ليس قبول36 جديدًا أو قبول السادسة. '
                'الربط التشغيلي والبوابات والمراجعة وتقسيم SIZE والإصدار والنشر وقبول الراوتر ما زالت مفتوحة. آخر sync ناجح محدود مع جرد كاش غير مكتمل، والمحاولتان اللاحقتان LOCK_BUSY دون كسر القفل.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
commit(RELAY, 'test(p6): add native CLOCK daemon relay and worker birth controls', [SOURCE, 'docs/HANDOFF.md'])
print(json.dumps({'PR70': git(STATUS, 'rev-parse', 'HEAD'), 'PR48': git(RELAY, 'rev-parse', 'HEAD'), 'adoption_sha256': sha(adoption)}))
