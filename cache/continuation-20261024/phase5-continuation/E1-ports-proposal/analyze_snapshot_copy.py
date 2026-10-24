"""Static installed-library contract review only; no pydantic/project import."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
site=ROOT/".venv/Lib/site-packages"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
inputs={
    "version":site/"pydantic/version.py",
    "model_dump":site/"pydantic/main.py",
    "generator":site/"pydantic/_internal/_generate_schema.py",
    "core_schema":site/"pydantic_core/core_schema.py",
    "instrument":WT/"src/trader_domain/venues.py",
    "producer":WT/"src/trader_domain/venue_models.py",
    "tests":WT/"tests/unit/execution/test_venue_models.py",
    "lock":WT/"requirements-dev.lock",
}
texts={name:path.read_text(encoding="utf-8") for name,path in inputs.items()}
assert "VERSION = '2.13.5'" in texts["version"]
assert "_COMPATIBLE_PYDANTIC_CORE_VERSION = '2.46.5'" in texts["version"]
assert "pydantic==2.13.5" in texts["lock"] and "pydantic-core==2.46.5" in texts["lock"]
assert "strict: Whether to require an exact instance of `cls`" in texts["core_schema"]
assert "if (plain) dataclass doesn't have config, we use the parent's config" in texts["generator"]
assert "return self.__pydantic_serializer__.to_python(" in texts["model_dump"]
tree=ast.parse(texts["instrument"])
key=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="InstrumentKey")
assert any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="dataclass" for n in key.decorator_list)
assert not any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in {"__get_pydantic_core_schema__","__pydantic_serializer__"} for n in key.body)
producer=ast.parse(texts["producer"])
copy_function=next(n for n in producer.body if isinstance(n,ast.FunctionDef) and n.name=="_copy_snapshot")
scoped=next(n for n in producer.body if isinstance(n,ast.ClassDef) and n.name=="_ScopedInstrument")
detach=next(n for n in scoped.body if isinstance(n,ast.FunctionDef) and n.name=="_detach_key")
assert not any(isinstance(k,ast.keyword) and k.arg=="mode" and isinstance(k.value,ast.Constant) and k.value.value=="before" for deco in detach.decorator_list for k in (deco.keywords if isinstance(deco,ast.Call) else []))
receipt={
    "status":"STATIC_SERIALIZATION_STRICT_DATACLASS_CONTRACT_MISMATCH_NATIVE_CONFIRMATION_PENDING",
    "source_frozen_unchanged":True,
    "inputs":{name:{"path":str(path),"sha256":sha(path)} for name,path in inputs.items()},
    "installed_and_locked_versions":{"pydantic":"2.13.5","pydantic_core":"2.46.5"},
    "evidence":[
        {"path":str(inputs["core_schema"]),"lines":"3449-3506","fact":"Dataclass core schema explicitly documents strict as requiring an exact instance of cls; dataclass_exact_type is a declared native validation error."},
        {"path":str(inputs["generator"]),"lines":"1865-1868,1940-1955","fact":"Vanilla dataclass without custom config inherits parent strict config and uses native dataclass schema/default field serialization, including its post_init and frozen/slot semantics."},
        {"path":str(inputs["model_dump"]),"lines":"427-498","fact":"model_dump is dictionary serialization through SchemaSerializer.to_python, not a raw-field identity-preserving clone; default polymorphic/serialization settings apply."},
        {"path":str(inputs["instrument"]),"lines":"180-202","fact":"InstrumentKey is an ordinary frozen slotted dataclass with no custom Pydantic schema/serializer."},
        {"path":str(inputs["producer"]),"function":"_copy_snapshot","line":copy_function.lineno,"fact":"Scoped snapshot is serialized then model_validate(strict=True) is called. Its native key therefore crosses serialization into a mapping before the strict dataclass field validator; the after _detach_key cannot repair rejected input."}
    ],
    "result":"The installed schema contracts support the predicted dataclass_exact_type mismatch on a normal native InstrumentKey snapshot clone. No runtime call has been executed here: native132 remains the authority for the actual trace/count.",
    "expected_existing_new_oracles":[
        {"node":"tests/unit/execution/test_venue_models.py::test_result_keeps_legacy_read_outcome_and_readonly_stable_write_reason_separate","kind":"valid native record -> actual wrapper copy; expected product call failure before assertion"},
        {"node":"tests/unit/execution/test_venue_models.py::test_only_an_accepted_result_can_carry_native_facts[ACCEPTED]","kind":"same product copy contract"},
        {"node":"tests/unit/execution/test_venue_models.py::test_result_copies_snapshots_and_refuses_mutable_or_cross_book_collections","kind":"same product tuple-copy contract"},
        {"node":"tests/unit/execution/test_venue_models.py::test_order_and_algo_snapshots_preserve_native_string_ids_and_unknown_states","kind":"separate negative fixture also uses normal.model_dump(); expected quantity failure can be masked by invalid serialized key, so its raw-input construction must preserve native key too if confirmed"}
    ],
    "minimal_proposed_repair_if_actual_trace_confirms":"Copy/revalidate declared raw field values ({name:getattr(value,name) for name in type(value).model_fields}) with existing strict validators, so native InstrumentKey/Scope retain their typed input form and detach normally. Do not relax strict, coerce key dictionaries, remove validation, or change financial/venue policies. Correct only the affected negative fixture raw-field reconstruction separately; keep its quantity assertion unchanged.",
    "limitations":"The native validator/serializer implementation is compiled; no claim of an observed Rust exception, exact actual message, failed-node count or completed RED is made from static analysis.",
    "executed":{"project_or_pydantic_imports":0,"pytest":0,"native":0,"source_edits":0}
}
out=HERE/"snapshot-copy-static-concern.json"
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
print(json.dumps({"path":str(out),"sha256":sha(out),"status":receipt["status"]},indent=2))
