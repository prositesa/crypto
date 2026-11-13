"""Extend Root's host AST proof to the independently identified declaration binders."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/early-portal-20261113"
review = E / "http-admission-review-v1/strict-repair-integrated6-v1/INDEPENDENT_INTEGRATED_SOURCE_REVIEW_V1.json"
assert hashlib.sha256(review.read_bytes()).hexdigest() == "0f009d4ad6e56e1438611d9784737d8f9cfe7b0ce3bcb9928e1415783b96683d"
original = R / "_wf/codex-01a187fc/verify_http_architecture_delta_20261113.py"
raw = original.read_bytes()
text = raw.decode("utf-8")
anchor = '    "foreign-import": (prelude, security.replace("from trader_domain.portal_http_prelude import", "from foreign.policy import", 1)),\n'
new = anchor + '''    "decorated-enum": (prelude.replace("class WriteMethod(StrEnum):", "@foreign_decorator\\nclass WriteMethod(StrEnum):", 1), security),
    "enum-metaclass": (prelude.replace("class WriteMethod(StrEnum):", "class WriteMethod(StrEnum, metaclass=foreign_class):", 1), security),
    "enum-type-parameter": (prelude.replace("class WriteMethod(StrEnum):", "class WriteMethod[T = foreign_call()](StrEnum):", 1), security),
    "import-shadow": (prelude.replace("class WriteMethod(StrEnum):", "from enum import Enum as StrEnum\\n\\nclass WriteMethod(StrEnum):", 1), security),
'''
changes = [
    (anchor, new), ('E / "ROOT_SOURCE_PROOF.json"', 'E / "ROOT_SOURCE_PROOF_V2.json"'),
    ('E / "static-v1"', 'E / "static-v2"'),
    ("ROOT_HTTP_ARCHITECTURE_SOURCE_INVERSE_CONTEXT_POSITIVE_AND8_MUTANTS_PASS",
     "ROOT_HTTP_ARCHITECTURE_SOURCE_INVERSE_CONTEXT_POSITIVE_AND12_MUTANTS_PASS"),
]
for old, replacement in changes:
    assert text.count(old) == 1
    text = text.replace(old, replacement, 1)
ast.parse(text)
target = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v2_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, replacement in reversed(changes):
    assert inverse.count(replacement) == 1
    inverse = inverse.replace(replacement, old, 1)
assert inverse.encode("utf-8") == raw
proof = E / "http-architecture-preflight-v1/HOST_PROOF_V2_ORCHESTRATION.json"
assert not proof.exists()
proof.write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "scope": "HOST_AST_ONLY_NOT_GATE",
    "delta": "IndependentOPEN1 classheader/binders: append4 meaningful AST mutants and separate result paths; no scanner/product/authority change",
    "next": "Run source-context proof and current static checks; no runtime result inferred"
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("HTTP_ROOT_PROOF_V2_PREPARED_NOT_EXECUTED")
