"""Extend selected raw publication checks, without changing synchronizer filters."""
from pathlib import Path

here = Path(__file__).resolve().parent
original = (here / 'check_publication_0054_01a16039.py').read_text()
extension = '''
for name in ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py',
             'src/trader/admin/ctl/virtual_account.py', 'tests/unit/ctl/test_paper_fee_wiring.py',
             'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_stage_a_wiring.py'):
    selected[('code', name)] = repo / name
binding = repo / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1'
for name in ('actual-adoption-six-v1.json', 'actual148-before-v1.json',
             'actual148-root-audit-v1.json', 'actual148-independent-completed-audit-v1.json',
             'whole-before-01a16039.json', 'whole-host-01a16039-receipt.json',
             'whole-root-audit-01a16039-v1.json'):
    path = binding / name
    if path.is_file():
        cache(path)
for folder in ('R11-CONFIGURED-BINDING-ACTUAL148', 'R11-CONFIGURED-BINDING'):
    for path in (repo / '.cache/linux-gate' / folder / 'run-0001').iterdir():
        if path.is_file():
            cache(path)
for folder in ('vault-contract-v1', 'file-header-v1'):
    base = security / folder
    for name in ('packet.json', 'root-review-01a16039.json'):
        cache(base / name)
for name in ('src/trader_safebox/vault/fileformat.py', 'src/trader_safebox/vault/errors.py',
             'src/trader_safebox/vault/vault.py', 'src/trader_safebox/vault/memory.py',
             'tests/safebox/vault/test_file_header.py', 'tests/safebox/vault/test_portable_contract.py'):
    cache(security / 'file-header-v1/source' / name)
for name in ('v6-startup-candidate-packet-01a16039.json',
             'v6-startup-root-review-01a16039.json',
             'v6-startup-peer-review-linux-mail-01a16039.json',
             'v6-startup-diagnostic-design-01a16039.json'):
    path = here / name
    if path.is_file():
        cache(path)
for path in (here / 'candidates-v6-startup').iterdir():
    if path.is_file() and path.suffix in ('.py', '.json'):
        cache(path)
'''
assert original.count('rows = []\n') == 1
target = here / 'check_publication_extended_01a16039.py'
assert not target.exists()
target.write_text(original.replace('rows = []\n', extension + '\nrows = []\n'))
print(target)
