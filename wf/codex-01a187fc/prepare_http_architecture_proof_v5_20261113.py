"""Append only independent relative/star binding mutants to the strict host proof."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
source = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v4_20261113.py"
raw = source.read_bytes()
text = raw.decode("utf-8")
anchor = '    "import-shadow": (prelude.replace("class WriteMethod(StrEnum):", "from enum import Enum as StrEnum\\n\\nclass WriteMethod(StrEnum):", 1), security),\n'
addition = (
    '    "relative-import": (prelude.replace("from enum import StrEnum", "from .enum import StrEnum", 1), security),\n'
    '    "wildcard-import": (prelude + "\\nfrom trader_domain.foreign_policy import *\\n", security),\n'
)
changes = [
    (anchor, anchor + addition),
    ("ROOT_SOURCE_PROOF_V4.json", "ROOT_SOURCE_PROOF_V5.json"),
    ("static-v4", "static-v5"),
    ("POSITIVE_AND12_MUTANTS_PASS", "POSITIVE_AND14_MUTANTS_PASS"),
]
for old, new in changes:
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
ast.parse(text)
target = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v5_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
E = R / ".cache/p6-full-closure/early-portal-20261113/http-architecture-preflight-v1"
(E / "HOST_PROOF_V5_ORCHESTRATION.json").write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "scope": "HOST_AST_ONLY_NOT_GATE",
    "delta": "Independentc83e defining binder same-root cause: append2 relative/star mutants plus separate result paths",
    "preparation_refusal": {
        "chunk": "010c74", "dependent_absent_file_chunk": "3d5814",
        "cause": "Complex quote-bearing source passed to PowerShell -c; preparation failed before creating workflow. Dependent absent-file invocation also returned nonzero; no source test/commit/readiness followed.",
        "correction": "File-backed apply_patch plus separately checked preparation result before any dependent invocation"
    }
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("HOST_PROOF_V5_PREPARED_NOT_EXECUTED")
