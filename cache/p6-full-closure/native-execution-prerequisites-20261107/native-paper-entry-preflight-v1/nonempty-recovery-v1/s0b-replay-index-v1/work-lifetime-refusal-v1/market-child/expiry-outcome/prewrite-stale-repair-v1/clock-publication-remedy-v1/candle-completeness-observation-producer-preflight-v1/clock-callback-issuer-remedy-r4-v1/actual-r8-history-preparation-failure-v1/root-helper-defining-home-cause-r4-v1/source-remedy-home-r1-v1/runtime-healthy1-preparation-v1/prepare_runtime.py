from pathlib import Path
import ast
import difflib
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
B = C / 'candle-completeness-observation-producer-preflight-v1/clock-callback-issuer-remedy-r4-v1/actual-r8-history-preparation-failure-v1'
P = B / 'original-raise-observer-test1-v1/branch-observer-r2-v1/event-constants-r3-v1/setup-before-tool-final-v1/bounded-output-r4-v1/runtime-one-preparation-v1'
E = B / 'root-helper-defining-home-cause-r4-v1/source-remedy-home-r1-v1/runtime-healthy1-preparation-v1'
I = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/source-imported-helper-home1-integration-20261117-v1'

def xp(path):
    text = str(path)
    return path if text.startswith('\\\\?\\') else Path('\\\\?\\'+text.replace('/', '\\'))

def read(path):
    return xp(path).read_bytes()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def write(path, raw):
    path = xp(path)
    assert not path.exists(), str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)

def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode('utf-8')

integration_raw = read(I/'SOURCE_INTEGRATION.json')
assert sha(integration_raw) == '7f451e69231e573fbb2f6b81bbc97fd5c62b7ecce5b717227dcfcf2076dd2405'
integration = json.loads(integration_raw)
assert integration['source_head'] == '534be19bf5afc230cce3a7fd542447867efa020f'
assert integration['source_tree'] == 'ed449c2b341b31f727bf4b7432680fbd3dd2f6c6'
base_raw = read(I/'STATIC_PHYSICAL2112_AFTER.json')
assert sha(base_raw) == integration['static2112_map_sha256'] == '006c76dc5b5f21208b2a64667890f4e056d5603406a19893aa65b322544f45c7'
base = json.loads(base_raw)
assert len(base['physical2112']) == 2112
runner_raw = read(P/'run_candle_observer_r4_healthy1.py')
archive_raw = read(P/'archive_candle_observer_r4_healthy1.py')
assert sha(runner_raw) == '71ff01a272e24304a4d9aeee2e5d2f7f6114982900e6df12aff4bbc3614a2c74'
assert sha(archive_raw) == 'b3f6ca205da652b55b654323487384ffccb1b0d2467787e2670b95ccf1f975b5'
shared = [
 ('p5-candle-observer-r4-healthy1-a', 'p5-source-home-fix-healthy1-a'),
 ('p5-candle-observer-r4-healthy1/', 'p5-source-home-fix-healthy1/'),
 ('DIAG-P5-CANDLE-OBSERVER-R4-HEALTHY1-A', 'DIAG-P5-SOURCE-HOME-FIX-HEALTHY1-A'),
]
runner_changes = [
 ("assert INTEGRATION['path']=='tests/unit/ctl/test_stage_a_wiring.py'", "assert INTEGRATION['path']=='src/trader/admin/ctl/market_source.py'"),
 ("assert INTEGRATION['before_sha256']=='24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d'", "assert INTEGRATION['before_sha256']=='f2ff92b46ea4c376096ca627e5ffe9b31a38ee47528a483030e850585d5d75da'"),
 ("assert INTEGRATION['after_sha256']=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'", "assert INTEGRATION['after_sha256']=='a07cf40e0deb6d82af7a1d2aee6c8d1b6a233a3796169796e8329e9d49ba026b'"),
 ('5520dd9f2971c801fe2fa5a863a59ea91e3699b6701915bb879a3a092bcd10e9', '38502f0d4a88eb59fdaf32480eb59548358b763a30845ac54e29a18849d9896c'),
 ('e6607c25759e36c5898c03fd61bd642f01fae01a3971b2bc4012152df035489e', '8681ba138c5e84112270bd9c8a00faf079ae9c1adea45c2702c91b1bc890e431'),
 ('a6504899f41e141197b90b086154e73751a941205bab4e74bdc8b1185e4f622a', '4b93fe0373b290b9445bd860d9f05aedc0a86a405a4fc710222a623db36f34e1'),
 ("assert before['files']['src/trader/admin/ctl/market_source.py']['sha256']=='f2ff92b46ea4c376096ca627e5ffe9b31a38ee47528a483030e850585d5d75da'", "assert before['files']['src/trader/admin/ctl/market_source.py']['sha256']=='a07cf40e0deb6d82af7a1d2aee6c8d1b6a233a3796169796e8329e9d49ba026b'\nassert before['files']['tests/unit/ctl/test_stage_a_wiring.py']['sha256']=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'"),
]

def derive(raw, changes):
    text = raw.decode('utf-8')
    for old, new in changes:
        assert old in text, old
        text = text.replace(old, new)
    result = text.encode('utf-8')
    restored = text
    for old, new in reversed(changes):
        assert new in restored, new
        restored = restored.replace(new, old)
    assert restored.encode('utf-8') == raw
    return result

