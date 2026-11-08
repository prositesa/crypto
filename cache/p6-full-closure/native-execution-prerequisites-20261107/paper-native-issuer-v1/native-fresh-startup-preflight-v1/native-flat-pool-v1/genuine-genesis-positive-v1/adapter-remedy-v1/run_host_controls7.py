import sys,importlib.util,json,traceback,hashlib
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201");sys.path[:0]=[str(W),str(W/"src")]
import pytest
p=W/"tests/unit/paper/test_financial_schema_adapters.py";spec=importlib.util.spec_from_file_location("e11_schema_controls",p);assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
cases=[]
for native in (True,False):cases.append((m.test_original_declared_proxy_policy_bytes_remain_exact,(native,)))
for field,value in [("version",True),("policy_id",""),("pools",())]:cases.append((m.test_policy_codec_matches_original_bytes_or_refusal,(field,value)))
for v in ("missing","extra","unsupported-proxy"):cases.append((m.test_complete_field_and_unsupported_proxy_refusals_remain_exact,(v,)))
for v in ("10000.00","1.0000E+4","NaN","Infinity"):cases.append((m.test_decimal_representation_and_nonfinite_refusals_remain_exact,(v,)))
for name in ("test_input_codec_bytes_and_new_values_are_not_cached","test_model_rebuild_same_class_uses_fresh_original_schema","test_changed_field_annotation_uses_original_fresh_refusal","test_mutated_existing_annotation_metadata_cannot_reuse_stale_validator","test_changed_dataclass_declaration_uses_original_fresh_refusal","test_unknown_mutable_annotation_is_not_registered_or_retained","test_incomplete_declared_metadata_uses_original_fresh_refusal"):
 cases.append((getattr(m,name),()))
rows=[]
with pytest.MonkeyPatch.context() as patch:
 m.test_proxy_policy_builds_only_required_final_root_adapter(patch);rows.append({"name":"constructorcount","result":"PASS"})
with pytest.MonkeyPatch.context() as patch:
 m.test_original_final_strict_json_validation_runs_for_every_encode(patch);rows.append({"name":"final_strict_json_each_call","result":"PASS"})
for native in (True,False):cases.append((m.test_original_derived_financial_cut_bytes_and_roundtrip_are_exact,(native,)))
for descriptor in ("classmethod","staticmethod"):
 with pytest.MonkeyPatch.context() as patch:
  m.test_changed_dependent_model_schema_hook_uses_original_fresh_refusal(patch,descriptor);rows.append({"name":"changed_dependent_model_schema_hook","descriptor":descriptor,"result":"PASS"})
for fn,args in cases:
 try:fn(*args)
 except Exception as error:
  traceback.print_exc();rows.append({"name":fn.__name__,"args":repr(args),"result":"FAIL","error":type(error).__name__+":"+str(error)})
 else:rows.append({"name":fn.__name__,"args":repr(args),"result":"PASS"})
print(json.dumps(rows,indent=2));out=Path(__file__).with_name("HOST_CONTROLS_7.json");assert not out.exists();out.write_text(json.dumps({"grade":"HOST_PURE_DOMAIN_ONLY_NOT_NATIVE_GATE","source_sha256":hashlib.sha256(Path(m.financial.__file__).read_bytes()).hexdigest(),"test_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"results":rows},indent=2)+"\n",encoding="utf-8");raise SystemExit(1 if any(r["result"]=="FAIL" for r in rows) else 0)
