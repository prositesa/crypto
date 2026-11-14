"""Read-only merge forecast and pre-integration claim; no source/index merge."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
N = H / 'disable-http-actual2-integration-claim-v1'
TARGET = '7b5f8f3781aef7f4093ae1fe3a604a2908e9c81c'
UPSTREAM = '52fda10bf9f501d35b5f0f4b73ccf8fd48f53662'
SOURCE7 = '666535529600c3b90718638ba22c14b59cd53d60'
SOURCE3 = '72c0db43a02c157e10201f62feb9fcc9067ad3f0'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
commands = []

def git(*args, allow_conflict=False):
    cmd = ['git', '-c', 'core.fsmonitor=false', *args]
    process = subprocess.Popen(cmd, cwd=W, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = process.communicate()
    commands.append({'command': cmd, 'pid': process.pid, 'exit': process.returncode,
                     'stdout_sha256': sha(out), 'stderr_sha256': sha(err)})
    assert process.returncode in ({0, 1} if allow_conflict else {0}), (args, err.decode('utf-8'))
    return out

def text(*args):
    return git(*args).decode('utf-8').strip()

def metadata(ref):
    result = {}
    for row in git('ls-tree', '-r', '-z', ref).split(b'\0'):
        if row:
            value, name = row.split(b'\t', 1)
            mode, kind, oid = value.decode('ascii').split()
            assert kind == 'blob'
            result[name.decode('utf-8')] = {'mode': mode, 'oid': oid}
    return result

def blob(ref, path):
    assert path != 'deploy/router/bootstrap.toml'
    return git('show', ref + ':' + path)

def functions(raw):
    result = {}
    tree = ast.parse(raw.decode('utf-8'))
    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, ast.ClassDef):
                walk(node.body, prefix + node.name + '.')
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[prefix + node.name] = node
    walk(tree.body)
    return result

def dump(node):
    return ast.dump(node, include_attributes=False)

assert not N.exists()
assert text('rev-parse', 'HEAD') == TARGET
assert text('branch', '--show-current') == 'codex/p6-portal-disable'
assert not text('status', '--porcelain=v1') and not text('diff', '--cached', '--name-only')
assert text('diff', '--name-only', SOURCE7, TARGET).splitlines() == ['docs/HANDOFF.md']
assert text('diff', '--name-only', SOURCE3, UPSTREAM).splitlines() == ['docs/HANDOFF.md']
index_path = Path(text('rev-parse', '--git-path', 'index'))
if not index_path.is_absolute():
    index_path = W / index_path
index_before = sha(index_path.read_bytes())
target_tree = text('rev-parse', TARGET + '^{tree}')
upstream_tree = text('rev-parse', UPSTREAM + '^{tree}')
base = text('merge-base', TARGET, UPSTREAM)
assert target_tree == 'a5cf306325f72fc3b6171d802dfc4ce562395762'
assert base == 'eac16910fcc11937737b91b04b05c3be77bc7161'
target_meta = metadata(TARGET)
upstream_meta = metadata(UPSTREAM)
assert len(target_meta) == 2543 and len(upstream_meta) == 2542
assert 'deploy/router/bootstrap.toml' not in target_meta and 'deploy/router/bootstrap.toml' not in upstream_meta
forecast_raw = git('merge-tree', '--write-tree', '--messages', TARGET, UPSTREAM, allow_conflict=True)
forecast_lines = forecast_raw.decode('utf-8').splitlines()
forecast_tree = forecast_lines[0]
assert len(forecast_tree) == 40
conflicts = [line.split('\t', 1)[1] for line in forecast_lines if '\t' in line]
assert conflicts == ['docs/HANDOFF.md'] * 3
forecast_meta = metadata(forecast_tree)
assert len(forecast_meta) == 2543
non_doc_delta = [p for p in text('diff', '--name-only', TARGET, forecast_tree).splitlines() if p != 'docs/HANDOFF.md']
assert non_doc_delta == ['src/trader_dash/__init__.py', 'src/trader_dash/app.py', 'tests/unit/dash/test_app.py']

cp7_path = H / 'disable-author-v1/checkpoint-003-final-source7/CHECKPOINT.json'
cp3_path = H / 'actual2-repair-author-v1/checkpoint-001-final-source3/CHECKPOINT.json'
assert sha(cp7_path.read_bytes()) == '024f5344e53fce142e7e060ec13bbc70e3077facb7ed0ed886499d199981bceb'
assert sha(cp3_path.read_bytes()) == '379a83cc7fd376bd27caa8eb7e63f0fd428edf90eb1c6a1992f302ae0aeb6917'
cp7 = json.loads(cp7_path.read_bytes())
cp3 = json.loads(cp3_path.read_bytes())
pins7 = cp7['source_pins']
pins3 = cp3['sources']
paths9 = sorted(set(pins7) | set(pins3))
assert len(paths9) == 9
before9 = {}
upstream9 = {}
prospective9 = {}
for path in paths9:
    raw = blob(TARGET, path)
    assert (W / path).read_bytes() == raw
    before9[path] = {**target_meta[path], 'sha256': sha(raw)}
    prospective9[path] = {**forecast_meta[path], 'sha256': sha(blob(forecast_tree, path))}
    upstream9[path] = ({**upstream_meta[path], 'sha256': sha(blob(UPSTREAM, path))}
                       if path in upstream_meta else {'absent': True})
assert all(before9[p]['sha256'] == pin for p, pin in pins7.items())
assert all(upstream9[p]['sha256'] == pin for p, pin in pins3.items())
assert all(prospective9[p] == before9[p] for p in pins7 if p != 'src/trader_dash/app.py')
assert prospective9['src/trader_dash/__init__.py'] == upstream9['src/trader_dash/__init__.py']
assert prospective9['tests/unit/dash/test_app.py'] == upstream9['tests/unit/dash/test_app.py']
old_app = blob(TARGET, 'src/trader_dash/app.py')
new_app = blob(forecast_tree, 'src/trader_dash/app.py')
up_app = blob(UPSTREAM, 'src/trader_dash/app.py')
old_functions, new_functions, upstream_functions = map(functions, (old_app, new_app, up_app))
assert set(new_functions) - set(old_functions) == {'_initialize_safe_response'}
assert set(old_functions) - set(new_functions) == set()
assert dump(new_functions['_initialize_safe_response']) == dump(upstream_functions['_initialize_safe_response'])
ctor_names = {'_HTTP.__init__', '_Runtime.__init__'}
for name, old_fn in old_functions.items():
    current = new_functions[name]
    if name in ctor_names:
        assert [ast.unparse(x) for x in current.body[:2]] == ['_sources()', '_initialize_safe_response()']
        assert [dump(x) for x in current.body[2:]] == [dump(x) for x in old_fn.body]
    else:
        assert dump(current) == dump(old_fn), name
old_test_app = blob(TARGET, 'tests/unit/dash/test_app.py')
new_test_app = blob(forecast_tree, 'tests/unit/dash/test_app.py')
assert new_test_app.startswith(old_test_app)

old139_path = H / 'disable-remaining139-preparation-v1/QUALIFICATION.json'
old139 = json.loads(old139_path.read_bytes())
assert old139['selection']['plain_function_selectors'] == 44
assert old139['selection']['literal_cases'] == 139
literal_proof = {}
for selector, item in old139['selected_function_proof'].items():
    path, name = selector.split('::')
    fn = functions(blob(forecast_tree, path))[name]
    assert sha(dump(fn).encode('utf-8')) == item['function_AST_sha256'], selector
    literal_proof[selector] = {'function_AST_sha256': item['function_AST_sha256'],
                               'literal_cases': item['literal_cases'], 'status': 'PROSPECTIVE_AST_ONLY_HOLD'}
assert sum(v['literal_cases'] for v in literal_proof.values()) == 139

plans_before = {}
for path, pin in old139['canonical_plan_pins_before'].items():
    assert sha((R / path).read_bytes()) == pin, path
    if not path.startswith('.cache/'):
        assert sha(blob(TARGET, path)) == sha(blob(UPSTREAM, path)) == sha(blob(forecast_tree, path)) == pin
    plans_before[path] = pin
tool_pins = old139['tool_pins_before_after']
assert all(sha((R / p).read_bytes()) == pin for p, pin in tool_pins.items())
input_proof = {}
expected_changed_inputs = {'src/trader_dash/app.py', 'tests/unit/dash/test_app.py', 'src/trader_dash/__init__.py'}
for path, pin in {**old139['source_and_fixed_dependencies_before'], **old139['package_grant_config_frozen_PG_pins'], **old139['master_dev_error_before_after']}.items():
    assert path != 'deploy/router/bootstrap.toml'
    assert sha(blob(TARGET, path)) == pin, path
    prospective = sha(blob(forecast_tree, path))
    assert prospective == pin or path in expected_changed_inputs, path
    input_proof[path] = {'before_sha256': pin, 'prospective_sha256': prospective,
                         'status': 'CHANGED_QUALIFY_AFTER_ACTUAL_MERGE' if prospective != pin else 'PIN_HELD'}

healthy_path = H / 'disable-healthy1-preparation-v1/DIAG-P6-DISABLE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json'
actual8_path = H / 'actual2-failed-new-affected8-preparation-v1/DIAG-P6-HTTP-ACTUAL2-REPAIR8-A/ROOT_ACTUAL_RESULT.json'
pg_path = H / 'actual2-current-pregate-v1/RESULT.json'
healthy = json.loads(healthy_path.read_bytes())
actual8 = json.loads(actual8_path.read_bytes())
pg = json.loads(pg_path.read_bytes())
assert sha(healthy_path.read_bytes()) == 'fae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8'
assert healthy['head'] == SOURCE7 and healthy['outcomes'] == {'passed': 1} and healthy['exit'] == 0
assert sha(actual8_path.read_bytes()) == '98819bbeefa40616d7bc4525af2097db92e812f9cdf51582db76190b21e27259'
assert actual8['head'] == SOURCE3 and actual8['outcomes'] == {'passed': 8} and actual8['exit'] == 0
assert sha(pg_path.read_bytes()) == 'e521f6d832c5200acf4f4de63324831782c3815cd801bd37de4f82a3f8169a40'
assert pg['exit'] == 0 and pg['head'] == SOURCE3

assert text('rev-parse', 'HEAD') == TARGET and not text('status', '--porcelain=v1')
assert sha(index_path.read_bytes()) == index_before
assert all(sha((W / p).read_bytes()) == v['sha256'] for p, v in before9.items())
assert all(sha((R / p).read_bytes()) == pin for p, pin in plans_before.items())
assert all(sha((R / p).read_bytes()) == pin for p, pin in tool_pins.items())

claim = {
    'format': 'p6.disable.http.actual2.integration.claim.v1',
    'utc': datetime.now(timezone.utc).isoformat(),
    'status': 'CLAIM_ONLY_BEFORE_SOURCE_MERGE_GATE_HOLD_WAIT_ROOT_POINTER_RELEASE',
    'owner': 'SBox /root/p6_safebox_failure /win-naji claimed DisableW records-only Git/index/HF; Root main coordination/release/integratedreview/gates',
    'goal': 'Ordinary no-ff dependency merge qualified HTTP195 actual2 source into existing Draft197; NOT main PR merge',
    'before': {'head': TARGET, 'tree': target_tree, 'count': 2543, 'branch': 'codex/p6-portal-disable',
               'index_sha256': index_before, 'source7_pins': pins7, 'source9_metadata_and_pins': before9},
    'upstream': {'head': UPSTREAM, 'tree': upstream_tree, 'count': 2542, 'source_head': SOURCE3,
                 'source3_pins': pins3, 'source9_metadata_and_pins': upstream9},
    'forecast': {'merge_base': base, 'tree': forecast_tree, 'only_conflict': 'docs/HANDOFF.md',
                 'nonDocdelta': non_doc_delta, 'automatic_app_merge': True,
                 'no_index_ref_worktree_source_mutation': True,
                 'prospective_source9_metadata_and_pins': prospective9},
    'provenance': {
        'source7_checkpoint': sha(cp7_path.read_bytes()), 'source7_static': cp7['static'],
        'source3_checkpoint': sha(cp3_path.read_bytes()), 'source3_static': cp3['static'],
        'HTTP_root_source_C0': 'b9c0920e57d935a2e110bd3d45a4c403e7dec1c080c8efb54659d3c2b3953e9d',
        'HTTP_current_PG_GREEN': sha(pg_path.read_bytes()),
        'HTTP_actual8_GREEN': {'path': str(actual8_path.relative_to(R)).replace('\\','/'), 'sha256': sha(actual8_path.read_bytes()), 'source_head': SOURCE3},
        'Disable_old_healthy1_GREEN': {'path': str(healthy_path.relative_to(R)).replace('\\','/'), 'sha256': sha(healthy_path.read_bytes()), 'source_head': SOURCE7},
        'old_NORMAL66': 'RED12608PASS2FAIL/CLEAN/f8c61256/eac169 remainsRED; B neverstarted; no wholeRED upgrade',
        'no_transfer': 'No source9 runtime acceptance from old healthy1 or HTTP8; future exact source/input qualification and separate gate authorization required.'},
    'preservation': {'prospective_old_app_all_functionAST_exact_except_2_ctor_prefixes': True,
                     'two_ctor_prefixes': sorted(ctor_names), 'new_helper_exact_upstream': True,
                     'old_test_app_wholebyte_prefix_exact': True,
                     'old52_business_and_disable54_source_and_oracles': 'UNCHANGED: same original read fixture/test bodies and disable/newarchitecture source files; no business/helper relaxation',
                     'old139': {'path': str(old139_path.relative_to(R)).replace('\\','/'), 'sha256': sha(old139_path.read_bytes()),
                                'old_source': SOURCE7, 'functions':44, 'literal_cases':139, 'status':'PROSPECTIVE_LITERAL_AST_DATA_ONLY_HOLD_NOT_AUTHORIZED_NOT_PASSED',
                                'excluded_old_healthy1_not_automatically_excluded_from_new_source_qualification': True}},
    'effective': 'Same e9b04/1a1fed sixplan/amendment ownership: L12/B11 Phase6 basic one-disable consumer; P9/P17 unchanged; realaccounts blocked P7P8.',
    'plan_pins_before_after': plans_before, 'tool_pins_before_after': tool_pins,
    'limits': ['No source merge yet; Root pointer+explicit release first',
               'Then ordinary --no-ff upstream dependency merge, not main/PRmerge; only HF conflict resolution preserving latest Root P6/P5 updates',
               'No manual code-conflict fix/new logic without Root; source9 union exact9 paths, no other writes/grants/semantics',
               'After actualmerge measure source9, affected static/inverses; no pytest/Docker/router/native without separate Root authorization',
               'Original source/security UID1001/1002/1003/protected endpoint/auth/current generation/sourceguards/no-retry unchanged; finite2 fixture DATA no native credit',
               'No protected bootstrap physical read/stat/hash, no credential access, no deploy/LIVE/paid/realaccount/3da change',
               'Native/default/TLS/cohort/fullphase/IR/verifiedmerge/release/deploy debts remain OPEN'],
    'next': 'Publish this pre-integration claim with own currentNow/row/Arabic, push+remote verify, send Root claim/head/forecast; HOLD source/gates until Root pointer/release.'}
N.mkdir()
(N / 'FORECAST.stdout.log').write_bytes(forecast_raw)
(N / 'PROSPECTIVE_APP.py').write_bytes(new_app)
(N / 'INPUT_QUALIFICATION.json').write_text(json.dumps(input_proof, indent=2) + '\n', encoding='utf-8')
(N / 'OLD139_LITERAL_AST_HOLD.json').write_text(json.dumps(literal_proof, indent=2) + '\n', encoding='utf-8')
(N / 'GIT_READ_COMMANDS.json').write_text(json.dumps(commands, indent=2) + '\n', encoding='utf-8')
claim_path = N / 'CLAIM.json'
claim_path.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
claim_sha = sha(claim_path.read_bytes())

hf = W / 'docs/HANDOFF.md'
before_hf = hf.read_bytes()
hf_text = before_hf.decode('utf-8')
lines = hf_text.splitlines()
nows = [s for s in lines if ' TO ROOT / DISABLE OWNERS: PORTALDISABLE7 ' in s]
rows = [s for s in lines if s.startswith('| P6 paired provider disable consumer |')]
summaries = [s for s in lines if s.startswith('- نجحت أول حالة للتعطيل مع الإيصال')]
assert len(nows) == len(rows) == len(summaries) == 1
detail = ('HTTP/disable-http-actual2-integration-claim-v1/CLAIM.json SHA' + claim_sha
          + '; BEFORE Disable7b5f8f37/Ta5cf/2543/source666+CP024f/static245/oldhealthy1fae; upstream52fda10b/source72c0/CP379a83/staticd1a/RootC0b9c/currentPG66GREENe521+actual8GREEN98819bbe. '
          'Fresh merge-tree forecast91f818e5/baseeac169 onlyHF conflict, app automatic, nonDocdelta init/app/test_app only; prospective source9 metadata/pins/source/package/tool/6plan inputs qualified. '
          'Old52 business+Disable54/old19+13 bodies/oracles held; source666 remaining44fn139literalcase data preserved PROSPECTIVE_ONLY_HOLD, no runtime scope/credit transfer. '
          'Oldhealthy1fae bound666; actual8 bound72c0 = failed2+new3+3 affectedpriorPASS; neither qualifies unmerged source9. '
          'NO SOURCE MERGE YET / no gates; Root main pointer+release first, then ordinary no-ff dependency merge into197, HF-only conflict resolution preserving current canonical P6/P5; no manual codefix/newlogic without Root. '
          'After actualmerge source9/static/inverse/input qualification; future runtime dispatch separate. '
          'OriginalNORMAL66 f8 RED12608P2F/BSTOP retained; no mainPRmerge/no newdisable semantics/otherwrites/grants/nativeUID/authflags. '
          'Protectedbootstrap physical untouched; originalsync56810LOCKHELD1 retained/no mirrorcredit. Native/default/TLS/cohort/IR/gates/verifiedmerge/release/deploy/full6 OPEN; realaccounts BLOCKEDP7P8.')
now = ('ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / DISABLE OWNERS: PORTALDISABLE7 HTTP_ACTUAL2_DEPENDENCY_CLAIM_ONLY_SOURCE_GATE_HOLD; SBox/win-naji ownDisableW claim-only Git/index/HF. ' + detail)
row = '| P6 paired provider disable consumer | Root01a1d35d-6f16 / SBox integration claim-only Git/index/HF / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | HTTP_ACTUAL2_DEPENDENCY_CLAIM_ONLY; ' + detail + ' |'
summary = ('- نجحت أول حالة للتعطيل على مصدرها السابق مع الإيصال والتنظيف؛ وحُجز الآن دمج إصلاحHTTP المؤهل في فرع١٩٧ دون بدء الدمج أو فحص جديد. '
           'توقع الدمج يقتصر على تعارض التوثيق، وتبقى الحالات١٣٩ بيانات حصر معلقة حتى تأهيل المصدر المدمج. '
           'نجاح فحصHTTP التمهيدي وحالاته الثماني لا يغيّر إخفاق الفحص الشامل السابق، والقبول الكامل٦ باقٍ.')
hf_text = hf_text.replace(nows[0], now, 1).replace(rows[0], row, 1).replace(summaries[0], summary, 1)
assert hf.read_bytes() == before_hf
hf.write_text(hf_text, encoding='utf-8', newline='\n')
(N / 'HANDOFF_CLAIM_WRITE.json').write_text(json.dumps({'claim_sha256':claim_sha, 'before_sha256':sha(before_hf), 'after_sha256':sha(hf.read_bytes()), 'source_merge_performed':False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'claim_sha256':claim_sha, 'forecast_tree':forecast_tree,
                  'before_head':TARGET,'before_tree':target_tree,'prospective_paths':paths9,
                  'source_merge_performed':False,'runtime_performed':False}, indent=2))