new_runner = derive(runner_raw, [*shared, *runner_changes])
new_archive = derive(archive_raw, shared)
runner_path = E/'run_source_home_fix_healthy1.py'
archive_path = E/'archive_source_home_fix_healthy1.py'
write(runner_path, new_runner)
write(archive_path, new_archive)
for path, raw, old in [(runner_path,new_runner,runner_raw),(archive_path,new_archive,archive_raw)]:
    compile(raw,str(path),'exec')
    old_defs = {node.name:ast.dump(node,include_attributes=False) for node in ast.parse(old).body if isinstance(node,ast.FunctionDef)}
    new_defs = {node.name:ast.dump(node,include_attributes=False) for node in ast.parse(raw).body if isinstance(node,ast.FunctionDef)}
    assert old_defs == new_defs
    write(E/(path.stem+'.patch'), ''.join(difflib.unified_diff(old.decode('utf-8').splitlines(True),raw.decode('utf-8').splitlines(True),fromfile='original/'+path.name,tofile='prepared/'+path.name)).encode('utf-8'))
# Execute only the two original pure parser functions on synthetic primitive DATA.
archive_ast = ast.parse(new_archive)
parser_nodes = [node for node in archive_ast.body if isinstance(node,ast.FunctionDef) and node.name in {'valid','parse_rows'}]
parser_namespace = {'ast':ast}
exec(compile(ast.Module(body=parser_nodes,type_ignores=[]),'pure-parser-model','exec'),parser_namespace)
parse = parser_namespace['parse_rows']
assert parse('CANDLE_HISTORY_RAISE_ROWS []') == []
assert len(parse('CANDLE_HISTORY_RAISE_ROWS '+repr([('q',1,('e',),None)]*32))) == 32
for malformed in ['CANDLE_HISTORY_RAISE_ROWS '+repr([('q',1,('e',),None)]*33), 'CANDLE_HISTORY_RAISE_ROWS __import__("os")', 'CANDLE_HISTORY_RAISE_ROWS [...]']:
    try:
        parse(malformed)
    except (AssertionError,ValueError,SyntaxError):
        pass
    else:
        raise AssertionError('malformed primitive parser input accepted')
assert not any(isinstance(node,ast.Assert) and ({name.id for name in ast.walk(node.test) if isinstance(name,ast.Name)} & {'markers','rows','report'}) for node in archive_ast.body)
proof = {
 'original_runner_sha256':sha(runner_raw),'original_archive_sha256':sha(archive_raw),
 'runner_sha256':sha(new_runner),'archive_sha256':sha(new_archive),
 'runner_whole_raw_inverse':True,'archive_whole_raw_inverse':True,
 'all_runner_and_archive_function_AST_unchanged':True,
 'runtime_changes':[*shared,*runner_changes],
 'archive_changes':shared,
 'only_new_schema_guard':'StageA97493 remains exact although integration now targets Source',
 'successful_pytest_zero_markers_supported':True,
 'failure_trace_only_when_explicit_marker_present':True,
 'pure_parser_0_and_32_valid_33_expression_ellipsis_refused':True,
 'no_actual_runner_or_archiver_executed_in_preparation':True,
 'no_product_imports':True,
}
write(E/'RUNTIME_DERIVATION_PROOF.json',encode(proof))
prep = {
 'runner':{'path':str(runner_path),'sha256':sha(new_runner)},
 'archive':{'path':str(archive_path),'sha256':sha(new_archive)},
 'integration':{'path':str(I/'SOURCE_INTEGRATION.json'),'sha256':sha(integration_raw)},
 'static2112_map_sha256':sha(base_raw),
 'source_head':integration['source_head'],'source_tree':integration['source_tree'],
 'source_freeze':integration['source_freeze'],'actual_type1':integration['actual_type1'],'independent_review':integration['independent_review'],
 'label':'DIAG-P5-SOURCE-HOME-FIX-HEALTHY1-A',
 'worktree':str(R/'.claude/worktrees/p5-source-home-fix-healthy1-a'),
 'output':str(R/'.cache/p5-source-home-fix-healthy1/DIAG-P5-SOURCE-HOME-FIX-HEALTHY1-A'),
 'selectors':['tests/unit/ctl/test_stage_a_wiring.py::test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication'],
 'expected_cases':1,'request_parameters':0,
 'execute_argv':['C:/Python314/python.exe','-I',str(runner_path),'--root-execute-integrated',str(I/'SOURCE_INTEGRATION.json'),sha(integration_raw)],
 'archive_argv':['C:/Python314/python.exe','-I',str(archive_path),'--root-archive-terminal'],
 'proof_sha256':sha(read(E/'RUNTIME_DERIVATION_PROOF.json')),
 'status':'PREPARED_NOT_YET_EXECUTED',
}
write(E/'PREPARATION.json',encode(prep))
print(json.dumps({'runner':sha(new_runner),'archive':sha(new_archive),'proof':prep['proof_sha256'],'preparation':sha(read(E/'PREPARATION.json')),'E':str(E)},indent=2))
