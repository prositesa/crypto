"""Cache-only initial adaptation; never imports a project module."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
DEST = HERE / "src/trader/admin/vault"
DEST.mkdir(parents=True, exist_ok=True)
candidate = ROOT / ".cache/si-impl/SI3/candidate/tree/src/trader_safebox/vault"
source = (candidate / "filevault.py").read_text(encoding="utf-8")
tree = ast.parse(source)
lines = source.splitlines(keepends=True)
imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("trader_safebox")]
first, last = imports[0].lineno - 1, imports[-1].end_lineno
new_imports = '''from trader.admin.vault.fileformat import (
    MAX_FILE_BYTES,
    Subkeys,
    VaultHeader,
    VaultIndex as _VaultIndex,
    _held_keys,
    _namespace,
    _refuse,
    open_index_file,
)
from trader.admin.vault.errors import (
    InvalidNameError,
    VaultFileAbsentError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultPermissionError,
    VaultStorageError,
)
'''
adapted = "".join(lines[:first]) + new_imports + "".join(lines[last:])
(DEST / "filevault.py").write_text(adapted, encoding="utf-8", newline="\n")
old = (ROOT / "src/trader/admin/vault/errors.py").read_text(encoding="utf-8")
tail = (candidate / "errors.py").read_text(encoding="utf-8")
tail = tail[tail.index("class VaultFileCorruptError"):]
extra = '''

class VaultExistsError(VaultUnavailableError):
    """Explicit initialization refused existing vault state."""

    def __init__(self) -> None:
        super().__init__("EXISTS")


class VaultBusyError(VaultUnavailableError):
    """The one original five-second lock acquisition budget expired."""

    def __init__(self) -> None:
        super().__init__("BUSY")


class VaultCommitUncertainError(VaultUnavailableError):
    """Publication may have happened; do not automatically retry the mutation."""

    def __init__(self) -> None:
        super().__init__("COMMIT_UNCERTAIN")


class VaultCommittedCleanupError(VaultUnavailableError):
    """Publication barriers returned, but later backup/cleanup failed."""

    committed = True

    def __init__(self) -> None:
        super().__init__("COMMITTED_CLEANUP_FAILED")
'''
old = old.replace('The value does not fit a Credential Manager blob and no DPAPI overflow file is set up.', 'The value exceeds the configured vault storage bound.')
old = old.replace('The store underneath (Credential Manager, DPAPI, the overflow directory) refused.\n\n    The message carries the operation and the Windows error number, which are not secret.', 'The underlying store refused. Only fixed safe operation or state text is exposed.')
(DEST / "errors.py").write_text(old.rstrip() + "\n\n\n" + tail.rstrip() + extra + "\n", encoding="utf-8", newline="\n")
original_ast = {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
mapped_ast = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(adapted).body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
assert original_ast == mapped_ast
manifest = {
    "kind": "CACHE_INITIAL_READER_KERNEL_IMPORT_ONLY_ADAPTATION",
    "status": "CANDIDATE_ONLY_NO_IMPORT_TEST_OR_SOURCE_ADOPTION",
    "original": str(candidate / "filevault.py"),
    "original_sha256": hashlib.sha256((candidate / "filevault.py").read_bytes()).hexdigest(),
    "reader_kernel_all_class_function_AST_exact": True,
    "original_functions_classes": len(original_ast),
    "errors_candidate_sha256": hashlib.sha256((DEST / "errors.py").read_bytes()).hexdigest(),
    "filevault_import_adapted_sha256": hashlib.sha256((DEST / "filevault.py").read_bytes()).hexdigest(),
}
(HERE / "initial-reuse.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="ascii")
print(json.dumps(manifest, indent=2))
