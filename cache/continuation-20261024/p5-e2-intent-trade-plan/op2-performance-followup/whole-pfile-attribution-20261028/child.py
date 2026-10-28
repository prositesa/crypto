"""One original seven-property cold pytest cProfile invocation. No acceptance credit."""
import cProfile
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import exact_code_rows, inventory, packet, read, require, save, selector_preflight, sha, valid_statistics

HERE, OUT, WORK = Path("/harness"), Path("/evidence"), Path("/work")

def project_snapshot(profile):
    rows = {}
    for entry in profile.getstats():
        code = entry.code
        if not hasattr(code, "co_filename") or not code.co_filename.startswith("/work/"):
            continue
        key = (code.co_filename, code.co_firstlineno, code.co_name, code.co_qualname, hashlib.sha256(code.co_code).hexdigest())
        rows[key] = {"calls": entry.callcount, "recursive_calls": entry.reccallcount, "self_seconds": entry.inlinetime, "cumulative_seconds": entry.totaltime}
    return rows

def top_delta(before, after, limit=30):
    rows = []
    for key, values in after.items():
        delta = {n: v - before.get(key, {}).get(n, 0) for n, v in values.items()}
        if any(delta.values()):
            rows.append({"file": key[0], "line": key[1], "name": key[2], "qualname": key[3], "bytecode_sha256": key[4], **delta})
    return sorted(rows, key=lambda r: (-r["cumulative_seconds"], r["file"], r["line"]))[:limit]

