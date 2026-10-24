"""Prepare only the five claimed metadata files; no imports or tests of project code."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"
BEFORE = HERE / "before"
claim_path = ROOT / ".cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-claims-v2/receipt.json"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
raw = {path: (WT / path).read_bytes() for path in claim["paths"]}
for path, data in raw.items():
    assert hashlib.sha256(data).hexdigest() == claim["paths"][path], path
for path, data in raw.items():
    before = BEFORE / path
    before.parent.mkdir(parents=True, exist_ok=True)
    if before.exists():
        assert before.read_bytes() == data
    else:
        before.write_bytes(data)

DOC = "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; RULES-PRECEDENCE M\u00a756 amendment; ARCHITECTURE AR-P-02"
REASON = "AES-256-GCM sealing of the encrypted local vault"
ROW = ("src/trader/admin/vault/fileformat.py", "SCOPE-CRED", "imports cryptography", DOC, REASON)


def write(path: str, source: str) -> None:
    target = SOURCE / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8", newline="\n")


scope = raw["tests/architecture/rules/scope.py"].decode("utf-8")
assert "LINUX_PORT_GRANTS" not in scope
table = '''# L6 owns exactly one credential import. Q-SI3-1/A3 retains the CORE Linux vault
# until SI9; this grants no SAFE_BOX import or other credential capability.
LINUX_PORT_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader/admin/vault/fileformat.py",
        "SCOPE-CRED",
        "imports cryptography",
        "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; "
        "RULES-PRECEDENCE M\u00a756 amendment; ARCHITECTURE AR-P-02",
        "AES-256-GCM sealing of the encrypted local vault",
    ),
)


'''
marker = "def apply_grants("
assert scope.count(marker) == 1
scope = scope.replace(marker, table + marker)
write("tests/architecture/rules/scope.py", scope)

trip = raw["tests/architecture/test_tripwires.py"].decode("utf-8")
trip = trip.replace("from tests.architecture.rules.scope import (\n", "from tests.architecture.rules.scope import (\n    LINUX_PORT_GRANTS,\n", 1)
trip = trip.replace("ALL_GRANTS += KR_GRANTS\n", "ALL_GRANTS += KR_GRANTS\n# L6: one separately pinned Linux file-vault credential import, no generic rule change.\nALL_GRANTS += LINUX_PORT_GRANTS\n", 1)
old_assert = "assert new_restricted_grants(PHASE_2_GRANTS, PHASE_3_GRANTS) == []"
assert trip.count(old_assert) == 1
trip = trip.replace(old_assert, "assert new_restricted_grants(PHASE_2_GRANTS + LINUX_PORT_GRANTS, PHASE_3_GRANTS) == []")
trip = trip.replace('"""G12: Phase 3 is read only. Only Phase 2 rows (compared by identity) use these rules."""', '"""G12 stays read only; only original Phase 2/L6 rows count as earlier identities."""')
trip += '''

def test_linux_port_grants_are_exactly_the_single_literal_file_vault_import() -> None:
    """Independent literal: a second row or a changed capability is a failure."""
    assert len(LINUX_PORT_GRANTS) == 1
    assert [
        (row.path, row.rule, row.detail, row.document, row.reason)
        for row in LINUX_PORT_GRANTS
    ] == [
        (
            "src/trader/admin/vault/fileformat.py",
            "SCOPE-CRED",
            "imports cryptography",
            "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; "
            "RULES-PRECEDENCE M\u00a756 amendment; ARCHITECTURE AR-P-02",
            "AES-256-GCM sealing of the encrypted local vault",
        )
    ]


def test_linux_port_grant_is_live_and_used_once_by_the_real_scope_tables() -> None:
    row = LINUX_PORT_GRANTS[0]
    assert (PROJECT_ROOT / row.path).is_file()
    assert sum(grant is row for grant in ALL_GRANTS) == 1
    assert tuple(grant for grant in ALL_GRANTS if grant.path == row.path) == (row,)
    assert all(grant is not row for grant in PHASE_2_GRANTS + PHASE_3_GRANTS)
    assert row.document.strip()
    assert row.reason.strip()
'''
write("tests/architecture/test_tripwires.py", trip)

unit = raw["tests/unit/boundary/test_scope_rule.py"].decode("utf-8")
unit = unit.replace("    BULK_WORDS,\n", "    BULK_WORDS,\n    LINUX_PORT_GRANTS,\n", 1)
unit += '''

# L6 adds a separate one-row table; the original Phase 2/3 tables above stay exact.
def _assert_exact_linux_port_rows(rows: tuple[Grant, ...]) -> None:
    assert len(rows) == 1
    assert [(row.path, row.rule, row.detail, row.document, row.reason) for row in rows] == [
        (
            "src/trader/admin/vault/fileformat.py",
            "SCOPE-CRED",
            "imports cryptography",
            "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; "
            "RULES-PRECEDENCE M\u00a756 amendment; ARCHITECTURE AR-P-02",
            "AES-256-GCM sealing of the encrypted local vault",
        )
    ]


def test_linux_port_table_has_only_its_literal_owned_crypto_row() -> None:
    _assert_exact_linux_port_rows(LINUX_PORT_GRANTS)


@pytest.mark.parametrize("path", ["src/trader/admin/vault/fileformat.py", "src/trader/admin/vault/filevault.py"])
def test_a_second_linux_port_grant_cannot_pass_the_literal_pin(path: str) -> None:
    extra = Grant(path, "SCOPE-CRED", "imports cryptography", "unapproved", "unapproved")
    with pytest.raises(AssertionError):
        _assert_exact_linux_port_rows(LINUX_PORT_GRANTS + (extra,))


@pytest.mark.parametrize(
    "source",
    [
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\\n",
        "from cryptography.hazmat.primitives.kdf.hkdf import HKDF\\n",
    ],
    ids=["AEAD", "HKDF"],
)
def test_linux_port_grant_matches_the_original_raw_crypto_finding(source: str) -> None:
    found = scan_text(scan_scope_law, source, label="src/trader/admin/vault/fileformat.py")
    assert [(row.rule, row.detail) for row in found] == [("SCOPE-CRED", "imports cryptography")]
    assert apply_grants(found, LINUX_PORT_GRANTS) == []
    assert unused_grants(found, LINUX_PORT_GRANTS) == []


@pytest.mark.parametrize(
    "path",
    [
        "src/trader/admin/vault/filevault.py",
        "src/trader/admin/vault/vaultkey.py",
        "src/trader/admin/vault/fileformat_extra.py",
        "src/trader/risk/crypto.py",
    ],
)
def test_linux_port_grant_does_not_authorize_crypto_in_another_file(path: str) -> None:
    source = "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\\n"
    found = scan_text(scan_scope_law, source, label=path)
    assert [(row.rule, row.detail) for row in found] == [("SCOPE-CRED", "imports cryptography")]
    assert apply_grants(found, LINUX_PORT_GRANTS) == found


def test_linux_port_crypto_grant_does_not_hide_other_restricted_imports() -> None:
    source = "import cryptography\\nimport getpass\\nimport subprocess\\n"
    found = scan_text(scan_scope_law, source, label="src/trader/admin/vault/fileformat.py")
    remaining = apply_grants(found, LINUX_PORT_GRANTS)
    assert {(row.rule, row.detail) for row in remaining} == {
        ("SCOPE-CRED", "imports getpass"),
        ("SCOPE-PROC", "imports subprocess"),
    }


def test_linux_port_identity_does_not_forgive_a_new_equal_restricted_row() -> None:
    original = LINUX_PORT_GRANTS[0]
    copied = Grant(original.path, original.rule, original.detail, original.document, original.reason)
    assert copied == original
    assert copied is not original
    assert new_restricted_grants(PHASE_2_GRANTS + LINUX_PORT_GRANTS, (copied,)) == [copied]
'''
write("tests/unit/boundary/test_scope_rule.py", unit)

project = raw["pyproject.toml"].decode("utf-8")
start = project.index('id = "AR-B-01-VAULT"')
end = project.index("[[tool.importlinter.contracts]]", start)
block = project[start:end]
old = 'forbidden_modules = ["win32cred", "win32crypt"]'
assert block.count(old) == 1
block = block.replace(old, 'forbidden_modules = [\n  "win32cred", "win32crypt",\n  "cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf",\n]')
project = project[:start] + block + project[end:]
write("pyproject.toml", project)

contracts = raw["tests/architecture/rules/contracts.py"].decode("utf-8")
start = contracts.index('contract_id="AR-B-01-VAULT"')
end = contracts.index("    ContractSpec(", start)
block = contracts[start:end]
old = '"forbidden_modules": frozenset({"win32cred", "win32crypt"})'
assert block.count(old) == 1
block = block.replace(old, '"forbidden_modules": frozenset({"win32cred", "win32crypt", "cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf"})')
old = 'fixture={"trader/adapters/binance/leak.py": "import win32crypt\\n"}'
assert block.count(old) == 1
block = block.replace(old, 'fixture={"trader/adapters/binance/leak.py": "import win32crypt\\nfrom cryptography.hazmat.primitives.ciphers.aead import AESGCM\\nfrom cryptography.hazmat.primitives.kdf.hkdf import HKDF\\n"}')
contracts = contracts[:start] + block + contracts[end:]
write("tests/architecture/rules/contracts.py", contracts)

for path in claim["paths"]:
    if path.endswith(".py"):
        ast.parse((SOURCE / path).read_bytes())
print(json.dumps({"kind": "CACHE5_CANDIDATE_WRITTEN_NO_SOURCE_TESTS_IMPORTS", "paths": list(claim["paths"]), "row": ROW}, ensure_ascii=True, indent=2))
