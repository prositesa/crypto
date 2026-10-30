from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

CACHE = Path(__file__).resolve().parent
FROZEN = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/core-link-idle-v1/native-repair")
PYTHON = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe")
HEAD = "fc82629507c7d2451b367dfc9c4f73f05df26125"
ARCHIVE_SHA256 = "d096daed3ff546be3701a7f9695408cbf7d8a9335af305db67156b97eb2e6ce9"
EPOCH = "1793355484"
SOURCE = CACHE / "build-source-fc8262950"
OUTPUT = CACHE / "wheels-fc8262950"
TEMP = CACHE / "temp-fc8262950"
PACKAGES = {"trader", "trader_domain", "trader_harness", "trader_shim", "trader_ctl", "trader_dash", "trader_lab", "trader_safebox"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(name: str, value: object) -> None:
    (CACHE / name).write_text(json.dumps(value, sort_keys=True, ensure_ascii=True, indent=2) + "\n", encoding="utf-8", newline="\n")


def file_map(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


def main() -> None:
    manifest_bytes = (FROZEN / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    archive_bytes = (FROZEN / "frozen.zip").read_bytes()
    assert manifest["head"] == HEAD
    assert manifest["all_git_blobs_match"] is True
    assert manifest["file_count"] == 1891 == len(manifest["files"])
    assert manifest["archive_sha256"] == ARCHIVE_SHA256 == sha(archive_bytes)
    expected = manifest["files"]
    for path in (SOURCE, OUTPUT, TEMP):
        assert not path.exists(), f"new controlled target already exists: {path.name}"
        assert path.parent.resolve() == CACHE
    with zipfile.ZipFile(FROZEN / "frozen.zip") as archive:
        names = [i.filename for i in archive.infolist()]
        assert len(names) == len(set(names))
        files = {i.filename: i for i in archive.infolist() if not i.is_dir()}
        assert set(files) == set(expected)
        for name, info in files.items():
            parts = PurePosixPath(name)
            assert not parts.is_absolute() and ".." not in parts.parts and "\\" not in name
            assert stat.S_IFMT(info.external_attr >> 16) in {0, stat.S_IFREG}
            assert sha(archive.read(info)) == expected[name], name
        project = tomllib.loads(archive.read("pyproject.toml").decode("utf-8"))
        dev_lock_bytes = archive.read("requirements-dev.lock")
        dev_lock = dev_lock_bytes.decode("utf-8")
        assert project["build-system"] == {"requires": ["setuptools==84.0.0"], "build-backend": "setuptools.build_meta"}
        assert "setuptools==84.0.0" in project["project"]["optional-dependencies"]["dev"]
        pins = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)", dev_lock, flags=re.MULTILINE))
        assert pins["setuptools"] == "84.0.0" and pins["packaging"] == "26.3"
        tools_code = "import importlib.metadata,json,sys; names=('pip','setuptools','packaging'); print(json.dumps({'python':sys.version,'versions':{n:importlib.metadata.version(n) for n in names}},sort_keys=True))"
        probe = subprocess.run([str(PYTHON), "-I", "-B", "-c", tools_code], capture_output=True, timeout=30, check=True)
        (CACHE / "tool-probe.stdout").write_bytes(probe.stdout)
        (CACHE / "tool-probe.stderr").write_bytes(probe.stderr)
        tools = json.loads(probe.stdout.decode("utf-8"))
        assert tools["versions"]["setuptools"] == pins["setuptools"]
        assert tools["versions"]["packaging"] == pins["packaging"]
        write_json("preflight.json", {"claim": "804f10309", "head": HEAD, "archive_sha256": ARCHIVE_SHA256, "manifest_sha256": sha(manifest_bytes), "source_file_count": len(expected), "all_frozen_zip_file_sha256_match_manifest": True, "root_all_git_blobs_match_receipt": manifest["all_git_blobs_match"], "source_basis": manifest["source_basis"], "excluded_worktree_at_freeze": manifest["worktree_status_at_freeze"], "tools": tools, "required_build_backend_pin": pins["setuptools"], "packaging_dev_pin": pins["packaging"], "requirements_dev_lock_sha256": sha(dev_lock_bytes), "pip_pin": None, "pip_role": "existing command runner, not repository-pinned backend; version recorded, no replacement/install/download", "external_wheel_distribution": "not required by setuptools84 built-in bdist_wheel", "source_date_epoch": {"value": EPOCH, "origin": "readonly git show -s --format=%ct fc82629507c7d2451b367dfc9c4f73f05df26125"}})
        SOURCE.mkdir()
        OUTPUT.mkdir()
        TEMP.mkdir()
        for name, info in files.items():
            destination = SOURCE.joinpath(*PurePosixPath(name).parts)
            assert destination.resolve().is_relative_to(SOURCE.resolve())
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.read(info))
    before = file_map(SOURCE)
    assert before == expected
    write_json("source-before.json", before)
    env = {
        "SystemRoot": os.environ.get("SystemRoot", "C:/Windows"),
        "WINDIR": os.environ.get("WINDIR", "C:/Windows"),
        "COMSPEC": "C:/Windows/System32/cmd.exe",
        "PATH": "C:/Windows/System32;C:/Python314;C:/Users/NSDAA/CRYPTO/.venv/Scripts",
        "TEMP": str(TEMP), "TMP": str(TEMP), "SOURCE_DATE_EPOCH": EPOCH,
        "PIP_CONFIG_FILE": os.devnull, "PYTHONDONTWRITEBYTECODE": "1",
    }
    command = [str(PYTHON), "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-input", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "--no-cache-dir", "--wheel-dir", str(OUTPUT), str(SOURCE)]
    write_json("build-command.json", {"argv": command, "cwd": str(CACHE), "environment_keys": sorted(env), "environment_policy": "fixed minimal nonsensitive env; no user profile, credential/index/proxy env inherited; only Windows system-directory strings retained; PIP_CONFIG_FILE devnull", "timeout_seconds": 120, "network_controls": "no-index + no-deps + no-build-isolation; no version check; no install/download requested", "source_date_epoch": EPOCH})
    build = subprocess.run(command, cwd=CACHE, env=env, capture_output=True, timeout=120, check=False)
    (CACHE / "build.stdout").write_bytes(build.stdout)
    (CACHE / "build.stderr").write_bytes(build.stderr)
    after_all = file_map(SOURCE)
    after_original = {name: after_all[name] for name in expected}
    assert after_original == before
    generated = {name: value for name, value in after_all.items() if name not in expected}
    write_json("source-after.json", after_original)
    write_json("generated-source-build-artifacts.json", generated)
    write_json("temporary-build-artifacts.json", file_map(TEMP))
    write_json("build-result.json", {"exit_code": build.returncode, "stdout_sha256": sha(build.stdout), "stderr_sha256": sha(build.stderr), "source_original_files_before_after_equal": True, "generated_source_artifact_count": len(generated), "artifact_policy": "new clean cache build source only; generated build/lib and egg-info outputs are build artifacts, not tracked source"})
    assert build.returncode == 0, "offline wheel build failed; original stdout/stderr retained"
    wheels = list(OUTPUT.glob("*.whl"))
    assert len(wheels) == 1
    wheel_path = wheels[0]
    wheel_bytes = wheel_path.read_bytes()
    spec = importlib.util.spec_from_file_location("program_wheel_frozen_release_manifest", SOURCE / "deploy/router/release_manifest.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    target = module.Target("cp314", "manylinux_2_41_aarch64")
    info = module.inspect_wheel(wheel_path.name, wheel_bytes, target)
    assert info.python_tags == {"py3"} and info.abi_tags == {"none"} and info.platform_tags == {"any"}
    contents = module.wheel_contents(wheel_bytes)
    dist_info = info.dist_info
    allowed_metadata = {"METADATA", "WHEEL", "top_level.txt", "RECORD"}
    inventory = {}
    package_paths = set()
    for name, data in contents.items():
        parts = PurePosixPath(name).parts
        assert not any(p in {"tests", ".cache", "__pycache__", "home", ".env", ".git", ".claude"} for p in parts)
        if parts[0] in PACKAGES:
            rel = "src/" + name
            assert rel in expected and sha(data) == expected[rel], name
            assert name.endswith((".py", ".typed", ".json", ".toml", ".sql")), name
            package_paths.add(name)
            source_rel = rel
        else:
            assert parts[0] == dist_info and len(parts) == 2 and parts[1] in allowed_metadata, name
            source_rel = None
        inventory[name] = {"bytes": len(data), "sha256": sha(data), "frozen_source": source_rel}
    required_modules = {name.removeprefix("src/") for name in expected if name.startswith("src/") and PurePosixPath(name).parts[1] in PACKAGES and name.endswith((".py", "/py.typed"))}
    assert required_modules <= package_paths
    sql = {name: expected[name] for name in expected if name.startswith("src/trader/store/migrations/") and name.endswith(".sql")}
    assert len(sql) == 4
    assert all(contents[name.removeprefix("src/")] == (SOURCE/name).read_bytes() for name in sql)
    harness = {name: expected[name] for name in expected if name.startswith("src/trader_harness/") and name.endswith((".py", "/py.typed"))}
    assert harness and all(name.removeprefix("src/") in package_paths for name in harness)
    metadata = BytesParser().parsebytes(contents[dist_info + "/METADATA"])
    wheel_metadata = BytesParser().parsebytes(contents[dist_info + "/WHEEL"])
    assert metadata["Name"] == "trader-desktop" and metadata["Version"] == "0.0.0.dev0"
    assert metadata["Requires-Python"] == ">=3.14,<3.15"
    assert wheel_metadata["Root-Is-Purelib"] == "true" and wheel_metadata.get_all("Tag") == ["py3-none-any"]
    write_json("wheel-inventory.json", inventory)
    write_json("metadata-field-inventory.json", {"METADATA": list(metadata.raw_items()), "WHEEL": list(wheel_metadata.raw_items())})
    write_json("sql-migrations.json", {name: {"sha256": digest, "bytes": len(contents[name.removeprefix("src/")]), "wheel_member": name.removeprefix("src/"), "exact_source_bytes": True} for name, digest in sql.items()})
    write_json("required-harness-modules.json", harness)
    assert sha((FROZEN / "frozen.zip").read_bytes()) == ARCHIVE_SHA256
    assert (FROZEN / "manifest.json").read_bytes() == manifest_bytes
    assert {name: sha((SOURCE/name).read_bytes()) for name in expected} == expected
    result = {"claim": "804f10309", "status": "QUALIFIED_WINDOWS_OFFLINE_PROGRAM_WHEEL_DATA_ONLY", "head": HEAD, "frozen_archive_sha256": ARCHIVE_SHA256, "frozen_source_files": len(expected), "all_original_source_sha256_before_after_held": True, "clean_cache_build_source": str(SOURCE), "build_exit_code": build.returncode, "wheel": {"path": str(wheel_path), "sha256": sha(wheel_bytes), "bytes": len(wheel_bytes), "info": {field.name: sorted(value) if isinstance(value, frozenset) else value for field in dataclasses.fields(info) for value in [getattr(info, field.name)]}, "record_and_metadata_inspected_by": "frozen deploy/router/release_manifest.py inspect_wheel", "inspector_sha256": expected["deploy/router/release_manifest.py"], "target": {"python": target.python, "platform": target.platform}, "pure_python_tag": "py3-none-any", "compatible_as_data": True, "entries": len(contents), "required_python_and_typed_source_files_present": len(required_modules), "harness_source_files_exact": len(harness), "all_committed_store_sql_files_exact": len(sql), "store_sql_total_bytes": sum(len(contents[name.removeprefix("src/")]) for name in sql), "unlisted_package_file_count": 0, "tests_cache_home_env_private_files_admitted": False}, "build_tools": tools, "pip_repository_pin": None, "build_backend_pin_validated": True, "packaging_dev_pin_validated": True, "generated_source_build_artifacts": len(generated), "no_install": True, "no_download_or_dependency_resolution_requested": True, "program_or_provider_runtime_executed": False, "pytest_or_native_tests_run": False, "ARM_or_emulation_executed": False, "active_worktree_used_for_build": False, "active_ROOT_policy_WIP": "excluded by committed frozen snapshot; current policy2 WIP not this artifact; refresh payload after future source integration", "limits": ["DATA packaging evidence only; no Core/paper/market schema or runtime acceptance", "Windows pure-Python build accepted as wheel DATA by aarch64 Target; no aarch64 execution", "No complete locked runtime environment, image, target, deployment, release or phase closure proved", "Existing pip runner version recorded but repository does not pin pip; backend and dev packaging pins matched", "Public program version remains actual metadata 0.0.0.dev0; no schema/range/version invented"]}
    result["evidence_sha256"] = {p.name: sha(p.read_bytes()) for p in sorted(CACHE.iterdir()) if p.is_file() and p.name not in {"result.json", "failure.json"}}
    write_json("result.json", result)
    print(json.dumps({"status": result["status"], "wheel_sha256": result["wheel"]["sha256"], "wheel_bytes": result["wheel"]["bytes"], "sql_files": len(sql), "harness_files": len(harness), "result_sha256": sha((CACHE/"result.json").read_bytes())}, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        write_json("failure.json", {"status": "HELD", "exception_type": type(exc).__name__, "detail": str(exc), "source_head": HEAD, "failure_artifacts_preserved": True, "no_runtime_acceptance": True})
        raise
