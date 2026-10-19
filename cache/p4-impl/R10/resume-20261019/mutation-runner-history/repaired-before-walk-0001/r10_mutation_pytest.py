"""Private Linux pytest child. No -I: hash-seed/D3 environment must be honored."""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import platform
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, "/harness")
from r10_mutation_exec_common import bytecode_files, inside, module_name, save, sha


def main() -> int:
    tree, proof, request_path = (Path(arg).resolve() for arg in sys.argv[1:4])
    if tree != Path("/work") or not proof.is_relative_to(Path("/evidence")):
        raise ValueError("Wrong private runtime paths")
    request = json.loads(request_path.read_bytes())
    if bytecode_files(tree):
        raise ValueError("Private bytecode exists before source-only imports")
    sys.path[:0] = [str(tree / "src"), str(tree)]
    os.chdir(tree)
    modules = {}
    for path, expected in request["module_sha256"].items():
        target = inside(tree, path)
        module = importlib.import_module(module_name(path))
        if Path(module.__file__).resolve() != target.resolve() or sha(target.read_bytes()) != expected:
            raise ValueError("Production import/hash escaped private snapshot: " + path)
        modules[path] = {"path": str(target), "sha256": expected}
    data = {
        "python": sys.version, "version": platform.python_version(), "platform": sys.platform,
        "machine": platform.machine(), "executable": sys.executable,
        "ignore_environment": sys.flags.ignore_environment, "utf8_mode": sys.flags.utf8_mode,
        "seed": os.environ.get("PYTHONHASHSEED"), "modules": modules,
        "configured": False, "finished": False,
        "zero_private_bytecode_before_imports": True,
    }
    if (data["version"] != "3.14.8" or data["platform"] != "linux" or data["machine"] != "x86_64"
            or data["ignore_environment"] or data["utf8_mode"] != 1 or data["seed"] != "1"):
        raise ValueError("Wrong pinned Linux/Python/hash-seed runtime")
    save(proof, data, exclusive=True)

    class RuntimeProof:
        def pytest_configure(self, config):
            from hypothesis import settings
            current = settings()
            profile = {"name": settings.get_current_profile_name(), "max_examples": current.max_examples,
                       "derandomize": current.derandomize, "database_is_none": current.database is None,
                       "deadline_is_none": current.deadline is None}
            expected = {"name": "gate", "max_examples": 500, "derandomize": True,
                        "database_is_none": True, "deadline_is_none": True}
            data.update(hypothesis=profile, configured=True)
            save(proof, data)
            if profile != expected:
                raise ValueError("Hypothesis profile differs from gate")

        def pytest_collection_finish(self, session):
            data["collected_nodeids"] = [item.nodeid for item in session.items]
            save(proof, data)

        def pytest_sessionfinish(self, session, exitstatus):
            for path, expected in request["module_sha256"].items():
                module = sys.modules[module_name(path)]
                target = inside(tree, path)
                if Path(module.__file__).resolve() != target.resolve() or sha(target.read_bytes()) != expected:
                    raise ValueError("Private module identity changed during pytest")
            if bytecode_files(tree):
                raise ValueError("A child created unexpected private bytecode")
            data["zero_private_bytecode_after_tests"] = True
            data.update(finished=True, pytest_exit=int(exitstatus))
            save(proof, data)

    import pytest
    return int(pytest.main(sys.argv[4:], plugins=[RuntimeProof()]))


if __name__ == "__main__":
    raise SystemExit(main())
