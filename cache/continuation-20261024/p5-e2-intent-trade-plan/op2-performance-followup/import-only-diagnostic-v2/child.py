"""One cold native import, passive importtime+cProfile; no pytest entry or test call."""
import cProfile
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import pstats
import sys
import time
from pathlib import Path

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def save(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")

def inventory(root, pruned=()):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and not any(part in pruned for part in p.relative_to(root).parts)}

def main():
    request = json.loads(Path(sys.argv[1]).read_bytes())
    evidence, work = Path("/evidence"), Path("/work")
    result = {"schema": "e2-import-only-child-v1", "status": "STARTED", "pid": os.getpid(),
              "parent_pid": os.getppid(), "property_calls": None, "acceptance": False}
    save(evidence / "child-start.json", result)
    profile = cProfile.Profile()
    private_before = {}
    profile_started = False
    failure = None
    imported = None
    try:
        if platform.python_version() != "3.14.8" or sys.platform != "linux" or platform.machine() != "x86_64":
            raise ValueError("Wrong pinned Linux/Python runtime")
        if sys.flags.ignore_environment or not sys.flags.utf8_mode or not sys.dont_write_bytecode:
            raise ValueError("Wrong native UTF8/environment/bytecode flags")
        if os.geteuid() != 1000 or os.environ.get("PYTHONHASHSEED") != "1":
            raise ValueError("Wrong uid/hashseed")
        if sha(__file__) != request["child_sha256"]:
            raise ValueError("Child code pin differs")
        private_before = inventory(work)
        if private_before != request["source_files"]:
            raise ValueError("Private cold source must equal all original manifest bytes")
        save(evidence / "child-private-before.json", private_before)
        sys.path[:0] = [str(work / "src"), str(work)]
        os.chdir(work)
        before_project = sorted(n for n in sys.modules if n == "trader_domain" or n.startswith("trader_domain.") or n.startswith("tests.unit.execution"))
        if before_project:
            raise ValueError("Project modules already warm before setup")
        setup_started = time.perf_counter_ns()
        importlib.import_module("tests.conftest")
        from hypothesis import settings
        active = settings()
        profile_values = {"name": settings.get_current_profile_name(), "max_examples": active.max_examples,
                          "deadline_is_none": active.deadline is None, "derandomize": active.derandomize,
                          "database_type": type(active.database).__name__}
        expected_profile = {"name": "dev", "max_examples": 100, "deadline_is_none": True,
                            "derandomize": False, "database_type": "DirectoryBasedExampleDatabase"}
        if profile_values != expected_profile:
            raise ValueError("Exact native source dev profile differs")
        cold_project = sorted(n for n in sys.modules if n == "trader_domain" or n.startswith("trader_domain.") or n.startswith("tests.unit.execution"))
        if cold_project:
            raise ValueError("Domain or timed execution modules were imported by setup")
        setup_finished = time.perf_counter_ns()
        before_module = request["module"] in sys.modules
        if before_module:
            raise ValueError("Timed module is already imported")
        # Standard C profiler is passive. Import executes declarations/@given constructors,
        # but this driver never collects/calls a test or draws/runs a strategy.
        started = time.perf_counter_ns()
        profile_started = True
        profile.enable()
        try:
            imported = importlib.import_module(request["module"])
        finally:
            profile.disable()
        ended = time.perf_counter_ns()
        expected_path = work / request["Pfile"]
        if Path(imported.__file__).resolve() != expected_path or sha(expected_path) != request["Pfile_sha256"]:
            raise ValueError("Imported P-file origin differs")
        result.update(profile=profile_values, setup_ns=setup_finished-setup_started,
                      import_elapsed_profiled_ns=ended-started, cold_project_before_import=cold_project,
                      Pfile_origin={"path": str(expected_path), "sha256": sha(expected_path)})
        result["status"] = "IMPORT_RETURNED"
    except BaseException as exc:
        failure = {"class": type(exc).__name__, "message": str(exc)}
        result["status"] = "DIAGNOSTIC_REFUSED"
    finally:
        profile.disable()
        profile.dump_stats(str(evidence / "import.prof"))
        functions = []
        if profile_started:
            try:
                stats = pstats.Stats(profile)
                functions = [{"file": key[0], "line": key[1], "function": key[2],
                              "primitive_calls": value[0], "total_calls": value[1],
                              "self_seconds_profiled": value[2], "cumulative_seconds_profiled": value[3]}
                             for key, value in stats.stats.items()]
            except TypeError:
                failure = failure or {"class": "ProfileStatsUnavailable", "message": "No complete passive profile"}
        save(evidence / "profile-functions.json", sorted(functions, key=lambda x: (-x["cumulative_seconds_profiled"], x["file"], x["line"])))
        forbidden = []
        actual_properties = []
        for row in functions:
            file, name, count = row["file"].replace("\\", "/"), row["function"], row["total_calls"]
            if file == "/work/" + request["Pfile"] and name in request["property_function_names"]:
                actual_properties.append(row)
            pytest_entry = "/_pytest/" in file and name in {"main", "console_main", "_main", "perform_collect", "pytest_collection", "pytest_runtest_call", "pytest_runtest_protocol"}
            conjecture = "/hypothesis/internal/conjecture/" in file and name in {"run", "run_engine", "test_function", "cached_test_function", "draw", "draw_integer", "draw_boolean", "draw_float", "draw_string", "draw_bytes"}
            example_draw = "/hypothesis/strategies/" in file and name in {"example", "do_draw"}
            if count and (pytest_entry or conjecture or example_draw):
                forbidden.append(row)
        origins = {}
        for name, module in list(sys.modules.items()):
            if not (name == "tests" or name.startswith("tests.") or name == "trader_domain" or name.startswith("trader_domain.")):
                continue
            raw = getattr(module, "__file__", None)
            if raw is None:
                paths = [str(Path(p).resolve()) for p in getattr(module, "__path__", ())]
                if not paths or any(not Path(p).is_relative_to(work) for p in paths):
                    failure = failure or {"class": "ForeignNamespace", "message": name}
                origins[name] = {"namespace_paths": paths}
            else:
                path = Path(raw).resolve()
                rel = path.relative_to(work).as_posix() if path.is_relative_to(work) else None
                pin = sha(path) if rel in request["source_files"] else None
                if rel is None or request["source_files"].get(rel) != pin:
                    failure = failure or {"class": "ForeignProjectOrigin", "message": name}
                origins[name] = {"path": str(path), "sha256": pin}
        full_after = inventory(work)
        save(evidence / "child-private-after.json", full_after)
        source_after = inventory(work, set(request["pruned_directories"]))
        if source_after != request["source_files"]:
            failure = failure or {"class": "SourceChanged", "message": "Private source namespace differs"}
        if any(p.suffix in {".pyc", ".pyo"} for p in work.rglob("*") if p.is_file()):
            failure = failure or {"class": "BytecodeWritten", "message": "Native bytecode appeared"}
        changes = {p: {"before": private_before.get(p), "after": full_after.get(p)}
                   for p in sorted(set(private_before) | set(full_after))
                   if private_before.get(p) != full_after.get(p)}
        if any(not p.startswith(".cache/hypothesis/") for p in changes):
            failure = failure or {"class": "UnexpectedPrivateWrite", "message": "Non-Hypothesis cache file changed"}
        if forbidden or actual_properties:
            failure = failure or {"class": "ForbiddenExecution", "message": "Collection/test/draw/trial observed"}
        versions = {}
        for package in ("hypothesis", "pytest", "pydantic", "pydantic_core"):
            try:
                versions[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                versions[package] = None
                failure = failure or {"class": "InstalledPackageUnavailable", "message": package}
        result.update(error=failure, source_namespace_unchanged=source_after==request["source_files"],
                      full_private_inventory_exact=full_after==private_before,
                      full_private_changes=changes, actual_module_origins=origins,
                      property_calls=actual_properties, forbidden_collection_draw_trial_calls=forbidden,
                      computed_hash_import_calls=[x for x in functions if x["function"]=="computed_hash" and "/work/src/trader_domain/" in x["file"]],
                      profile_outputs={"import.prof": sha(evidence/"import.prof"), "profile-functions.json": sha(evidence/"profile-functions.json")},
                      runtime={"python": platform.python_version(), "platform": sys.platform, "machine": platform.machine(),
                               "uid": os.geteuid(), "utf8_mode": sys.flags.utf8_mode, "ignore_environment": sys.flags.ignore_environment,
                               "dont_write_bytecode": sys.dont_write_bytecode, "hashseed": os.environ.get("PYTHONHASHSEED")},
                      versions=versions, actual_cpu_count=os.cpu_count(), actual_cpu_affinity=sorted(os.sched_getaffinity(0)),
                      no_warmup_or_retry=True, diagnostic_not_timing_acceptance=True,
                      strategy_declaration_construction_is_import_side_effect=True,
                      strategy_draw_or_trial_allowed=False)
        result["status"] = "IMPORT_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE" if failure is None else "DIAGNOSTIC_REFUSED"
        save(evidence / "child-result.json", result)
    return 0 if failure is None else 3

if __name__ == "__main__":
    raise SystemExit(main())
