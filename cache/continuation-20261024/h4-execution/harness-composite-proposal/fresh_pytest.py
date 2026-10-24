"""Exactly one pytest session in a fresh Linux process, with native source proof."""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import platform
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import HEX, bytecode, complete_identity, inside, module_name, read, save, sha


def main() -> int:
    request_path, proof_path = (Path(value).resolve() for value in sys.argv[1:3])
    if not request_path.is_relative_to(Path("/evidence")) or not proof_path.is_relative_to(Path("/evidence")):
        raise ValueError("Child requests/proofs must remain in new evidence")
    request = read(request_path)
    targets = request.get("source_targets")
    if request.get("schema") != "h4-composite-child-request-v1" or not isinstance(targets, list) or len(targets) != 2 or not all(isinstance(target, dict) for target in targets):
        raise ValueError("Composite child requires exactly two native targets")
    paths = [target["path"] for target in targets]
    if paths != sorted(set(paths)) or len(set(paths)) != 2 or any(target.get("kind") != "python_module" for target in targets):
        raise ValueError("Both distinct native targets must be sorted")
    for target in targets:
        if any(not isinstance(target.get(field), str) or not HEX.fullmatch(target[field]) for field in ("base_sha256", "sha256")):
            raise ValueError("Both target pins are required")
        if sha(inside(Path("/src"), target["path"]).read_bytes()) != target["base_sha256"]:
            raise ValueError("Target original pin differs from the readonly source")
        if request["expected_private_inventory"].get(target["path"]) != target["sha256"]:
            raise ValueError("Composite target differs from full private inventory")
    work = Path("/work")
    if bytecode(work):
        raise ValueError("Private bytecode must be removed before fresh source imports")
    sys.path[:0] = [str(work / "src"), str(work)]
    os.chdir(work)
    expected_files = request["expected_private_inventory"]
    prefixes = {"tests", "scripts"} | {Path(path).parts[1] for path in expected_files if path.startswith("src/") and len(Path(path).parts) > 2}
    data = {
        "schema": "h4-composite-child-proof-v1", "pid": os.getpid(), "parent_pid": os.getppid(),
        "python": sys.version, "version": platform.python_version(), "platform": sys.platform,
        "machine": platform.machine(), "executable": sys.executable,
        "ignore_environment": sys.flags.ignore_environment, "utf8_mode": sys.flags.utf8_mode,
        "hash_seed": os.environ.get("PYTHONHASHSEED"), "cwd": str(work),
        "configured": False, "finished": False, "integrity_errors": [], "failures": [],
        "collected_nodeids": [], "effective_test_settings": {}, "module_origins": {},
        "bytecode_before_imports": [], "source_targets": targets, "expected_complete_payload_sha256": request["complete_payload_sha256"],
    }
    save(proof_path, data, exclusive=True)
    if data["version"] != "3.14.8" or data["platform"] != "linux" or data["machine"] != "x86_64" or data["ignore_environment"] or data["utf8_mode"] != 1 or data["hash_seed"] != "1":
        raise ValueError("Wrong native Linux/Python/UTF8/hash-seed runtime")

    def origins() -> dict:
        found = {}
        for name, module in list(sys.modules.items()):
            if module is None:
                continue
            raw = getattr(module, "__file__", None)
            project_prefix = name.split(".", 1)[0] in prefixes
            if raw is None:
                if project_prefix:
                    paths = [Path(value).resolve() for value in getattr(module, "__path__", ())]
                    if not paths or any(not path.is_relative_to(work) for path in paths):
                        raise ValueError("Foreign project namespace: " + name)
                    found[name] = {"namespace_paths": [str(path) for path in paths]}
                continue
            path = Path(raw).resolve()
            if not path.is_relative_to(work):
                if project_prefix:
                    raise ValueError("Foreign project module: " + name + ":" + str(path))
                continue
            rel = path.relative_to(work).as_posix()
            if rel not in expected_files or not path.is_file() or sha(path.read_bytes()) != expected_files[rel]:
                raise ValueError("Unpinned private module: " + name + ":" + rel)
            found[name] = {"path": str(path), "sha256": expected_files[rel]}
        return found

    def target_pins() -> dict:
        results, descriptors = {}, []
        for target in targets:
            path = inside(work, target["path"])
            actual = sha(path.read_bytes())
            if actual != target["sha256"]:
                raise ValueError("Composite target changed during child: " + target["path"])
            name = module_name(target["path"])
            module = sys.modules.get(name)
            if module is None or Path(module.__file__).resolve() != path.resolve():
                raise ValueError("Composite target was not imported from its exact private file: " + target["path"])
            results[target["path"]] = {"path": str(path), "sha256": actual, "base_sha256": target["base_sha256"], "kind": target["kind"], "module": name}
            descriptors.append({"path": target["path"], "base_sha256": target["base_sha256"], "mutant_sha256": actual})
        payload = complete_identity(descriptors)
        if payload != request["complete_payload_sha256"]:
            raise ValueError("Complete two-file payload differs")
        return {"targets": results, "complete_payload_sha256": payload}

    import pytest

    class RuntimeProof:
        def pytest_configure(self, config):
            from hypothesis import settings

            current = settings()
            profile = {"name": settings.get_current_profile_name(), "max_examples": current.max_examples, "derandomize": current.derandomize, "database_is_none": current.database is None, "deadline_is_none": current.deadline is None}
            expected = {"name": "gate", "max_examples": 500, "derandomize": True, "database_is_none": True, "deadline_is_none": True}
            data["profile"] = profile
            if profile != expected:
                data["integrity_errors"].append("Effective Hypothesis profile differs from the frozen gate profile")
                save(proof_path, data)
                raise ValueError(data["integrity_errors"][-1])
            for target in targets:
                # Either target import failure remains infrastructure, never a kill.
                try:
                    importlib.import_module(module_name(target["path"]))
                except BaseException as error:
                    data["integrity_errors"].append("Target import failed: " + target["path"] + ": " + repr(error))
                    save(proof_path, data)
                    raise
            data["targets_before"] = target_pins()
            data["module_origins_before"] = origins()
            data["configured"] = True
            save(proof_path, data)

        def pytest_collection_finish(self, session):
            data["collected_nodeids"] = [item.nodeid for item in session.items]
            for item in session.items:
                config = getattr(getattr(item, "obj", None), "_hypothesis_internal_use_settings", None)
                if config is not None:
                    data["effective_test_settings"][item.nodeid] = {"max_examples": config.max_examples, "derandomize": config.derandomize, "deadline": str(config.deadline), "database": type(config.database).__name__ if config.database is not None else None}
            save(proof_path, data)

        @pytest.hookimpl(hookwrapper=True)
        def pytest_runtest_makereport(self, item, call):
            outcome = yield
            report = outcome.get_result()
            if report.failed:
                exception = None if call.excinfo is None else call.excinfo.value
                message = "" if exception is None else str(exception)
                actual_assertion = isinstance(exception, AssertionError) or type(exception) is pytest.fail.Exception
                data["failures"].append({"nodeid": item.nodeid, "when": report.when, "actual_assertion": actual_assertion and report.when == "call", "exception_type": None if exception is None else type(exception).__name__, "message": message, "longrepr": str(report.longrepr)})
                save(proof_path, data)

        def pytest_sessionfinish(self, session, exitstatus):
            try:
                data["targets_after"] = target_pins()
                data["module_origins"] = origins()
                data["bytecode_after_tests"] = [str(path) for path in bytecode(work)]
                if data["bytecode_after_tests"]:
                    raise ValueError("A child created private bytecode")
            except BaseException as error:
                data["integrity_errors"].append(repr(error))
            data.update(finished=True, pytest_exit=int(exitstatus))
            save(proof_path, data)

    code = int(pytest.main(sys.argv[3:], plugins=[RuntimeProof()]))
    if data["integrity_errors"]:
        return 3
    return code


if __name__ == "__main__":
    raise SystemExit(main())
