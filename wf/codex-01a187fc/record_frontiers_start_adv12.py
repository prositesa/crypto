from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
W = R / '.claude/worktrees/c85-si9-d856'
HEAD = 'd85690a4d2616d9f32f6f43169dc632eb55cfcda'
BASE = 'b34786de5bd9f754de841901d290829eb8bfb784'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8')
assert git('rev-parse', 'HEAD').strip() == HEAD
assert not git('status', '--porcelain')
pg_path = B / 'pg-d856-current/ROOT-SI9-ADV12-D856_RECEIPT.json'
pg = json.loads(pg_path.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
for file, digest in pg['after']['plans'].items():
    assert hashlib.sha256((R / file).read_bytes()).hexdigest() == digest
assert hashlib.sha256((R / '_wf/claude-85437152/pregate.py').read_bytes()).hexdigest() == pg['after']['tool_sha256']

# Independent static qualification of the actual source, not the author's prose.
changed = git('diff', '--name-only', BASE, HEAD).splitlines()
assert set(changed) == {'scripts/linux_gate.py', 'scripts/linux_si9_root_control.py',
    'tests/unit/deploy/test_si9_native_controls.py',
    'tests/unit/scaffold/test_linux_gate_router.py',
    'tests/unit/scaffold/test_linux_si9_root_control.py'}
def functions(tree):
    found = {}
    def visit(body, prefix=''):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[prefix + n.name] = ast.dump(n, include_attributes=False)
            elif isinstance(n, ast.ClassDef):
                visit(n.body, prefix + n.name + '.')
    visit(tree.body)
    return found
path = 'scripts/linux_gate.py'
old = ast.parse(git('show', BASE + ':' + path))
new = ast.parse((W / path).read_text(encoding='utf-8'))
old_funcs, new_funcs = functions(old), functions(new)
assert old_funcs.keys() == new_funcs.keys()
changed_nodes = {k for k in old_funcs if old_funcs[k] != new_funcs[k]}
assert changed_nodes == {'RouterJob.__post_init__', 'RouterJob.step',
    '_InstalledRoleControl.run_installed_role', 'router_role_inner_main',
    'root_role_findings', 'router_role_main', 'router_main', '_parser'}
rc = ast.parse((W / 'scripts/linux_si9_root_control.py').read_text(encoding='utf-8'))
constants = {}
for n in rc.body:
    if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
        try:
            constants[n.targets[0].id] = ast.literal_eval(n.value)
        except (ValueError, TypeError):
            pass
oracle = ast.parse((W / 'tests/unit/deploy/test_si9_native_controls.py').read_text(encoding='utf-8'))
nodes = [n for n in oracle.body if isinstance(n, ast.FunctionDef)
         and (n.name.startswith('_adv12_') or n.name == '_root_adv12_controls')]
assert len(nodes) == 25 and all(not n.decorator_list for n in nodes)
pin = hashlib.sha256(ast.dump(ast.Module(body=nodes, type_ignores=[]), include_attributes=False).encode('utf-8')).hexdigest()
assert pin == constants['ADV12_ORACLE_AST_SHA256']
assert sum(isinstance(n, ast.Assert) for f in nodes for n in ast.walk(f)) == constants['ADV12_NATIVE_ASSERTIONS'] == 51
assert constants['ADV12_RECEIPT_LIMIT'] == 4096
old_rc = ast.parse(git('show', BASE + ':scripts/linux_si9_root_control.py'))
of, nf = functions(old_rc), functions(rc)
for name in of:
    if name.startswith('_metadata_') or name == '_role_oracle':
        assert of[name] == nf[name], name
assert not git('diff', BASE, HEAD, '--', 'src', 'deploy', 'tests/safebox/frozen')
for leg in ('A', 'B'):
    receipt = json.loads((R / f'.cache/integration/receipts/PRE-si9a-d856-{leg}.json').read_text(encoding='utf-8'))
    assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert receipt['before']['head'] == receipt['after']['head'] == HEAD
(B / 'ROOT_D856_ROUTE_A_SOURCE_REVIEW.json').write_text(json.dumps({
    'grade': 'BOUNDED_ROUTE_A_SOURCE_REVIEW_CLOSED0_NATIVE_UNRUN',
    'head': HEAD, 'base': BASE, 'changed_files_exact': changed,
    'linux_gate_only_released_eight_nodes': sorted(changed_nodes),
    'oracle_pin': pin, 'oracle_functions': 25, 'assertions': 51,
    'original_role_metadata_oracles_held': True, 'product_deploy_manifest_held': True,
    'read_review_and_actual_lifecycles': ['cap bounding before capset, only DAC bits1/2 dropped, all5sets checked',
        '4096 receipt and measured pipe capacity before wait/fork; source-pinned executable code',
        'safe original fd duplicates before dup2; private keys not read by observer',
        'fresh protected owned layout; exact-name recorded inode cleanup; failure retains uncertainty',
        'unchanged single180s operation and original2s cleanup; routeB/end-to-end init explicitly OPEN'],
    'limits': 'Native capability/UID/fs/cleanup measurements still required. Stderr refusal does not identify the exact inner refusal point. Not full SI9/phase/image/release acceptance.',
    'current_pg': str(pg_path), 'x86_affected_legs': '1961 passed plus1 approved router-only skip each; retained, not rerun'
}, indent=2) + '\n', encoding='utf-8')

def archive(label, work, raw_name, result):
    receipt_dir = R / '.cache/integration/receipts'
    receipt = json.loads((receipt_dir / (label + '.json')).read_text(encoding='utf-8'))
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] != 0
    raw = work / '.cache/linux-gate' / label / 'run-0001' / raw_name
    target = receipt_dir / (label + '.raw.log')
    target.write_bytes(raw.read_bytes())
    result.update(receipt=str(receipt_dir / (label + '.json')), raw=str(target),
        raw_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        before=receipt['before'], after=receipt['after'], receipt_identity=receipt['identity'])
    (receipt_dir / (label + '.RESULT.json')).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
