from pathlib import Path
import copy
import difflib
import hashlib
import json
import tomllib

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root/'.cache/continuation-20261024/linux-runtime-reconciliation/metadata-candidate'
assert not out.exists()
out.mkdir()
p = tree/'pyproject.toml'
raw = p.read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'f528ec225637c80e5873a7372a0c102b90c1585d33f98cb99893589dc20edfd3'
old = raw.decode('utf-8')
new = old
mapping = [
 ('GLOSSARY 1.1 / SECURITY 3-4: exchange keys live in core (Vault) only; harness, shim, ctl, dash and lab hold none and never read the Credential Manager or a DPAPI file. trader_domain is listed too: every process imports it.',
  'GLOSSARY 1.1 / SECURITY 3-4 and Q-SI3-1/A3: exchange-key custody stays within the approved native Linux CORE vault/KeyManager until SI9; satellites and trader_domain receive no secret-backend imports. Legacy Windows credential modules remain prohibited; they are not runtime dependencies.'),
 ('AR-B-01: only the admin package may reach the Credential Manager', 'AR-B-01: credential backends stay within the admin package'),
 ('GLOSSARY 2.2 / SECURITY 4: Vault (trader.admin) reads the exchange secrets from the Credential Manager or the DPAPI file; no other package imports win32cred or win32crypt.',
  'GLOSSARY 2.2 / SECURITY 4 and the Linux/router amendment: native vault custody belongs in trader.admin. This contract retains the legacy win32cred/win32crypt prohibition outside admin; it grants no permission to use a Windows backend. Linux cryptography boundaries are reviewed separately under L6/L7.'),
 ("ARCHITECTURE section 7 'Not used': keyring (CRED-04). Credential Manager is called through win32cred in trader.admin only.",
  "ARCHITECTURE section 7 'Not used': keyring (CRED-04). Current product custody targets the encrypted native Linux vault under Q-SI3-1/A3; the old Windows credential backend is retired platform work, not a runtime requirement."),
]
for a, b in mapping:
    assert new.count(a) == 1, a
    new = new.replace(a, b, 1)
before = tomllib.loads(old)
after = tomllib.loads(new)
stripped = copy.deepcopy(after)
for i, (a, b) in enumerate(zip(before['tool']['importlinter']['contracts'], stripped['tool']['importlinter']['contracts'], strict=True)):
    for key in ('name', 'broken_contract_guidance'):
        b[key] = a[key]
assert before == stripped
for rel, data in [('originals/pyproject.toml', raw), ('candidate/pyproject.toml', new.encode('utf-8'))]:
    dest = out/rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
patch = ''.join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile='a/pyproject.toml', tofile='b/pyproject.toml'))
(out/'changes.patch').write_text(patch, encoding='utf-8', newline='\n')
receipt = {'path': 'pyproject.toml', 'before_sha256': hashlib.sha256(raw).hexdigest(), 'after_sha256': hashlib.sha256(new.encode()).hexdigest(), 'changes': mapping, 'entire_parsed_toml_equal_except_display_names_and_guidance': True, 'runtime_source_or_dependency_changes': 0, 'tests_executed': 0}
(out/'proposal.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(receipt, indent=2))
