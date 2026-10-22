"""Independent incremental native source review and actual legacy AST comparison."""
import ast
import copy
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
load = lambda p: json.loads(p.read_bytes())
bundle = here / 'candidate-bundle-source20-test21-pinned.json'
assert sha(bundle) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
p = load(bundle)
peer = here / 'native-quality-source20-test21-independent-peer-r11-v1.json'
assert sha(peer) == 'ac0e5f020776287489d811d416f226ab1d2caad61c7e1802ca1cd67e56710556'
rows = []
for name, row in p['paths'].items():
    assert sha(here / 'candidates-v21' / name) == row['candidate_sha256']
    if name.startswith('src/'):
        assert sha(root / name) == row['actual_preimage_sha256']
        rows.append({'path': name, 'candidate_sha256': row['candidate_sha256'], 'actual_preimage_sha256': row['actual_preimage_sha256']})

def clazz(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)

def method(tree, owner, name):
    return next(n for n in clazz(tree, owner).body if isinstance(n, ast.FunctionDef) and n.name == name)

name = 'src/trader_domain/market_source.py'
actual = ast.parse((root / name).read_bytes())
final = ast.parse((here / 'candidates-v21' / name).read_bytes())
assert dump(clazz(actual, '_SourceOperations')) == dump(clazz(final, '_SourceOperations'))
name = 'src/trader/risk/market_source.py'
actual = ast.parse((root / name).read_bytes())
final = ast.parse((here / 'candidates-v21' / name).read_bytes())
legacy = copy.deepcopy(method(final, 'OwnedMarketController', '_publish'))
branches = [i for i,n in enumerate(legacy.body) if isinstance(n, ast.If) and any(isinstance(c, ast.Name) and c.id == '_NQ_NATIVE_PUBLISH' for c in ast.walk(n))]
assert len(branches) == 1
del legacy.body[branches[0]]
calls = [n for n in ast.walk(legacy) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_OwnedMarket']
assert len(calls) == 1 and len(calls[0].args) == 4 and ast.unparse(calls[0].args[3]) == 'market.native_quality'
calls[0].args.pop()
assert dump(legacy) == dump(method(actual, 'OwnedMarketController', '_publish'))
name = 'src/trader/marketdata/publisher.py'
actual = ast.parse((root / name).read_bytes())
final = ast.parse((here / 'candidates-v21' / name).read_bytes())
init = copy.deepcopy(method(final, 'VerdictPublisher', '__init__'))
added = [i for i,n in enumerate(init.body) if isinstance(n, (ast.Assign, ast.AnnAssign)) and '_native_quality_candidate' in ast.unparse(n)]
assert len(added) == 1
del init.body[added[0]]
assert dump(init) == dump(method(actual, 'VerdictPublisher', '__init__'))
delta = load(here / 'root-source20-delta-since-v5/index.json')
assert len(delta['rows']) == 5 and sum(row['raw_exact_v5'] for row in delta['rows']) == 3
for row in delta['rows']:
    assert sha(here / 'candidates-v5' / row['path']) == row['before_sha256']
    assert sha(here / 'candidates-v21' / row['path']) == row['final_sha256']
    assert sha(here / 'root-source20-delta-since-v5' / row['diff']) == row['diff_sha256']
out = here / 'root-source20-bounded-CAS-delta-review.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'SOURCE_ONLY_BOUNDED_NATIVE_COMPLETION_CAS_REVIEW_RUNTIME_PENDING',
    'reviewer': '/root', 'source5_pins': rows, 'peer_sha256': sha(peer),
    'actual_legacy_SourceOperations_whole_AST_exact': True,
    'actual_legacy_publish_AST_exact_except_native_dispatch_branch_and_native_child_carry': True,
    'actual_publisher_init_AST_exact_except_single_transient_candidate_assignment': True,
    'incremental_read': 'Complete admin31477B and controller9785B v5-to-source20 diffs read. Remaining publisher/domain3 rawexact v5 already covered by prior root raw/math/time limited readf2aeb95d. This supplement reviews added native authority/CAS/cleanup source; does not turn old runtime into final runtime.',
    'review': [
        'Original source operations remain unchanged; native path holds original begin/stage/claim/controller functions. Exact original class namespaces, original C descriptors and native storage/key guards precede dispatch. Instance _current/_valid or changed class descriptor cannot become a native final-lock callback.',
        'Initial lease/current predicate is retained through outward/publication/history copies. It pins same source/controller/repository storage, lock, registry, native slot membership, owner/family/key/callsite/revision/expectedRoot, original active invocation and exact completion/updates/header. Later freshly-created lease cannot rebind the initial predicate used at CAS.',
        'Native-only store uses held native dict and Lock, original expected fullRoot identity then one root assignment. Candidate/history/publication allocations and mathematical work stay offlock. Native dictionary key checks avoid foreign hash/equality/descriptor dispatch; original trusted native object graphs are the bounded ownership scope.',
        'QUALITY wildcard refusal occurs before raw/bracket work and again before native copy; legacy PASS/wildcard helper unchanged. Reset/forget/abort and accepted winner/continuation duties remain explicit; no scalar None or copied DTO grants authority.',
        'Held native cleanup actions operate original invocation/slot fields and controller; late method donation is not invoked as cleanup. Returned outward value is prebuilt and actual winner is not rolled back after postCAS cleanup exception.'
    ],
    'limits': 'Finite native metadata/callsite association, not arbitrary global/functioncode/closure/Root private graph rewriting, unbounded forged allocation or interpreter security. New quality time observes U inside M0/M1; U+offset not exact UTC(M1), and unsupported UTC-dependent session/candle source remains unavailable. No fullRiskInputs/69/18P/evaluate-recheck/nonflat/orders/ENTRY/economic authority.',
    'runtime': 'Source20/test21 runtime76 RED56PASS/20fixturephaseFAIL is preserved. Test22 guard-only repair20/union76 and4affected originalmodules pending separate complete raw/source audits. No actualadoption/sourceacceptance/fullR11 claim from this source read.'}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': 'SOURCE_ONLY_RUNTIME_PENDING'}))
