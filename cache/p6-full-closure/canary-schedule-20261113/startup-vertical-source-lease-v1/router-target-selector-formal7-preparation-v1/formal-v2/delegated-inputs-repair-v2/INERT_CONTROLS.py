"""Public scratch only. No project Git, package import or delegated capture."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import base64
import csv
import hashlib
import importlib.util
import io
import json
import marshal
import os
import stat
import struct
import sys
import tempfile

P = Path(__file__).parent
target = P.parent / "DELEGATED_INPUTS.py"
initial = target.read_bytes()
compile(initial, str(target), "exec")
spec = importlib.util.spec_from_file_location("delegated_inputs_inert", target)
assert spec is not None and spec.loader is not None
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)
results = []


def ok(name, check):
    check()
    results.append({"control": name, "pass": True})


def refuse(name, callback):
    try:
        callback()
    except (RuntimeError, ValueError, OSError):
        results.append({"control": name, "pass": True})
    else:
        raise AssertionError("did not refuse: " + name)


def expect(condition):
    assert condition


def pyc(source, source_data, *, hash_based=True, altered_code=None, altered_hash=False, altered_time=False):
    code = compile(source_data if altered_code is None else altered_code, str(source), "exec", dont_inherit=True)
    if hash_based:
        h = b"bad-hash" if altered_hash else importlib.util.source_hash(source_data)
        header = importlib.util.MAGIC_NUMBER + struct.pack("<I", 3) + h
    else:
        stamp = int(source.stat().st_mtime) + int(altered_time)
        header = importlib.util.MAGIC_NUMBER + struct.pack("<III", 0, stamp & 0xFFFFFFFF, len(source_data))
    return header + marshal.dumps(code)


try:
    expected_packages = {"mypy", "mypy_extensions", "typing_extensions", "librt", "ast_serialize", "pathspec",
                         "pydantic", "pydantic_core", "typing_inspection", "annotated_types", "ruff", "setuptools", "pywin32"}
    ok("exact_thirteen_packages_include_pathspec", lambda: expect(set(subject.PACKAGES) == expected_packages))
    require_root = P.resolve()
    assert require_root.is_relative_to(subject.R / ".cache")
    scratch_root = "\\\\?\\" + str(require_root) if os.name == "nt" else str(require_root)
    with tempfile.TemporaryDirectory(dir=scratch_root) as temporary:
        root = Path(temporary)
        assert root.is_absolute() and root.parent == Path(scratch_root)
        venv = root / "venv"
        site = venv / "Lib/site-packages"
        site.mkdir(parents=True)
        (venv / "Scripts").mkdir()
        ok("record_legitimate_scripts_parent", lambda: expect(subject.record_path("../../Scripts/mypy.exe", site=site, root=venv) == venv / "Scripts/mypy.exe"))
        with patch.object(Path, "lstat", side_effect=AssertionError("must reject before stat")):
            refuse("record_protected_component_before_normalize", lambda: subject.record_path("bootstrap.toml/../safe.py", site=site, root=venv))
            refuse("record_escape_before_stat", lambda: subject.record_path("../../../outside.py", site=site, root=venv))
            refuse("record_drive_before_stat", lambda: subject.record_path("C:/outside.py", site=site, root=venv))
        source = site / "public.py"
        raw = b"raise RuntimeError('source must never execute')\n"
        source.write_bytes(raw)
        cache = site / "__pycache__"
        cache.mkdir()
        compiled = cache / ("public." + sys.implementation.cache_tag + ".pyc")
        trusted = {source: hashlib.sha256(raw).hexdigest()}
        compiled.write_bytes(pyc(source, raw))
        ok("hashed_pyc_authenticated_without_execution", lambda: expect(subject.authenticate_pyc(compiled, venv, trusted)["mode"] == "hash"))
        compiled.write_bytes(pyc(source, raw, altered_code=b"print('untrusted bytecode')\n"))
        refuse("pyc_substituted_code", lambda: subject.authenticate_pyc(compiled, venv, trusted))
        compiled.write_bytes(pyc(source, raw, altered_hash=True))
        refuse("pyc_wrong_source_hash", lambda: subject.authenticate_pyc(compiled, venv, trusted))
        other_code = compile(raw, "C:/public-outside/no.py", "exec", dont_inherit=True)
        compiled.write_bytes(importlib.util.MAGIC_NUMBER + struct.pack("<I", 3) + importlib.util.source_hash(raw) + marshal.dumps(other_code))
        refuse("pyc_source_filename_outside_owned_source", lambda: subject.authenticate_pyc(compiled, venv, trusted))
        compiled.write_bytes(pyc(source, raw, hash_based=False))
        ok("timestamp_pyc_source_and_code_authenticated", lambda: expect(subject.authenticate_pyc(compiled, venv, trusted)["mode"] == "timestamp"))
        compiled.write_bytes(pyc(source, raw, hash_based=False, altered_time=True))
        refuse("pyc_wrong_source_timestamp", lambda: subject.authenticate_pyc(compiled, venv, trusted))
        with patch.object(subject, "safe_file", side_effect=AssertionError("unowned source must refuse first")):
            refuse("pyc_missing_source_ownership", lambda: subject.authenticate_pyc(compiled, venv, {}))
        real_lstat = Path.lstat
        def fake_lstat(path):
            if path == source:
                return SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0x400)
            return real_lstat(path)
        with patch.object(Path, "lstat", fake_lstat), patch.object(Path, "read_bytes", side_effect=AssertionError("junction must refuse before body")):
            refuse("file_reparse_before_body", lambda: subject.safe_file(source, venv))
        fake_entry = SimpleNamespace(name="child", path=str(site / "child"), stat=lambda follow_symlinks=False: SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=0x400))
        with patch.object(subject.os, "scandir", return_value=[fake_entry]):
            refuse("directory_reparse_before_descent", lambda: subject.entries(site, venv))
        ok("optional_orjson_absent", lambda: expect(subject.optional_orjson([]) == "ABSENT"))
        refuse("optional_orjson_present_not_adopted", lambda: subject.optional_orjson([(site / "orjson", None)]))

        work = root / "work"
        work.mkdir()
        config = ('[tool.mypy]\nplugins=["pydantic.mypy"]\nmypy_path="src"\ncache_dir=".cache/mypy"\nplatform="linux"\npython_version="3.13"\n'
                  '[tool.ruff]\ncache-dir=".cache/ruff"\nsrc=["src","tests","scripts","tools"]\n')
        config_path = work / "pyproject.toml"
        config_path.write_bytes(config.encode())
        ok("actual_parsed_local_config", lambda: expect(subject.qualify_config(work)["mypy"]["python_version"] == "3.13"))
        config_path.write_bytes((config + 'extend="../outside.toml"\n').encode())
        refuse("ruff_extend_refused", lambda: subject.qualify_config(work))
        config_path.write_bytes(config.replace('plugins=["pydantic.mypy"]', 'plugins=["other.plugin"]').encode())
        refuse("mypy_other_plugin_refused", lambda: subject.qualify_config(work))
        config_path.write_bytes(config.encode())
        closer = work / "tests/unit/scaffold"
        closer.mkdir(parents=True)
        (closer / ".ruff.toml").write_bytes(b"line-length=90\n")
        refuse("closest_changed_test_config_refused", lambda: subject.qualify_config(work))
        (closer / ".ruff.toml").unlink()
        (work / "mypy.ini").write_bytes(b"[mypy]\n")
        refuse("higher_priority_mypy_config_refused", lambda: subject.qualify_config(work))
        (work / "mypy.ini").unlink()

        startup = root / "startup"
        startup.mkdir()
        ok("startup_known_root_empty", lambda: expect(len(subject.startup_absence([(startup, root)])) == 1))
        for candidate in ("sitecustomize.py", "sitecustomize.pyc", "sitecustomize.cp314-win_amd64.pyd", "usercustomize.abi3.pyd"):
            path = startup / candidate
            path.write_bytes(b"public")
            refuse("startup_" + candidate, lambda: subject.startup_absence([(startup, root)]))
            path.unlink()
        (startup / "sitecustomize").mkdir()
        refuse("startup_package_directory", lambda: subject.startup_absence([(startup, root)]))
        (startup / "sitecustomize").rmdir()
        (startup / "__pycache__").mkdir()
        (startup / "__pycache__" / ("usercustomize." + sys.implementation.cache_tag + ".pyc")).write_bytes(b"public")
        refuse("startup_tagged_cached_form", lambda: subject.startup_absence([(startup, root)]))

        # A tiny distribution RECORD exercises the actual reader and census.
        pkg = site / "sample"
        pkg.mkdir()
        module = pkg / "__init__.py"
        body = b"value = 7\n"
        module.write_bytes(body)
        pkg_cache = pkg / "__pycache__"
        pkg_cache.mkdir()
        cache_file = pkg_cache / ("__init__." + sys.implementation.cache_tag + ".pyc")
        cache_file.write_bytes(pyc(module, body))
        info = site / "sample-1.dist-info"
        info.mkdir()
        (info / "METADATA").write_bytes(b"Name: sample\nVersion: 1\n")
        csv_output = io.StringIO()
        writer = csv.writer(csv_output, lineterminator="\n")
        for path in (module, info / "METADATA"):
            contents = path.read_bytes()
            encoded = base64.urlsafe_b64encode(hashlib.sha256(contents).digest()).rstrip(b"=").decode()
            writer.writerow([path.relative_to(site).as_posix(), "sha256=" + encoded, len(contents)])
        writer.writerow([cache_file.relative_to(site).as_posix(), "", ""])
        writer.writerow(["sample-1.dist-info/RECORD", "", ""])
        (info / "RECORD").write_bytes(csv_output.getvalue().encode())
        with patch.object(subject, "V", venv), patch.object(subject, "SITE", site), patch.object(subject, "PACKAGES", ("sample",)):
            candidates = subject.entries(site, venv)
            package_result, caches = subject.distribution_capture(candidates)
            ok("record_census_authenticates_unhashed_pyc", lambda: expect(len(package_result) == 1 and len(caches) == 1))
            original_record = (info / "RECORD").read_bytes()
            original_cache = cache_file.read_bytes()
            def record_with_hashed_cache(contents):
                rows = list(csv.reader(io.StringIO(original_record.decode())))
                encoded = base64.urlsafe_b64encode(hashlib.sha256(contents).digest()).rstrip(b"=").decode()
                rows[2] = [cache_file.relative_to(site).as_posix(), "sha256=" + encoded, str(len(contents))]
                text = io.StringIO()
                csv.writer(text, lineterminator="\n").writerows(rows)
                (info / "RECORD").write_bytes(text.getvalue().encode())
            record_with_hashed_cache(original_cache)
            package_result, caches = subject.distribution_capture(candidates)
            ok("record_hashed_pyc_still_authenticates_source", lambda: expect(len(caches) == 1))
            malicious_cache = pyc(module, body, altered_code=b"value = 900\n")
            cache_file.write_bytes(malicious_cache)
            record_with_hashed_cache(malicious_cache)
            refuse("record_hash_cannot_authorize_different_pyc_source", lambda: subject.distribution_capture(candidates))
            cache_file.write_bytes(original_cache)
            (info / "RECORD").write_bytes(original_record)
            (pkg / "unrecorded.py").write_bytes(b"public = True\n")
            refuse("package_unrecorded_import_candidate", lambda: subject.distribution_capture(candidates))
            (pkg / "unrecorded.py").unlink()
            (site / "sample.pyd").write_bytes(b"public-not-executable")
            refuse("top_level_competing_extension", lambda: subject.distribution_capture(subject.entries(site, venv)))

    assert target.read_bytes() == initial
    report = {"status": "PASS_INERT_PUBLIC_DELEGATION_CONTROLS_ONLY", "source_sha256": hashlib.sha256(initial).hexdigest(),
              "controls": results, "actual_capture": False, "actual_project_git": False,
              "package_imports_or_execution": False, "protected_body_reads": False}
    (P / "INERT_RESULT.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(json.dumps({"status": report["status"], "count": len(results), "source_sha256": report["source_sha256"]}))
except BaseException as error:
    (P / "INERT_FAILURE.json").write_bytes((json.dumps({"completed": results, "error_type": type(error).__name__, "error": str(error)}, indent=2) + "\n").encode())
    raise
