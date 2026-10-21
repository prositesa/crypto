"""Own-package isolated Linux tool and focused portable contract test harness."""
from pathlib import Path

here = Path(__file__).resolve().parent
old = here.parent / "keyintake-v1"
inner = (old / "run_inner.py").read_text(encoding="utf-8")
inner = inner.replace("'scrub','vaultkey']", "'scrub','vaultkey','vault','memory']")
inner = inner.replace("leg=sys.argv[2]", "leg=sys.argv[2]\n    assert sys.flags.utf8_mode == (0 if leg == 'A' else 1)\n    collected=[]\n    by_file={}")
before = "                assert hashlib.sha256(path.read_bytes()).hexdigest()==expected[path.relative_to(root).as_posix()]"
after = before + "\n                collected.append(item.nodeid)\n                by_file[path.name]=by_file.get(path.name,0)+1\n                if hasattr(item,'callspec') and 'vault' in item.callspec.params:\n                    assert item.callspec.params['vault']=='memory'"
assert inner.count(before) == 1
inner = inner.replace(before, after)
before = "'--junitxml='+str(report),'tests/safebox/vault']"
after = "'--junitxml='+str(report),'tests/safebox/vault/test_vault_contract.py','tests/safebox/vault/test_names.py','tests/safebox/vault/test_portable_contract.py']"
assert inner.count(before) == 1
inner = inner.replace(before, after)
before = "'hypothesis':{'max_examples':500,'derandomize':True,'database':None,'deadline':None}}"
after = "'hypothesis':{'max_examples':500,'derandomize':True,'database':None,'deadline':None},'collected':collected,'cases_by_file':by_file}"
assert inner.count(before) == 1
inner = inner.replace(before, after)
(here / "run_inner.py").write_bytes(inner.encode("utf-8"))
(here / "pytest.ini").write_bytes((old / "pytest.ini").read_bytes())
outer = (old / "run_linux.py").read_text(encoding="utf-8")
outer = outer.replace("if arm64:\n    image=", "if sys.argv[1:]==['--pytest-only']:jobs=jobs[1:]\nif arm64:\n    image=")
outer = outer.replace("si3-secret-masker", "si3-vault-contract")
outer = outer.replace("CACHE ONLY own Secret/Masker/errors/scanner foundation; no FIFO/runtime/full SI3 acceptance", "CACHE ONLY portable Vault/validators/InMemoryVault focused tests; no prior125/385/44 rerun or encrypted backend/full SI3 acceptance")
(here / "run_linux.py").write_bytes(outer.encode("utf-8"))
