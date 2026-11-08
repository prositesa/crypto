from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-actor')
HEAD = '0679bed9b81352ae99380a08be16927c17844cfe'
BASE = '33a889fa2e5cc26dab8f65933392667fa8deed47'


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


frozen = json.loads((Q / 'FROZEN.json').read_text(encoding='utf-8'))
proof = (Q / 'SOURCE_PROOF.json').read_bytes()
assert sha(proof) == frozen['proof_sha256']
changed = git('diff', '--name-only', BASE, HEAD).decode().splitlines()
source_path = 'src/trader/sys/service/paper_entry.py'
test_path = 'tests/unit/service/test_native_paper_entry_admission.py'
assert set(changed) == {source_path, test_path, 'AGENTS.md', 'docs/HANDOFF.md'}, changed
for path, digest in frozen['files'].items():
    assert sha(git('show', HEAD + ':' + path)) == digest, path
source = git('show', HEAD + ':' + source_path)
tests = git('show', HEAD + ':' + test_path)
tree = ast.parse(source.decode('utf-8'))
test_tree = ast.parse(tests.decode('utf-8'))
cases = {}
for node in test_tree.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert ast.literal_eval(decorator.args[0]) != 'request'
            count *= len(ast.literal_eval(decorator.args[1]))
    cases[test_path + '::' + node.name] = count
assert sum(cases.values()) == 7
dependency_paths = [
    'src/trader/risk/engine.py', 'src/trader/risk/paper_prepared.py',
    'src/trader/sys/service/paper_entry_publication.py',
    'src/trader/sys/service/paper_plans.py',
]
dependencies = {}
for path in dependency_paths:
    blob = git('show', HEAD + ':' + path)
    assert blob == git('show', BASE + ':' + path)
    dependencies[path] = {'sha256': sha(blob), 'unchanged_to_base': True}
packet = {
    'status': 'CLOSED0_SOURCE_ONLY',
    'grade': 'NONAUTHOR_WHOLE_NEW_MODULE_AND_WHOLE_TEST_REVIEW_NO_EXECUTION',
    'reviewer': '/root/recon_takeover', 'utc': datetime.now(timezone.utc).isoformat(),
    'head': HEAD, 'base': BASE, 'source_sha256': sha(source), 'test_sha256': sha(tests),
    'source_proof_sha256': sha(proof),
    'independent_delta': {'changed_paths': changed, 'all_old_tracked_product_and_test_blobs_unchanged': True, 'literal_cases': cases, 'expected_cases': 7},
    'original_dependencies_read_and_pinned': dependencies,
    'reviewed_contracts': [
        'Admission constructor requires completed original publication registry plus defining publication owner, genuine Runtime storage/loop/started repository and exact Risk/plans association. No typed DATA or detached prepared lease substitutes for completed publication.',
        'Actual original RiskEngine.prepare_paper_entry context is entered and yielded in the SAME current Task. Its original retained receipt, book admission, immutable deadline and prepared lease are retained; no new risk evaluation/refusal audit is introduced.',
        'New admitted views exist only in the original issued weak registry and verify same current Task, actual prepared capture, Runtime/Risk/repository association and current root/deadline before reads or commit. Returned approval is DATA copied through the original strict model helper.',
        'Async commit authenticates original Engine and its exact admission association. Attempted is set before the first publication await; cancellation/exception cannot retry the same admitted context.',
        'Only captured original NativePaperEntryPublication.commit_async performs the publication; defining class surfaces and completed owner associations are checked first. Original final-stage/loan/Store physical receipt checks remain in the unchanged publisher/repository.',
        'Synchronous commit always refuses. Context finally retires only its view while original RiskEngine context releases original book admission/prepared lease. close marks the actual issued admission closed, and subsequent views/attempts fail closed. No physical unknown outcome is asserted successful or cleared here.',
        'All four new owned holder/public classes have defining surfaces before corresponding registry/field operations and constructors; complete registered owner/lease identities remain required. No review expansion into unrelated hypothetical Python mutation paths.',
    ],
    'whole_test_disposition': 'Seven bounded origin/refusal cases with zero-getter/unissued context or real Runtime/prepared refusal. None claims an approved issued admission, financial FULL, actor or native availability positive.',
    'new_actionable_findings': [],
    'evidence_limits': {
        'current_static': 'PG18337 was running when review assigned; Root qualifies its actual terminal identity separately.',
        'native': 'ALL7_UNRUN_ON_REVIEWED_SOURCE',
        'not_closed': [
            'Genuine retained approved ENTRY and ADD admission/actor positives.',
            'Concrete PAPER native machine/journal/TX2/O2/SENT/recovery and final approved actor binding.',
            'Borrowed Source read deadline, pre-plan current observation refresh and current G1/S9/ACTIVE/Clock unions.',
            'Physical cancellation/disposal receiver controls and affected architecture/hardening/full gates.',
            'Actual default factory, verified integration/merge, required deployment/release and whole Phase5/Phase6 acceptance.',
        ],
    },
    'reviewer_actions': {'Root_files_edited': False, 'product_or_test_imports': False, 'tests_or_native_Docker_router_executed': False, 'shared_inbox_ACK': False},
}
out = Q / 'RECON_ADMISSION_SOURCE_REVIEW.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes())}, indent=2))
