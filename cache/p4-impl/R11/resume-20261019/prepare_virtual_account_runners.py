"""Finite cache-only derivation; parses/compiles helpers but never runs them."""
from pathlib import Path
import ast
import hashlib
import json

HERE = Path('.cache/p4-impl/R11/resume-20261019')
OUT = HERE / 'virtual-account-runner-preparation'
OUT.mkdir(exist_ok=False)
proposal_raw = (HERE / 'virtual-account-focused-runner-proposal.json').read_bytes()
assert hashlib.sha256(proposal_raw).hexdigest() == 'a3b99edbc01d28245ced1f86471299767e2167b4c7c81d0c6b7e353293949f69'
proposal = json.loads(proposal_raw)
selection = proposal['selection']
NEW = (
    'src/trader_domain/virtual_account.py', 'src/trader/risk/virtual_account.py',
    'src/trader/admin/ctl/virtual_account.py', 'tests/unit/risk/test_virtual_account.py',
    'tests/unit/risk/test_owned_account_source.py', 'tests/unit/ctl/test_virtual_account_wiring.py',
    'tests/unit/ctl/virtual_account_support.py',
)
SCOPE = 'Flat virtual-account genesis and finite affected siblings only; no guard, settlement, full69, ENTRY, durable recovery or fullR11 acceptance'
OLD = {'windows': 'f63a73aa6eecf9213f95e191e651bddd0fea51e96508218f0eee5b3d50405c22',
       'linux': '3c79e6239909eced0dd80a92ad2341f77741476aa20b488239398120f2d1f3b7'}

CHILD = '''import hashlib, importlib, json, os, platform, sys
from pathlib import Path
folder = Path(sys.argv[1])
inputs = json.loads((folder / 'inputs.json').read_bytes())
expected, production, auxiliary = inputs['expected'], inputs['production'], inputs['auxiliary']
tests, test_modules = inputs['tests'], set(inputs['test_modules'])
expected_deselection = inputs['expected_deselection']
assert test_modules == {node.split('::')[0] for node in tests}
is_linux = sys.platform == 'linux'
root = Path('/repo') if is_linux else Path.cwd()
assert platform.python_version() == ('3.14.8' if is_linux else '3.14.6')
assert sys.platform == ('linux' if is_linux else 'win32')
assert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()
assert sys.pycache_prefix == ('/tmp/virtual-account-pycache' if is_linux else str(folder / 'fresh-cache'))
if is_linux:
    assert (os.getuid(), os.getgid()) == (1000, 1000)
    assert Path(sys.executable).resolve() == Path('/opt/venv/bin/python').resolve()
    assert Path('/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth').read_bytes() == b'/repo/src\\n'
sys.path[:0] = [str(root / 'src'), str(root)]
proof = {'python':sys.version,'platform':sys.platform,'executable':sys.executable,
         'pycache_prefix':sys.pycache_prefix,'production':{},'auxiliary':{},
         'collected':[],'deselected':[],'test_modules':{}}
if is_linux:
    proof.update(uid=os.getuid(),gid=os.getgid())
for name, relative in production.items():
    module = importlib.import_module(name)
    origin = Path(module.__file__).resolve()
    assert origin == root / relative
    digest = hashlib.sha256(origin.read_bytes()).hexdigest()
    assert digest == expected[relative]
    proof['production'][name] = {'path':str(origin),'sha256':digest}
def write_new(name, value):
    with (folder / name).open('x',encoding='utf-8',newline='\\n') as stream:
        json.dump(value,stream,indent=2)
        stream.write('\\n')
import pytest
class Proof:
    def pytest_deselected(self, items):
        proof['deselected'].extend(item.nodeid for item in items)
    def pytest_collection_finish(self, session):
        from hypothesis import settings
        active = settings()
        assert active.max_examples == 500 and active.derandomize and active.database is None and active.deadline is None
        proof['hypothesis'] = {'max_examples':active.max_examples,'derandomize':active.derandomize,'database_none':active.database is None,'deadline_none':active.deadline is None}
        for item in session.items:
            origin = Path(item.module.__file__).resolve()
            relative = origin.relative_to(root).as_posix()
            assert relative in test_modules
            digest = hashlib.sha256(origin.read_bytes()).hexdigest()
            assert digest == expected[relative]
            proof['test_modules'][relative] = {'path':str(origin),'sha256':digest}
            proof['collected'].append(item.nodeid)
        for name, relative in auxiliary.items():
            module = sys.modules.get(name)
            assert module is not None, name
            origin = Path(module.__file__).resolve()
            assert origin == root / relative
            digest = hashlib.sha256(origin.read_bytes()).hexdigest()
            assert digest == expected[relative]
            proof['auxiliary'][name] = {'path':str(origin),'sha256':digest}
        assert set(proof['test_modules']) == test_modules and proof['collected']
        assert proof['deselected'] == expected_deselection
        write_new('collection.json', proof)
code = None
try:
    code = pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),
                       '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',
                       *('--deselect='+node for node in expected_deselection),*tests],plugins=[Proof()])
finally:
    proof['pytest_exit'] = None if code is None else int(code)
    proof['source_hashes_after'] = {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in expected}
    write_new('imports.json' if is_linux else 'identity.json', proof)
assert proof['source_hashes_after'] == expected
raise SystemExit(code)
'''
compile(CHILD, '<virtual-account-child>', 'exec')

