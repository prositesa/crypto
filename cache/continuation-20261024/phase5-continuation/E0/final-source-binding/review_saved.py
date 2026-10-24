"""Read-only committed-source applicability check; reuse sealed E0 raw reviews, no tests."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/continuation-20261024'
E0 = BASE / 'phase5-continuation/E0'
ARCHIVE = BASE / 'linux-archives/P5-E0-INTEGRATED'
WT = ROOT / '.claude/worktrees/codex-p5-e0-guardrails'
OUT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


def git(*args):
    done = subprocess.run(['git', '-C', str(WT), *args], capture_output=True, check=True)
    return done.stdout


integration_path = E0 / 'accepted-main-integration/receipt.json'
integration = read(integration_path)
manifest = read(ARCHIVE / 'manifest.json')
old_manifest = read(BASE / 'linux-archives/P5-E0-EXACTPAIR/manifest.json')
raw_review_path = E0 / 'repair-v2/exactpair-mutations/handoff-independent-review/review.json'
assert sha(raw_review_path) == 'ee1ec82335d3223481d091d3b232f371485bc5c16809e43a60c68561f3ff4cde'
raw_review = read(raw_review_path)
assert raw_review['status'] == 'CLOSED' and raw_review['issues'] == []
head = integration['head']
assert head == manifest['head'] == '1b1de34cb33b1271c7e53dedfa0841cb99e93599'
assert integration['before'] == old_manifest['head'] == raw_review['source_head'] == 'e1b4e89e7473f73a7b13d713ff74c683528c0412'
assert integration['accepted_main'] == 'bcdf167c247d69bc2fe3efba9015a9eb42b021dc'
assert len(manifest['files']) == 1283
assert sha(ARCHIVE / 'source.zip') == manifest['archive_sha256'] == '56def982416cfe83a77a6ecb617e77e5b977c4d90ab43c1f4b74f7379c926b34'
delta = git('diff', '--name-only', integration['accepted_main'], head, '--').decode('utf-8').splitlines()
expected = set(integration['own_pins']) | {'docs/HANDOFF.md'}
assert set(delta) == expected == set(integration['own_delta_vs_main'])
assert len(integration['own_pins']) == 11
bound = {}
for path, digest in integration['own_pins'].items():
    assert manifest['files'][path] == old_manifest['files'][path] == digest
    committed = git('show', head + ':' + path)
    assert hashlib.sha256(committed).hexdigest() == digest
    assert sha(ARCHIVE / 'source' / path) == digest
    assert sha(WT / path) == digest
    bound[path] = digest
assert all(sha(ARCHIVE / 'source' / path) == digest for path, digest in manifest['files'].items())

# This is source-drift qualification, not another security-oracle review/campaign.
scope_path = 'tests/architecture/rules/scope.py'
old_scope = ast.parse(git('show', integration['accepted_main'] + ':' + scope_path).decode('utf-8'))
new_scope = ast.parse((ARCHIVE / 'source' / scope_path).read_text(encoding='utf-8'))


def assignments(tree):
    found = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            found[node.target.id] = node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            found[node.targets[0].id] = node.value
    return found


old, new = assignments(old_scope), assignments(new_scope)
unchanged_grants = []
for name, value in old.items():
    if name.endswith('GRANTS') or 'PINNED' in name:
        assert name in new and ast.dump(value, include_attributes=False) == ast.dump(new[name], include_attributes=False)
        unchanged_grants.append(name)
assert ast.literal_eval(new['PHASE_5_GRANTS']) == ()
assert set(ast.literal_eval(new['PHASE_5_PACKAGES'].args[0])) == {
    'trader.execution', 'trader.recon', 'trader.bus', 'trader.adapters.sim',
    'trader.adapters.paper', 'trader.admin.api', 'trader.admin.audit', 'trader.sys.control',
}
non_docs = [p for p in delta if not p.startswith('docs/')]
assert [p for p in non_docs if p.startswith('src/')] == ['src/trader/adapters/paper/__init__.py']
paper = ast.parse((ARCHIVE / 'source/src/trader/adapters/paper/__init__.py').read_text())
assert len(paper.body) == 1 and isinstance(paper.body[0], ast.Expr) and isinstance(paper.body[0].value, ast.Constant)
gate_path = ARCHIVE / 'gate-P5-E0-FINAL-result.json'
gate_result = read(gate_path) if gate_path.exists() else None
receipt = {
    'status': 'CONDITIONALLY_ELIGIBLE_SOURCE_BINDING_CLOSED_FINAL_GATE_PENDING',
    'issues': [], 'review_type': 'Independent final E0 source binding eligibility, reusing exact prior actual raw audit.',
    'head': head, 'accepted_main': integration['accepted_main'], 'before': integration['before'],
    'integration_receipt': pin(integration_path), 'archive_manifest': pin(ARCHIVE / 'manifest.json'),
    'archive_sha256': manifest['archive_sha256'], 'source_files_rehashed': 1283,
    'actual_committed_delta_vs_main': delta, 'exact_preserved_E0_source11': bound,
    'no_product_execution_delta': 'Only src product path is an inert paper package docstring; no financial function, endpoint, dependency lock, execution backend, credential or write implementation added.',
    'grant_boundary': {'existing_grant_and_pin_AST_exact': unchanged_grants, 'PHASE_5_GRANTS_empty': True,
                       'package_scope': 'Eight explicitly named Phase5 homes opened by bounded E0 guardrails, no broad permission or later-service acceptance.'},
    'raw_evidence_reused_without_rereview_or_execution': pin(raw_review_path),
    'five_actual_mutants_and_eight_restored': 'The11 producer/oracle blobs are byte-identical to the independently reviewed e1b4 archive. All five causal call-assertion kills, restored8 and officialunion8 retain their exact scope; zero new kill credit.',
    'functional_delta_retained': 'Original7 native failures closed by scoped29/one exact-pair repair; historic321 only qualified historical aggregate, no invented node ledger, summed case credit or old replay.',
    'live_gate': {'session': 53913, 'pid': 47904, 'label': 'P5-E0-FINAL',
                  'process': pin(ARCHIVE / 'gate-P5-E0-FINAL-process.json'),
                  'terminal_result_at_review': gate_result, 'required_for_bounded_final_acceptance': True,
                  'launches': 1, 'replays': 0},
    'remaining': ['Actual final official gate outcome and root bounded guardrail acceptance/publication.'],
    'later_phase_context_not_an_extra_blocker_for_bounded_E0': ['LX-V/B12 and fullPhase5 runtime/entry prerequisites remain open; this does not invent them as additional requirements for these bounded guardrails.'],
    'formal_E0_acceptance': False, 'formal_LX_V_or_B12_or_Phase5_acceptance': False,
    'source_or_git_or_docs_mutations': 0, 'tests_or_native_runs': 0,
}
destination = OUT / 'conditional-eligibility.json'
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'path': str(destination), 'sha256': sha(destination),
                  'preserved_E0_paths': len(bound), 'committed_delta_paths': len(delta), 'gate_terminal': gate_result is not None, 'issues': []}))
