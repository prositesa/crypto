"""Static, cache-only exact context-delta review. Never imports project modules."""
from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/continuation-20261024/kr12-implementation'
HERE = Path(__file__).parent / 'final-r5'
WT = BASE / 'api-r5/source'
MAP = BASE / 'usd-parity-before/callsite-map.json'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text(encoding='utf-8'))
def norm(node): return ast.dump(node, include_attributes=False)

class RemoveDeclaredDelta(ast.NodeTransformer):
    def visit_Call(self, node):
        self.generic_visit(node)
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
        if name in {'_asset_usd', '_usd', '_usd_fraction'}:
            node.keywords = [kw for kw in node.keywords if kw.arg != 'venue']
        return node
    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if node.name in {'_asset_usd', '_usd', '_usd_fraction'}:
            zipped = list(zip(node.args.kwonlyargs, node.args.kw_defaults))
            node.args.kwonlyargs = [arg for arg, default in zipped if arg.arg != 'venue']
            node.args.kw_defaults = [default for arg, default in zipped if arg.arg != 'venue']
        if node.name in {'settlement', '_settlement'}:
            node.body = [statement for statement in node.body if not (
                isinstance(statement, ast.Assign) and ast.unparse(statement) == 'account = self.inputs.account(VenueId.KRAKEN)'
            )]
            for statement in node.body:
                if isinstance(statement, ast.If) and isinstance(statement.test, ast.BoolOp):
                    if ast.unparse(statement.test).startswith('account is None or not any('):
                        statement.test = ast.parse('self.inputs.account(VenueId.KRAKEN) is None', mode='eval').body
        if node.name == '_aggregate_context':
            node.body = [statement for statement in node.body if not (
                isinstance(statement, ast.Assign) and ast.unparse(statement) == 'account = self.inputs.account(VenueId.KRAKEN)'
            )]
            for statement in node.body:
                if isinstance(statement, ast.If) and ast.unparse(statement.test).startswith('account is not None and any('):
                    statement.test = ast.parse('self.inputs.account(VenueId.KRAKEN) is not None', mode='eval').body
        if node.name == '_aggregate_book':
            node.body = [statement for statement in node.body if not (
                isinstance(statement, ast.Assign) and ast.unparse(statement) == 'settlement_account = self.inputs.account(VenueId.KRAKEN)'
            )]
            for statement in node.body:
                if isinstance(statement, ast.If) and ast.unparse(statement.test).startswith('settlement_account is not None and any('):
                    statement.test = ast.parse('VenueId.KRAKEN in venues', mode='eval').body
        return node
    def visit_BoolOp(self, node):
        self.generic_visit(node)
        exact = ast.parse('venue_of(venue) is VenueId.KRAKEN', mode='eval').body
        node.values = [n for n in node.values if norm(n) != norm(exact)]
        return node.values[0] if len(node.values) == 1 else node

mapping = load(MAP)
records = []
for rel, spec in mapping.items():
    before_path = BASE / 'usd-parity-before' / Path(rel).name
    current_path = WT / rel
    assert sha(before_path) == spec['before_sha256']
    current_bytes = current_path.read_bytes()
    dest = HERE / 'source' / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        assert dest.read_bytes() == current_bytes, 'Do not overwrite a frozen source review'
    else:
        dest.write_bytes(current_bytes)
    before = ast.parse(before_path.read_text(encoding='utf-8'))
    after = ast.parse(current_bytes.decode('utf-8'))
    reverted = RemoveDeclaredDelta().visit(copy.deepcopy(after))
    if rel.endswith('risk_verify.py'):
        for node in reverted.body:
            if isinstance(node, ast.ImportFrom) and node.module == 'trader_domain.contract_family':
                node.names = [name for name in node.names if name.name != 'ContractVenue']
    if norm(before) != norm(reverted):
        print(''.join(difflib.unified_diff(ast.unparse(before).splitlines(True), ast.unparse(reverted).splitlines(True), n=2))[:7000])
        raise AssertionError(rel)
    expected = {ast.unparse(ast.parse(r['call'], mode='eval').body): r['owner'] for r in spec['calls']}
    calls = []
    helpers = []
    for node in ast.walk(after):
        if isinstance(node, ast.FunctionDef) and node.name in {'_asset_usd', '_usd', '_usd_fraction'}:
            args = dict(zip((a.arg for a in node.args.kwonlyargs), node.args.kw_defaults))
            assert 'venue' in args and args['venue'] is None
            helpers.append({'name': node.name, 'line': node.lineno, 'venue_required_keyword_only': True})
        if not isinstance(node, ast.Call): continue
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
        if name not in {'_asset_usd', '_usd', '_usd_fraction'}: continue
        keywords = [kw for kw in node.keywords if kw.arg == 'venue']
        assert len(keywords) == 1
        owner = ast.unparse(keywords[0].value)
        plain = copy.deepcopy(node)
        plain.keywords = [kw for kw in plain.keywords if kw.arg != 'venue']
        old_call = ast.unparse(plain)
        assert old_call in expected and expected[old_call] == owner, (rel, old_call, owner)
        calls.append({'line': node.lineno, 'call': ast.unparse(node), 'native_owner': owner})
    assert len(calls) == len(spec['calls'])
    assert sha(current_path) == hashlib.sha256(current_bytes).hexdigest(), 'Author source changed during read'
    records.append({'path': rel, 'before_sha256': sha(before_path), 'reviewed_sha256': sha(dest),
                    'entire_AST_exact_after_reversing_only_declared_venue_delta': True,
                    'required_helpers': helpers, 'all_conversion_calls': calls})

