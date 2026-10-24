from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024/linux-runtime-reconciliation'
out = base/'platform-docs-checkpoint'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=t, text=True, encoding='utf-8').strip()
assert git(tree, 'rev-parse', 'HEAD') == '5f98b0fb9faefd57514987591708681aa41196e7'
assert git(root, 'rev-parse', 'HEAD') == 'b4e88a1a330d99c0c42f01f950d6ef197a6ea2e2'
recs = json.loads((base/'reference-candidate-v4/source-ready.json').read_text(encoding='utf-8'))['records']
secondary = json.loads((root/'.cache/continuation-20261024/windows-runtime-doc-audit/secondary-reconciliation-proposal/v3/source-ready.json').read_text())
for pins in secondary['source_pins']:
    recs.append({'path': pins['path'], 'after_sha256': pins['candidate_sha256']})
recs.append({'path': 'pyproject.toml', 'after_sha256': '4a8dfab9f6a3168ae3262de377bc47a21c18ce01ef92a0656fccef37dbb5e683'})
for rec in recs:
    assert sha(tree/rec['path']) == rec['after_sha256'], rec['path']
security = tree/'docs/SECURITY.md'
raw = security.read_bytes()
(out/'SECURITY.before-whitespace.md').write_bytes(raw)
text = raw.decode('utf-8')
old = '**Historical platform record (old same-Windows-user residual; current Linux compromise risk is bounded by the actually established custody/profile boundary)** \n'
new = old.replace('** \n', '**\n')
assert text.count(old) == 1
security.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
for rec in recs:
    if rec['path'] == 'docs/SECURITY.md':
        rec['after_sha256'] = sha(security)
        rec['ROOT_post_peer_delta'] = 'Exactly one trailing space removed from a standalone historical-label line; no prose/section/policy change.'
hand_task = (tree/'docs/HANDOFF.md').read_text(encoding='utf-8')
assert 'ROOT14final05018c31 / peer971fd1c9' in hand_task
p = root/'docs/HANDOFF.md'
raw = p.read_bytes()
text = raw.decode('utf-8')
(out/'canonical.HANDOFF.before.md').write_bytes(raw)
for a_marker, b_marker in [('## ملخص للمستخدم', '## Now ('), ('## Now (', '## Work board (')]:
    a = text.index(a_marker)
    b = text.index(b_marker, a+len(a_marker))
    source_a = hand_task.index(a_marker)
    source_b = hand_task.index(b_marker, source_a+len(a_marker))
    text = text[:a]+hand_task[source_a:source_b]+text[b:]
tasks = ['Linux platform reference reconciliation', 'Linux runtime import-contract guidance', 'Linux runtime secondary documentation', 'Linux-only runtime reconciliation (Windows remnants)', 'Linux L6 CORE format/key reuse (A3)', 'Linux L6 public transaction owner (A3)']
lines = text.splitlines()
for task in tasks:
    row = next(s for s in hand_task.splitlines() if s.startswith('| '+task+' |'))
    matches = [i for i, line in enumerate(lines) if line.startswith('| '+task+' |')]
    assert len(matches) == 1
    parts = lines[matches[0]].split('|')
    parts[3] = row.split('|')[3]
    lines[matches[0]] = '|'.join(parts)
assert p.read_bytes() == raw
p.write_text('\n'.join(lines)+'\n', encoding='utf-8', newline='\n')
updates = []
for t in (tree, root):
    paths = [*[r['path'] for r in recs], 'docs/HANDOFF.md'] if t == tree else ['docs/HANDOFF.md']
    actual = set(git(t, 'diff', '--name-only').splitlines())
    assert actual == set(paths), (str(t), actual ^ set(paths))
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: reconcile remaining Windows runtime references with Linux router target'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
runtime_diffs = git(tree, 'diff', '--name-only', 'origin/main...HEAD', '--', 'src')
assert not runtime_diffs, runtime_diffs
result = {'updates': updates, 'applied_paths': recs, 'independent_peer': '971fd1c9d041ca555835259430852c7d892f871303aab1249a71325c34795096', 'root_delta': 'one trailing space only after peer; diff --check now passes', 'all_runtime_source_exact_origin_main': True, 'functional_tests_or_replays': 0, 'publication': 'PENDING_PR', 'runtime_migration': 'OPEN'}
(out/'receipt.json').write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print(json.dumps({'updates': updates, 'paths': len(recs), 'all_runtime_source_exact_origin_main': True, 'publication': 'PENDING_PR'}), flush=True)
