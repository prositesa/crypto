"""Resolve only the measured append conflict, preserving current-main ledger bytes."""
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
working = repo / '.claude/worktrees/fz-codex/pr213-integration'
evidence = repo / '.cache/integration/pr213-20261123'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, raw=False):
    result = subprocess.run(['git', '-C', str(working), *args], check=True, env=env,
                            capture_output=True)
    return result.stdout if raw else result.stdout.decode('utf-8').strip()

assert git('branch', '--show-current') == 'claude/tool-tb-short'
old_head = git('rev-parse', 'HEAD')
main = git('rev-parse', 'MERGE_HEAD')
base = git('merge-base', old_head, main)
assert old_head == 'ed918e6a788e4b7cb883f0c67667586134b50530'
assert git('diff', '--name-only', '--diff-filter=U').splitlines() == ['docs/spec/mistakes-ledger.md']
name = 'docs/spec/mistakes-ledger.md'
base_bytes = git('show', f'{base}:{name}', raw=True)
pr_bytes = git('show', f'{old_head}:{name}', raw=True)
main_bytes = git('show', f'{main}:{name}', raw=True)
before_lines, after_lines = base_bytes.splitlines(keepends=True), pr_bytes.splitlines(keepends=True)
edits = [op for op in difflib.SequenceMatcher(a=before_lines, b=after_lines, autojunk=False).get_opcodes()
         if op[0] != 'equal']
assert len(edits) == 1 and edits[0][0] == 'replace'
_, i, j, k, m = edits[0]
old, new = b''.join(before_lines[i:j]), b''.join(after_lines[k:m])
assert main_bytes.count(old) == 1
resolved = main_bytes.replace(old, new, 1)
assert resolved.replace(new, old, 1) == main_bytes, 'later main ledger bytes changed'
assert resolved.count(b'### ') == main_bytes.count(b'### ')
(working / name).write_bytes(resolved)
git('add', '--', name)
assert not git('diff', '--name-only', '--diff-filter=U')

handoff = working / 'docs/HANDOFF.md'
original_handoff = handoff.read_bytes()
lines = original_handoff.decode('utf-8').splitlines(keepends=True)
for index, line in enumerate(lines):
    if line.startswith('- **') and 'ROOT PR213 CHECKS 20261123' in line:
        lines[index] = (
            '- **ROOT PR213 CHECKS 20261123 / TO CLAUDE 85437152 (Codex session 01a20925, win-naji): '
            'current-main conflict resolved before tests.** '
            f'Ordinary merge of main {main} into existing claude/tool-tb-short (prior head {old_head}). '
            'Only conflict was docs/spec/mistakes-ledger.md: preserve the whole current-main ledger, replacing '
            'exactly the one old giant-traceback paragraph with PR213\'s automated-guard paragraph. '
            'A reversible byte proof and unchanged heading count preserve every later lesson. '
            'The runner and its two tests remain byte-identical to the original PR; all other runtime inputs '
            'are those of current main. Read and ACK Claude\'s full scope/merge message: no tests on old head, '
            'tool-derived affected set plus every measured test importer of scripts/linux_gate.py; '
            'x86 Linux Docker and native trader-test B together, A only if required. '
            'This merge commit is the source to freeze and qualify; exact head/tree, merge parents, '
            'conflict proof and receipt labels go in .cache/integration/pr213-20261123. '
            'No gate or merge acceptance claimed yet. NEXT: pre-gate on this merged head, then qualifying legs.\n'
        )
    if line.startswith('| PR213 runner qualifying checks |'):
        lines[index] = ('| PR213 runner qualifying checks | Codex session 01a20925 / win-naji | '
                        'Current-main ledger conflict resolved with all lessons preserved; '
                        'new merge head awaits exact-source pre-gate and x86/native qualifying legs. |\n')
assert handoff.read_bytes() == original_handoff
with handoff.open('w', encoding='utf-8', newline='') as stream:
    stream.write(''.join(lines))
git('add', '--', 'docs/HANDOFF.md')
changed = set(git('diff', '--name-only', main).splitlines())
assert changed == {'docs/HANDOFF.md', name, 'scripts/linux_gate.py',
                   'tests/unit/scaffold/test_linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py'}, changed
for filename in ('scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate.py',
                 'tests/unit/scaffold/test_linux_gate_router.py'):
    assert (working / filename).read_bytes().replace(b'\r\n', b'\n') == git('show', f'{old_head}:{filename}', raw=True)
git('diff', '--check', main)
git('commit', '-m', 'Merge current main into PR213 and preserve later ledger lessons before qualification')
head = git('rev-parse', 'HEAD')
tree = git('rev-parse', 'HEAD^{tree}')
assert not git('status', '--porcelain')
git('push', 'origin', 'claude/tool-tb-short')
evidence.mkdir(parents=True, exist_ok=True)
proof = {'utc': datetime.now(timezone.utc).isoformat(), 'old_pr_head': old_head, 'main_parent': main,
         'merge_base': base, 'merged_head': head, 'merged_tree': tree,
         'conflicts': [name], 'all_current_main_lessons_preserved': True,
         'main_ledger_sha256': hashlib.sha256(main_bytes).hexdigest(),
         'resolved_ledger_sha256': hashlib.sha256(resolved).hexdigest(),
         'main_heading_count': main_bytes.count(b'### '), 'resolved_heading_count': resolved.count(b'### '),
         'old_head_test_execution': 'UNRUN; only affected-set preparation existed',
         'python_files_identical_to_original_pr': True, 'changed_vs_main': sorted(changed)}
(evidence / 'integration.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
(evidence / 'main-ledger-before.md').write_bytes(main_bytes)
(evidence / 'resolved-ledger.md').write_bytes(resolved)
print(json.dumps({'merged_head': head, 'main_parent': main, 'changed': sorted(changed)}, indent=2))
