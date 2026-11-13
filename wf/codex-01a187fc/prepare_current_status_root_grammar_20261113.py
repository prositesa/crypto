"""Apply the already claimed Root-only current STATUS grammar; never run product code."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-grammar-v1"
name = "deploy/router/brain_account_homes.py"
p = W / name
old = p.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(old) == "e17a5a6ca2617b51ab48783c7fd4e100118cceec5e5d44502a211818fdd6d4a7"
assert not E.exists()
claim = json.loads((E.parent / "CLAIM.json").read_bytes())
assert name in claim["ownership"]["Root_serialized_final"]["production"]
integration_path = E.parent / "dependency-integration-v1/INTEGRATION.json"
assert sha(integration_path.read_bytes()) == "db3f1be1deed02fa9d28c0ec0f1d7deea553c8e3c3d7f42c7217fcb99cfa6987"
integration = json.loads(integration_path.read_bytes())
assert integration, "The exact dependency merge must be recorded before source author release."
release_path = E.parent / "dependency-timer-oracle-integration-v1/INTEGRATION.json"
assert sha(release_path.read_bytes()) == "e0bcf9c52ce1d543813c2f552588a3d8b20747388ceb78c07a51bb37ebc08deb"
before_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode("ascii").strip()
before = old.decode("utf-8")
after = before
changes = []

def replace(old_text: str, new_text: str) -> None:
    global after
    assert after.count(old_text) == 1
    after = after.replace(old_text, new_text, 1)
    changes.append((old_text, new_text))

fields = '''_CURRENT_STATUS_FIELDS: Final = frozenset(
    {
        "format",
        "purpose",
        "provider_id",
        "runner_uid",
        "account_id",
        "account_add_record_hash",
        "activation_record_hash",
        "context_generation",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "stable_installation_sha256",
        "observed_installation_sha256",
        "operation_id",
    }
)
'''
replace('_CATALOG_FIELDS: Final =', fields + '_CATALOG_FIELDS: Final =')
helper = '''def _current_status_reference(row: dict[str, object], provider: str, model: str) -> str:
    """Independent DATA grammar; existing AccountHomes supplies all native custody."""
    if model or row["purpose"] != "STARTUP":
        raise AccountError("ACCOUNT_CURRENT_STATUS_FIELDS_REFUSED")
    generation = row["context_generation"]
    if type(generation) is not int or not 1 <= generation <= _MAX_INTEGER:
        raise AccountError("ACCOUNT_CURRENT_STATUS_GENERATION_REFUSED")
    operation = _text(row["operation_id"], _DIGEST)
    for name in (
        "account_add_record_hash",
        "activation_record_hash",
        "stable_installation_sha256",
        "observed_installation_sha256",
    ):
        _text(row[name], _DIGEST)
    identity = {
        "format": "brain.current-account-status/v1",
        "provider": provider,
        **{
            name: row[name]
            for name in (
                "purpose",
                "account_id",
                "account_add_record_hash",
                "activation_record_hash",
                "context_generation",
                "start_nonce",
                "boot_id",
                "time_namespace",
                "stable_installation_sha256",
            )
        },
    }
    if hashlib.sha256(_canonical(identity)[:-1]).hexdigest() != operation:
        raise AccountError("ACCOUNT_CURRENT_STATUS_OPERATION_REFUSED")
    return "status/" + provider + ".json"


'''
replace('def decode_context(', helper + 'def decode_context(')
replace(
    '    expected = _STATUS_FIELDS if status else (_LOGIN_FIELDS if mode == "LOGIN" else _CALL_FIELDS)\n',
    '    current_status = status and row.get("format") == "brain.account-current-status-context.v1"\n'
    '    expected = (\n'
    '        _CURRENT_STATUS_FIELDS\n'
    '        if current_status\n'
    '        else (_STATUS_FIELDS if status else (_LOGIN_FIELDS if mode == "LOGIN" else _CALL_FIELDS))\n'
    '    )\n'
)
replace(
    '        + ("status" if status else ("login" if mode == "LOGIN" else "call"))\n',
    '        + (\n'
    '            "current-status"\n'
    '            if current_status\n'
    '            else ("status" if status else ("login" if mode == "LOGIN" else "call"))\n'
    '        )\n'
)
replace(
    '    wanted = _operation_reference(row, provider, mode, kind, model)\n',
    '    wanted = (\n'
    '        _current_status_reference(row, provider, model)\n'
    '        if current_status\n'
    '        else _operation_reference(row, provider, mode, kind, model)\n'
    '    )\n'
)
ast.parse(after, filename=name)
test_name = "tests/unit/deploy/test_brain_current_status_root.py"
template = R / "_wf/codex-01a187fc/current_status_root_test_template_20261113.py"
test_raw = template.read_bytes()
test_ast = ast.parse(test_raw.decode("utf-8"), filename=test_name)
test_rows = []
for node in test_ast.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
        count = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
                names = ast.literal_eval(dec.args[0])
                names = names.split(",") if isinstance(names, str) else names
                assert all(n.strip() != "request" for n in names)
                assert isinstance(dec.args[1], (ast.List, ast.Tuple))
                count *= len(dec.args[1].elts)
        test_rows.append({"selector": test_name + "::" + node.name, "literal_cases": count})
assert sum(row["literal_cases"] for row in test_rows) == 62
assert test_name in claim["ownership"]["Root_serialized_final"]["tests"]
assert not (W / test_name).exists()
inverse = after
for original, changed in reversed(changes):
    assert inverse.count(changed) == 1
    inverse = inverse.replace(changed, original, 1)
assert inverse.encode("utf-8") == old
old_ast = ast.parse(before)
new_ast = ast.parse(after)
changed_functions = {"decode_context", "_current_status_reference"}
old_functions = {n.name: ast.dump(n, include_attributes=False) for n in old_ast.body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_functions = {n.name: ast.dump(n, include_attributes=False) for n in new_ast.body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert set(new_functions) - set(old_functions) == {"_current_status_reference"}
assert all(new_functions[n] == v for n, v in old_functions.items() if n not in changed_functions)
E.mkdir()
(E / "brain_account_homes.before.py").write_bytes(old)
p.write_text(after, encoding="utf-8", newline="\n")
(W / test_name).write_bytes(test_raw)
result = {
    "source_head_before": before_head,
    "claim": sha((E.parent / "CLAIM.json").read_bytes()),
    "integration": sha(integration_path.read_bytes()),
    "source_release": sha(release_path.read_bytes()),
    "path": name, "before_sha256": sha(old), "after_sha256": sha(p.read_bytes()),
    "new_test": {"path": test_name, "sha256": sha(test_raw), "literal_cases": 62},
    "whole_byte_inverse": True, "all_other_top_level_classes_and_functions_AST_exact": True,
    "scope": "SOURCE_ONLY_UNQUALIFIED",
    "unchanged": [
        "RootPolicy and helper payload", "same AccountContext class",
        "AccountHomes custody and native claims", "old operation reference",
        "all existing tests"
    ],
    "next": "Independent source review, static checks and actual Linux controls after complete source freeze",
}
(E / "SOURCE_PROOF.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
(E / "LITERAL_SELECTORS.json").write_text(json.dumps(test_rows, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
