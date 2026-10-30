from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import sys
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

CACHE = Path(__file__).resolve().parent
FROZEN = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/core-link-idle-v1/native-repair")
SOURCE = CACHE / "build-source-fc8262950"
OUTPUT = CACHE / "wheels-fc8262950"
HEAD = "fc82629507c7d2451b367dfc9c4f73f05df26125"
ARCHIVE = "d096daed3ff546be3701a7f9695408cbf7d8a9335af305db67156b97eb2e6ce9"
PACKAGES = {"trader", "trader_domain", "trader_harness", "trader_shim", "trader_ctl", "trader_dash", "trader_lab", "trader_safebox"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put(name: str, obj: object) -> None:
    (CACHE/name).write_text(json.dumps(obj,sort_keys=True,ensure_ascii=True,indent=2)+"\n",encoding="utf-8",newline="\n")


def main() -> None:
    preflight=json.loads((CACHE/"preflight.json").read_text(encoding="utf-8"))
    build=json.loads((CACHE/"build-result.json").read_text(encoding="utf-8"))
    manifest_bytes=(FROZEN/"manifest.json").read_bytes()
    manifest=json.loads(manifest_bytes)
    assert manifest["head"]==HEAD and manifest["archive_sha256"]==ARCHIVE
    assert manifest["all_git_blobs_match"] is True and manifest["file_count"]==1891
    assert sha((FROZEN/"frozen.zip").read_bytes())==ARCHIVE
    expected=manifest["files"]
    before=json.loads((CACHE/"source-before.json").read_text(encoding="utf-8"))
    after=json.loads((CACHE/"source-after.json").read_text(encoding="utf-8"))
    assert before==after==expected
    assert {name:sha((SOURCE/name).read_bytes()) for name in expected}==expected
    assert build["exit_code"]==0 and build["source_original_files_before_after_equal"] is True
    assert sha((CACHE/"build.stdout").read_bytes())==build["stdout_sha256"]
    assert sha((CACHE/"build.stderr").read_bytes())==build["stderr_sha256"]
    wheels=list(OUTPUT.glob("*.whl"))
    assert len(wheels)==1
    wheel=wheels[0]
    data=wheel.read_bytes()
    spec=importlib.util.spec_from_file_location("program_wheel_existing_release_manifest",SOURCE/"deploy/router/release_manifest.py")
    assert spec is not None and spec.loader is not None
    inspector=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=inspector
    spec.loader.exec_module(inspector)
    target=inspector.Target("cp314","manylinux_2_41_aarch64")
    info=inspector.inspect_wheel(wheel.name,data,target)
    assert info.python_tags=={"py3"} and info.abi_tags=={"none"} and info.platform_tags=={"any"}
    contents=inspector.wheel_contents(data)
    inventory={}
    package_paths=set()
    for name,member in contents.items():
        parts=PurePosixPath(name).parts
        assert not any(p in {"tests",".cache","__pycache__","home",".env",".git",".claude"} for p in parts)
        if parts[0] in PACKAGES:
            source="src/"+name
            assert source in expected and sha(member)==expected[source],name
            assert name.endswith((".py",".typed",".json",".toml",".sql")),name
            package_paths.add(name)
        else:
            assert parts[0]==info.dist_info and len(parts)==2 and parts[1] in {"METADATA","WHEEL","top_level.txt","RECORD"},name
            source=None
        inventory[name]={"bytes":len(member),"sha256":sha(member),"frozen_source":source}
    required={name.removeprefix("src/") for name in expected if name.startswith("src/") and PurePosixPath(name).parts[1] in PACKAGES and name.endswith((".py","/py.typed"))}
    assert required<=package_paths
    sql={name:digest for name,digest in expected.items() if name.startswith("src/trader/store/migrations/") and name.endswith(".sql")}
    assert len(sql)==4 and all(sha(contents[name.removeprefix("src/")])==digest for name,digest in sql.items())
    harness={name:digest for name,digest in expected.items() if name.startswith("src/trader_harness/") and name.endswith((".py","/py.typed"))}
    assert harness and all(sha(contents[name.removeprefix("src/")])==digest for name,digest in harness.items())
    metadata=BytesParser().parsebytes(contents[info.dist_info+"/METADATA"])
    wheel_metadata=BytesParser().parsebytes(contents[info.dist_info+"/WHEEL"])
    project=tomllib.loads((SOURCE/"pyproject.toml").read_text(encoding="utf-8"))
    expected_python=project["project"]["requires-python"]
    assert metadata["Name"]==project["project"]["name"] and metadata["Version"]==project["project"]["version"]
    assert {s.strip() for s in metadata["Requires-Python"].split(",")}=={s.strip() for s in expected_python.split(",")}
    assert wheel_metadata["Root-Is-Purelib"]=="true" and wheel_metadata.get_all("Tag")==["py3-none-any"]
    put("wheel-inventory.json",inventory)
    put("metadata-field-inventory.json",{"METADATA":list(metadata.raw_items()),"WHEEL":list(wheel_metadata.raw_items())})
    put("sql-migrations.json",{name:{"sha256":digest,"bytes":len(contents[name.removeprefix("src/")]),"wheel_member":name.removeprefix("src/"),"exact_source_bytes":True} for name,digest in sql.items()})
    put("required-harness-modules.json",harness)
    put("inspection-disposition.json",{"initial_result":"historical witness AssertionError after actual build EXIT0 and strict wheel/RECORD verification", "initial_failure_receipt_sha256":sha((CACHE/"failure.json").read_bytes()), "initial_qualification_script_sha256":sha((CACHE/"qualify.py").read_bytes()), "line":151,"cause":"literal Requires-Python order assumed in cache witness", "frozen_pyproject_requires_python":expected_python, "actual_wheel_requires_python":metadata["Requires-Python"],"repair":"compare exact same comma-separated constraints as sets, preserving each operator and version", "same_wheel_inspected_without_rebuild":True, "production_or_metadata_changed":False,"original_failure_bytes_preserved":True})
    assert {name:sha((SOURCE/name).read_bytes()) for name in expected}==expected
    assert sha((FROZEN/"frozen.zip").read_bytes())==ARCHIVE and (FROZEN/"manifest.json").read_bytes()==manifest_bytes
    result={"claim":"804f10309","status":"QUALIFIED_WINDOWS_OFFLINE_PROGRAM_WHEEL_DATA_ONLY","head":HEAD,"frozen_archive_sha256":ARCHIVE,"frozen_source_files":1891,"all_original_source_sha256_before_after_held":True,"new_clean_cache_build_source":str(SOURCE),"build_exit_code":0,"wheel":{"path":str(wheel),"sha256":sha(data),"bytes":len(data),"info":{f.name:sorted(v) if isinstance(v,frozenset) else v for f in dataclasses.fields(info) for v in [getattr(info,f.name)]},"inspector":"frozen deploy/router/release_manifest.py inspect_wheel + wheel_contents, including complete RECORD hashes/sizes/membership","inspector_sha256":expected["deploy/router/release_manifest.py"],"target":{"python":target.python,"platform":target.platform},"pure_python_tag":"py3-none-any","compatible_as_data":True,"entries":len(contents),"required_python_and_typed_source_files_present":len(required),"harness_source_files_exact":len(harness),"all_committed_store_sql_files_exact":len(sql),"store_sql_total_bytes":sum(len(contents[n.removeprefix("src/")]) for n in sql),"unlisted_package_files_admitted":0,"tests_cache_home_env_private_files_admitted":False,"requires_python_actual":metadata["Requires-Python"],"requires_python_frozen":expected_python,"requires_python_exact_constraints_match":True},"build_tools":preflight["tools"],"build_backend_pin_validated":True,"packaging_dev_pin_validated":True,"pip_repository_pin":None,"pip_runner_role":"existing26.1.2 orchestrator recorded; no repositorypip pin is claimed","generated_source_artifact_count":build["generated_source_artifact_count"],"historical_inspection_failure":"preserved failure.json/qualify.py; corrected order-only metadata witness in inspect_existing.py, same actual wheel, no rebuild","no_install":True,"no_download_or_dependency_resolution_requested":True,"program_or_provider_runtime_executed":False,"pytest_or_native_tests_run":False,"ARM_or_emulation_executed":False,"active_worktree_used_for_build":False,"active_ROOT_policy_WIP":"excluded by committed frozen snapshot; current policy2 WIP not this artifact; future integrated source needs payload refresh","limits":["DATA packaging proof only; no Core/paper/market schema/version/range invented or runtime ready claimed","Windows pure-Python build accepted as wheel DATA by cp314/aarch64 Target; no ARM execution","No locked complete programruntime/dependency closure/install/startup/image/target/deployment/release/phase acceptance","Existing backend+packaging versions checked against frozen pins; no fresh tool install/hash-verified toolwheel installation done"]}
    result["evidence_sha256"]={p.name:sha(p.read_bytes()) for p in sorted(CACHE.iterdir()) if p.is_file() and p.name!="result.json"}
    put("result.json",result)
    print(json.dumps({"status":result["status"],"wheel_sha256":sha(data),"wheel_bytes":len(data),"entries":len(contents),"sql_files":len(sql),"harness_files":len(harness),"required_py_typed_files":len(required),"result_sha256":sha((CACHE/"result.json").read_bytes())},sort_keys=True))


if __name__=="__main__":
    main()