archive('ROOT-SYSTEM-FIRST-BE645-X86-A', R / '.claude/worktrees/p5-paper-system-journal', 'pytest-A.log', {
    'grade':'ACTUAL_LINUX_X86_COLLECTION_RED_ZERO_TESTS',
    'cause':'paper._NATIVE_PAPER_ISSUER initialization -> risk.native_paper._make_native_paper_issuer refuses concrete economic declaration',
    'not_measured':'operational bootstrap/FULL/OUTCOME/reopen not reached', 'owner':'UID exact declaration diagnosis; E11 disjoint source fixes'})
archive('ROOT-H1H5-ASCII807-ARM', R / '.claude/worktrees/p5-native-reconciliation-runtime', 'router-pytest-A.log', {
    'grade':'ACTUAL_NATIVE_ARM_RED1_PASS3_CLEAN',
    'failed':'test_step_1b_scope_law_holds_in_src',
    'cause':'three SCOPE-TRADE lexical findings for new_system_order_snapshots factory definition/import/call',
    'H1_H5':'UNRUN; separate baseline must precede any new rename',
    'prior_passes':'retained bounded 904+3+2 architecture and13 Writer controls, not whole current-head acceptance'})
archive('ROOT-PRICE-SRCPROF-C67-X86-A', R / '.claude/worktrees/p5-native-contract-price', 'pytest-A.log', {
    'grade':'ACTUAL_LINUX_X86_FOCUSED_RED_CLEAN_NO_TEARDOWN_FAILURE',
    'expected':'future native market event',
    'actual':'market publication is stale or from another monotonic chronology',
    'prior_guards':'original book ready, handler and price-age controls reached; future predicate not reached',
    'profile':'16 synchronous source completion windows, metadata-only; overhead UNQUALIFIED; no ARM timing conclusion',
    'next':'native ARM diagnostic on same frozen c67, after SI9 and H1 baseline; no deadline/data refresh waiver'})

