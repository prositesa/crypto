"""Linux-only scratch trial loop, entered after the official offline prepare step."""
import os
import platform
import subprocess
import sys
import traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from si3_common import (gate_module, inventory, load, mutated_files, node_matches,
                        payload_at, qualify, require, sha, verify_pins, write_json, normalize_recorders, BUNDLE, proof_documents, source_directories)

SOURCE = Path("/src")
WORK = Path("/work")
OUT = Path("/si3-evidence")
ARCHIVE = Path("/si3-archive")
INPUT = Path("/si3-input")

def main():
    require(len(sys.argv) == 5, "qualified full-gate runtime/ZIP arguments required")
    expected_python, expected_machine, expected_zip_sha, controls_json = sys.argv[1:]
    import json
    controls = json.loads(controls_json)
    require(set(controls) == set(BUNDLE), "exact control bundle required")
    verify_pins(INPUT, controls)
    proof_documents(INPUT)
    gate = gate_module(SOURCE)
    manifest = load(ARCHIVE / "manifest.json")
    pins = manifest["files"]
    payload, selectors = payload_at(INPUT / "payload.json")
    result = {"status": "RUNNING", "head": manifest["head"], "rounds": [],
              "python": sys.version.split()[0], "machine": platform.machine(), "platform": sys.platform,
              "expected_python": expected_python, "expected_machine": expected_machine,
              "source_zip_sha256": expected_zip_sha,
              "payload_sha256": sha((INPUT / "payload.json").read_bytes()),
              "source_manifest_sha256": sha((ARCHIVE / "manifest.json").read_bytes()),
              "source_pins": len(pins), "network": "none", "native_trials_executed": 0}
    pristine = None
    code = 1
    try:
        require(sys.platform == "linux" and sys.version.split()[0] == expected_python and platform.machine() == expected_machine, "exact qualified full-gate Linux runtime required")
        require(sha((ARCHIVE / "source.zip").read_bytes()) == expected_zip_sha == manifest["archive_sha256"], "source ZIP differs before campaign")
        verify_pins(SOURCE, pins)
        require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "immutable source inventory differs")
        verify_pins(WORK, pins)
        pristine = inventory(WORK, gate.PRUNED_DIRECTORIES)
        pristine_directories = source_directories(WORK, gate.PRUNED_DIRECTORIES)
        result["scratch_initial_extra_files"] = {name: digest for name, digest in pristine.items() if name not in pins}
        require(all(pristine.get(k) == v for k, v in pins.items()), "scratch snapshot differs")

        def identity(expected):
            verify_pins(INPUT, controls)
            proof_documents(INPUT)
            require(len(source_directories(SOURCE, gate.PRUNED_DIRECTORIES)) == 155, "immutable source directory count differs")
            require(sha((ARCHIVE / "source.zip").read_bytes()) == expected_zip_sha, "immutable source ZIP drift")
            verify_pins(SOURCE, pins)
            require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "read-only source drift")
            require(inventory(WORK, gate.PRUNED_DIRECTORIES) == expected, "scratch source/inverse-target identity drift")
            require(source_directories(WORK, gate.PRUNED_DIRECTORIES) == pristine_directories, "scratch directory inventory drift")

        def trial(name, tests, expected=None, *, kill=False):
            identity(pristine if not kill else expected[1])
            report_path = OUT / (name + ".official.json")
            observation_path = OUT / (name + ".observation.json")
            command = gate.leg_command(str(report_path), ["-p", "strict_plugin", "--si3-observation=" + str(observation_path), *tests])
            command[1:1] = ["-B", "-X", "pycache_prefix=/scratch/si3-fresh-" + name]
            environment = gate.child_environment({**gate.LEG_ENVIRONMENTS["B"], "PYTHONPATH": "/si3-control",
                                                  "PYTHONDONTWRITEBYTECODE": "1",
                                                  "PYTHONPYCACHEPREFIX": "/scratch/si3-pyc-" + name})
            result["native_trials_executed"] += 1
            with (OUT / (name + ".log")).open("wb") as handle:
                done = subprocess.run(command, cwd=WORK, env=environment, stdout=handle, stderr=subprocess.STDOUT, timeout=900, check=False)
            require(report_path.is_file() and observation_path.is_file(), "missing official/control recorder")
            report, observation = load(report_path), load(observation_path)
            report, observation = normalize_recorders(report, observation, pristine if not kill else expected[1])
            write_json(OUT / (name + ".canonical.official.json"), report)
            write_json(OUT / (name + ".canonical.observation.json"), observation)
            if expected is None:
                expected_ids = observation["collected"]
                require(len(expected_ids) == len(tests) and set(expected_ids) == set(tests), "baseline must collect exactly the three full literal IDs")
                require(all(any(node_matches(n, s) for n in expected_ids) for s in tests), "literal selector did not collect")
            else:
                expected_ids = expected[0]
            problems = qualify(report, observation, done.returncode, expected_ids, kill=kill)
            record = {"name": name, "selectors": tests, "expected_node_ids": sorted(expected_ids), "pytest_exit": done.returncode,
                      "outcomes": report["outcomes"], "problems": problems,
                      "official_sha256": sha(report_path.read_bytes()), "observation_sha256": sha(observation_path.read_bytes()),
                      "log_sha256": sha((OUT / (name + ".log")).read_bytes())}
            write_json(OUT / (name + ".qualified.json"), record)
            identity(pristine if not kill else expected[1])
            require(not problems, name + ": " + "; ".join(problems))
            return record

        baseline = trial("baseline", selectors)
        result["baseline"] = baseline
        baseline_ids = baseline["expected_node_ids"]
        for round_number in (1, 2):
            round_result = {"round": round_number, "mutations": []}
            result["rounds"].append(round_result)
            write_json(OUT / "result.json", result)
            for item in payload["mutations"]:
                identity(pristine)
                changes = mutated_files(SOURCE, item)
                originals = {name: (WORK / name).read_bytes() for name in changes}
                expected_inventory = {**pristine, **{name: sha(data) for name, data in changes.items()}}
                expected_ids = [node for node in baseline_ids if any(node_matches(node, s) for s in item["tests"])]
                require(bool(expected_ids) and all(any(node_matches(n, s) for n in expected_ids) for s in item["tests"]), "mutant selector mismatch")
                record = {"id": item["id"], "killed": False,
                          "mutated_files": {name: sha(data) for name, data in changes.items()}}
                round_result["mutations"].append(record)
                try:
                    for name, data in changes.items():
                        (WORK / name).write_bytes(data)
                    # Remove Python bytecode through a fresh interpreter flag, not arbitrary deletion.
                    # Every pytest process gets PYTHONDONTWRITEBYTECODE; no prior mutant can be reused.
                    record["trial"] = trial(item["id"] + "-r" + str(round_number), item["tests"], (expected_ids, expected_inventory), kill=True)
                    record["killed"] = True
                finally:
                    for name, data in originals.items():
                        (WORK / name).write_bytes(data)
                    identity(pristine)
                    record["restored_all_source_exact"] = True
                    write_json(OUT / "result.json", result)
                print("SI3-MUTATION " + item["id"] + " round " + str(round_number) + " assertion-killed/restored", flush=True)
            round_result["restored_baseline"] = trial("restored-r" + str(round_number), selectors, (baseline_ids, pristine))
            write_json(OUT / "result.json", result)
        require(len(result["rounds"]) == 2 and all(len(r["mutations"]) == 3 and all(m["killed"] for m in r["mutations"]) for r in result["rounds"]), "incomplete3x2")
        result["status"] = "STRICT_LINUX_3X2_GREEN"
        code = 0
    except BaseException as exc:
        result["status"] = "RED_OR_UNQUALIFIED"
        result["failure_type"] = type(exc).__name__
        result["failure"] = str(exc)
        (OUT / "controller-failure.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        try:
            verify_pins(INPUT, controls)
            proof_documents(INPUT)
            verify_pins(SOURCE, pins)
            require(sha((ARCHIVE / "source.zip").read_bytes()) == expected_zip_sha, "source ZIP differs after campaign")
            result["source_zip_before_after_exact"] = True
            require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "final source inventory drift")
            if pristine is not None:
                require(inventory(WORK, gate.PRUNED_DIRECTORIES) == pristine, "final scratch restoration drift")
            result["final_source_and_scratch_identity_exact"] = True
        except BaseException as exc:
            result["status"] = "RED_OR_UNQUALIFIED"
            result["identity_failure"] = str(exc)
            code = 1
        write_json(OUT / "result.json", result)
        print("SI3-CONTROLLER-RESULT " + __import__("json").dumps(result), flush=True)
    return code

if __name__ == "__main__":
    raise SystemExit(main())
