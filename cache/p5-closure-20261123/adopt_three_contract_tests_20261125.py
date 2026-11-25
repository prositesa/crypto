from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/p5-continuity-20261124'
PACKET = AREA / 'current-A3-contract-tests-20261125/core'
BASE = '9c614fce2f3dd4319f690b6e49d44a4327081050'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

g = module('a3_adopt_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('a3_adopt_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
before = g.git(ROOT, 'rev-parse', 'HEAD')
assert before == '0b190d9546fff5388da27a5152d1fb089bbb12e9'
assert not g.git(ROOT, 'status', '--porcelain')
assert not g.git(ROOT, 'diff', BASE, before, '--', 'src', 'scripts', 'tests')
manifest_raw = (PACKET / 'final-delivery.json').read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest() == '331c6576e20205ea208f4a1bc6352995a41b13d86a6b2e45eecc5a0333c95093'
manifest = json.loads(manifest_raw)
assert manifest['base'] == BASE
assert hashlib.sha256((PACKET / 'source-proof.json').read_bytes()).hexdigest() == manifest['proof_sha256']
allowed = {
    'tests/unit/service/test_native_paper_market_delivery.py': {'test_terminal_delivery_full_rollback_keeps_cursor_and_operation_debt', 'test_cancelled_market_observer_keeps_loan_until_real_child_finally'},
    'tests/unit/service/test_native_paper_receiver_reads.py': {'test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget'},
}
expected = {
    'test_native_paper_market_delivery': 'eb8db1f2e1a0b48a2092b902656ba257e703367fe8828570cc1a0155856b58cd',
    'test_native_paper_receiver_reads': '548b5dbd58508e399b64827c498c18110e12b59a52ecf58a60d8d9fc50c246be',
}
pending = []
for name, functions in allowed.items():
    path = ROOT / name
    stem = path.stem
    original = (PACKET / (stem + '.original.py')).read_bytes()
    candidate = (PACKET / (stem + '.candidate.py')).read_bytes()
    assert path.read_bytes() == original
    assert g.runner(['git', '-C', str(ROOT), 'show', BASE + ':' + name]).stdout == original
    assert hashlib.sha256(candidate).hexdigest() == expected[stem]
    old_tree, new_tree = ast.parse(original), ast.parse(candidate)
    for tree in (old_tree, new_tree):
        found = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in functions}
        assert found == functions
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in functions:
                node.body = []
    assert ast.dump(old_tree, include_attributes=False) == ast.dump(new_tree, include_attributes=False)
    pending.append((name, original, candidate))
assert set(manifest['proposed_paths']) == set(allowed)
for name, original, candidate in pending:
    path = ROOT / name
    assert path.read_bytes() == original
    path.write_bytes(candidate)

status = 'Current9c qualifyingA276PASS3FAIL/archive84a5240a preserved. All three actual reached failures traced to obsolete test expectations against measured current contracts. Adopt exact two-file/three-body packet331c6576: SQLite rollback retains original error in actual protection failure custody and unchanged cursor/no receipt, physically joined MARKET resources retire; trigger drop alone must permit genuine durable retry. Cancellation keeps loan/exact child alive until original finally, then checks same typed revoked error/custody, no ACK/cursor movement and actual physical retirement. Receiver terminal follows independent pre-write debt/Q completion oracle with fresh census/no reasons. Outside three definitions/all signatures/imports/helpers/other test bytes held; product src/scripts unchanged. Direct static02 GREEN2 preparation only; original static01 errors retained. Changed official fullpregate/tool-selected A/B and integrated review delta now pending. Full9c B77 session81255 remains running; native original FILL retry prepared in NB2 after pre-test BUSY archive74525ece/own cleanup; recorder holder must actually terminate/clean before dispatch. Original5s/SYSTEM6s and all18/fullhardening/mutations/verifiedmerge/release/deploy OPEN.'
path = ROOT / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **Current P5 source:**': '- **Current P5 source:** ' + status + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Current A3 contract-bound test-only repair adopted/331c6576; actual gates pending. Prior9c sourceC0/static0 retained, fullB77 running. Original native retry prepared awaiting actual recorder holder cleanup. All18/fullhardening/mutations/merge/release/deploy OPEN. |\n',
    '| P5-CURRENT-A3-REPAIR-20261125 |': '| P5-CURRENT-A3-REPAIR-20261125 | Root Codex01a20925 / win-naji; Core CACHE author returned clean | Adopted two files/three bodies from packet331c6576, whole outside/signatures held, product unchanged. Root direct contract/delta review complete; changed official scope/runtime and integrated delta review pending. No native/phase acceptance. |\n',
}
for prefix, text in replacements.items():
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[index] = text
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (')]
rows[index] = 'Current checkpoint (2026-11-25): ' + status + '\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/spec/mistakes-ledger.md'
raw = path.read_bytes()
entry = '\n\n### P5-PHYSICAL-RETIREMENT-VS-DURABLE-DELIVERY-20261125\n\nActual qualifying A on9c614f failed three genuine cases (276PASS3FAIL, archive84a5240a). Two expected economic issued/failure debt or a context-close UNRETIRED error after the real child/barrier/loan finally had already completed; the third hardcoded HELD despite independently proven empty remaining debt. This confused physical resource ownership with the durable unconsumed delivery. Test-only repair retains original SQLite ABORT, cursor/no receipt and all real loan/exclusivity/Writer/money assertions; it additionally proves original error custody, actual joined cleanup and durable retry after removing only the abort trigger. READY/HELD comes from independent pre-write debts minus genuine committed completions with fresh final census. Source/protection deadlines unchanged. The integration regression assertions are the automated guard. Direct static02 preparation GREEN2, original static01 Ruff/type failures preserved; authoritative changed runtime pending, never relabeled GREEN.\n'
assert '### P5-PHYSICAL-RETIREMENT-VS-DURABLE-DELIVERY-20261125' not in raw.decode('utf-8')
path.write_bytes(raw + entry.encode('utf-8'))
files = [*allowed, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
c.pipeline(ROOT, 'test: distinguish durable delivery from retired physical loans', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert set(g.git(ROOT, 'diff', '--name-only', BASE, head, '--', '.', ':(exclude)docs/**').splitlines()) == set(allowed)
proof = {'base':BASE,'head':head,'before':before,'clean':not g.git(ROOT,'status','--porcelain'),'paths':[{'path':name,'sha256':hashlib.sha256(candidate).hexdigest()} for name, original, candidate in pending],'product_src_scripts_unchanged':True,'only_three_test_bodies_changed':True,'manifest_sha256':hashlib.sha256(manifest_raw).hexdigest(),'direct_review':'Root actual production contract/source-proof and exact candidate delta reviewed; no weaker debt/FULL/child/cancellation authority','independent_review':'Current product9c C042391 retained; changed test-only integration delta to be associated separately','runtime':False}
(AREA / 'current-A3-contract-tests-20261125/source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
path = AREA / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head,p5_current_root_code_head=head,p5_three_contract_tests_union=proof,p5_current_block='Actual A3 test-only repair adopted; current changed PG/runtime pending while prior9c B77 completes',next='Run exact newhead full official pregate against9c, then its tool-selected changed legs; SAME final review only changed3test-body delta, reuse previous product C0. Poll old B81255; actual native holder cleanup precedes original prepared NB2 run.',updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'paths':len(allowed),'only_three_test_bodies_changed':True,'product_unchanged':True,'runtime':False}))
