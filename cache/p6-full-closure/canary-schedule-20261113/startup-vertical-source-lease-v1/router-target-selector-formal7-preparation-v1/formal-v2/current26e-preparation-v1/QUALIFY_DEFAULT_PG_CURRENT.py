"""Join actual PG and before/after inputs; never creates a gate result."""
from pathlib import Path
import hashlib
import importlib.util
import json

P = Path(__file__).parent.parent
D = Path(__file__).parent

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def pin(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

def save(path, value):
    data = (json.dumps(value, indent=2) + "\n").encode("utf-8")
    if path.exists():
        assert path.read_bytes() == data
    else:
        path.write_bytes(data)

source = read(D / "FROZEN.json")["source"]
raw = read(D / "DEFAULT_PG_RESULT.json")
assert raw["exit"] == 0 and raw["primary_error"] is None and not raw["after_errors"]
assert raw["source"] == source and raw["source_before_after_equal"] is True
assert raw["tool_sha256"] == "42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9"
after_operation = read(D / "INPUT_AFTER26E_RESULT.json")
assert after_operation["status"] == "CAPTURE_COMPLETE_REQUIRES_SOURCE_REVIEW" and after_operation["exit"] == 0
assert after_operation["source"] == source and after_operation["helper_unchanged"] is True
assert after_operation["helper_sha256"] == "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d"
assert after_operation["output_sha256"] == pin(D / "INPUT_AFTER26E.json")["sha256"]
before = read(D / "INPUT_BEFORE26E.json")
after = read(D / "INPUT_AFTER26E.json")
assert after["status"] == "FINITE_DELEGATION_INPUTS_CAPTURED_NOT_STANDALONE_READER_C0"
immutable = ("python", "environment_nonempty", "venv_cfg_sha256", "packages", "startup", "optional_orjson",
             "configuration", "startup_absence", "src")
assert all(before[key] == after[key] for key in immutable)
assert not any(after["environment_nonempty"].values()) and len(after["packages"]) == 61
assert before["bytecode_namespaces"]["outside_executed_namespace"] == after["bytecode_namespaces"]["outside_executed_namespace"]
cache_changes = {}
for key in ("compiled_caches", "editable_compiled_caches"):
    earlier, later = before[key], after[key]
    cache_changes[key] = {"added": sorted(set(later) - set(earlier)), "removed": sorted(set(earlier) - set(later)),
                          "changed": sorted(name for name in set(earlier) & set(later) if earlier[name] != later[name])}
    # Both captures independently use the same reviewed compiler/source-loader
    # rules. Mutable bytecode may differ; immutable defining sources may not.
    for name in set(earlier) & set(later):
        if "source_sha256" in earlier[name] and "source_sha256" in later[name]:
            assert earlier[name]["source_sha256"] == later[name]["source_sha256"]
after_path = D / "AFTER_INPUT_QUALIFICATION.json"
save(after_path, {"status": "QUALIFIED_CURRENT_DELEGATION_AFTER", "source": source,
                  "operation": pin(D / "INPUT_AFTER26E_RESULT.json"), "input": pin(D / "INPUT_AFTER26E.json"),
                  "before_input": pin(D / "INPUT_BEFORE26E.json"), "immutable_inputs_equal": list(immutable),
                  "mutable_cache_changes_revalidated": cache_changes, "bytecode_immutable_claim": False})
stdout = (D / "DEFAULT_PG.stdout").read_text(encoding="utf-8")
emitted = [line.removeprefix("PREGATE-AFFECTED ") for line in stdout.splitlines() if line.startswith("PREGATE-AFFECTED ")]
assert len(emitted) == 1 and "PREGATE GREEN (static)." in stdout and "PREGATE RED" not in stdout
scope = json.loads(emitted[0])
expected = ["tests/architecture", "tests/safebox/gate/test_si5c_system.py", "tests/unit/scaffold/test_linux_gate.py",
            "tests/unit/scaffold/test_linux_gate_router.py", "tests/unit/scaffold/test_linux_gate_serial.py",
            "tests/unit/scaffold/test_linux_si9_root_control.py", "tests/unit/scaffold/test_root_namespace_view.py"]
assert scope == expected
adapted = dict(raw)
assert raw["origin_main"] == "26e25763635393fbf231bfbbd94b194acb3bc5be"
adapted["default_origin_main"] = raw["origin_main"]
adapted["source_record"] = pin(D / "DEFAULT_PG_RESULT.json")
adapted["schema_adapter"] = {"default_origin_main": "origin_main", "other_fields_changed": False}
adapted_path = D / "ADAPTED_RAW_PG.json"
save(adapted_path, adapted)
pg = {"status": "QUALIFIED_DEFAULT_FULL_GREEN", "source": source, "raw_result": pin(adapted_path),
      "original_raw_result": pin(D / "DEFAULT_PG_RESULT.json"),
      "included_RAW_and_all_metadata_before_after_exact": True, "original_default_argv_only": True,
      "reader_closure_closed": True, "tool_sha256": raw["tool_sha256"], "actual_affected_paths": scope,
      "default_origin_main": raw["origin_main"], "default_merge_base": raw["default_merge_base"],
      "before_input": pin(D / "CURRENT_INPUT_QUALIFICATION.json"), "after_input": pin(after_path),
      "whole_phase_acceptance": False}
assert hashlib.sha256((P / "DISPATCHER.py").read_bytes()).hexdigest() == "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
spec = importlib.util.spec_from_file_location("qualify_pg_record", P / "DISPATCHER.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.validate_pg(adapted, pg, source)
pg_path = D / "DEFAULT_PG_QUALIFIED.json"
save(pg_path, pg)
reader = read(D / "READER_ADMISSION.json")
reader.update(default_pg=pin(pg_path), after_input=pin(after_path))
save(D / "ORIGINAL845_READER_QUALIFIED.json", reader)
print(json.dumps({"status": pg["status"], "source": source, "affected_paths": scope,
                  "pg": pin(pg_path), "after": pin(after_path), "reader": pin(D / "ORIGINAL845_READER_QUALIFIED.json")}))