result = {
    'status': 'SOURCE_ONLY_FINAL_R5_VENUE_CONTEXT_AND_EMPTY_ACCOUNT_REPAIRS_CLOSED_NO_ISSUES',
    'before_callsite_map': str(MAP), 'before_callsite_map_sha256': sha(MAP),
    'modules': records,
    'counts': {'book': 6, 'evaluate_including_wrapper_forwarding': 5, 'verify': 14, 'total': 25},
    'semantic_review': [
        'Every conversion now receives required keyword-only original ContractVenue; there is no current-candidate default that could misclassify a foreign reservation or isolated wallet.',
        'USD1:1 additionally requires the owner to map to Kraken and the original native Kraken SettlementPool. Existing stable asset/index conversion stays unchanged for every other venue.',
        'Each caller passes the actual pool, position, reservation, or instrument owner. In the verifier pool reservation subtraction already requires reservation.key.segment == pool.venue, so passing pool.venue there is exact.',
        'This closes the new global Kraken-presence grant on validated foreign USD-denominated positions/reservations without expanding the pre-existing margin schema or introducing non-Kraken USD pools.',
        'All three complete module ASTs are identical to the sealed immediate pre-repair sources after reversing only the explicit venue keyword/helper parameter/Kraken-owner predicate, its ContractVenue typing import in verifier, and the separately reviewed four actualUSD-pool predicates. No other financial expression changes in this delta.',
    ],
    'root_validated_domain_finding': {
        'impossible_pools': 'AccountState rejects non-Kraken USD pools and nonempty Kraken USDT pools via _SEGMENT_RULES.usd_settled.',
        'actual_validated_path': 'HeldPosition and ReservationView have independent Asset margin_asset; AccountState enforces segment ownership but not equality to InstrumentRiskSpec.margin_asset, and RiskInputs does not bind it. Foreign USD isolated wallet/reservation can therefore reach these converters without an impossible USD PoolBalance.',
        'scope': 'Fail-closed input compatibility; no claim that a native exchange actually emitted such a mismatched row.',
    },
    'empty_account_boundary_closed': 'Kraken pools=() is structurally permitted and old valuation sums to0. Producer gate and aggregate context plus independent raw gate and aggregate book now all require an actualUSD pool before FX-only logic, agreeing with the collector. This does not infer nonemptyKrUSDT support or synthesize an account; actualUSD pools with missing component/quote facts still enter the existing fail-closed path.',
    'saved_controls_reported_by_author_not_rerun': 'Original valid foreign isolated/reservation controls2 DID NOT RAISE BookError -> repaired4PASS including realKrUSD and actualUSDT approval. Empty-account positive baseline1 FX_UNKNOWN AssertionError ->5PASS including four missing/forged originalUSD facts. Named current oracles independently read; no re-execution or final gate acceptance.',
    'execution': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'docker': 0, 'tracked_source_writes': 0},
    'final_archive_action': 'Bind these exact reviewed3 pins to final13 archive; review any subsequent AST delta before adoption.',
}
out = HERE / 'mv14-source-review.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'conversion_calls': 25,
                  'reviewed_pins': {r['path']: r['reviewed_sha256'] for r in records}}))
