"""Preserve actual RED and qualify only the corrected constructor expectation."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = root / '.cache/p5-closure-20261123/legacy-guard-collection-20261124'
qual = canon / '.cache/integration/qualifications/P5-GUARD-COLLECTION-77a9-B-20261124/result.json'
result = json.loads(qual.read_text(encoding='utf-8'))
assert result['status'] == 'RED' and result['head'] == '77a9d7ce9aa6a73693b261b878c0c4d6d880d612'
assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and result['worktree_removed']
saved = Path(result['archive'])
assert hashlib.sha256(saved.read_bytes()).hexdigest() == result['archive_sha256']
(area / 'original-qualifying-red-77a9.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('guard', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
path = Path('tests/unit/risk/test_paper_guard_source.py')
original = guard.runner(['git', '-C', str(root), 'show', '77a9d7ce9aa6a73693b261b878c0c4d6d880d612:' + path.as_posix()]).stdout
candidate = (root / path).read_bytes()
before, after = ast.parse(original), ast.parse(candidate)
def defs(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
b, a = defs(before), defs(after)
assert set(a) == set(b) and len(a) == 39
changed = [name for name in a if ast.dump(a[name]) != ast.dump(b[name])]
assert changed == ['test_generic_pending_genesis_public_dto_and_hash_never_register_guard_authority']
old = '    with pytest.raises(TypeError):\n        guard.PaperGuardOwner(world.repo, RiskBook.PAPER)'
new = '    unregistered = guard.PaperGuardOwner(world.repo, RiskBook.PAPER)\n    with pytest.raises(guard.PaperGuardUnavailable, match="no registration"):\n        unregistered.capture()\n    assert world.repo._paper_guards[RiskBook.PAPER] is fixed'
assert original.decode().replace(old, new).encode() == candidate
proof = dict(status='ONE_OBSOLETE_CONSTRUCTOR_ASSERTION_TO_REAL_UNREGISTERED_READ_REFUSAL',
    product_modified=False, changed=changed, unchanged_definitions=38,
    sha256=hashlib.sha256(candidate).hexdigest(), original_red_archive=result['archive_sha256'])
(area / 'constructor-source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')

commands = [[str(canon / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', '--stdin-filename', path.as_posix(), '-'],
            [str(canon / '.venv/Scripts/ruff.exe'), 'format', '--check', '--diff', '--no-cache', '--stdin-filename', path.as_posix(), '-'],
            [str(canon / '.venv/Scripts/python.exe'), '-I', '-X', 'utf8', '-m', 'mypy', '--strict', '--cache-dir',
             str(canon / '.cache/integration/pregate-cache/p5-legacy-guard-constructor-20261124'), path.as_posix()]]
logs = []
for i, argv in enumerate(commands):
    r = subprocess.run(argv, input=candidate if i < 2 else None, cwd=root, capture_output=True)
    logs.append(dict(argv=argv, exit=r.returncode, stdout=r.stdout.decode('utf-8', 'replace'), stderr=r.stderr.decode('utf-8', 'replace')))
    (area / 'constructor-static.json').write_text(json.dumps(logs, indent=2) + '\n', encoding='utf-8')
    r.check_returncode()

path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
lines = text.splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:**')]
lines[index] = ('- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:** Actual full affected shared qualification77a9/base82e5 passed collection/static/fence0/A[] and ran all71:70PASS/1RED2.10s, obsolete direct PaperGuardOwner TypeError expectation505c2dfe. Original bb4998597c4c914a22dc270b2b59eb097cb60c647975b7f8b0a756ddc1c75235 clean/unchanged/archiveSHA/frozen removal verified. Current constructor lawfully makes an unregistered facade; capture/snapshot/facts still require real registration. Correct ONLY that assertion to actual unregistered.capture refusal and unchanged canonical repository owner/root, preserving every remaining assertion. All38 other definitions byte/AST held; source proof constructor-source-proof.json, Ruff-stdin/format/fresh strictMypy1 GREEN. Shared next affected B still required, no A/native needed for this test delta. Three retired repr subjects/fake donor test stay retired; all real math/money/freshness/copy/lifecycle guards held. No product/clock/limit/skip changes; Core and P6 leases disjoint, phaseOPEN.\n')
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
path = root / 'docs/spec/mistakes-ledger.md'
text = path.read_text(encoding='utf-8')
text += ('\n\n### 2026-11-24 Constructor availability is not installed financial authority\n\nThe first repaired guard module actually collected and ran71 cases on exact77a9:70PASS/1FAIL2.10s, fingerprint505c2dfe, clean unchanged archivebb499859. The surviving old test still required PaperGuardOwner(repository, PAPER) itself to raise TypeError, although current constructor only stores the legitimate owner/book and static positions; it neither registers nor publishes anything. Real capture/snapshot/facts reject missing registration. Root read these methods and changed only that obsolete constructor expectation to the real unregistered.capture refusal, keeping the original repository owner, root, hash, no-authority and every other assertion unchanged. No production constructor fence restored. All38 other definitions held; static GREEN, runtime successor pending. Lesson: test refusal at the actual financial read/registration boundary; merely constructing a lawful unregistered facade grants no authority and need not be prohibited. Original RED is preserved, never called GREEN.\n')
path.write_text(text, encoding='utf-8', newline='\n')
path = root / 'docs/spec/lessons.md'
text = path.read_text(encoding='utf-8')
text += ('\n- Unregistered facades (2026-11-24): a lawful constructor can return an unregistered facade without publishing source authority. Keep the actual registration/capture/facts refusal and unchanged canonical owner/root assertions; do not restore a canceled constructor fence to satisfy an old TypeError expectation.\n')
path.write_text(text, encoding='utf-8', newline='\n')
commit = module('commit', canon / '_wf/codex-01a20b61/checked_commit.py')
commit.pipeline(root, 'test: assert missing guard registration at the read boundary',
    ['tests/unit/risk/test_paper_guard_source.py', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/lessons.md'],
    'HEAD:claude/p5-path-merge', guard.runner, expected_head='77a9d7ce9aa6a73693b261b878c0c4d6d880d612')
head = guard.git(root, 'rev-parse', 'HEAD')
assert not guard.git(root, 'status', '--porcelain')
print(json.dumps(dict(status='CLEAN_PUSHED_STATIC_GREEN', head=head, runtime='UNRUN')))
