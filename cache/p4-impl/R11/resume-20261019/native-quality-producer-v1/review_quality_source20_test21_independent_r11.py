"""Independent cache source review; stdlib AST and hashes, never product execution."""
from pathlib import Path
import ast
import copy
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)

def functions(tree):
    found = {}
    def visit(nodes, prefix=''):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                key = prefix + n.name
                if not isinstance(n, ast.ClassDef):
                    found[key] = n
                visit(n.body, key + '.')
    visit(tree.body)
    return found

def main():
    bundle_path = BASE/'candidate-bundle-v20-pinned.json'
    final_path = BASE/'candidate-bundle-source20-test21-pinned.json'
    assert sha(bundle_path) == 'd607709df712ddc9b7451b0bfc21d51050975b13d674bdaf1800d43905ae60fc'
    assert sha(final_path) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
    bundle, final = [json.loads(p.read_text()) for p in (bundle_path, final_path)]
    source_pins = {}
    trees = {}
    for p, row in bundle['paths'].items():
        candidate = Path(row['candidate'])
        assert sha(candidate) == row['candidate_sha256']
        if p.startswith('src/'):
            assert sha(ROOT/p) == row['actual_preimage_sha256']
            source_pins[p] = row['candidate_sha256']
            trees[p] = (ast.parse((ROOT/p).read_text()), ast.parse(candidate.read_text()))
    assert len(source_pins) == 5
    exceptions = {
        'src/trader/admin/ctl/market_source.py': {'_scope_valid','BinanceMarketSource._source_begin','BinanceMarketSource._source_complete'},
        'src/trader/marketdata/publisher.py': {'VerdictPublisher.__init__'},
        'src/trader/risk/market_source.py': {'OwnedMarketController._bind','OwnedMarketController._close','OwnedMarketController._publish'},
        'src/trader_domain/market_source.py': set(),
        'src/trader_domain/quality_publication.py': set(),
    }
    exact = {}
    for p, (old, new) in trees.items():
        a, b = functions(old), functions(new)
        assert all(k in b for k in a)
        assert all(dump(n) == dump(b[k]) for k,n in a.items() if k not in exceptions[p]), p
        exact[p] = {'old_functions': len(a), 'exact_unchanged': sorted(set(a)-exceptions[p]), 'declared_reviewed_delta': sorted(exceptions[p])}
    domain = 'src/trader_domain/market_source.py'
    cls = lambda t,n: next(x for x in t.body if isinstance(x, ast.ClassDef) and x.name == n)
    assert dump(cls(trees[domain][0], '_SourceOperations')) == dump(cls(trees[domain][1], '_SourceOperations'))
    publisher = 'src/trader/marketdata/publisher.py'
    old, new = [functions(t)['VerdictPublisher.__init__'] for t in trees[publisher]]
    normalized = copy.deepcopy(new)
    removed = [n for n in normalized.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Attribute) and n.target.attr == '_native_quality_candidate']
    assert len(removed) == 1
    normalized.body.remove(removed[0])
    assert dump(old) == dump(normalized)
    risk = 'src/trader/risk/market_source.py'
    old, new = [functions(t)['OwnedMarketController._publish'] for t in trees[risk]]
    normalized = copy.deepcopy(new)
    branch = [n for n in normalized.body if isinstance(n,ast.If) and any(isinstance(x,ast.Name) and x.id == '_NQ_NATIVE_PUBLISH' for x in ast.walk(n))]
    assert len(branch) == 1
    normalized.body.remove(branch[0])
    calls = [n for n in ast.walk(normalized) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id == '_OwnedMarket']
    assert len(calls) == 1 and len(calls[0].args) == 4
    assert dump(calls[0].args[-1]) == dump(ast.parse('market.native_quality',mode='eval').body)
    calls[0].args.pop()
    assert dump(old) == dump(normalized)
    changed = []
    for p, row in final['paths'].items():
        q = Path(row['candidate'])
        assert sha(q) == row['candidate_sha256']
        prior = Path(bundle['paths'][p]['candidate'])
        if sha(q) != sha(prior):
            changed.append(p)
            tree = ast.parse(q.read_text())
            adds = []
            for n in ast.walk(tree):
                if isinstance(n,ast.ClassDef) and n.name == 'Descriptor':
                    for op in list(n.body):
                        if isinstance(op,ast.FunctionDef) and op.name == '__set__':
                            adds.append(op)
                            n.body.remove(op)
            assert len(adds) == 2
            assert dump(tree) == dump(ast.parse(prior.read_text()))
    assert changed == ['tests/unit/ctl/test_native_quality_producer.py']
    assert all(source_pins[p] == r['candidate_sha256'] for p,r in final['paths'].items() if p.startswith('src/'))
    output = BASE/'native-quality-source20-test21-independent-peer-r11-v1.json'
    assert not output.exists()
    report = {
        'schema':'same-r11-native-quality-source20-test21-independent-peer-v1',
        'reviewer':'/root/r11_feasibility',
        'status':'SOURCE_AND_DECLARED_TEST_DELTA_CLEAR_RUNTIME_AND_ADOPTION_PENDING',
        'source20_bundle_sha256':sha(bundle_path),
        'final_source20_test21_bundle_sha256':sha(final_path),
        'source5_pins':source_pins,
        'original_functions_independently_compared':exact,
        'whole_original_SourceOperations_AST_exact':True,
        'legacy_publish_whole_AST_exact_after_only_native_dispatch_and_child_carry_removed':True,
        'publisher_init_exact_after_only_one_transient_annotation_removed':True,
        'test21_only_two_data_descriptor_setters_added_all_other_AST_assertions_and_causal2_exact':True,
        'source_read_findings':[],
        'reviewed_order':[
            'Original class namespaces and native instance dictionaries reject operation overrides before begin/raw/bracket; original functions are held for begin/stage/claim.',
            'Bridge and controller independently refuse pre-existing quality wildcard before raw and copy respectively, preserving winner and continuation.',
            'Held current predicate anchors original source/controller/repository dictionaries, publication lock, registry, operation storage, bounded PASS/NATIVE_PASS slot membership, invocation header and revision.',
            'Held claimed predicate retains that original predicate through CAS and anchors completion, pending slot and update-field identities; final factory is not substituted as new authority.',
            'Native publication copies publication/history off lock, requires original accepted-history predecessor identity, and allocates the candidate before CAS.',
            'Native CAS uses the held lock and exact original repository dictionary; native_check uses held C field readers and native dictionary/string scans, then assigns one root containing accepted publication and history.',
            'No dynamic operation current/valid/completion/discard method or live repository/controller descriptor is called under native publication lock.',
            'Post-CAS discard/end use finite held C descriptor operations and identity-based cleanup; failed cleanup cannot roll back the already published winner/history.',
        ],
        'limits':[
            'Read-only source/AST review, not a runtime pass; final76 cases are not executed by this reviewer.',
            'No arbitrary Python closure/global/interpreter rewrite isolation; finite native source metadata scope only.',
            'No session routing, UTC-dependent consumer authority, proof scheduling, ENTRY or full R11 acceptance.',
            'Preserved v5 wildcard RED and v8 late donor functional RED are not relabelled.',
        ],
        'no_product_execution_tests_tracked_docs_memory_git_or_router_writes':True,
    }
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'receipt':str(output),'sha256':sha(output),'status':report['status']}))

if __name__ == '__main__':
    main()
