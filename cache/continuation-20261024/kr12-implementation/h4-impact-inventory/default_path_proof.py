"""Conditional AST equality and serialization provenance; never executes project code."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
HERE = Path(__file__).parent
OLD = CACHE / 'linux-archives/P4-H4-041-BOUNDARY/source'
NEW = CACHE / 'kr12-implementation/api-r5/source'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def norm(node): return ast.dump(node, include_attributes=False)
def definitions(path):
    found = {}
    def walk(body, prefix=''):
        for n in body:
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + n.name
                found[name] = n
                walk(n.body, name + '.')
    tree = ast.parse(path.read_text(encoding='utf-8'))
    walk(tree.body)
    return tree, found

class UnderLegacyDefaults(ast.NodeTransformer):
    def visit_IfExp(self, node):
        self.generic_visit(node)
        if ast.unparse(node) == 'amount if reference_delta is None else reference_delta':
            return ast.Name(id='amount', ctx=ast.Load())
        return node
    def visit_Call(self, node):
        self.generic_visit(node)
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ''
        if name == 'flow': node.keywords = [kw for kw in node.keywords if kw.arg != 'reference_delta']
        if name in {'_asset_usd', '_usd', '_usd_fraction'}: node.keywords = [kw for kw in node.keywords if kw.arg != 'venue']
        return node
    def visit_ClassDef(self, node):
        self.generic_visit(node)
        remove = {'RiskObservation': {'reference_flow'}, 'EvaluationPolicy': {'settlement_limits', 'settlement_total_loss_fraction'},
                  'AccountState': {'settlement_pool'}, 'RiskInputs': {'settlement_history'}}.get(node.name, set())
        node.body = [n for n in node.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id in remove)]
        if node.name == 'EvaluationPolicy': node.body = [n for n in node.body if not (isinstance(n, ast.FunctionDef) and n.name == '_validate_settlement_policy')]
        if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str): node.body.pop(0)
        return node
    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str): node.body.pop(0)
        if node.name == 'flow':
            zipped = list(zip(node.args.kwonlyargs, node.args.kw_defaults))
            node.args.kwonlyargs = [a for a, d in zipped if a.arg != 'reference_delta']
            node.args.kw_defaults = [d for a, d in zipped if a.arg != 'reference_delta']
            node.body = [n for n in node.body if not (isinstance(n, ast.If) and ast.unparse(n.test).startswith('reference_delta is not None'))]
        if node.name == '_observe':
            for n in node.body:
                if isinstance(n, ast.If) and ast.unparse(n.test).startswith('obs.flow != 0 or obs.reference_flow'):
                    n.test = ast.parse('obs.flow != 0', mode='eval').body
        if node.name == '__post_init__':
            node.body = [n for n in node.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and ast.unparse(n.value) == 'self._validate_settlement_policy()')]
        if node.name == 'policy_hash':
            node.body = [n for n in node.body if not (isinstance(n, ast.If) and ast.unparse(n.test).startswith('self.settlement_limits is not None'))]
        if node.name == '_one_venue_one_of_each':
            node.body = [n for n in node.body if not (isinstance(n, ast.If) and ast.unparse(n.test) == 'self.settlement_pool is not None')]
        if node.name in {'_asset_usd', '_usd', '_usd_fraction'}:
            zipped = list(zip(node.args.kwonlyargs, node.args.kw_defaults))
            node.args.kwonlyargs = [a for a, d in zipped if a.arg != 'venue']
            node.args.kw_defaults = [d for a, d in zipped if a.arg != 'venue']
            node.body = [n for n in node.body if not (isinstance(n, ast.Assign) and ast.unparse(n).startswith('account = ') and 'account(VenueId.KRAKEN)' in ast.unparse(n))]
            node.body = [n for n in node.body if not (isinstance(n, ast.If) and ast.unparse(n.test).startswith("asset == 'USD' and venue_of(venue) is VenueId.KRAKEN"))]
        return node

proofs = []
for rel, names, condition in [
    ('src/trader_domain/risk_state.py', ['NavLedger', 'RiskObservation', '_observe'], 'reference_delta/reference_flow are absent or None, as in original APIs. Old fields/serialization remain; explicit KR12 reference-flow values are excluded from this reduction.'),
    ('src/trader_domain/risk_evaluate.py', ['EvaluationPolicy'], 'Both new optional settlement policy fields are None. The conditional hash insert and settlement-only validation do not execute.'),
    ('src/trader_domain/risk_inputs.py', ['AccountState', 'RiskInputs'], 'New settlement_pool and settlement_history are absent/None. Existing settlement/basis fields already existed in original KR1 and are not deleted or assumed absent.'),
    ('src/trader_domain/risk_book.py', ['_asset_usd'], 'The native KrakenUSD parity predicate is false (source owner nonKraken OR no original Kraken componentaccount). Existing index/stable conversion is unchanged.'),
    ('src/trader_domain/risk_evaluate.py', ['_EntryCase._usd', '_EntryCase._usd_fraction'], 'The native KrakenUSD parity predicate is false. The required owner keyword is a new explicit caller context; reverse only it for old-function comparison.'),
    ('src/trader_domain/risk_verify.py', ['_Check._usd'], 'The native KrakenUSD parity predicate is false; stable/index/freshness paths remain exactly original.'),
]:
    a, b = definitions(OLD / rel)[1], definitions(NEW / rel)[1]
    for name in names:
        old, new = UnderLegacyDefaults().visit(copy.deepcopy(a[name])), UnderLegacyDefaults().visit(copy.deepcopy(b[name]))
        exact = norm(old) == norm(new)
        assert exact, (rel, name)
        proofs.append({'path': rel, 'declaration': name, 'original_file_sha256': sha(OLD / rel), 'final_r5_file_sha256': sha(NEW / rel),
            'original_AST_sha256': hashlib.sha256(norm(a[name]).encode()).hexdigest(),
            'final_r5_AST_sha256': hashlib.sha256(norm(b[name]).encode()).hexdigest(),
            'conditional_AST_exact_after_declared_dead_path_reduction': exact, 'required_input_condition': condition,
            'docstrings_excluded_from_executable_comparison': True})

rows_path = HERE / 'rows-frozen13-r5.json'
rows = json.loads(rows_path.read_text(encoding='utf-8'))
constants = []
for row in rows:
    for target in row.get('targets', []):
        if not target.get('within_declared_13_KR12_paths') or 'scoped_producer_AST_exact' in target: continue
        rel = target['path']
        oldroot = Path(row['historical_source'])
        oldtext = (oldroot / rel).read_text(encoding='utf-8')
        needle = target['application']['old']
        assert oldtext.count(needle) == 1
        line = oldtext[:oldtext.index(needle)].count('\n') + 1
        oldtree, newtree = definitions(oldroot / rel)[0], definitions(NEW / rel)[0]
        statement = next(n for n in oldtree.body if n.lineno <= line <= n.end_lineno)
        assert isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name)
        name = statement.target.id
        counterpart = next(n for n in newtree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name)
        assert norm(statement) == norm(counterpart)
        constants.append({'id': row['id'], 'path': rel, 'module_constant': name, 'whole_assignment_AST_exact': True,
                          'AST_sha256': hashlib.sha256(norm(statement).encode()).hexdigest(), 'primary_nodes': row['primary_nodes']})
assert len(constants) == 5

result = {
    'status': 'CONDITIONAL_DEFAULT_PATH_AND_FIVE_CONSTANT_PROOFS_SOURCE_ONLY_NOT_ACCEPTANCE',
    'source_r5_receipt_sha256': sha(NEW.parent / 'receipt.json'),
    'first991_sha256': sha(CACHE / 'h4-execution/acceptance/first991.json'),
    'executable_AST_reduction_proofs': proofs,
    'module_constant_anchor_granularity_resolved': constants,
    'serialization_source_proof': [
        'AccountState.settlement_pool and RiskInputs.settlement_history are new Field(default=None, exclude_if=_absent); _absent is value is None. Old RiskInputs.settlement/basis already used this exact omission rule and retain their prior AST.',
        'RiskObservation.reference_flow is new Field(default=None, exclude_if=_absent). Removing only this omitted field yields the exact old class AST. Old fields, serializers and defaults are unchanged.',
        'EvaluationPolicy.policy_hash conditionally adds the two settlement fields only when at least one is notNone. Reducing that conditional plus no-op validation at defaults yields the exact old EvaluationPolicy AST.',
        'NavLedger.flow defaultreference_deltaNone reduces exactly to original amount-based unit/reference equations; _observe with absent/Nonereference_flow reduces to original flow condition/call and remainder AST.',
    ],
    'important_limits': [
        'These are conditional executable-source proofs, not per-baseline branch traces or current source mutation kills. Raw historical arbitrary RiskInputs were not serialized.',
        'Original validated RiskInputs cannot supply new typed SettlementPool/history objects that were not defined by those source APIs; still inspect actual named fixtures for pre-existing KrakenUSD pools/quotes/basis and model_copy extras before applying a no-USD predicate proof.',
        'The four newly aligned FX gate predicates require actualKrUSD-pool absence, a stronger condition than missing new component facts. Do not infer that condition solely from unchanged target/oracle AST or loaded module names.',
        'New native venue keywords must be checked per original caller, already independently mapped25/25; no candidate-venue fallback is permitted.',
        'Full final integrated manifest and unaffected dependency pin equality remain pending. Historical first991 acceptance is preserved on its original native sources.',
    ],
    'execution': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'docker': 0, 'source_writes': 0},
}
out = HERE / 'default-path-and-constants-proof.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'conditional_proofs': len(proofs), 'constants': len(constants)}))