INVENTORY = '''def inventory() -> dict[str, str]:
    raw = subprocess.check_output(['git','-c','core.fsmonitor=false','ls-files','-z'],cwd=ROOT)
    tracked = {name for name in raw.decode('utf-8').split('\\0') if name}
    if len(tracked - NEW_FILES) != 933:
        raise RuntimeError('expected933 canonical base paths; no partial inventory')
    result = {}
    for name in sorted(tracked | NEW_FILES):
        path = ROOT / name
        if path.is_symlink() or path.is_junction() or not path.is_file():
            raise RuntimeError('missing or nonregular canonical input: '+name)
        result[name] = sha(path.read_bytes())
    if len(result) != 940:
        raise RuntimeError('expected940 canonical inputs')
    return result
'''
CANONICAL = '''canonical_path = Path(args.canonical_freeze).resolve(strict=True)
if not canonical_path.is_relative_to(ROOT) or canonical_path.is_symlink() or canonical_path.is_junction() or not canonical_path.is_file():
    raise RuntimeError('explicit regular project canonical freeze required')
canonical_bytes = canonical_path.read_bytes()
canonical = json.loads(canonical_bytes)
if type(canonical) is not dict or len(canonical) != 940 or not all(type(v) is str and re.fullmatch('[0-9a-f]{64}',v) for v in canonical.values()):
    raise RuntimeError('exact940 external canonical hashes required')
canonical_before = inventory()
if canonical_before != canonical:
    raise RuntimeError('canonical940 differs from reviewed freeze; nothing run')
'''
INPUT_WRITE = '''write_new(folder / 'inputs.json', {'expected':expected,'production':PRODUCTION,'auxiliary':AUXILIARY,'tests':TESTS,'test_modules':TEST_MODULES,'expected_deselection':EXPECTED_DESELECTION})
inputs_bytes = (folder / 'inputs.json').read_bytes()
'''
report = {'status':'CACHE_ONLY_SYNTAX_PREPARED_NOT_EXECUTED','proposal_sha256':hashlib.sha256(proposal_raw).hexdigest(),'helpers':{}}

def literal(tree, name):
    node = next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets))
    return ast.literal_eval(node.value)

