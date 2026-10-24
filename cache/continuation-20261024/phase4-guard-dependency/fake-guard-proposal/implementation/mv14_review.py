"""Bounded independent source and retained native10 review; imports no project code."""
from pathlib import Path
import ast
import hashlib
import json
import tomllib
from fractions import Fraction

BASE = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
WT = BASE/'.claude/worktrees/codex-phase4-integration'
ARCHIVE = BASE/'.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE'
SOURCE = ARCHIVE/'source'
NATIVE = ARCHIVE/'P4-INDEP-NATIVE'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
pins = {}


def pin(path):
    pins[path.relative_to(BASE).as_posix()] = sha(path)
    return pins[path.relative_to(BASE).as_posix()]


def normalize(text):
    tree = ast.parse(text)
    class SplitPlainAndAssertions(ast.NodeTransformer):
        def visit_Assert(self,node):
            if node.msg is None and isinstance(node.test,ast.BoolOp) and isinstance(node.test.op,ast.And):
                return [ast.Assert(test=value,msg=None) for value in node.test.values]
            return node
    tree = SplitPlainAndAssertions().visit(tree)
    imports = []
    body = []
    for node in tree.body:
        if isinstance(node,ast.If) and isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING':
            assert not node.orelse and all(isinstance(n,ast.ImportFrom) and n.module=='collections.abc' for n in node.body)
            imports.extend(ast.dump(n,include_attributes=False) for n in node.body)
            continue
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            if isinstance(node,ast.ImportFrom) and node.module=='typing' and [n.name for n in node.names]==['TYPE_CHECKING']:
                continue
            node.names.sort(key=lambda n:(n.name,n.asname or ''))
            imports.append(ast.dump(node,include_attributes=False))
        else:
            body.append(node)
    return sorted(imports),ast.dump(ast.Module(body=body,type_ignores=[]),include_attributes=False)


receipt = read(HERE/'receipt.json')
manifest = read(ARCHIVE/'manifest.json')
native = read(NATIVE/'result.json')
selection = read(NATIVE/'selection.json')
for path in [HERE/'receipt.json',HERE/'root-application.json',HERE/'native-core-omission-proposal.json',
             ARCHIVE/'manifest.json',NATIVE/'result.json',NATIVE/'selection.json',NATIVE/'run.log']:
    pin(path)
assert native['head'] == manifest['head'] == selection['head'] == '59ac6ae2515365fbd17cb19191cd3c356742e8d4'
assert native['exit'] == 0 and native['source_unchanged']
assert len(manifest['files']) == 1275
assert all(sha(SOURCE/relative) == digest for relative,digest in manifest['files'].items())
assert sha(NATIVE/'run.log') == native['log_sha256'] == 'dc28dd3a5668edf20777727765e5412e51e2075b785b5d9c5d2c27dfa604a5a5'
log = (NATIVE/'run.log').read_text(encoding='utf-8')
line = next(x for x in log.splitlines() if x.startswith('LINUX-GATE-RESULT '))
outcome = json.loads(line.removeprefix('LINUX-GATE-RESULT '))
assert outcome['machine'] == 'x86_64' and outcome['python'] == '3.14.8'
assert outcome['steps']['snapshot']['files'] == 1275 and outcome['steps']['snapshot']['skipped'] == 0
assert all(step['exit'] == 0 for step in outcome['steps'].values())
assert outcome['steps']['pytest-B']['report'] == {'exit_status':0,'outcomes':{'passed':10},'deselected':0,'failures':[],'skips':{}}
assert selection['command'][-1] == 'tests/integration/risk/test_guard_independence.py'
assert selection['command'][selection['command'].index('--leg')+1] == 'B'

source_review = {}
for relative,entry in receipt['implementation'].items():
    current = WT/relative
    original = Path(entry['cache_file']['path'])
    assert sha(original) == entry['cache_file']['sha256']
    assert sha(current) == sha(SOURCE/relative) == manifest['files'][relative]
    assert normalize(current.read_text(encoding='utf-8')) == normalize(original.read_text(encoding='utf-8'))
    source_review[relative] = {'current_sha256':pin(current),'cache_original_sha256':pin(original),
                             'native_source_sha256':sha(SOURCE/relative),
                             'financial_body_AST_identical_after_explicit_plain_AND_assert_split_normalization':True,
                             'import_multiset_identical_after_explicit_Mapping_TYPE_CHECKING_move':True}

