from pathlib import Path
import hashlib
import json
import subprocess
root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root/'.cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-claims-v2'
assert not out.exists()
out.mkdir()
paths = ['tests/architecture/rules/scope.py', 'tests/architecture/test_tripwires.py', 'tests/unit/boundary/test_scope_rule.py', 'pyproject.toml', 'tests/architecture/rules/contracts.py']
preimages = {n: hashlib.sha256((tree/n).read_bytes()).hexdigest() for n in paths}
def git(t, *a):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=t, text=True, encoding='utf-8').strip()
updates = []
for number, t in enumerate((tree, root)):
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    hand = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    at = hand.index('|---|---|---|\n', hand.index('## Work board ('))+len('|---|---|---|\n')
    assert '| Linux L6 functional scope and import contracts |' not in hand
    row = '| Linux L6 functional scope and import contracts | win-naji; Codex01a16a93 ROOT; codex/linux-runtime-reconciliation | CLAIMED exact5 scope.py/test_tripwires.py/tests-unit-boundary-test_scope_rule.py/pyproject.toml/contracts.py, listed functional-metadata-claims receipt. Source AFTER successfulsync: only authorized one-row fileformat CRED grant, AEAD/HKDF import fences and independent pins. Generic scanner/unrelated grants/financial rules/old Windows fences unchanged. |\n'
    hand = hand[:at]+row+hand[at:]
    a = hand.index('## Now (')
    b = hand.index('## Work board (', a)
    now = hand[a:b]
    marker = '- **Phase4 is CLOSED/published/merged PR9 bcdf167c2.**'
    addition = ('- **ROOT exact5 functional metadata paths are now CLAIMED** on the board; source only\n'
                '  after successfulsync. Only authorized fileformat CRED row, AEAD/HKDF fences and\n'
                '  independent pins; generic scanner/unrelated grants unchanged. KR4 format12 remains\n'
                '  cached: the preimage guard refused a moving errors dependency before any source\n'
                '  write. Wait for coherent sealed owner4/errors ABI, then apply both components once.\n'
                '  Existing shared Claude memory was updated in place to aff67f14 after PR17.\n')
    assert now.count(marker) == 1
    hand = hand[:a]+now.replace(marker, addition+marker, 1)+hand[b:]
    assert p.read_bytes() == raw
    p.write_text(hand, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: claim Linux vault architecture integration and retain source freeze'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
receipt = {'updates': updates, 'paths': preimages, 'source_release': 'WAIT_SUCCESSFUL_SYNC', 'foundation_source_applied': False, 'reason': 'Moving errors dependency refused before any source write; awaiting coherent sealed owner4 ABI.', 'native': 0}
(out/'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(receipt), flush=True)
