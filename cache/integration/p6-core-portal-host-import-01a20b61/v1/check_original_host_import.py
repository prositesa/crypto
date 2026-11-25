from pathlib import Path
import hashlib, importlib.util, json, sys
C=Path(r"C:/Users/NSDAA/CRYPTO"); W=C/".claude/worktrees/p6-core-portal-host-import-01a20b61"; A=Path(__file__).resolve().parent
assert sys.platform=="win32"
p=W/"scripts/linux_gate.py"
spec=importlib.util.spec_from_file_location("_p6_actual_original_host_gate",p)
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
assert gate.ROOT==W
helper=gate._trade_portal_control_module()
assert Path(helper.__file__)==W/"scripts/linux_trade_portal_control.py"
assert helper.CASE=="core-trade-portal" and callable(helper.fresh_artifacts) and callable(helper._launch)
assert "fcntl" not in sys.modules
facts={"status":"ACTUAL_ORIGINAL_WINDOWS_HOST_METADATA_IMPORT_GREEN","platform":sys.platform,"original_gate_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"helper_sha256":hashlib.sha256(Path(helper.__file__).read_bytes()).hexdigest(),"original_fixed_loader":"_trade_portal_control_module","host_artifact_api_available":True,"fcntl_import_deferred_to_real_native_owner":True,"fresh_artifacts_or_native_or_product_called":False,"SSH_or_freeze_or_router_effects":False,"failed_before_archive":"40ad71369387482b887dace92ad6cd5bfa847df93118b482e37406d179187bfd"}
(A/"ACTUAL-HOST-IMPORT.json").write_text(json.dumps(facts,indent=2)+"\n",encoding="utf-8")
print(json.dumps(facts))
