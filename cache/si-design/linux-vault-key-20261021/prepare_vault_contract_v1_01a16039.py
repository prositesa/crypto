"""Portable SI3 contract candidate only; preserve all preceding snapshots."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import shutil

here = Path(__file__).resolve().parent
project = here.parents[2]
base = here / "keyintake-v1/retained-wipe-oracle-v2/final/source"
folder = here / "vault-contract-v1"
folder.mkdir()
source = folder / "source"
shutil.copytree(base, source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
inputs = {}
read = lambda relative: (project / relative).read_text(encoding="utf-8")
write = lambda path, text: path.write_bytes(text.encode("utf-8"))
for name in ("vault", "memory"):
    relative = "src/trader/admin/vault/" + name + ".py"
    original = read(relative)
    inputs[relative] = sha(project / relative)
    new = original.replace("trader.admin.vault", "trader_safebox.vault").replace("trader.config.secret_scan", "trader_safebox.vault.secret_scan")
    if name == "vault":
        assert new.count('DEFAULT_NAMESPACE: Final = "trader-desktop"') == 1
        new = new.replace('DEFAULT_NAMESPACE: Final = "trader-desktop"', 'DEFAULT_NAMESPACE: Final = "trader"')
    comment = "# SI3 portable contract; inherited platform docstrings below are historical provenance.\n# InMemoryVault is a test fake. No encrypted file backend or production wiring is added.\n"
    write(source / "src/trader_safebox/vault" / (name + ".py"), comment + new)

relative = "tests/unit/vault/test_vault_contract.py"
inputs[relative] = sha(project / relative)
contract = read(relative)
tree = ast.parse(contract)
fixture = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "vault")
lines = contract.splitlines(keepends=True)
start = min(n.lineno for n in fixture.decorator_list) - 1
replacement = '''@pytest.fixture(params=["memory"])
def vault(request: pytest.FixtureRequest, test_namespace: str) -> Vault:
    """The portable memory leg only; Windows and encrypted-file backends are omitted."""
    assert request.param == "memory"
    return InMemoryVault(test_namespace)
'''
contract = "".join(lines[:start]) + replacement + "".join(lines[fixture.end_lineno:])
contract = contract.replace("import os\n", "").replace("from pathlib import Path\n", "")
contract = contract.replace("from tests.unit.vault.support import FakeCredentialBackend, canary", "from tests.safebox.vault.support import canary")
contract = contract.replace('windows_only = pytest.mark.skipif(os.name != "nt", reason="needs the Windows APIs")\n\n', "")
contract = contract.replace("trader.admin.vault", "trader_safebox.vault")
write(source / "tests/safebox/vault/test_vault_contract.py", "# Original contract test functions retained exactly after namespace-only imports.\n# Only the memory fixture is collected; historical module docstring is provenance.\n" + contract)

relative = "tests/unit/vault/test_names.py"
inputs[relative] = sha(project / relative)
names = read(relative)
tree = ast.parse(names)
omitted_name = "test_the_entry_name_pattern_is_the_one_the_configuration_uses_for_target_names"
omitted = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == omitted_name)
lines = names.splitlines(keepends=True)
names = "".join(lines[:omitted.lineno - 1]) + "".join(lines[omitted.end_lineno:])
names = names.replace("from trader.config import keys as config_keys\n", "")
names = names.replace("from tests.unit.vault.support", "from tests.safebox.vault.support")
names = names.replace("trader.admin.vault", "trader_safebox.vault")
write(source / "tests/safebox/vault/test_names.py", "# Legacy live-configuration equality check omitted: own safe-box closure cannot import trader.config.\n" + names)

relative = "tests/unit/vault/conftest.py"
inputs[relative] = sha(project / relative)
original = ast.parse(read(relative))
keep = []
for n in original.body:
    if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in {"TEST_NAMESPACE_PREFIX", "NAMESPACE_RANDOM_BYTES"}:
        keep.append(n)
    if isinstance(n, ast.FunctionDef) and n.name == "test_namespace":
        keep.append(n)
assert len(keep) == 3
fixtures = '"""Only the original independent synthetic namespace fixture; no real store fixture."""\n\nimport secrets\n\nimport pytest\n\n\n' + "\n\n\n".join(ast.unparse(n) for n in keep) + "\n"
write(source / "tests/safebox/vault/conftest.py", fixtures)

extra = '''"""Linux namespace amendment and portable rejection/privacy boundaries."""

import ast
from pathlib import Path
from typing import cast

import pytest

from trader_safebox.vault import memory, vault
from trader_safebox.vault.errors import InvalidNameError, SecretNotFoundError
from trader_safebox.vault.memory import InMemoryVault
from trader_safebox.vault.vault import (
    DEFAULT_NAMESPACE,
    ENTRY_NAME_PATTERN,
    validate_namespace,
    validate_prefix,
)


def test_linux_default_namespace_is_the_documented_trader() -> None:
    assert DEFAULT_NAMESPACE == "trader"
    instance = InMemoryVault()
    assert instance.namespace == "trader"
    assert instance.target_name("some_entry") == "trader/some_entry"


def test_own_entry_pattern_preserves_the_original_literal_contract() -> None:
    assert ENTRY_NAME_PATTERN == r"^[a-z][a-z0-9_]{1,40}$"


@pytest.mark.parametrize("bad", [None, False, 5, b"abc", ["abc"]])
def test_namespace_and_prefix_refuse_nontext_without_echo(bad: object) -> None:
    for validator in (validate_namespace, validate_prefix):
        with pytest.raises(InvalidNameError) as caught:
            validator(cast("str", bad))
        assert str(bad) not in str(caught.value)


def test_secret_looking_valid_name_is_redacted_in_missing_entry_error() -> None:
    public_name = "a" * 40
    with pytest.raises(SecretNotFoundError) as caught:
        InMemoryVault().fetch(public_name)
    assert str(caught.value) == "no entry named ***"
    assert public_name not in repr(caught.value)


@pytest.mark.parametrize("module", [vault, memory])
def test_portable_contract_has_no_io_environment_process_or_old_runtime_import(module: object) -> None:
    source_path = Path(getattr(module, "__file__"))
    tree = ast.parse(source_path.read_bytes())
    roots: set[str] = set()
    forbidden = {"open", "print", "exec", "eval", "getenv", "write_text", "write_bytes"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            roots.add((node.module or "").split(".")[0])
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr not in forbidden
    assert roots <= {"re", "typing", "threading", "trader_safebox"}
'''
write(source / "tests/safebox/vault/test_portable_contract.py", extra)

# A comparator independent of replacement mechanics: restore only documented import
# ownership/default before comparing all production AST, including old docstrings.
dump = lambda n: ast.dump(n, include_attributes=False)
class Owner(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            node.value = node.value.replace("trader_safebox.vault.secret_scan", "trader.config.secret_scan").replace("trader_safebox.vault", "trader.admin.vault")
        return node
    def visit_ImportFrom(self, node):
        if node.module and node.module.startswith("trader_safebox.vault"):
            node.module = ("trader.config.secret_scan" if node.module == "trader_safebox.vault.secret_scan" else node.module.replace("trader_safebox.vault", "trader.admin.vault", 1))
        return self.generic_visit(node)
    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.target.id == "DEFAULT_NAMESPACE":
            assert isinstance(node.value, ast.Constant) and node.value.value == "trader"
            node.value.value = "trader-desktop"
        return self.generic_visit(node)

for name in ("vault", "memory"):
    assert dump(Owner().visit(ast.parse((source / "src/trader_safebox/vault" / (name + ".py")).read_bytes()))) == dump(ast.parse(read("src/trader/admin/vault/" + name + ".py")))
functions = lambda t: {n.name: n for n in t.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
old_contract = functions(ast.parse(read("tests/unit/vault/test_vault_contract.py")))
new_contract = functions(ast.parse((source / "tests/safebox/vault/test_vault_contract.py").read_bytes()))
assert set(old_contract) == set(new_contract) and all(dump(fn) == dump(new_contract[n]) for n, fn in old_contract.items())
old_names = functions(ast.parse(read("tests/unit/vault/test_names.py")))
new_names = functions(ast.parse((source / "tests/safebox/vault/test_names.py").read_bytes()))
assert set(old_names) - set(new_names) == {omitted_name}
assert all(dump(old_names[n]) == dump(fn) for n, fn in new_names.items())
new_fixture = ast.parse((source / "tests/safebox/vault/conftest.py").read_bytes())
assert [dump(n) for n in new_fixture.body if not isinstance(n, (ast.Expr, ast.Import, ast.ImportFrom))] == [dump(n) for n in keep]
for relative, pin in inputs.items():
    assert sha(project / relative) == pin
basepins = {p.relative_to(base).as_posix(): sha(p) for p in base.rglob("*") if p.is_file()}
assert all(sha(source / n) == pin for n, pin in basepins.items())
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
(folder / "pins-initial.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
(folder / "reuse-proof-initial.json").write_text(json.dumps({
    "source_input_pins": inputs, "new_candidate_pins": pins,
    "production_AST_exact_after_import_ownership_and_documented_default": True,
    "inherited_platform_docstrings_AST_exact": True,
    "base18_raw_unchanged": basepins,
    "contract_all_original_test_functions_AST_exact": sorted(old_contract),
    "name_test_functions_AST_exact": sorted(new_names),
    "omitted_name_config_integration_test": omitted_name,
    "test_namespace_fixture_and_constants_AST_exact": True,
    "omitted": ["Both Windows fixture legs and real_credman lifecycle", "Legacy config import integration check", "Encrypted-file backend and its durability/AEAD/rotation tests", "Root shim/MANIFEST/actual runtime wiring/mail"],
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"folder": str(folder), "candidate_files": len(pins), "production": {p: pin for p, pin in pins.items() if p.endswith(("/vault.py", "/memory.py"))}, "old_contract_functions": len(old_contract), "name_functions": len(new_names)}, indent=2))
