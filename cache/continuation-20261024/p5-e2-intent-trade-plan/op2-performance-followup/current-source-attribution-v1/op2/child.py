"""One unchanged OP2 selector under cProfile; diagnostics never grant acceptance."""

import cProfile
import hashlib
import importlib.metadata
import json
import os
import platform
import pstats
import re
import sys
import time
from pathlib import Path


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    with Path(p).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, indent=2)
        handle.write("\n")


def inventory(root, pruned=()):
    return {
        p.relative_to(root).as_posix(): sha(p)
        for p in sorted(root.rglob("*"))
        if p.is_file() and not any(x in pruned for x in p.relative_to(root).parts)
    }


def main():
    request = json.loads(Path(sys.argv[1]).read_bytes())
    evidence, work = Path("/evidence"), Path("/work")
    result = {
        "schema": "e2-op2-profile-child-v1",
        "status": "STARTED",
        "pid": os.getpid(),
        "parent_pid": os.getppid(),
        "acceptance": False,
        "property_or_timing_credit": 0,
    }
    save(evidence / "child-start.json", result)
    profile = cProfile.Profile()
    before = {}
    failure = None
    pytest_exit = None
    proof = {
        "configured": False,
        "finished": False,
        "collected": [],
        "reports": [],
        "statistics": [],
    }
    started = None
    elapsed = None
    try:
        if (platform.python_version(), sys.platform, platform.machine(), os.geteuid()) != (
            "3.14.8",
            "linux",
            "x86_64",
            1000,
        ):
            raise ValueError("Pinned native owner/runtime differs")
        if (
            sys.flags.ignore_environment
            or not sys.flags.utf8_mode
            or not sys.dont_write_bytecode
            or sys.flags.optimize
        ):
            raise ValueError("Native flags differ")
        if os.environ.get("PYTHONHASHSEED") != "1" or os.environ.get("HYPOTHESIS_PROFILE") != "dev":
            raise ValueError("Native hash/profile environment differs")
        if sha(__file__) != request["child_sha256"]:
            raise ValueError("Child pin differs")
        before = inventory(work)
        save(evidence / "child-private-before.json", before)
        if before != request["source_files"]:
            raise ValueError("A cold exact original private source is required")
        if sha(work / request["Pfile"]) != request["Pfile_sha256"]:
            raise ValueError("Original Pfile differs")
        warm = sorted(
            n
            for n in sys.modules
            if n == "trader_domain"
            or n.startswith("trader_domain.")
            or n.startswith("tests.unit.execution")
        )
        if warm:
            raise ValueError("Project modules already warm")
        result["cold_project_modules"] = warm
        sys.path[:0] = [str(work / "src"), str(work)]
        os.chdir(work)
        argv = [
            request["selector"],
            "--hypothesis-profile=dev",
            "--hypothesis-show-statistics",
            "-p",
            "scripts.linux_gate",
            "--linux-gate-report",
            str(evidence / "pytest-gate.json"),
            "-p",
            "no:cacheprovider",
            "--basetemp=/scratch/op2-profile-basetemp",
            "--junitxml=" + str(evidence / "pytest.xml"),
            "-q",
            "-o",
            "verbosity_assertions=2",
        ]
        result["pytest_argv"] = argv
        started = time.perf_counter_ns()
        profile.enable()
        try:
            import pytest

            class Observer:
                def pytest_configure(self, config):
                    from hypothesis import settings

                    active = settings()
                    proof["profile"] = {
                        "name": settings.get_current_profile_name(),
                        "max_examples": active.max_examples,
                        "deadline_is_none": active.deadline is None,
                        "derandomize": active.derandomize,
                        "database_type": type(active.database).__name__,
                    }
                    if proof["profile"] != request["expected_profile"]:
                        raise ValueError("Original native conftest dev100 differs")
                    proof["configured"] = True

                def pytest_collection_finish(self, session):
                    proof["collected"] = [item.nodeid for item in session.items]
                    for item in session.items:
                        value = getattr(item.obj, "_hypothesis_internal_use_settings", None)
                        if value is not None:
                            proof.setdefault("item_settings", {})[item.nodeid] = {
                                "max_examples": value.max_examples,
                                "derandomize": value.derandomize,
                                "deadline": str(value.deadline),
                            }

                def pytest_runtest_logreport(self, report):
                    proof["reports"].append(
                        {
                            "nodeid": report.nodeid,
                            "when": report.when,
                            "outcome": report.outcome,
                            "duration_seconds_profiled": report.duration,
                            "failure": str(report.longrepr) if report.failed else None,
                        }
                    )
                    stats = getattr(report, "_hypothesis_stats", None)
                    if stats is not None:
                        proof["statistics"].append({"nodeid": report.nodeid, "text": stats})

                def pytest_sessionfinish(self, session, exitstatus):
                    proof["finished"] = True
                    proof["exit"] = int(exitstatus)

            pytest_exit = int(pytest.main(argv, plugins=[Observer()]))
        finally:
            profile.disable()
            elapsed = time.perf_counter_ns() - started
    except BaseException as exc:
        failure = {"class": type(exc).__name__, "message": str(exc)}
    finally:
        profile.disable()
        profile.dump_stats(str(evidence / "op2.prof"))
        functions = []
        if started is not None:
            try:
                stats = pstats.Stats(profile)
                for (file, line, function), value in stats.stats.items():
                    callers = [
                        {
                            "file": k[0],
                            "line": k[1],
                            "function": k[2],
                            "counts_and_seconds": list(v) if isinstance(v, tuple) else v,
                        }
                        for k, v in value[4].items()
                    ]
                    functions.append(
                        {
                            "file": file,
                            "line": line,
                            "function": function,
                            "primitive_calls": value[0],
                            "total_calls": value[1],
                            "self_seconds_profiled": value[2],
                            "cumulative_seconds_profiled": value[3],
                            "callers": callers,
                        }
                    )
            except TypeError:
                failure = failure or {
                    "class": "ProfileUnavailable",
                    "message": "Incomplete profile",
                }
        save(
            evidence / "profile-functions.json",
            sorted(
                functions, key=lambda v: (-v["cumulative_seconds_profiled"], v["file"], v["line"])
            ),
        )
        summaries = []
        for entry in proof["statistics"]:
            phase = None
            for line in entry["text"].splitlines():
                match = re.fullmatch(r"  - during (\w+) phase \([^\n]+ seconds\):", line)
                if match:
                    phase = match.group(1)
                counts = re.fullmatch(
                    r"    - (\d+) passing, (\d+) failing, and (\d+) invalid test cases", line
                )
                if counts:
                    summaries.append(
                        {
                            "phase": phase,
                            "valid": int(counts[1]),
                            "failing": int(counts[2]),
                            "invalid": int(counts[3]),
                        }
                    )
        property_calls = [
            v
            for v in functions
            if v["file"] == "/work/" + request["Pfile"]
            and v["function"] in request["property_function_names"]
        ]
        own_calls = sum(
            v["total_calls"] for v in property_calls if v["function"] == request["property_name"]
        )
        other_calls = [
            v
            for v in property_calls
            if v["function"] != request["property_name"] and v["total_calls"]
        ]
        generate = [v for v in summaries if v["phase"] == "generate"]
        reports = proof["reports"]
        if (
            pytest_exit != 0
            or not proof["configured"]
            or not proof["finished"]
            or proof["collected"] != [request["selector"]]
            or len(reports) != 3
            or {x["when"] for x in reports} != {"setup", "call", "teardown"}
            or any(x["nodeid"] != request["selector"] or x["outcome"] != "passed" for x in reports)
            or len(proof["statistics"]) != 1
            or proof["statistics"][0]["nodeid"] != request["selector"]
            or len(generate) != 1
            or generate[0]["valid"] != 100
            or any(x["failing"] for x in summaries)
            or own_calls != 100
            or other_calls
        ):
            failure = failure or {
                "class": "DiagnosticContract",
                "message": "One original100valid/0fail OP2 call/profile/statistics required",
            }
        origins = {}
        for name, module in list(sys.modules.items()):
            if not (
                name == "tests"
                or name.startswith("tests.")
                or name == "trader_domain"
                or name.startswith("trader_domain.")
            ):
                continue
            raw = getattr(module, "__file__", None)
            if raw is None:
                paths = [str(Path(x).resolve()) for x in getattr(module, "__path__", ())]
                if not paths or any(not Path(x).is_relative_to(work) for x in paths):
                    failure = failure or {"class": "ForeignNamespace", "message": name}
                origins[name] = {"namespace_paths": paths}
            else:
                path = Path(raw).resolve()
                rel = path.relative_to(work).as_posix() if path.is_relative_to(work) else None
                pin = sha(path) if rel in request["source_files"] else None
                if rel is None or request["source_files"].get(rel) != pin:
                    failure = failure or {"class": "ForeignProjectOrigin", "message": name}
                origins[name] = {"path": str(path), "sha256": pin}
        if "tests.conftest" not in origins or request["module"] not in origins:
            failure = failure or {
                "class": "MissingSourceOrigin",
                "message": "Actual conftest/Pfile not observed",
            }
        after = inventory(work)
        save(evidence / "child-private-after.json", after)
        source_after = inventory(work, set(request["pruned_directories"]))
        changes = {
            n: {"before": before.get(n), "after": after.get(n)}
            for n in sorted(before.keys() | after.keys())
            if before.get(n) != after.get(n)
        }
        if source_after != request["source_files"] or any(
            not n.startswith(".cache/hypothesis/") for n in changes
        ):
            failure = failure or {
                "class": "PrivateSourceChanged",
                "message": "Only disclosed Hypothesis cache additions permitted",
            }
        if any(x.suffix in {".pyc", ".pyo"} for x in work.rglob("*") if x.is_file()):
            failure = failure or {
                "class": "BytecodeWritten",
                "message": "Private bytecode appeared",
            }
        versions = {}
        for name in request["expected_versions"]:
            try:
                versions[name] = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                versions[name] = None
                failure = failure or {"class": "PackageMissing", "message": name}
        if versions != request["expected_versions"]:
            failure = failure or {
                "class": "VersionMismatch",
                "message": "Actual critical installed versions differ from locks",
            }
        gate_path = evidence / "pytest-gate.json"
        gate = json.loads(gate_path.read_bytes()) if gate_path.is_file() else None
        if (
            not isinstance(gate, dict)
            or gate.get("exit_status") != 0
            or gate.get("outcomes") != {"passed": 1}
            or gate.get("deselected")
            or gate.get("failures")
            or gate.get("skips")
        ):
            failure = failure or {
                "class": "StrictGateReport",
                "message": "Official selected pytest report not1PASS/zeroother",
            }
        result.update(
            status="OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE"
            if failure is None
            else "DIAGNOSTIC_REFUSED",
            error=failure,
            pytest_exit=pytest_exit,
            proof=proof,
            hypothesis_phase_counts=summaries,
            OP2_body_calls=own_calls,
            other_property_body_calls=other_calls,
            all_profiled_property_body_calls=property_calls,
            actual_module_origins=origins,
            profiled_pytest_elapsed_ns=elapsed,
            full_private_exact=before == after,
            full_private_changes=changes,
            source_namespace_unchanged=source_after == request["source_files"],
            versions=versions,
            runtime={
                "python": platform.python_version(),
                "platform": sys.platform,
                "machine": platform.machine(),
                "uid": os.geteuid(),
                "hashseed": os.environ.get("PYTHONHASHSEED"),
                "utf8_mode": sys.flags.utf8_mode,
                "ignore_environment": sys.flags.ignore_environment,
            },
            actual_cpu_count=os.cpu_count(),
            actual_cpu_affinity=sorted(os.sched_getaffinity(0)),
            pytest_artifacts={
                n: sha(evidence / n)
                for n in ["pytest.xml", "pytest-gate.json"]
                if (evidence / n).is_file()
            },
            profile_artifacts={
                n: sha(evidence / n) for n in ["op2.prof", "profile-functions.json"]
            },
            profile_scope="One pytest.main invocation for originalOP2 only; includes import/collection/setup. Public report phase durations and completecaller edges separate attribution, no walltimeacceptance.",
            no_warmup_or_retry=True,
            timing_acceptance=False,
        )
        save(evidence / "child-result.json", result)
    return 0 if failure is None else 3


if __name__ == "__main__":
    raise SystemExit(main())
