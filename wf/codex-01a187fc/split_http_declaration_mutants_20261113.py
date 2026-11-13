"""Retain original eight controls and separate the six new declaration controls."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-request-admission"
E = R / ".cache/p6-full-closure/early-portal-20261113/http-architecture-preflight-v1"
path = W / "tests/architecture/test_tripwires.py"
before = path.read_bytes()
proof = json.loads((E / "ROOT_SOURCE_PROOF_V5.json").read_bytes())
assert hashlib.sha256(before).hexdigest() == proof["current"]["tests/architecture/test_tripwires.py"]
(E / "static-v5/SOURCE_TEST_TRIPWIRES.py").write_bytes(before)
old = subprocess.check_output(["git", "show", "a9579ce1a74f6c0e56fef5590100cc47c78be95b:tests/architecture/test_tripwires.py"], cwd=R).decode("utf-8")
text = before.decode("utf-8")
name = "test_l12_http_policy_rows_reject_context_or_capability_expansion"
def span(source):
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = source.splitlines(keepends=True)
    start = min([node.lineno, *(n.lineno for n in node.decorator_list)]) - 1
    return "".join(lines[:start]), "".join(lines[start:node.end_lineno]), "".join(lines[node.end_lineno:])
head, previous, tail = span(text)
assert not tail.strip()
original_eight = span(old)[1]
new = '''


@pytest.mark.parametrize(
    "fault",
    ["decorated-enum", "enum-metaclass", "enum-type-parameter", "import-shadow", "relative-import", "wildcard-import"],
)
def test_l12_closed_declaration_rejects_binding_expansion(fault: str) -> None:
    prelude = (SRC_ROOT / "trader_domain/portal_http_prelude.py").read_text(encoding="utf-8")
    security = (SRC_ROOT / "trader_dash/security.py").read_text(encoding="utf-8")
    original = prelude
    if fault == "decorated-enum":
        prelude = prelude.replace("class WriteMethod(StrEnum):", "@foreign_decorator\\nclass WriteMethod(StrEnum):", 1)
    elif fault == "enum-metaclass":
        prelude = prelude.replace("class WriteMethod(StrEnum):", "class WriteMethod(StrEnum, metaclass=foreign_class):", 1)
    elif fault == "enum-type-parameter":
        prelude = prelude.replace("class WriteMethod(StrEnum):", "class WriteMethod[T = foreign_call()](StrEnum):", 1)
    elif fault == "import-shadow":
        prelude = prelude.replace("class WriteMethod(StrEnum):", "from enum import Enum as StrEnum\\n\\nclass WriteMethod(StrEnum):", 1)
    elif fault == "relative-import":
        prelude = prelude.replace("from enum import StrEnum", "from .enum import StrEnum", 1)
    else:
        prelude += "\\nfrom trader_domain.foreign_policy import *\\n"
    assert prelude != original
    with pytest.raises((AssertionError, StopIteration)):
        _assert_l12_http_policy_data_context(prelude, security)
'''
updated = head + original_eight + new
ast.parse(updated)
tmp = path.with_name(".test_tripwires.declaration-split.tmp")
assert not tmp.exists()
tmp.write_text(updated, encoding="utf-8", newline="\n")
assert path.read_bytes() == before
os.replace(tmp, path)
workflow = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v5_20261113.py"
raw = workflow.read_bytes()
source = raw.decode("utf-8")
changes = [
    ("ROOT_SOURCE_PROOF_V5.json", "ROOT_SOURCE_PROOF_V6.json"),
    ("static-v5", "static-v6"),
    ('    "test_l12_http_policy_rows_reject_context_or_capability_expansion",\n',
     '    "test_l12_http_policy_rows_reject_context_or_capability_expansion", "test_l12_closed_declaration_rejects_binding_expansion",\n'),
]
for old_value, new_value in changes:
    assert source.count(old_value) == 1
    source = source.replace(old_value, new_value, 1)
ast.parse(source)
target = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v6_20261113.py"
assert not target.exists()
target.write_text(source, encoding="utf-8", newline="\n")
inverse = source
for old_value, new_value in reversed(changes):
    assert inverse.count(new_value) == 1
    inverse = inverse.replace(new_value, old_value, 1)
assert inverse.encode("utf-8") == raw
(E / "HOST_PROOF_V6_ORCHESTRATION.json").write_text(json.dumps({
    "original_workflow_sha256": hashlib.sha256(raw).hexdigest(),
    "current_workflow_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_workflow_byte_exact": True, "original_eight_test_block_byte_exact_to_a957": True,
    "static_v5_complexity_refusal_preserved": True,
    "delta": "Separate six actual class/import declaration controls; same15total cases/14hostmutants, no scanner/policy/gate waiver"
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("ORIGINAL_EIGHT_RESTORED_SEPARATE_SIX_PREPARED")
