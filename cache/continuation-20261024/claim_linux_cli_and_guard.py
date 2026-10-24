from pathlib import Path
import hashlib
import json
import subprocess
root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024'
out = base/'linux-runtime-reconciliation/cli-and-guard-claims'
assert not out.exists()
out.mkdir()
source = base/'windows-runtime-audit/linux-vault-recovery/cli-integration-proposal/proposal.json'
assert hashlib.sha256(source.read_bytes()).hexdigest() == 'ce3f2117a6ff680a9c4835cf31ed8c840cdf7552974bbe9bc1e3ad8799d360ee'
proposal = json.loads(source.read_text(encoding='utf-8'))
cli = proposal['proposed_ROOT_cli_claim_exact_15_paths']
guard = proposal['ROOT_existing_process_guard_2_paths_separate_from_backend_owners']
assert len(cli) == 15 and len(guard) == 2
preimages = {}
for record in [*cli, *guard]:
    name = record['path']
    p = tree/name
    pre = record['preimage']
    assert p.exists() == pre['exists'], name
    digest = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    if digest is not None:
        assert digest == pre['sha256'], name
    preimages[name] = digest
def git(t, *a):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=t, text=True, encoding='utf-8').strip()
updates = []
for number, t in enumerate((tree, root)):
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    a = text.index('## Now (')
    b = text.index('## Work board (', a)
    now = text[a:b]
    point = '- **Phase4 is CLOSED/published/merged PR9 bcdf167c2.**'
    assert now.count(point) == 1
    addition = ('- **Actual CLI integration is now CLAIMED:** MV exact15 paths from proposalce3f2117,\n'
                '  ROOT exact2 process_guard/test_process_guard paths. Source AFTER successfulsync.\n'
                '  Both secret-capable composition branches call guard_process first before protected\n'
                '  backend imports/key intake. Public market/risk dispatch stays cold with no Vault\n'
                '  imports; guard-first means before any secret, not importing Vault on public routes.\n'
                '  Native FileVault/FileKeys plus one registered Masker, FIFO fd only/no env/no fallback;\n'
                '  old argument/exit/zero-request/private-export controls preserved. Public writer3\n'
                '  bounded review findings require minimal v2 repairs before application. FullL6/L7,\n'
                '  init--replace archive, custody/export and actual Linux/ARM acceptance remain OPEN.\n')
    text = text[:a]+now.replace(point, addition+point, 1)+text[b:]
    at = text.index('|---|---|---|\n', text.index('## Work board ('))+len('|---|---|---|\n')
    rows = ('| Linux CLI native vault integration | win-naji; Codex01a16a93 ROOT / mv14c_review; codex/linux-runtime-reconciliation | CLAIMED exact15 paths/proposalce3f2117/cli-and-guard-claims receipt. Source AFTER successfulsync; cache-only implementation may proceed. Lazy real Linux factory +7vault verbs +old controls; no Vault module on public market/risk routes, shared native masker, FIFO key intake/no env/no Windows fallback. No fullL6/backend/deployment acceptance. |\n'
            '| Linux process memory guard | win-naji; Codex01a16a93 ROOT; codex/linux-runtime-reconciliation | CLAIMED ONLY new src/trader/admin/vault/process_guard.py and tests/unit/vault/test_process_guard.py aftersuccessfulsync. Native PR_SET_DUMPABLE0/RLIMIT_CORE0/umask077 before secrets in both protected roots; fixed safe failure, actual subprocess proof. Public routes remain Vault-cold; no host pytest process setting changes or unsupported-platform fallback. |\n')
    assert '| Linux CLI native vault integration |' not in text
    text = text[:at]+rows+text[at:]
    assert p.read_bytes() == raw
    p.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: claim real Linux CLI integration and process secret guard'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
receipt = {'updates': updates, 'cli_paths': [r['path'] for r in cli], 'guard_paths': [r['path'] for r in guard], 'preimages': preimages, 'source_release': 'WAIT_SUCCESSFUL_SYNC', 'native': 0, 'composition_clarification': 'Guard first before secrets in both protected roots; public routes remain Vault-cold.'}
(out/'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(receipt), flush=True)
