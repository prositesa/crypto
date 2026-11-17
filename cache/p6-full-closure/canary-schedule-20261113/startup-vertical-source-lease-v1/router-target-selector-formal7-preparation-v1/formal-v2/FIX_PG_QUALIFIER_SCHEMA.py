from pathlib import Path
import hashlib
import json

P = Path(__file__).parent
D = P / "source-cut-v1"
old = (P / "QUALIFY_DEFAULT_PG.py").read_bytes()
(P / "QUALIFY_DEFAULT_PG.before-origin-schema.py").write_bytes(old)
failure = {"status": "METADATA_QUALIFIER_FAILED_AFTER_INPUT_COMPARISON", "error": "KeyError: default_origin_main",
           "actual_producer_field": "origin_main", "original_pg_result_unchanged": True,
           "completed_after_input_qualification": "AFTER_INPUT_QUALIFICATION.json",
           "qualifier_sha256": hashlib.sha256(old).hexdigest()}
(D / "QUALIFIER_SCHEMA_FAILURE.json").write_bytes((json.dumps(failure, indent=2) + "\n").encode("utf-8"))
text = old.decode("utf-8")
text = text.replace('    assert not path.exists()\n    path.write_bytes((json.dumps(value, indent=2) + "\\n").encode("utf-8"))',
                    '    data = (json.dumps(value, indent=2) + "\\n").encode("utf-8")\n    if path.exists():\n        assert path.read_bytes() == data\n    else:\n        path.write_bytes(data)')
anchor = 'pg = {"status": "QUALIFIED_DEFAULT_FULL_GREEN", "source": source, "raw_result": pin(D / "DEFAULT_PG_RESULT.json"),'
replacement = '''adapted = dict(raw)
assert raw["origin_main"] == "c1870cc3b6a8b1e290a5520550bd27fa74c1ea03"
adapted["default_origin_main"] = raw["origin_main"]
adapted["source_record"] = pin(D / "DEFAULT_PG_RESULT.json")
adapted["schema_adapter"] = {"default_origin_main": "origin_main", "other_fields_changed": False}
adapted_path = D / "ADAPTED_RAW_PG.json"
save(adapted_path, adapted)
pg = {"status": "QUALIFIED_DEFAULT_FULL_GREEN", "source": source, "raw_result": pin(adapted_path),
      "original_raw_result": pin(D / "DEFAULT_PG_RESULT.json"),'''
assert text.count(anchor) == 1
text = text.replace(anchor, replacement)
text = text.replace('"default_origin_main": raw["default_origin_main"]', '"default_origin_main": raw["origin_main"]')
text = text.replace('module.validate_pg(raw, pg, source)', 'module.validate_pg(adapted, pg, source)')
target = P / "QUALIFY_DEFAULT_PG_V2.py"
assert not target.exists()
compile(text, str(target), "exec")
target.write_bytes(text.encode("utf-8"))
print("SCHEMA_ADAPTER_PREPARED_ORIGINAL_RESULT_UNCHANGED")
