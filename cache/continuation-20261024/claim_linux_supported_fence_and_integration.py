from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024/linux-runtime-reconciliation'
out = base/'supported-fence-and-integration-claims'
assert not out.exists()
out.mkdir()
proposal = base/'functional-metadata-candidate/proof/kr4-supported-seam-proposal.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest() == '5eff685c7bf9f5402decc594477fc0968b23390741881ebee88c7057518d6ba8'
seam = ['tests/architecture/rules/vault_crypto.py','tests/architecture/rules/linter.py','tests/architecture/test_import_contracts.py']
integration = ['tests/unit/vault/test_vault_contract.py','tests/unit/vault/test_static_rules.py','tests/unit/vault/test_no_secret_leak.py','tests/unit/ctl/test_real_wiring.py','tests/unit/vault/test_private_half.py','tests/unit/vault/test_keypairs_rsa.py','src/trader/admin/vault/keypairs.py','src/trader/admin/vault/secret.py']
def git(t,*a):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
preimages = {n:hashlib.sha256((tree/n).read_bytes()).hexdigest() if (tree/n).exists() else None for n in seam+integration}
updates = []
for number,t in enumerate((tree,root)):
    assert not git(t,'status','--porcelain')
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    a = text.index('## Now (')
    b = text.index('## Work board (',a)
    now = text[a:b]
    note = ('- **Additional exact source claims, source AFTER successful sync:** supported-seam proposal\n'
            '  5eff685c adds3 paths vault_crypto.py/linter.py/test_import_contracts.py to ROOT metadata\n'
            '  ownership (author KR4). Retain old native AR-B-01-VAULT Windows contract/fixture EXACT;\n'
            '  add separate AR-B-01-VAULT-PRIMITIVES with the same13 core scopes/exact2 dot-prefixes,\n'
            '  supported AST Contract API, fail-closed setup and independent ciphers/KDF controls.\n'
            '  No broad root cryptography ban, import ignores, raw-scope changes or plugin-origin fallback.\n'
            '  ROOT also claims exact8 L6 integration/docs paths listed in supported-fence-and-\n'
            '  integration-claims/receipt.json: file-backed existing contract/private-half/RSA/no-leak,\n'
            '  every locked state with zero signed requests, static file/AEAD guards and2 docstrings.\n'
            '  Old assertions and Windows backend controls remain until legitimate L7 removal.\n'
            '  New CORE file fixtures use native gate tmp_path under existing /scratch/basetemp;\n'
            '  uid1000/mode0700 checks stay, no chmod of ancestors or weakened production permissions.\n')
    assert 'Additional exact source claims, source AFTER successful sync' not in now
    text = text[:a]+now.replace('- **NEXT:**',note+'- **NEXT:**',1)+text[b:]
    marker = '|---|---|\n'
    assert text.count(marker) >= 1
    rows = ('| Linux supported primitive import fence | win-naji; Codex01a16a93 ROOT / kr4_review; codex/linux-runtime-reconciliation | CLAIMED additional3 tests/architecture/rules/vault_crypto.py (new), rules/linter.py, test_import_contracts.py; proposal5eff685c. Retain originalWindows contract/fixture; separate exact2-prefix AST contract, fixed13scopes, origin controls and independent negatives. Source AFTER successfulsync; native0. |\n'
            '| Linux L6 integration and portable API docs | win-naji; Codex01a16a93 ROOT; codex/linux-runtime-reconciliation | CLAIMED exact8 test_vault_contract/test_static_rules/test_no_secret_leak/ctl-test_real_wiring/test_private_half/test_keypairs_rsa plus keypairs.py/secret.py docstrings; full paths/preimages in supported-fence-and-integration-claims receipt. Preserve old assertions; add FileVault/native private-half/locked signing refusal/secret-canary checks. Source AFTER successfulsync; no Windows removal/fullL7 claim. |\n')
    board = text.index('## Work board (')
    pos = text.index(marker,board)+len(marker)
    text = text[:pos]+rows+text[pos:]
    assert p.read_bytes() == raw
    p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim supported Linux primitive fence and native integration checks'],cwd=t,check=True)
    branch = git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')})
result = {'updates':updates,'additional_fence3':seam,'integration8':integration,'task_preimages':preimages,'proposal_sha256':hashlib.sha256(proposal.read_bytes()).hexdigest(),'source_release':'PENDING successful canonical sync','native':0}
(out/'receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