helper = WT/'tests/invariants/fakes/fake_guard.py'
tree = ast.parse(helper.read_text(encoding='utf-8'))
actual_imports = sorted({n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom) and n.module})
assert not any(x.startswith(('trader.','trader_domain','tests.')) for x in actual_imports)
assert set(actual_imports) <= {'dataclasses','hashlib','types','typing','collections.abc','trader_safebox','trader_safebox.guard','trader_safebox.guard.steps'}
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'eval','exec','__import__'} for n in ast.walk(tree))

manifest_path = WT/'src/trader_safebox/data/MANIFEST.toml'
actual_manifest = tomllib.loads(manifest_path.read_text(encoding='utf-8'))
assert sha(manifest_path) == manifest['files']['src/trader_safebox/data/MANIFEST.toml']
new_rows = [row for row in actual_manifest['file'] if row['path'].startswith('tests/invariants/fakes/')]
assert len(new_rows) == 2
assert {row['path']:row['kind'] for row in new_rows} == {
    'tests/invariants/fakes/__init__.py':'FILE','tests/invariants/fakes/fake_guard.py':'INVARIANT'}
assert all(row['sha256']==sha(WT/row['path']) for row in new_rows)
manifest_text = manifest_path.read_text(encoding='utf-8')
old_prefix = manifest_text.split('# P4 INDEP-02: independently owned pure guard fixture.')[0].rstrip('\n')+'\n'
old_prefix_hash = hashlib.sha256(old_prefix.encode()).hexdigest()
assert old_prefix_hash == receipt['source_pins']['src/trader_safebox/data/MANIFEST.toml']
pin(manifest_path)
frozen = 'tests/safebox/frozen/test_guard_properties.py'
assert pin(WT/frozen) == sha(SOURCE/frozen) == receipt['original_frozen_property_sha256_preserved']

