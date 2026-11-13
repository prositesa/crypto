"""Keep original proof strict while extracting one static binding helper."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
source = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v2_20261113.py"
raw = source.read_bytes()
text = raw.decode("utf-8")
changes = [
    ('E / "ROOT_SOURCE_PROOF_V2.json"', 'E / "ROOT_SOURCE_PROOF_V3.json"'),
    ('E / "static-v2"', 'E / "static-v3"'),
    (
        '    "_assert_l12_http_policy_data_context", "test_l12_http_policy_rows_are_owned_data_with_exact_context",\n',
        '    "_assert_l12_closed_vocabulary_bindings", "_assert_l12_http_policy_data_context", "test_l12_http_policy_rows_are_owned_data_with_exact_context",\n',
    ),
    (
        'node = next(n for n in new_ast.body if isinstance(n, ast.FunctionDef) and n.name == "_assert_l12_http_policy_data_context")\n'
        'namespace = {"ast": ast, "scan_scope_law": scanner.scan_scope_law}\n'
        'exec(compile(ast.Module(body=[node], type_ignores=[]), "<only-root-owned-source-context>", "exec"), namespace)\n'
        'guard = namespace[node.name]\n',
        'nodes = [n for n in new_ast.body if isinstance(n, ast.FunctionDef) and n.name in {"_assert_l12_closed_vocabulary_bindings", "_assert_l12_http_policy_data_context"}]\n'
        'assert len(nodes) == 2\n'
        'namespace = {"ast": ast, "scan_scope_law": scanner.scan_scope_law}\n'
        'exec(compile(ast.Module(body=nodes, type_ignores=[]), "<only-root-owned-source-context>", "exec"), namespace)\n'
        'guard = namespace["_assert_l12_http_policy_data_context"]\n',
    ),
]
for old, new in changes:
    assert text.count(old) == 1
    text = text.replace(old, new, 1)
ast.parse(text)
target = R / "_wf/codex-01a187fc/verify_http_architecture_delta_v3_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
E = R / ".cache/p6-full-closure/early-portal-20261113/http-architecture-preflight-v1"
(E / "HOST_PROOF_V3_ORCHESTRATION.json").write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "scope": "HOST_AST_ONLY_NOT_GATE",
    "delta": "Extract one exact source-context binding helper after retained static complexity refusal; same12mutants/source4/scanner/grants"
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("HTTP_ROOT_PROOF_V3_PREPARED_NOT_EXECUTED")
