from pathlib import Path
import hashlib
import json

C = Path(__file__).parent
P = C.parent
source = json.loads((C / 'CLAIM.json').read_text(encoding='utf-8'))
def save(path, data):
    assert not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest()}
original = P / 'reader-preflight-v1/READER_PREFLIGHT.py'
raw = original.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '0c79d0e16325104cde656bcbe574ee21eb9ac1ee160a01e31cb32cd17dc996fe'
helper = save(C / 'reader-preflight-v1/READER_PREFLIGHT.py', raw)
contract = json.loads((P / 'reader-preflight-v1/CURRENT_CONTRACT.json').read_text(encoding='utf-8'))
contract.update(status='DRAFT_CURRENT_METADATA_CONTRACT_REQUIRES_ROOT_REVIEW', head=source['head'], tree=source['tree'],
                origin_main=source['default_origin_main'], merge_base=source['default_merge_base'],
                contract_review='Pending Root current26e binding review; source batch IR8ab94341; no execution authorization inferred.')
draft = save(C / 'reader-preflight-v1/CONTRACT_DRAFT.json', (json.dumps(contract, indent=2)+'\n').encode('utf-8'))
original_git = (P / 'GIT_DELEGATION.py').read_bytes()
old = b'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-target206-default-ba89f2ecc'
new = b'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-target206-default-41a7dcedf'
assert original_git.count(old) == 1
current_git = original_git.replace(old, new)
binding = save(C / 'GIT_DELEGATION_CURRENT.py', current_git)
assert current_git.replace(new, old) == original_git
result = {'status': 'PREPARED_BINDINGS_NOT_EXECUTED', 'metadata_helper': helper, 'metadata_contract_draft': draft,
          'git_delegation_binding': binding, 'git_delegation_changed_literals': 1,
          'git_delegation_inverse_bytes_equal': True, 'source': {k: source[k] for k in ('head', 'tree', 'count')}}
saved = save(C / 'READER_BINDING_PREPARATION.json', (json.dumps(result, indent=2)+'\n').encode('utf-8'))
print(json.dumps({**result, 'packet': saved}))