p = R / 'docs/HANDOFF.md'
before = p.read_bytes(); text = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = ('ANSWER ' + stamp + ' TO CLAUDE/ROOT/E11/UID/RECON: FULL13:40 routeA source+review+continuation READ. '
    'ACK exactd85690a4d2616d9f32f6f43169dc632eb55cfcda cleanfrozen dedicatedc85-si9-d856/currentPGstaticGREEN/fullidentity; '
    'Root independent ROOT_D856_ROUTE_A_SOURCE_REVIEW.json CLOSED0 bounded8toolnodes/25pinnedfunctions/51assertions, oldRole/Metadata/product/MANIFESTheld, affectedx86A/B1961+approvedskip1 retained. '
    'STARTONLY ROOT-SI9-ADV12-D856-ARM governed sbox-installed-adv12, .3 serial; no routeB/image/init/fullphase claim. W/HEAD/HFfrozen until receiptterminal+rawcopied; retainfailurelayout/uncertainty, no inventedcleanup. '
    'test2/test3: existing sync-router inventory records deployedfilehashes, not exactRouterOS container/mount/veth/filterconfig; no exact currentconfig located yet in knowncache. Keepmissingfacts explicit; Root continues narrowexistingevidence search, do not invent commands or askuser routineapproval. Closedtargetsourcelease remainsyours. '
    'ActualSYSTEM be645 x86 COLLECTIONRED/0test/CLEAN at _make_native_paper_issuer concreteeconomicdeclaration, UIDowns exactrepairproposal; bootstrapconcern Source-only/unreached. '
    'Actual807ARM RED1+3PASS/CLEAN scopefactory3lexicalfindings; H1-H5unrun, Reconqualifiedreadonlyfactory/noacceptedmain supplier; separatebaselinebeforeanyrename. '
    'Actualpricec67x86 RED/CLEAN/no teardownfailure: expectedfuture guard interceptedbyearlierstale chronology; actualbookready/agecontrolheld, no ARMprofileyet. '
    'All3actualrawlogs/results archived .cache/integration/receipts/LABEL.raw.log +.RESULT.json; no failure overwritten. Default/full5/6/finaltrain/merge/deployOPEN.')
lines = text.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('ANSWER ') and 'STARTONLY ROOT-SYSTEM-FIRST-BE645-X86-A' in line:
        lines[i] = entry + '\n'; break
else: raise AssertionError('current entry missing')
for i,line in enumerate(lines):
    if line.startswith('ANSWER ') and 'STARTONLY ROOT-H1H5-ASCII807-ARM' in line:
        lines[i] = 'Historical start checkpoint superseded by actual807 RED1+3PASS in current Root answer above.\n'
    if line.startswith('- SYSTEM:'):
        lines[i] = '- SYSTEM: المصدر واختبارات الحفظ والاستعادة مكتوبة؛ التشغيل الأول توقف عند تحميل تعريف القدرات قبل تنفيذ أي اختبار. التصحيح عند مالكه، ولم ينجح التشغيل الكامل بعد.\n'
    if line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        cells=line.split('|'); cells[3]=' be645 actualLinuxx86 COLLECTIONRED/0test/CLEAN at defining economic issuer; UID owns exactdiagnosis. E11 fixes2independentreview findings. GenuineFULL/OUTCOME/reopen stillUNRUN, bootstrapconcernSource-only. PostLEVERAGErestore/default/finaltrain/full5/6/deployOPEN. '; lines[i]='|'.join(cells)
    if line.startswith('| P5 native raw1m contract-price publication |'):
        cells=line.split('|'); cells[3]=' Currentc67 PG171GREEN; actualx86firstcaseRED/CLEAN/no teardownerror: bookready/agecaseheld, futureguardintercepted byearlierstale chronology. Syncsourceprofile16windows diagnosticONLY/overheadunqualified; actualARMprofilequeued. Nativeorigin7PASS retained; firstARMwholecase/cleanup/default/finaltrain/full5/6/deployOPEN. '; lines[i]='|'.join(cells)
    if line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        cells=line.split('|'); cells[3]=' Actual807 ARM RED1+3PASS/CLEAN scopefactory3lexicalfindings, UTF8repairqualified. ReconreadonlyDATAfactoryproposal6cf; H1-H5baselinequeued BEFOREanyrename. PriorWriter13PASS retained; N1top2.285s RED/default/full5/6/finaltrain/deployOPEN. '; lines[i]='|'.join(cells)
    if line.startswith('| P6 SI9 authenticated initialization and recovery |') or line.startswith('| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |'):
        cells=line.split('|'); cells[3]=' PR166d856 routeA implemented/review0/currentPGGREEN/x861961+1approvedskip each CLEAN. Root STARTONLY actualARM sbox-installed-adv12 ondedicatedfrozenW; prior1513each+consent11each retained. RouteB realimage/mount/init/default/finalgates/review/merge/deploy/full5/6OPEN. '; lines[i]='|'.join(cells)
assert p.read_bytes() == before
p.write_bytes(''.join(lines).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Record actual closure blockers and qualify native SI9 route A'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),'ROOT-SI9-ADV12-D856-ARM','router-pytest','--root-control','sbox-installed-adv12','--label','ROOT-SI9-ADV12-D856-ARM'],cwd=R).returncode)