for leg, oldsha in OLD.items():
    original = HERE / f'check_market_source_repair_{leg}.py'
    raw = original.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == oldsha
    (OUT / original.name).write_bytes(raw)
    tree = ast.parse(raw)
    production = proposal['proposed_origin_maps'][leg]
    auxiliary = literal(tree, 'AUXILIARY') | {
        'tests.unit.ctl.virtual_account_support':'tests/unit/ctl/virtual_account_support.py',
        'tests.unit.risk.test_reservation_factory':'tests/unit/risk/test_reservation_factory.py',
    }
    tests = tuple(selection['new_'+leg+'_modules'] + selection['whole_affected_old_modules'] + selection['old_market_exact_sibling_nodes'] + (selection['linux_architecture_exact_nodes'] if leg=='linux' else []))
    modules = tuple(dict.fromkeys(node.split('::')[0] for node in tests))
    deselected = tuple(selection['windows_exact_deselected_nodes'] if leg=='windows' else [])
    files = tuple(dict.fromkeys([*production.values(),*auxiliary.values(),*modules]))
    for name in modules:
        t = ast.parse(Path(name).read_bytes())
        assert not any(isinstance(n,ast.ClassDef) and any(isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and f.name.startswith('test') for f in n.body) for n in ast.walk(t)), name
    values = {'PRODUCTION':production,'AUXILIARY':auxiliary,'TESTS':tests,'TEST_MODULES':modules,
              'FILES':files,'PINNED_FILES':files,'EXPECTED_DESELECTION':deselected}
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in values:
            node.value = ast.parse(repr(values[node.targets[0].id]),mode='eval').body
    tree.body = [n for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name=='inventory')]
    tree.body[15:15] = [ast.parse('NEW_FILES = frozenset('+repr(NEW)+')').body[0]] if leg=='windows' else []
    if leg=='linux':
        for n in tree.body:
            if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='NEW_FILES':n.value=ast.parse('frozenset('+repr(NEW)+')',mode='eval').body
    for name in ['TEST_MODULES','EXPECTED_DESELECTION']:
        if not any(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets) for n in tree.body):
            tree.body.append(ast.parse(name+' = '+repr(values[name])).body[0])
    tree.body.insert(16,ast.parse(INVENTORY).body[0])
    text = ast.unparse(ast.fix_missing_locations(tree))+'\n'
    text = text.replace('market-source-repair','virtual-account').replace('market-source-pytest','virtual-account-pytest')
    text = text.replace("parser.add_argument('--pins',", "parser.add_argument('--canonical-freeze', required=True)\n    parser.add_argument('--pins',")
    text = text.replace('args = parser.parse_args()', 'args = parser.parse_args()\n'+''.join('    '+line+'\n' for line in CANONICAL.splitlines()).rstrip())
    start = text.index('    child = ')
    end = text.index('\n',start)
    text = text[:start]+'    child = '+repr(CHILD)+text[end:]
    if leg=='windows':
        oldcommand=next(line for line in text.splitlines() if line.startswith('    command = '))
        newcommand="    command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'pycache_prefix=' + str(folder / 'fresh-cache'), str(folder / 'child.py'), str(folder)]"
        text=text.replace(oldcommand, ''.join('    '+line+'\n' for line in INPUT_WRITE.splitlines())+newcommand+"\n    command_units = len(subprocess.list2cmdline(command).encode('utf-16-le')) // 2 + 1\n    if command_units > 32767:\n        raise RuntimeError('Windows command exceeds CreateProcess limit; nothing run')")
        text=text.replace("receipt['expected_deselection'] = []", "receipt['expected_deselection'] = list(EXPECTED_DESELECTION)")
        text=text.replace("identity['deselected'] == collection['deselected'] == []", "identity['deselected'] == collection['deselected'] == list(EXPECTED_DESELECTION)")
        where="    receipt['after'] = pins()"
        extra="""    canonical_after = inventory()
    receipt['canonical_hashes_before'] = canonical_before
    receipt['canonical_hashes_after'] = canonical_after
    receipt['watched_count'] = len(canonical_before)
    receipt['canonical_freeze_sha256'] = sha(canonical_bytes)
    receipt['canonical_unchanged'] = canonical_after == canonical_before == canonical and canonical_path.read_bytes() == canonical_bytes
    receipt['inputs_unchanged'] = (folder / 'inputs.json').read_bytes() == inputs_bytes
    receipt['command_utf16_units'] = command_units
"""
        text=text.replace(where,extra+where)
        text=text.replace("done.returncode == 0 and receipt['unchanged']", "done.returncode == 0 and receipt['canonical_unchanged'] and receipt['inputs_unchanged'] and receipt['unchanged']")
    else:
        marker="    name = 'crypto-p4-virtual-account-' + owner_run_id"
        extra="    with (folder / 'child.py').open('x',encoding='utf-8',newline='\\n') as stream:\n        stream.write(child)\n"+''.join('    '+line+'\n' for line in INPUT_WRITE.splitlines())
        text=text.replace(marker,extra+marker)
        text=text.replace("'-c', child, json.dumps(expected), json.dumps(TESTS), json.dumps(AUXILIARY)","'/evidence/child.py', '/evidence'")
        text=text.replace("'expected_deselection': []", "'expected_deselection': list(EXPECTED_DESELECTION)")
        text=text.replace("complete = bool(result.get('complete'))", "complete = canonical_path.read_bytes() == canonical_bytes and before == canonical and bool(result.get('complete'))")
        text=text.replace("'hashes_before': before", "'canonical_freeze_sha256': sha(canonical_bytes), 'canonical_freeze_unchanged': canonical_path.read_bytes() == canonical_bytes, 'hashes_before': before")
    text=text.replace('Three complete repaired modules and their genuine sibling controls; unchanged15source; no fullR11 or ENTRY acceptance',SCOPE)
    # Preserve terminal identity proof even on semantic RED; no exit0 in id mapping.
    if leg=='linux':
        text=text.replace("result['identities_complete'] = exact_cases", "result['identities_complete'] = exact_cases\n    result['inputs_unchanged'] = (folder / 'inputs.json').read_bytes() == inputs_bytes")
        text=text.replace("proof['pytest_exit'] == 0 and exact_cases", "proof['pytest_exit'] == 0 and result['inputs_unchanged'] and exact_cases")
    parsed=ast.parse(text)
    # Constants appended above must execute before the __main__ entry point.
    constants=[n for n in parsed.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {'TEST_MODULES','EXPECTED_DESELECTION'} for t in n.targets)]
    parsed.body=[n for n in parsed.body if n not in constants]
    parsed.body[16:16]=constants
    text=ast.unparse(ast.fix_missing_locations(parsed))+'\n'
    compile(text,'<virtual-account-'+leg+'>','exec')
    target=HERE/f'check_virtual_account_{leg}.py'
    with target.open('x',encoding='utf-8',newline='\n') as stream:stream.write(text)
    (OUT/f'{leg}-child.py').write_text(CHILD,encoding='utf-8')
    report['helpers'][leg]={'path':str(target),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'original_sha256':oldsha,'production':production,'auxiliary':auxiliary,'tests':tests,'test_modules':modules,'files':files,'expected_deselection':deselected,'module_functions_only_verified':True}
with (OUT/'receipt.json').open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2);stream.write('\n')
print(json.dumps({leg:{'sha256':d['sha256'],'external_count':len(d['files']),'modules':len(d['test_modules'])} for leg,d in report['helpers'].items()}))