def main():
    request = read(sys.argv[1])
    bundle, payload = packet(HERE, request["bundle_sha256"])
    pins = request["source_files"]
    profile = cProfile.Profile()
    proof = {"collected": [], "reports": [], "statistics": [], "deselected": 0}
    costs, phases, code_refs, objects = {}, {}, {}, {}
    result = {"status": "DIAGNOSTIC_REFUSED", "acceptance": False, "timing_credit": 0}
    failure, exitcode = None, None
    before = inventory(WORK)
    try:
        require((platform.python_version(), sys.platform, platform.machine(), os.geteuid()) == ("3.14.8", "linux", "x86_64", 1000), "native runtime/owner")
        require(sys.dont_write_bytecode and not sys.flags.optimize and sys.flags.utf8_mode and not sys.flags.ignore_environment, "native interpreter flags")
        require(os.environ.get("PYTHONHASHSEED") == "1" and os.environ.get("HYPOTHESIS_PROFILE") == "dev", "hash/profile environment")
        require(before == pins, "cold private source exact")
        require(not any(n == "pytest" or n.startswith("_pytest") or n == "hypothesis" or n.startswith("hypothesis.") or n.startswith("trader") or n.startswith("tests") for n in sys.modules), "cold import precondition")
        lines = selector_preflight(WORK, payload)
        sys.path[:0] = [str(WORK / "src"), str(WORK)]
        os.chdir(WORK)
        started = time.perf_counter_ns()
        profile.enable()
        mark = time.perf_counter_ns()
        import pytest
        costs["cold_pytest_import_seconds_profiled"] = (time.perf_counter_ns() - mark) / 1e9
        imported = time.perf_counter_ns()

        class Observer:
            def pytest_configure(self, config):
                del config
                from hypothesis import settings
                active = settings()
                actual = {"name": settings.get_current_profile_name(), "max_examples": active.max_examples, "deadline_is_none": active.deadline is None, "derandomize": active.derandomize, "database_type": type(active.database).__name__}
                require(actual == payload["expected_profile"], "actual original dev profile")
                proof["profile"] = actual

            def pytest_sessionstart(self, session):
                del session
                costs["startup_configuration_seconds_profiled"] = (time.perf_counter_ns() - imported) / 1e9

            @pytest.hookimpl(hookwrapper=True, tryfirst=True)
            def pytest_collection(self, session):
                del session
                begin, snapshot = time.perf_counter_ns(), project_snapshot(profile)
                yield
                costs["collection_seconds_profiled"] = (time.perf_counter_ns() - begin) / 1e9
                phases["collection_project_functions"] = top_delta(snapshot, project_snapshot(profile))

            def pytest_collection_finish(self, session):
                proof["collected"] = [item.nodeid for item in session.items]
                for item in session.items:
                    require(item.nodeid in payload["selectors"], "unrelated item")
                    fn = item.obj
                    inner = getattr(getattr(fn, "hypothesis", None), "inner_test", None)
                    require(inner is not None and hasattr(inner, "__code__"), "actual Hypothesis inner function")
                    code = inner.__code__
                    require(code.co_filename == str(WORK / payload["Pfile"]) and code.co_name == item.name and code.co_firstlineno in lines[item.name], "true original inner code origin")
                    code_refs[item.nodeid] = code
                    objects[item.nodeid] = fn
                    active = getattr(fn, "_hypothesis_internal_use_settings", None)
                    require(active is not None and active.max_examples == 100 and active.deadline is None and active.derandomize is False, "per-item dev100 settings")

            @pytest.hookimpl(hookwrapper=True, tryfirst=True)
            def pytest_runtest_call(self, item):
                begin, snapshot = time.perf_counter_ns(), project_snapshot(profile)
                yield
                costs.setdefault("call_seconds_profiled", {})[item.nodeid] = (time.perf_counter_ns() - begin) / 1e9
                phases.setdefault("calls_project_functions", {})[item.nodeid] = top_delta(snapshot, project_snapshot(profile))

            def pytest_deselected(self, items):
                proof["deselected"] += len(items)

            def pytest_runtest_logreport(self, report):
                proof["reports"].append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome, "duration_seconds_profiled": report.duration, "failure": str(report.longrepr) if report.failed else None})
                stats = getattr(report, "_hypothesis_stats", None)
                if stats is not None:
                    proof["statistics"].append({"nodeid": report.nodeid, "text": stats})

            def pytest_sessionfinish(self, session, exitstatus):
                del session
                proof["exit_status"] = int(exitstatus)

        argv = [*payload["selectors"], "--hypothesis-profile=dev", "--hypothesis-show-statistics", "-p", "scripts.linux_gate", "--linux-gate-report", str(OUT / "pytest-gate.json"), "-p", "no:cacheprovider", "--basetemp=/scratch/whole-pfile-basetemp", "-q", "-o", "verbosity_assertions=2"]
        result["pytest_argv"] = argv
        exitcode = int(pytest.main(argv, plugins=[Observer()]))
        profile.disable()
        costs["whole_pytest_invocation_seconds_profiled"] = (time.perf_counter_ns() - started) / 1e9
        reports = proof["reports"]
        require(exitcode == 0 and proof.get("exit_status") == 0 and proof["deselected"] == 0, "selected suite completion")
        require(proof["collected"] == payload["selectors"] and len(reports) == 21, "all seven exact IDs")
        for nodeid in payload["selectors"]:
            own = [r for r in reports if r["nodeid"] == nodeid]
            require({r["when"] for r in own} == {"setup", "call", "teardown"} and len(own) == 3 and all(r["outcome"] == "passed" for r in own), "one complete PASS per property")
        require(valid_statistics(proof["statistics"], payload["selectors"]), "actual observer Hypothesis generate100/zero failing for each property")
        identities = {}
        for nodeid, code in code_refs.items():
            rows = exact_code_rows(profile, code)
            require(objects[nodeid].hypothesis.inner_test.__code__ is code and len(rows) == 1 and rows[0].callcount >= 100, "exact profiled inner code identity")
            entry = rows[0]
            identities[nodeid] = {"identity_test": "profile.getstats entry.code is item.obj.hypothesis.inner_test.__code__", "held_after": True, "filename": code.co_filename, "firstlineno": code.co_firstlineno, "name": code.co_name, "qualname": code.co_qualname, "bytecode_sha256": hashlib.sha256(code.co_code).hexdigest(), "actual_body_calls_including_explicit_examples": entry.callcount, "self_seconds_profiled": entry.inlinetime, "cumulative_seconds_profiled": entry.totaltime}
        result["inner_code_identity"] = identities
        official = read(OUT / "pytest-gate.json")
        require(official.get("exit_status") == 0 and official.get("outcomes") == {"passed": 7} and official.get("deselected") == 0 and not official.get("failures") and not official.get("skips"), "official seven-PASS/zero-other report")
        origins = {}
        for name, module in list(sys.modules.items()):
            if not (name == "tests" or name.startswith("tests.") or name.startswith("trader")):
                continue
            raw = getattr(module, "__file__", None)
            if raw:
                path = Path(raw).resolve()
                require(path.is_relative_to(WORK), "foreign project module")
                rel = path.relative_to(WORK).as_posix()
                require(pins.get(rel) == sha(path), "project origin byte identity")
                origins[name] = {"relative": rel, "sha256": pins[rel]}
            else:
                paths = [Path(p).resolve() for p in getattr(module, "__path__", ())]
                require(paths and all(p.is_relative_to(WORK) for p in paths), "foreign project namespace")
        require("tests.conftest" in origins and payload["module"] in origins, "actual conftest/Pfile origins")
        result["project_origins"] = origins
        versions = {n: importlib.metadata.version(n) for n in payload["expected_versions"]}
        require(versions == payload["expected_versions"], "critical installed versions")
        result["versions"] = versions
        result["status"] = "WHOLE_PFILE_PROFILE_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE"
    except BaseException as exc:
        failure = {"class": type(exc).__name__, "message": str(exc)}
    finally:
        profile.disable()
        profile.dump_stats(str(OUT / "whole-pfile.prof"))
        after = inventory(WORK)
        changes = {n: {"before": before.get(n), "after": after.get(n)} for n in sorted(before.keys() | after.keys()) if before.get(n) != after.get(n)}
        held = inventory(WORK, set(request["pruned_directories"])) == pins and all(n.startswith(".cache/hypothesis/") and before.get(n) is None for n in changes)
        if not held:
            failure = failure or {"class": "PrivateSourceChanged", "message": "only disclosed Hypothesis cache additions allowed"}
        if failure:
            result["status"] = "DIAGNOSTIC_REFUSED"
        result.update(error=failure, pytest_exit=exitcode, proof=proof, costs=costs, source_namespace_unchanged=held, private_generated_changes=changes, runtime={"python": platform.python_version(), "machine": platform.machine(), "platform": sys.platform, "uid": os.geteuid()}, acceptance=False, timing_credit=0, no_warmup_or_retry=True)
        attribution = {"diagnostic_only": True, "costs": costs, "phase_attribution": phases, "top_project_functions": top_delta({}, project_snapshot(profile), 60), "cumulative_times_are_nonadditive": True, "cProfile_overhead_included": True, "acceptance": False}
        save(OUT / "attribution.json", attribution)
        result["attribution_sha256"] = sha(OUT / "attribution.json")
        result["profile_sha256"] = sha(OUT / "whole-pfile.prof")
        save(OUT / "child-result.json", result)
    return 0 if failure is None else 3

if __name__ == "__main__":
    raise SystemExit(main())
