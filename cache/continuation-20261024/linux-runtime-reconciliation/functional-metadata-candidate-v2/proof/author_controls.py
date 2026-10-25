import ast
from pathlib import Path
base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-candidate-v2')
source = base / 'source'
p = source / 'tests/architecture/rules/vault_crypto.py'
s = p.read_text(encoding='utf-8').replace('import ast\n', 'import ast\nimport keyword\n').replace('from typing import TYPE_CHECKING\n', 'from typing import TYPE_CHECKING, cast\n')
s = s.replace('all(part.isidentifier() for part in parts)', 'all(part.isidentifier() and not keyword.iskeyword(part) for part in parts)')
s = s.replace('source_modules=self.source_modules,\n                forbidden_modules=self.forbidden_modules,', 'source_modules=cast("Iterable[str]", self.source_modules),\n                forbidden_modules=cast("Iterable[str]", self.forbidden_modules),')
p.write_text(s, encoding='utf-8')
p = source / 'tests/architecture/rules/linter.py'
s = p.read_text(encoding='utf-8')
tree = ast.parse(s)
node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_DRIVER' for t in n.targets))
driver = '''import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys
import tomllib
with open("pyproject.toml", "rb") as config_file:
    config = tomllib.load(config_file)["tool"]["importlinter"]
source_root = Path("src").resolve()
origins = {}
for name in config["root_packages"]:
    spec = importlib.util.find_spec(name)
    expected = source_root / name / "__init__.py"
    if spec is None or spec.origin is None or Path(spec.origin).resolve() != expected:
        raise RuntimeError("fixture package origin mismatch: " + name)
    origins[name] = str(Path(spec.origin).resolve())
plugin_name = "tests.architecture.rules.vault_crypto"
plugin = importlib.util.find_spec(plugin_name)
expected_plugin = Path(sys.argv[1]).resolve()
if plugin is None or plugin.origin is None or Path(plugin.origin).resolve() != expected_plugin:
    raise RuntimeError("vault primitive contract origin mismatch")
origins[plugin_name] = str(expected_plugin)
print("IMPORT_LINTER_ORIGINS " + json.dumps(origins, sort_keys=True), flush=True)
if sys.argv[2] == "fixture":
    source_origins = {}
    for path in sorted(source_root.rglob("*.py")):
        if not path.read_bytes():
            continue
        relative = path.relative_to(source_root)
        if path.name == "__init__.py":
            module = ".".join(relative.parts[:-1])
            search = path.parent.parent
        else:
            module = ".".join((*relative.parts[:-1], path.stem))
            search = path.parent
        spec = importlib.machinery.PathFinder.find_spec(module, [str(search)])
        if spec is None or spec.origin is None or Path(spec.origin).resolve() != path.resolve():
            raise RuntimeError("fixture producer origin mismatch: " + module)
        source_origins[module] = str(path.resolve())
    print("IMPORT_LINTER_SOURCES " + json.dumps(source_origins, sort_keys=True), flush=True)
from importlinter.cli import lint_imports
sys.exit(lint_imports(no_cache=True, no_logo=True))
'''
lines = s.splitlines(keepends=True)
lines[node.lineno - 1:node.end_lineno] = ['_DRIVER = """' + driver + '"""\n']
s = ''.join(lines)
s = s.replace('str(PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"),\n', 'str(PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"),\n            "real" if project.resolve() == PROJECT_ROOT.resolve() else "fixture",\n')
p.write_text(s, encoding='utf-8')
p = source / 'tests/architecture/test_import_contracts.py'
s = p.read_text(encoding='utf-8')
s = s.replace('import tomllib\n', 'import json\nimport tomllib\n')
s = s.replace('from tests.architecture.rules.sources import python_files\n', '''from importlinter.domain.contract import InvalidContractOptions

from tests.architecture.rules.sources import python_files
from tests.architecture.rules.vault_crypto import (
    PrimitiveScanError,
    VaultPrimitiveImportContract,
    scan_primitive_imports,
    scan_primitive_packages,
)
''')
s = s.replace('        "AR-B-01-VAULT",\n', '        "AR-B-01-VAULT",\n        "AR-B-01-VAULT-PRIMITIVES",\n')
s += '''

# Linux L6/L7: separate dotted primitive rule; the original Win32 graph rule stays exact.
PRIMITIVE_CONTRACT_ID = "AR-B-01-VAULT-PRIMITIVES"
PRIMITIVE_PREFIXES = frozenset(
    {"cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf"}
)
PRIMITIVE_PLUGIN = "tests.architecture.rules.vault_crypto"


def test_the_primitive_contract_has_exact_scope_and_a_supported_registered_plugin() -> None:
    config = _configuration()
    assert config["contract_types"] == [
        "vault_primitive_imports: tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract"
    ]
    contract = _configured_contracts()[PRIMITIVE_CONTRACT_ID]
    assert contract["type"] == "vault_primitive_imports"
    assert set(contract["source_modules"]) == {
        "trader.config", "trader.store", "trader.bus", "trader.sys", "trader.marketdata",
        "trader.intel", "trader.risk", "trader.execution", "trader.recon", "trader.adapters",
        "trader.agent", "trader.tools", "trader.learn",
    }
    assert set(contract["forbidden_modules"]) == {
        "cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf"
    }
    assert "ignore_imports" not in contract
    assert "allow_indirect_imports" not in contract


def _origin_line(run: LinterRun, prefix: str) -> dict[str, str]:
    lines = [line.removeprefix(prefix) for line in run.output.splitlines() if line.startswith(prefix)]
    assert len(lines) == 1, run.output
    value = json.loads(lines[0])
    assert type(value) is dict
    assert all(type(key) is str and type(path) is str for key, path in value.items())
    return value


def test_the_real_linter_loads_the_primitive_plugin_from_this_repository(
    real_tree_run: LinterRun,
) -> None:
    origins = _origin_line(real_tree_run, "IMPORT_LINTER_ORIGINS ")
    assert set(origins) == ROOT_PACKAGES | {PRIMITIVE_PLUGIN}
    assert Path(origins[PRIMITIVE_PLUGIN]) == (
        PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"
    ).resolve()
    for name in ROOT_PACKAGES:
        assert Path(origins[name]) == (PROJECT_ROOT / "src" / name / "__init__.py").resolve()


def test_the_fixture_uses_regular_local_roots_and_its_actual_producer(tmp_path: Path) -> None:
    relative = "trader/adapters/base/vault_primitive_leak.py"
    project = build_fixture_project(
        tmp_path, {relative: "from cryptography.hazmat.primitives.kdf.hkdf import HKDF\\n"}
    )
    run = run_import_linter(project)
    origins = _origin_line(run, "IMPORT_LINTER_ORIGINS ")
    assert set(origins) == ROOT_PACKAGES | {PRIMITIVE_PLUGIN}
    for name in ROOT_PACKAGES:
        expected = (tmp_path / "src" / name / "__init__.py").resolve()
        assert expected.is_file()
        assert Path(origins[name]) == expected
    assert Path(origins[PRIMITIVE_PLUGIN]) == (
        PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"
    ).resolve()
    assert _origin_line(run, "IMPORT_LINTER_SOURCES ") == {
        "trader.adapters.base.vault_primitive_leak": str((tmp_path / "src" / relative).resolve())
    }
    assert run.broken() == {_contract_name(PRIMITIVE_CONTRACT_ID)}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize(
    "text",
    [
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\\n",
        "from cryptography.hazmat.primitives.kdf.hkdf import HKDF\\n",
    ],
    ids=["AEAD", "HKDF"],
)
def test_each_primitive_import_independently_breaks_only_its_contract(
    text: str, tmp_path: Path
) -> None:
    run = run_import_linter(
        build_fixture_project(tmp_path, {"trader/adapters/base/primitive.py": text})
    )
    assert run.broken() == {_contract_name(PRIMITIVE_CONTRACT_ID)}, run.output
    assert set(run.verdicts) == {spec.name for spec in CONTRACTS}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize("module", ["win32cred", "win32crypt"])
def test_each_original_windows_import_still_breaks_only_the_native_vault_contract(
    module: str, tmp_path: Path
) -> None:
    run = run_import_linter(
        build_fixture_project(tmp_path, {"trader/adapters/base/credential.py": f"import {module}\\n"})
    )
    assert run.broken() == {_contract_name("AR-B-01-VAULT")}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize("module", ["ciphers_extra", "kdf_extra"])
def test_a_near_prefix_is_not_a_forbidden_primitive(module: str, tmp_path: Path) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/adapters/base/near.py": f"import cryptography.hazmat.primitives.{module}\\n"},
        )
    )
    assert run.returncode == 0, run.output
    assert run.broken() == set()
    assert set(run.verdicts.values()) == {KEPT}


@pytest.mark.parametrize("module", ["ciphers.aead", "kdf.hkdf"])
def test_the_primitive_contract_does_not_forbid_the_owned_admin_vault(
    module: str, tmp_path: Path
) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/admin/vault/owned.py": f"import cryptography.hazmat.primitives.{module}\\n"},
        )
    )
    assert run.returncode == 0, run.output
    assert run.broken() == set()


def test_the_legacy_signer_is_not_caught_by_a_broader_crypto_root_ban(tmp_path: Path) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/adapters/base/transport/signing.py": (
                "from cryptography.hazmat.primitives.asymmetric import ed25519\\n"
            )},
        )
    )
    assert run.returncode == 0, run.output
    assert run.broken() == set()


def test_the_primitive_scan_includes_a_configured_package_initializer(tmp_path: Path) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/adapters/__init__.py": (
                "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\\n"
            )},
        )
    )
    assert run.broken() == {_contract_name(PRIMITIVE_CONTRACT_ID)}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize(
    "text",
    [
        "import cryptography.hazmat.primitives.ciphers as cipher\\n",
        "import cryptography.hazmat.primitives.kdf.hkdf as derive\\n",
        "from cryptography.hazmat.primitives import ciphers as cipher\\n",
        "from cryptography.hazmat.primitives import kdf as derive\\n",
        "if False:\\n    from cryptography.hazmat.primitives.ciphers.aead import AESGCM\\n",
        "def delayed():\\n    from cryptography.hazmat.primitives.kdf.hkdf import HKDF\\n",
    ],
    ids=["import-cipher", "import-kdf", "from-cipher", "from-kdf", "conditional", "function"],
)
def test_the_primitive_ast_rule_catches_alias_members_and_deferred_imports(text: str) -> None:
    rows = scan_primitive_imports(text, label="fixture.py", forbidden_modules=PRIMITIVE_PREFIXES)
    assert rows
    assert all(row.path == "fixture.py" and row.line > 0 for row in rows)
    assert any(
        row.module == prefix or row.module.startswith(prefix + ".")
        for row in rows for prefix in PRIMITIVE_PREFIXES
    )


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("source_modules", []),
        ("source_modules", ["trader.*"]),
        ("source_modules", ["trader..adapters"]),
        ("forbidden_modules", []),
        ("forbidden_modules", ["cryptography.hazmat.**"]),
        ("forbidden_modules", ["cryptography.hazmat..kdf"]),
    ],
)
def test_the_primitive_contract_refuses_empty_or_nonliteral_configuration(
    option: str, value: Any
) -> None:
    options = {
        "source_modules": ["trader.adapters"],
        "forbidden_modules": sorted(PRIMITIVE_PREFIXES),
    }
    options[option] = value
    with pytest.raises(InvalidContractOptions):
        VaultPrimitiveImportContract("invalid configuration", {}, options)


@pytest.mark.parametrize("option", ["source_modules", "forbidden_modules"])
def test_the_primitive_contract_requires_both_configured_lists(option: str) -> None:
    options = {
        "source_modules": ["trader.adapters"],
        "forbidden_modules": sorted(PRIMITIVE_PREFIXES),
    }
    del options[option]
    with pytest.raises(InvalidContractOptions):
        VaultPrimitiveImportContract("missing configuration", {}, options)


@pytest.mark.parametrize("missing", ["src", "package", "initializer"])
def test_the_primitive_scan_cannot_keep_a_missing_source(tmp_path: Path, missing: str) -> None:
    if missing != "src":
        (tmp_path / "src").mkdir()
    if missing == "initializer":
        (tmp_path / "src/trader/adapters").mkdir(parents=True)
    with pytest.raises(PrimitiveScanError, match="missing"):
        scan_primitive_packages(
            tmp_path,
            source_modules=("trader.adapters",),
            forbidden_modules=PRIMITIVE_PREFIXES,
        )


def test_the_primitive_scan_refuses_malformed_source_instead_of_reporting_kept() -> None:
    with pytest.raises(PrimitiveScanError, match="cannot parse"):
        scan_primitive_imports("def broken(:", label="bad.py", forbidden_modules=PRIMITIVE_PREFIXES)


def test_a_fixture_without_a_configured_regular_root_cannot_fall_back_to_real_source(
    tmp_path: Path,
) -> None:
    project = build_fixture_project(tmp_path, {})
    (project / "src/trader/__init__.py").unlink()
    run = run_import_linter(project)
    assert run.returncode != 0, run.output
    assert "fixture package origin mismatch: trader" in run.output
    assert run.verdicts == {}
'''
p.write_text(s, encoding='utf-8')
for path in source.rglob('*.py'):
    ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
print('Cache candidate edited; syntax AST only, no candidate imports or tests.')
