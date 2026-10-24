from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root / '.cache/continuation-20261024/linux-runtime-reconciliation/transaction-and-metadata-claims'
assert not out.exists()
out.mkdir()
def git(t, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=t, text=True, encoding='utf-8').strip()
paths = ['src/trader/admin/vault/filevault.py', 'src/trader/admin/vault/errors.py', 'tests/unit/vault/test_file_vault_io.py', 'tests/unit/vault/test_vault_states.py']
preimages = {}
for name in [*paths, 'pyproject.toml']:
    p = tree / name
    preimages[name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
assert preimages[paths[1]] == 'ef412390d06e43cb4af8c6a652c9f89dca58d8d64ac487b582abb91dd99c1100'
updates = []
for number, t in enumerate((tree, root)):
    p = t / 'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out / f'{number}.HANDOFF.before.md').write_bytes(raw)
    old = '  handoff_audit publicFileVault owner/errors/IOstates ABI proposal is CACHEONLY pendingclaim.\n  ROOTowns Git/sharedmetadata/pyproject/L6scope+CLI/processguard planning; sourceclaims next.\n'
    new = ('  KR4 exact12 and MV exact3 source RELEASED after canonical sync18172 EXIT0/up4/conflicts0.\n'
           '  handoff_audit now CLAIMS exact4 publicFileVault/errors/IOstates paths, proposalb609e238.\n'
           '  ROOT approved Clock+25ms boundedEvent waits under the unchanged5s contention deadline;\n'
           '  restore uses only authenticated source/current/managed generation maxima+1, refuses\n'
           '  overflow/invalid managed entries, and makes no latest/antirollback guarantee. Fixed\n'
           '  uncertain/committed-cleanup errors preserve publication facts without return-ABI change.\n'
           '  ROOT now CLAIMS pyproject display-name/guidance-only correction; all contract semantics\n'
           '  unchanged. CLI/process_guard/contracts/scope source needs separate exact claims.\n')
    assert text.count(old) == 1
    text = text.replace(old, new, 1)
    oldnext = ('- **NEXT:** sync these claims; MVcorrects3secondarydocs and KR4implements12recoveredformat/key\n'
               '  paths. ROOTclaims owner/CLI exactpaths afterABI, reviewsdocs/source, publishescorrected\n'
               '  documents and runs meaningfulfocusedLinux/ARM gates only on changedcode. No runtime migration\n'
               '  completion claim until realFileVault/CLI and all applicable acceptance evidence pass.\n')
    newnext = ('- **NEXT:** sync the new4+1 claims before source release. MVcorrects3secondarydocs and KR4\n'
               '  implements12recoveredformat/key paths; ROOTreviews and publishes corrected documents,\n'
               '  then coordinates actualFileVault/CLI and meaningful changed-code Linux/ARM evidence.\n'
               '  No runtime migration completion claim before all applicable acceptance passes.\n')
    assert oldnext in text
    text = text.replace(oldnext, newnext, 1)
    at = text.index('|---|---|---|\n', text.index('## Work board (')) + len('|---|---|---|\n')
    rows = ('| Linux L6 public transaction owner (A3) | win-naji; Codex01a16a93 ROOT / handoff_audit; codex/linux-runtime-reconciliation | CLAIMED exact4 filevault.py/errors.py/test_file_vault_io.py/test_vault_states.py; proposalb609e238, source AFTER successfulsync. Reuse retained authenticated-reader/privateatomic kernels, real5s flock owner, CRUD/init/rotation/prev+10backups/restore. Approved currentNow operational semantics; no fullL6/L7/ARM credit. |\n'
            '| Linux runtime import-contract guidance | win-naji; Codex01a16a93 ROOT; codex/linux-runtime-reconciliation | CLAIMED pyproject.toml only, exact legacy Windows display-name/guidance correction aftersuccessfulsync. IDs/types/source/forbidden modules/options unchanged; legacy module bans remain. No CRED grant or import-contract weakening. |\n')
    assert '| Linux L6 public transaction owner (A3) |' not in text
    text = text[:at] + rows + text[at:]
    assert p.read_bytes() == raw
    p.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: claim Linux vault transaction owner and platform guidance'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
receipt = {'updates': updates, 'owner_paths': paths, 'root_paths': ['pyproject.toml'], 'preimages': preimages, 'source_release': 'WAIT_SUCCESSFUL_SYNC', 'native_tests': 0}
(out / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(receipt), flush=True)
