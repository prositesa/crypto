"""Freeze bounded proposals and mechanical delta proof, without product execution."""
from pathlib import Path
import ast
import datetime
import difflib
import hashlib
import json
import shutil
import subprocess
import zipfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
authoring = json.loads((OUT / 'AUTHORING.json').read_text(encoding='utf-8'))
BASE = authoring['base']
PACKET = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/B55-current-repairs-20261125/static.json')
packet = json.loads(PACKET.read_text(encoding='utf-8'))
static = json.loads((OUT / 'static-01/results.json').read_text(encoding='utf-8'))
assert static['mypy'] == 0 and static['owned_fresh_cache_removed']
paths = authoring['paths']

def digest(data):
    return hashlib.sha256(data).hexdigest()

def write_json(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')

def functions(text):
    return {n.name: n for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

def segment(text, node):
    lines = text.splitlines(keepends=True)
    start = min([node.lineno] + [n.lineno for n in getattr(node, 'decorator_list', [])]) - 1
    return ''.join(lines[start:node.end_lineno])

proofs = {}
forward = []
inverse = []
for relative in paths:
    before = (OUT / 'before' / relative).read_bytes()
    after = (OUT / 'candidate' / relative).read_bytes()
    assert digest(before) == packet['before_sha256'][relative]
    checks = static['files'][relative]
    assert checks == {'sha256': digest(after), 'ast': 0, 'ruff': 0, 'format': 0}
    assert (ROOT / relative).read_bytes() == before, 'active test drift: ' + relative
    old, new = before.decode('utf-8'), after.decode('utf-8')
    old_nodes, new_nodes = functions(old), functions(new)
    scopes = set(authoring['changes'][relative]['changed_scopes'])
    removed = [x['name'] for x in authoring['changes'][relative]['removed_functions']]
    renamed = authoring['changes'][relative].get('renamed_tests', {})
    held = []
    for name, node in old_nodes.items():
        if name in scopes or name in renamed:
            continue
        assert name in new_nodes, name
        assert segment(old, node) == segment(new, new_nodes[name]), name
        held.append(name)
    assert set(new_nodes) - set(old_nodes) == set(renamed.values())
    assert set(old_nodes) - set(new_nodes) == set(removed) | set(renamed)
    old_tree, new_tree = ast.parse(old), ast.parse(new)
    def other_nodes(text, tree):
        return [segment(text, n) for n in tree.body if not isinstance(n,
            (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom))]
    assert other_nodes(old, old_tree) == other_nodes(new, new_tree)
    expected_imports = [n for n in old_tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    if relative.endswith('test_native_risk_config_source.py'):
        for node in expected_imports:
            if isinstance(node, ast.ImportFrom) and node.module == 'trader_domain.risk_limits':
                node.names = [item for item in node.names if item.name not in ('RiskLimitSet', 'RiskMethod')]
    if relative.endswith('test_stage_a_wiring.py'):
        expected_imports = [n for n in expected_imports if not (isinstance(n, ast.ImportFrom)
            and n.module == 'types' and [item.name for item in n.names] == ['FunctionType'])]
    actual_imports = [n for n in new_tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert [ast.dump(n, include_attributes=False) for n in expected_imports] == [ast.dump(n, include_attributes=False) for n in actual_imports]
    if renamed:
        previous, current = next(iter(renamed.items()))
        normalized = segment(new, new_nodes[current]).replace(current, previous).replace(
            '_on_return(PaperConfigurationOwner.risk_selection, capture)',
            '_on_return(_original_configured_risk_read_body(), capture)')
        assert ast.dump(ast.parse(normalized), include_attributes=False) == ast.dump(ast.parse(segment(old, old_nodes[previous])), include_attributes=False)
    proof = {'before_sha256': digest(before), 'candidate_sha256': digest(after),
        'unchanged_functions_byte_exact': held, 'held_function_count': len(held),
        'removed': removed, 'renamed': renamed,
        'all_other_top_level_nodes_byte_exact': True, 'imports_exact_authorized_removals_only': True,
        'before_assertions': sum(isinstance(n, ast.Assert) for n in ast.walk(ast.parse(old))),
        'candidate_assertions': sum(isinstance(n, ast.Assert) for n in ast.walk(ast.parse(new))),
        'active_tests_equal_before_at_freeze': True}
    if relative.endswith('test_native_risk_config_source.py'):
        node = new_nodes['_no_new_source_calls']
        called = segment(new, node)
        for expected in ('_NativePaperConfiguration.validate.__code__', '_NativePaperConfiguration.validate_guard.__code__', '_NativePaperConfiguration.finish.__code__', 'prior._no_new_loader_or_clock_reads()', 'assert observed == []'):
            assert expected in called
        proof['genuine_source_spy_all_native_loader_time_assertions_retained'] = True
        proof['all_economics_history_copy_isolation_and_real_race_functions_byte_exact'] = True
    if relative.endswith('test_stage_a_wiring.py'):
        proof['positive_body_ast_exact_except_name_and_actual_public_reader_observer'] = True
    proofs[relative] = proof
    forward.extend(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile='a/' + relative, tofile='b/' + relative))
    inverse.extend(difflib.unified_diff(new.splitlines(keepends=True), old.splitlines(keepends=True), fromfile='a/' + relative, tofile='b/' + relative))

(OUT / 'B55_STATIC_TESTS.patch').write_text(''.join(forward), encoding='utf-8', newline='')
(OUT / 'B55_STATIC_TESTS.inverse.patch').write_text(''.join(inverse), encoding='utf-8', newline='')
replay = OUT / 'inverse-proof'
replay.mkdir(exist_ok=False)
for relative in paths:
    target = replay / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((OUT / 'before' / relative).read_bytes())
replay_relative = replay.relative_to(ROOT).as_posix()
for patch_name in ('B55_STATIC_TESTS.patch', 'B55_STATIC_TESTS.inverse.patch'):
    patch = OUT / patch_name
    checked = subprocess.run(['git', 'apply', '--check', '--directory=' + replay_relative, str(patch)], cwd=ROOT, capture_output=True)
    assert checked.returncode == 0, checked.stderr.decode('utf-8', errors='replace')
    applied = subprocess.run(['git', 'apply', '--directory=' + replay_relative, str(patch)], cwd=ROOT, capture_output=True)
    assert applied.returncode == 0, applied.stderr.decode('utf-8', errors='replace')
    expected = 'candidate' if patch_name == 'B55_STATIC_TESTS.patch' else 'before'
    for relative in paths:
        assert (replay / relative).read_bytes() == (OUT / expected / relative).read_bytes()
write_json('DELTA-PROOF.json', {'scope':'mechanical source/byte proof only, not a test gate', 'files':proofs, 'forward_and_inverse_applied_in_owned_cache_only':True, 'all_original_bytes_restored':True})

contract_paths = {
    'src/trader/risk/paper_config.py': ('_read_risk_selection', '_fee_current', 'risk_selection', 'close'),
    'src/trader_domain/paper_config.py': ('_make_retained_paper_risk_copier', 'copy_paper_risk_selection', 'same_paper_risk_selection'),
    'src/trader/store/repos/paper_risk.py': ('to_bytes', 'from_bytes', '_paper_risk_event_from_bytes_full', 'closed_bindings'),
    'src/trader/admin/ctl/market_source.py': ('_legacy_configuration', '_configuration'),
}
contracts = {}
for relative, names in contract_paths.items():
    raw = subprocess.check_output(['git', 'show', f'{BASE}:{relative}'], cwd=ROOT)
    text = raw.decode('utf-8')
    tree = ast.parse(text)
    selected = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            selected.append({'name':node.name, 'line':node.lineno, 'end_line':node.end_lineno,
                'sha256':digest(segment(text,node).encode()), 'source':segment(text,node)})
    assert selected
    contracts[relative] = {'file_sha256':digest(raw), 'git_blob':subprocess.check_output(['git','rev-parse',f'{BASE}:{relative}'],cwd=ROOT,text=True).strip(), 'functions':selected}
write_json('READ-CONTRACTS.json', contracts)

gap_id = 'tests/unit/ctl/test_native_risk_config_source.py::test_actual_root_winner_during_original_copy_is_retained_without_read_publication[sticky-close]'
write_json('SOURCE-GAP.json', {
    'case':gap_id, 'baseline':BASE, 'original_result':'RED in actual full B, unchanged by test proposal',
    'source_path':'src/trader/risk/paper_config.py', 'source_function':'PaperConfigurationOwner._read_risk_selection',
    'measured_report':'actual full B reports selected PaperRiskSelection where the sticky-close branch requires None',
    'cause':'root is captured once at line1000; after copy-return observer performs actual owner.close(RETIRED), final line1016 _fee_current(root, active, ()) checks captured pre-close root. _fee_current reads no fresh repository root.',
    'smallest_root_owned_proposal':{'old':'if not self._fee_current(root, active, ()):\n            raise PaperConfigurationUnavailable("owned risk source closed during read")',
        'new':'if not self._fee_current(self._repository._capture_root(), active, ()):\n            raise PaperConfigurationUnavailable("owned risk source closed during read")'},
    'required_behavior':'actual sticky closure refuses the read; unrelated clock/financial Root movement preserves selected configured values and winning Root; no whole-Root identity condition',
    'test_refusal_assertion_byte_exact':True, 'source_changes_by_child':False, 'authority':'Root source owner decides and integrates; CACHE test proposal does not close this case'})

cases_key = next(key for key in ('cases', 'failures') if key in packet)
classification = []
for case in packet[cases_key]:
    name = case['id']
    if name == gap_id:
        disposition = 'REAL_PRODUCT_GAP_HELD_ASSERTION_UNCHANGED'
        detail = 'Root source freshness read required; no failure removed or expectation loosened'
    elif 'private_scalar_or_model_storage_change' in name or 'rejects_foreign_genuine_configuration_owner' in name:
        disposition = 'RETIRED_CANCELLED_PRIVATE_SELF_SUBSTITUTION'
        detail = 'explicit user decision SIMPLIFY-SELF-TAMPER-FENCES-20261119 and shared baseline §Remove'
    elif 'test_combined_event_' in name:
        disposition = 'PRESERVED_REAL_EXTERNAL_BYTES_VALIDATION'
        detail = 'strict from_bytes independently refuses changed risk payload hash and nonempty effects; valid event untouched'
    elif 'test_native_stage_a_consumes_' in name:
        disposition = 'REPAIRED_OBSERVER_OF_CURRENT_PUBLIC_METHOD'
        detail = 'two genuine calls and every economics/no-external-read/no-publication assertion held; no obsolete closure census'
    else:
        disposition = 'REPAIRED_SOURCE_SPY_CONTRACT'
        detail = 'pure reconstruct/validator calls allowed; source loader/native producer/time reads still forbidden; all test bodies held'
    classification.append({'id':name, 'original_fingerprint':case['fingerprint'], 'disposition':disposition, 'reason':detail})
assert len(classification) == 18
write_json('ASSERTION-CLASSIFICATION.json', {
    'reported_cases':classification,
    'additional_cancelled_previously_nonfailed_cases':[{'function':'test_native_stage_a_rechecks_private_configured_source_after_heavy_work','cases':4,'reason':'two sources ×two hook timings directly change own retained RiskMethod.__dict__; only cancelled subject, no genuine source publication or external malformed data'}],
    'retained_real_controls':'all other functions byte-exact; exact money/risk values, limits, units, selected history, caller copy isolation, true source close, harmless financial/clock successors, currentness commit, malformed external bytes and remaining StageA OS/market/clock/source tests remain',
    'no_new_guard_registry_provenance_or_donor_fence':True,
    'note':'outward detached selection copy mutation is retained as the public copy-isolation contract; no owner source record is forged in that test'})
shutil.copyfile(PACKET, OUT / 'ORIGINAL-FAILURES.json')
(OUT / 'LESSON.txt').write_text('Observe source acquisition separately from pure constructors/validation. Current readers may reconstruct retained values without reloading or refreshing a source. Observe the actual callable, not a removed wrapper closure. Retire direct private self-substitution tests under the user decision, while preserving real operation races and strict external-byte invalidity oracles. A final currentness check must read actual current state rather than its old captured root. Windows static preparation grants no runtime or phase acceptance.\n', encoding='utf-8')
write_json('SYNC-STATUS.json', {'start':{'command':['C:/Python314/python.exe','-I','scripts/sync_state.py','sync'],'tool_session':53040,'terminal_exit':1,'result':'LOCK_HELD','retry_or_override':False},'end':'pending ordinary single invocation after freeze'})

members = []
for prefix in ('before','candidate','static-01'):
    members.extend(path for path in (OUT / prefix).rglob('*') if path.is_file())
members.extend(OUT / name for name in ('AUTHORING.json','DELTA-PROOF.json','READ-CONTRACTS.json','SOURCE-GAP.json','ASSERTION-CLASSIFICATION.json','ORIGINAL-FAILURES.json','LESSON.txt','SYNC-STATUS.json','B55_STATIC_TESTS.patch','B55_STATIC_TESTS.inverse.patch','build.py','prepare.py','freeze.py'))
inventory = {p.relative_to(OUT).as_posix(): {'size':p.stat().st_size, 'sha256':digest(p.read_bytes())} for p in sorted(members)}
write_json('MANIFEST.json', {'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(), 'base':BASE,'root_docs_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(), 'scope':'CACHE_PROPOSAL_ONLY_NO_SOURCE_ADOPTION_OR_RUNTIME_CREDIT', 'path_count':len(paths),'paths':paths,'preparation':{'AST':4,'Ruff':4,'format':4,'strict_Mypy':4,'all_exit_zero':True}, 'real_product_gap':'SOURCE-GAP.json', 'members':inventory})
members.append(OUT / 'MANIFEST.json')
archive = OUT / 'B55-STATIC-TESTS.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members:
        z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == len(set(z.namelist())) == len(members)
    for path in members:
        assert z.read(path.relative_to(OUT).as_posix()) == path.read_bytes()
write_json('DELIVERY.json', {'manifest_sha256':digest((OUT / 'MANIFEST.json').read_bytes()), 'patch_sha256':digest((OUT / 'B55_STATIC_TESTS.patch').read_bytes()), 'inverse_sha256':digest((OUT / 'B55_STATIC_TESTS.inverse.patch').read_bytes()), 'archive_sha256':digest(archive.read_bytes()),'archive_members':len(members),'archive_members_CRC_and_bytes_verified':True,'path_count':len(paths),'tracked_edits':False,'runtime':False,'real_source_gap_held':gap_id})
print((OUT / 'DELIVERY.json').read_text(encoding='utf-8'))
