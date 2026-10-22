"""Cache-only one-test policy repair; no candidate/product import or collection."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[5]
RELATIVE = "tests/unit/binance_read/test_scope_law.py"
source = REPO / RELATIVE
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "d62509a5851efaff4d700c64fe55a5bcff9737a086feed23bc3e35ac4bf40a5f"
assert b"\r" not in raw
original = BASE / "preimage" / RELATIVE
candidate = BASE / "candidate" / RELATIVE
assert not original.exists() and not candidate.exists()
original.parent.mkdir(parents=True)
candidate.parent.mkdir(parents=True)
original.write_bytes(raw)
text = raw.decode("utf-8")
before = "    assert imported_roots(source) <= ALLOWED_IMPORT_ROOTS\n"
after = "    assert imported_roots(source) <= allowed_import_roots_for_source(path, source)\n"
assert text.count(before) == 1
text = text.replace(before, after)
marker = "\n\ndef printed_calls(source: str) -> list[str]:\n"
assert text.count(marker) == 1
helper = '''

def allowed_import_roots_for_source(path: Path, source: str) -> frozenset[str]:
    """One explicit client import for hashing an already-bounded response body.

    The original global list stays unchanged. No other path or hashlib import
    form receives this source-specific grant; unrelated forbidden roots remain
    forbidden even next to the permitted digest import.
    """
    if path != PACKAGE_DIRECTORY / "client.py":
        return ALLOWED_IMPORT_ROOTS
    hash_imports = [
        node
        for node in ast.walk(ast.parse(source))
        if (
            isinstance(node, ast.Import)
            and any(alias.name.split(".")[0] == "hashlib" for alias in node.names)
        )
        or (
            isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.split(".")[0] == "hashlib"
        )
    ]
    match hash_imports:
        case [ast.ImportFrom(module="hashlib", level=0, names=[ast.alias(name="sha256", asname=None)])]:
            return ALLOWED_IMPORT_ROOTS | {"hashlib"}
    return ALLOWED_IMPORT_ROOTS
'''
text = text.replace(marker, helper + marker)
tests = '''

@pytest.mark.parametrize(
    "snippet",
    ["from hashlib import sha256", "from hashlib import sha256\\nfrom json import loads"],
)
def test_only_the_exact_client_digest_import_gets_the_one_root_grant(snippet: str) -> None:
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / "client.py", snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS | {"hashlib"}
    assert imported_roots(snippet) <= allowed


@pytest.mark.parametrize(
    "snippet",
    [
        "from hashlib import sha256 as digest",
        "from hashlib import sha256 as sha256",
        "import hashlib",
        "import hashlib as digest",
        "from hashlib import *",
        "import hashlib._hashlib",
        "from hashlib._hashlib import sha256",
        "from hashlib import sha512",
        "from hashlib import sha256, sha512",
        "from hashlib import sha256, sha256",
        "from hashlib import sha256\\nfrom hashlib import sha256",
        "from hashlib import sha256\\nimport hashlib",
    ],
)
def test_the_digest_grant_rejects_every_wider_import_form(snippet: str) -> None:
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / "client.py", snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS
    assert "hashlib" in imported_roots(snippet)
    assert not imported_roots(snippet) <= allowed


@pytest.mark.parametrize("relative", ["adapter.py", "nested/client.py"])
def test_the_digest_grant_is_not_a_package_or_basename_exception(relative: str) -> None:
    snippet = "from hashlib import sha256"
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / relative, snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS
    assert not imported_roots(snippet) <= allowed


def test_the_exact_digest_grant_does_not_hide_an_unrelated_forbidden_import() -> None:
    snippet = "from hashlib import sha256\\nimport os"
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / "client.py", snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS | {"hashlib"}
    assert imported_roots(snippet) - allowed == {"os"}
    assert not imported_roots(snippet) <= allowed


def test_the_actual_client_uses_the_one_exact_digest_grant_and_no_other_root() -> None:
    path = PACKAGE_DIRECTORY / "client.py"
    source = path.read_text(encoding="utf-8")
    assert "hashlib" not in ALLOWED_IMPORT_ROOTS
    assert imported_roots(source) - ALLOWED_IMPORT_ROOTS == {"hashlib"}
    allowed = allowed_import_roots_for_source(path, source)
    assert allowed == ALLOWED_IMPORT_ROOTS | {"hashlib"}
    assert imported_roots(source) <= allowed
'''
result = (text + tests).encode("utf-8")
ast.parse(result, filename=RELATIVE)
candidate.write_bytes(result)
(BASE / "candidate.diff").write_bytes("".join(difflib.unified_diff(
    raw.decode().splitlines(True), result.decode().splitlines(True),
    fromfile=RELATIVE, tofile=RELATIVE)).encode("utf-8"))
record = {"status": "DRAFT_CACHE_ONE_TEST_ONLY_NO_RUNTIME", "path": RELATIVE,
    "original_sha256": hashlib.sha256(raw).hexdigest(), "candidate_sha256": hashlib.sha256(result).hexdigest(),
    "actual_client_sha256": hashlib.sha256((REPO / "src/trader/adapters/binance/client.py").read_bytes()).hexdigest(),
    "original_ALLOWS_and_scanners_preserved_pending_full_inverse": True,
    "functional_import_collection_runs": 0}
(BASE / "preparation-v1.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps(record))
