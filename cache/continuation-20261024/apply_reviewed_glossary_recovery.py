from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/gate-closure-180/glossary'
path = tree / 'docs/GLOSSARY.md'
candidate = (out / 'candidate.md').read_bytes()
review = out / 'independent-union-review.json'
assert hashlib.sha256(review.read_bytes()).hexdigest() == '6db41062cd0cb1751455c9c0dcd089c1927394c0d4ee97f9e75e5cc8a74b7e8a'
assert hashlib.sha256(candidate).hexdigest() == '1a7e75acebd49be1786a0d7e0e694e41bdf5fa4ed749772fc62f62725dba40e8'
assert hashlib.sha256(path.read_bytes()).hexdigest() == '41a0c983cfe271a7c1fbdc392bd4ed0e77d261e0ddc359bdc1a26913d2d91e51'
path.write_bytes(candidate)
assert path.read_bytes() == candidate
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration' and not git('diff', '--cached', '--name-only')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/GLOSSARY.md'], cwd=tree, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/GLOSSARY.md'
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = out / 'commit-message.txt'
message.write_text('docs: recover complete glossary and retain both branch additions\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
blob = subprocess.check_output(['git', 'show', head + ':docs/GLOSSARY.md'], cwd=tree)
assert blob == candidate
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
record = {'head': head, 'glossary_sha256': hashlib.sha256(candidate).hexdigest(),
          'both_complete_parent_versions_retained': True, 'independent_review_closed': True,
          'source_files_changed': ['docs/GLOSSARY.md'], 'native122_pending': True, 'main_merged': False}
(out / 'source-commit.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
