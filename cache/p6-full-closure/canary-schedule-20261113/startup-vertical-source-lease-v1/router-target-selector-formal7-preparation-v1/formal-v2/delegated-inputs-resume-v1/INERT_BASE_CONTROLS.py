"""New public scratch only; no actual installed-package hash, import or capture."""
from pathlib import Path
from unittest.mock import patch
import base64
import csv
import hashlib
import importlib.util
import io
import json
import marshal
import os
import struct
import sys
import tempfile

P = Path(__file__).parent
file = P / "PROPOSED_DELEGATED_INPUTS.py"
source = file.read_bytes()
compile(source, str(file), "exec")
spec = importlib.util.spec_from_file_location("proposal_public_controls", file)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
results = []


def passed(name):
    results.append({"control": name, "pass": True})


def refuse(name, callback):
    try:
        callback()
    except RuntimeError:
        passed(name)
    else:
        raise AssertionError("did not refuse " + name)


def bytecode(path, body):
    return (importlib.util.MAGIC_NUMBER + struct.pack("<I", 3) + importlib.util.source_hash(body)
            + marshal.dumps(compile(body, str(path), "exec", dont_inherit=True)))


def make_record(info, site, sources, caches):
    rows = []
    for path in sources:
        raw = path.read_bytes()
        pin = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
        rows.append([path.relative_to(site).as_posix(), "sha256=" + pin, str(len(raw))])
    rows.extend([[path.relative_to(site).as_posix(), "", ""] for path in caches])
    rows.append([info.name + "/RECORD", "", ""])
    text = io.StringIO()
    csv.writer(text, lineterminator="\n").writerows(rows)
    (info / "RECORD").write_bytes(text.getvalue().encode())


try:
    scratch = "\\\\?\\" + str(P.resolve()) if os.name == "nt" else str(P.resolve())
    with tempfile.TemporaryDirectory(dir=scratch) as temporary:
        root = Path(temporary)
        assert root.is_absolute() and root.parent == Path(scratch)
        venv = root / "venv"
        site = venv / "Lib/site-packages"
        core = site / "core"
        core.mkdir(parents=True)
        core_source = core / "__init__.py"
        core_body = b"raise RuntimeError('never execute this public control')\n"
        core_source.write_bytes(core_body)
        core_cache = core / "__pycache__" / ("__init__." + sys.implementation.cache_tag + ".pyc")
        core_cache.parent.mkdir()
        core_cache.write_bytes(bytecode(core_source, core_body))
        typed = site / "typed.py"
        typed_body = b"value = 100\n"
        typed.write_bytes(typed_body)
        shared = site / "__pycache__"
        shared.mkdir()
        typed_cache = shared / ("typed." + sys.implementation.cache_tag + ".pyc")
        typed_cache.write_bytes(b"MUST NOT READ UNSELECTED PYC")
        pytest_cache = shared / ("typed." + sys.implementation.cache_tag + "-pytest-9.1.1.pyc")
        pytest_cache.write_bytes(b"MUST NOT READ PYTEST CACHE")
        core_info, typed_info = site / "core-1.dist-info", site / "typed-1.dist-info"
        core_info.mkdir()
        typed_info.mkdir()
        make_record(core_info, site, [core_source], [core_cache])
        make_record(typed_info, site, [typed], [typed_cache])
        with patch.object(module, "V", venv), patch.object(module, "SITE", site), patch.object(module, "P", root), patch.object(module, "PACKAGES", ("core",)):
            candidates = module.entries(site, venv)
            original_safe_file = module.safe_file
            def checked_read(path, boundary):
                assert path not in {typed_cache, pytest_cache}, "unselected bytecode body read"
                return original_safe_file(path, boundary)
            with patch.object(module, "safe_file", side_effect=checked_read):
                packages, caches, namespaces = module.distribution_capture(candidates, root / "good.progress.jsonl")
            assert set(packages) == {"core-1.dist-info", "typed-1.dist-info"}
            assert len(caches) == 1 and len(namespaces["outside_executed_namespace"]) == 2
            assert packages["typed-1.dist-info"]["files"][typed.relative_to(venv).as_posix()]["sha256"] == hashlib.sha256(typed_body).hexdigest()
            passed("all_static_inputs_with_fixed_execution_namespace")
            passed("unselected_normal_and_pytest_cache_bodies_not_read")
            candidate = module.checkpoint_package_candidates(root / "good.progress.jsonl")
            assert set(candidate["packages"]) == {"core-1.dist-info", "typed-1.dist-info"}
            assert candidate["status"] == "CANDIDATE_FACTS_REQUIRE_SAME_FROZEN_INPUT_QUALIFICATION"
            passed("completed_package_facts_recoverable_not_auto_acceptance")
            with (root / "good.progress.jsonl").open("ab") as stream:
                stream.write(b'{"partial":')
            candidate = module.checkpoint_package_candidates(root / "good.progress.jsonl")
            assert candidate["truncated_tail"] and len(candidate["packages"]) == 2
            passed("partial_last_frame_preserves_prior_package_facts")
            typed.write_bytes(b"value = 900\n")
            refuse("unselected_static_source_integrity_still_required", lambda: module.distribution_capture(candidates, root / "failed.progress.jsonl"))
            candidate = module.checkpoint_package_candidates(root / "failed.progress.jsonl")
            assert set(candidate["packages"]) == {"core-1.dist-info"} and candidate["terminal"] == "ERROR"
            passed("later_package_failure_preserves_completed_package")
            typed.write_bytes(typed_body)
            legacy = core / "__init__.pyc"
            legacy.write_bytes(bytecode(core_source, b"different = 1\n"))
            refuse("legacy_selected_bytecode_still_authenticates", lambda: module.distribution_capture(candidates))
            legacy.unlink()
            rogue = core / "rogue.py"
            rogue.write_bytes(b"unregistered = 1\n")
            refuse("unregistered_selected_source_still_refused", lambda: module.distribution_capture(candidates))
            rogue.unlink()
            orphan = shared / ("orphan." + sys.implementation.cache_tag + ".pyc")
            orphan.write_bytes(b"not admitted by absence")
            refuse("unowned_tagged_cache_not_blindly_waived", lambda: module.distribution_capture(candidates))
            orphan.unlink()
            competing = site / "core.pyd"
            competing.write_bytes(b"unregistered native file")
            refuse("unregistered_native_candidate_still_refused", lambda: module.distribution_capture(module.entries(site, venv)))
    assert file.read_bytes() == source
    result = {"status": "PASS_NEW_PUBLIC_INERT_CONTROLS_ONLY", "source_sha256": hashlib.sha256(source).hexdigest(),
              "controls": results, "actual_package_hashes": 0, "actual_capture": False,
              "actual_project_git": False, "package_imports": False}
    (P / "INERT_PROPOSAL_RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
    print(json.dumps({"status": result["status"], "controls": len(results), "source_sha256": result["source_sha256"]}))
except BaseException as error:
    (P / "INERT_PROPOSAL_FAILURE.json").write_bytes((json.dumps({"completed": results, "error_type": type(error).__name__, "error": str(error)}, indent=2) + "\n").encode())
    raise
