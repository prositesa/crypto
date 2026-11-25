"""CACHE-only setting DATA decoder reuse; no product import or tracked write."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PIN = "f808ca3d8984d5fab41b70da134597673d59ca99"
SOURCE = "src/trader/store/repos/paper_risk.py"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{PIN}:{path}"], cwd=ROOT)


original = snapshot(SOURCE)
text = original.decode()
before = '''        raw = _canonical_text(text)
        result = TypeAdapter(kind).validate_json(raw, strict=True)
        if canonical_bytes(plain_object(result)) != raw:
            raise ValueError("PAPER_NATIVE_SETTING_MODEL_NONCANONICAL")
        return result
'''
after = '''
        def parse() -> T:
            raw = _canonical_text(text)
            result = TypeAdapter(kind).validate_json(raw, strict=True)
            if canonical_bytes(plain_object(result)) != raw:
                raise ValueError("PAPER_NATIVE_SETTING_MODEL_NONCANONICAL")
            return result

        def detach(value: T) -> T:
            return value.model_copy(deep=True)

        return once_by_bytes_detached(
            f"paper_risk.native_setting_origin.{name}", text, parse, detach
        )
'''
assert text.count(before) == 1
candidate = text.replace(before, after).encode()
ast.parse(candidate)
assert candidate.decode().replace(after, before).encode() == original
(HERE / "paper_risk.original.py").write_bytes(original)
(HERE / "paper_risk.candidate.py").write_bytes(candidate)
for name, left, right, lpath, rpath in (
    ("setting-model.patch", original, candidate, SOURCE, SOURCE),
    ("setting-model.inverse.patch", candidate, original, SOURCE, SOURCE),
):
    patch = "".join(difflib.unified_diff(
        left.decode().splitlines(keepends=True), right.decode().splitlines(keepends=True),
        fromfile=f"a/{lpath}", tofile=f"b/{rpath}",
    )).encode()
    (HERE / name).write_bytes(patch)

old_tree = ast.parse(original)
new_tree = ast.parse(candidate)
old_outer = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == "_native_setting_origin")
new_outer = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == old_outer.name)
old_model = next(n for n in old_outer.body if isinstance(n, ast.FunctionDef) and n.name == "model")
new_model = next(n for n in new_outer.body if isinstance(n, ast.FunctionDef) and n.name == "model")
parse = next(n for n in new_model.body if isinstance(n, ast.FunctionDef) and n.name == "parse")
dump = lambda n: ast.dump(n, include_attributes=False)
assert [dump(n) for n in old_model.body[2:]] == [dump(n) for n in parse.body]
new_outer.body[new_outer.body.index(new_model)] = old_model
assert dump(old_tree) == dump(new_tree)

contracts = {}
for path in (
    "src/trader/sys/service/paper_order_records.py",
    "src/trader/sys/service/paper_plans.py",
    "src/trader/store/repos/paper.py",
    "src/trader/store/repos/paper_protection.py",
    "src/trader_domain/financial_job_scope.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_intent.py",
    "src/trader_domain/risk_limits.py",
    "src/trader_domain/risk_ports.py",
    "src/trader_domain/venue_models.py",
):
    data = snapshot(path)
    target = HERE / "contracts" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    contracts[path] = digest(data)

proof = {
    "status": "CACHE_ONLY_NOT_SOURCE_QUALIFICATION",
    "pin": PIN,
    "source": SOURCE,
    "original_sha256": digest(original),
    "candidate_sha256": digest(candidate),
    "patch_sha256": digest((HERE / "setting-model.patch").read_bytes()),
    "inverse_sha256": digest((HERE / "setting-model.inverse.patch").read_bytes()),
    "whole_original_bytes_after_inverse": True,
    "whole_original_ast_after_restoring_only_nested_model": True,
    "strict_parser_ast_verbatim_in_parse": True,
    "outer_model_text_type_guard_ast_held": [dump(n) for n in old_model.body[:2]] == [dump(n) for n in new_model.body[:2]],
    "fixed_field_kind_pairs": {
        "intent_json": "TradeIntent", "answer_json": "GateAnswer", "inputs_json": "RiskInputs",
        "limits_json": "RiskLimitSet", "request_json": "SettingRequest",
    },
    "no_new_import_or_function_signature_or_other_definition_change": True,
    "contracts": contracts,
}
(HERE / "candidate-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
print(json.dumps({k: v for k, v in proof.items() if k.endswith("sha256") or k in {"pin", "status"}}, indent=2))
