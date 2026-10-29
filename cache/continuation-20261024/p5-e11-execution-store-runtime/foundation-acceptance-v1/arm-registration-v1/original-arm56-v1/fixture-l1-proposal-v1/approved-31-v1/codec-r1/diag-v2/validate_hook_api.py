"""Pure installed pytest hook-API check. No configure, collection, test or sampler."""
from pathlib import Path
import hashlib
import importlib.util
import inspect
import json
import sys
import threading
from unittest.mock import patch
import pytest
import pluggy
import _pytest.config
import _pytest.hookspec

HERE = Path(__file__).resolve().parent

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def validate(path, name, expect_bad):
    counts = {"thread_start": 0, "current_frames": 0}
    def forbidden_start(*args, **kwargs):
        counts["thread_start"] += 1
        raise AssertionError("thread start forbidden in API-only validation")
    def forbidden_frames(*args, **kwargs):
        counts["current_frames"] += 1
        raise AssertionError("frame sampling forbidden in API-only validation")
    before = {thread.ident for thread in threading.enumerate()}
    with patch.object(threading.Thread, "start", forbidden_start), patch.object(sys, "_current_frames", forbidden_frames):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        manager = _pytest.config.PytestPluginManager()
        assert manager.register(module, name=name) == name
        assert manager.is_registered(module)
        error = None
        try:
            manager.check_pending()
        except pluggy.PluginValidationError as exc:
            error = str(exc)
        assert (error is not None) == expect_bad
        if expect_bad:
            assert "unknown hook 'pytest_collection_start'" in error
        else:
            assert hasattr(module, "pytest_sessionstart") and not hasattr(module, "pytest_collection_start")
        assert manager._configured is False
        assert module._THREAD is None and module._START is None
        assert module._COUNT == 0 and module._BYTES == 0
        assert module._NODE is None and module._PHASE == "configure"
        assert not module._STOP.is_set()
        callers = manager.get_hookcallers(module)
        assert callers is not None and len(callers) == 7
        assert all(not impl.optionalhook for caller in callers for impl in caller.get_hookimpls() if impl.plugin is module)
    assert counts == {"thread_start": 0, "current_frames": 0}
    assert before == {thread.ident for thread in threading.enumerate()}
    return {"plugin_sha256": sha(path), "registered": True, "check_pending": "REJECTED_ACTUAL_UNKNOWN_HOOK" if expect_bad else "PASS", "error": error, "hook_names": sorted(caller.name for caller in callers), "configure_collection_tests_or_hook_callbacks_invoked": False, "forbidden_call_counts": counts, "thread_set_unchanged": True, "optional_hook_waiver": False}

def main():
    assert "session" in inspect.signature(_pytest.hookspec.pytest_sessionstart).parameters
    positive = validate(HERE / "p5_diag_c5.py", "p5_diag_candidate_api_only", False)
    negative = validate(HERE / "preimage/p5_diag_c5.py", "p5_diag_original_bad_api_only", True)
    result = {"status": "ACTUAL_INSTALLED_PYTEST_HOOK_API_POSITIVE_AND_ORIGINAL_BAD_NEGATIVE_PASS", "pytest_version": pytest.__version__, "pytest_init_sha256": sha(pytest.__file__), "hookspec_sha256": sha(_pytest.hookspec.__file__), "pluginmanager_source_sha256": sha(inspect.getsourcefile(_pytest.config.PytestPluginManager)), "positive": positive, "negative": negative, "native_runs": 0, "real_frames_read": 0, "real_threads_started": 0, "no_test_collection_or_configure": True, "acceptance_credit": False}
    (HERE / "hook-api-check.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "pytest_version": result["pytest_version"], "report_sha256": sha(HERE / "hook-api-check.json")}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