proposal = read(HERE/'native-core-omission-proposal.json')
assert sha(HERE/'native-core-omission-proposal.json') == 'cf26cfcd8699b201f0dc4bea97195963ab929ccc48fd41dce51133c60ae96452'
fault = proposal['mutations'][0]
assert len(fault['targets']) == 2 and fault['recheck_restored']
target_reviews = []
for target in fault['targets']:
    path = SOURCE/target['path']
    assert sha(path) == target['base_sha256'] == sha(WT/target['path'])
    src = path.read_bytes().decode()
    pieces = target['application']['scope'].split('.')
    body = ast.parse(src).body
    for part in pieces:
        nodes = [node for node in body if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==part]
        assert len(nodes)==1
        node = nodes[0]
        body = node.body
    fragment = ''.join(src.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    app = target['application']
    assert fragment.count(app['old']) == app['expected_matches'] == 1
    replacement = fragment.replace(app['old'],app['new'],1)
    mutant = src.replace(fragment,replacement,1)
    ast.parse(mutant)
    assert hashlib.sha256(mutant.encode()).hexdigest() == target['candidate_mutant_sha256']
    target_reviews.append({'path':target['path'],'scope':app['scope'],'base_sha256':pin(path),
                           'candidate_mutant_sha256':target['candidate_mutant_sha256'],'exact_anchor_count':1,
                           'source_effect':'Replace only HUMAN risk operand with existing ladder operand; financial kernel and independent guard unchanged.',
                           'syntax_only_no_execution':True})

loss = Fraction(100-99)+Fraction('.0006')*(100+99)+Fraction('.002')*99
assert loss == Fraction(6587,5000)
for ceiling,last,next_ in [('.005','37.953','37.954'),('.001','7.590','7.591')]:
    assert Fraction(last)*loss <= Fraction(ceiling)*10000 < Fraction(next_)*loss

review = {
 'status':'INDEPENDENT_FAKEGUARD_SOURCE_AND_SAVED_NATIVE10_REVIEW_CLOSED_NO_CONCRETE_ISSUE',
 'source_head':manifest['head'],'scope':list(source_review),'source_review':source_review,
 'exact_AST_differences_from_author_cache':['Ordinary adapter splits three plain conjunction assertions (liquidity presence, pool count/positions, side/order kind) into the same ordered individual assertions. Successful-path predicates/order are identical; failure messages become specific. No financial condition removed.',
   'FakeGuard moves Mapping import under TYPE_CHECKING and imports TYPE_CHECKING. Mapping appears only in a local variable annotation, which is not evaluated at runtime; no judge/callback/body changed.',
   'All other changes are whitespace/parenthesization. Body comparison explicitly normalizes only those three AND assertion splits; no generic semantic difference is discarded.'],
 'helper_imports':actual_imports,'independent_judge':'Only owned SI1 rules.check; no trader_domain/core fixture imports, arithmetic callback, supplied decision or enrollment from emitted output.',
 'publication_identity':'Guard facts enroll before evaluate by sha256(canonical SI1 wire bytes)+facts_seq, bound to owned ceiling/time/venues/authorities; envelope can resolve only that pre-enrolled pair.',
 'raw_adapter':'Explicit USD_M/BASE/BTC/BUY/LIMIT/ISOLATED1/MANUAL scope. Emitted quantity, price and provenance mapped to SI1 request/envelope; core risk, loss, cost, LimitUse or verdict is not the guard oracle.',
 'world_legitimacy':'Synthetic LIVE tests only: pre-existing HUMAN .005/.001 identities and mirrored consent, real documented ladder .10, original core cold-risk/exposure/stress/cash limits unchanged. No production defaults or LIVE authorization changed.',
 'native_baseline':{'result_sha256':sha(NATIVE/'result.json'),'log_sha256':sha(NATIVE/'run.log'),
                    'exit':0,'passed':10,'failed':0,'skipped':0,'python':'3.14.8','machine':'x86_64',
                    'source_files':1275,'all_source_pins_unchanged':True,'selection':'whole new test_guard_independence.py, leg B',
                    'actual_source_control_flow':'Each2 baseline+2 raw G6 counterfactual+6 citation controls invokes _bridge, requires actual native APPROVED/APPROVED_CLIPPED, emitted-field identity assertions, and original guardPASS before its own control.',
                    'no_rerun':True},
 'counterfactual_boundary':{'unit_loss_fraction':'6587/5000','human005':['37.953 PASS','37.954 categorical GUARD.RISK_PER_TRADE'],
                            'human001':['7.590 PASS','7.591 categorical GUARD.RISK_PER_TRADE'],
                            'classification':'Actual retained raw-output simulation, not mutated-native-core execution.'},
 'citation_controls':'Actual hash/sequence/ceiling changes separately refuse as categorical ENVELOPE_MISMATCH, never counted as financial ceiling catches.',
 'manifest':{'sha256':sha(manifest_path),'new_rows':new_rows,'old_prefix_sha256':old_prefix_hash,'old_prefix_matches_author_source_pin':True,
             'existing_frozen_property_unchanged':receipt['original_frozen_property_sha256_preserved']},
 'native_omission_proposal':{'sha256':sha(HERE/'native-core-omission-proposal.json'),'targets':target_reviews,
   'primary':fault['primary_nodes'],'status':'SOURCE_ONLY_COHERENT_ACTUAL_INDEP02_NATIVE_PROOF_OPEN',
   'causal_order':'GuardPASS assertion with categorical G6 message occurs before fixed expected-size check; a future real emitted unsafe approval must fail this assertion, not fixture/import/native-verifier refusal.',
   'conceptual_scope':'One complete entry-core HUMAN operand omission in both evaluator sizing/final fence and independent entry verifier; not omission of all ceilings or management path. No old kill credit.',
   'restore_required':True},
 'issues':[],'pinned_inputs':pins,
 'limits':['Standard native linux_gate retains aggregate10pass report, not separate per-case JUnit/sys.modules proof. No such evidence invented; future mutation harness must prove both actual mutated imports.',
           'Independent review executes only this stdlib artifact parser; no project import, tests, mutants, Docker, source/Git/MANIFEST writes.',
           'Native10 + raw counterfactual do not alone complete INDEP-02. Actual two-target omission/restoredGREEN remain open.',
           'No full phase gate, production publisher/mail or current KR12 acceptance implied.'],
 'phase_acceptance':False,'H4_credit':0
}
out=HERE/'mv14-review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'source_files':1275,'retained_native_passes':10,'issues':[],'INDEP02_actual_mutation':'OPEN'}))
