"""Linux-only scratch trial loop, entered after the official offline prepare step."""
import os
import platform
import subprocess
import sys
import traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from si2_common import (gate_module, inventory, load, mutated_files, node_matches,
                        payload_at, qualify, require, sha, verify_pins, write_json, normalize_recorders, contracts_at, causal_failures)

SOURCE = Path("/src")
WORK = Path("/work")
OUT = Path("/si2-evidence")
ARCHIVE = Path("/si2-archive")
INPUT = Path("/si2-input")

def main():
    require(len(sys.argv) == 5, "qualified full-gate runtime/ZIP arguments required")
    expected_python, expected_machine, expected_zip_sha, semantic = sys.argv[1:]
    require(semantic == "APPROVED_EXACT_TYPED_REFUSAL_CONTRACT_BREACH", "X17 semantic release missing")
    gate = gate_module(SOURCE)
    manifest = load(ARCHIVE / "manifest.json")
    pins = manifest["files"]
    payload, _ = payload_at(INPUT / "payload.json")
    contracts, payload, selectors = contracts_at(Path(__file__).resolve().parent, SOURCE, payload, archive=ARCHIVE)
    result = {"status": "RUNNING", "head": manifest["head"], "rounds": [],
              "python": sys.version.split()[0], "machine": platform.machine(), "platform": sys.platform,
              "expected_python": expected_python, "expected_machine": expected_machine,
              "source_zip_sha256": expected_zip_sha,
              "payload_sha256": sha((INPUT / "payload.json").read_bytes()),
              "source_manifest_sha256": sha((ARCHIVE / "manifest.json").read_bytes()),
              "source_pins": len(pins), "network": "none", "native_trials_executed": 0,
              "contracts_sha256": sha((Path(__file__).resolve().parent / "contracts-r3.json").read_bytes()), "semantic_adjudication": {"X17": semantic}}
    pristine = None
    code = 1
    try:
        require(sys.platform == "linux" and sys.version.split()[0] == expected_python and platform.machine() == expected_machine, "exact qualified full-gate Linux runtime required")
        require(sha((ARCHIVE / "source.zip").read_bytes()) == expected_zip_sha == manifest["archive_sha256"], "source ZIP differs before campaign")
        require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "immutable complete source inventory/hash/type differs")
        verify_pins(WORK, pins)
        pristine = inventory(WORK, gate.PRUNED_DIRECTORIES)
        require(all(pristine.get(k) == v for k, v in pins.items()), "scratch snapshot differs")

        def identity(expected):
            require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "read-only complete source inventory/hash/type drift")
            require(inventory(WORK, gate.PRUNED_DIRECTORIES) == expected, "scratch source/inverse-target identity drift")

        def trial(name, tests, expected=None, *, kill=False, mutant=None):
            trial_contract = contracts["mutants"][mutant] if mutant else {"mode": "BASELINE", "require_complete_phases": True}
            identity(pristine if not kill else expected[1])
            report_path = OUT / (name + ".official.json")
            observation_path = OUT / (name + ".observation.json")
            command = gate.leg_command(str(report_path), ["-p", "strict_plugin", "--si2-observation=" + str(observation_path), *tests])
            command.insert(1, "-B")
            environment = gate.child_environment({**gate.LEG_ENVIRONMENTS["B"], "PYTHONPATH": "/si2-control",
                                                  "PYTHONDONTWRITEBYTECODE": "1",
                                                  "PYTHONPYCACHEPREFIX": "/scratch/si2-pyc-" + name})
            result["native_trials_executed"] += 1
            with (OUT / (name + ".log")).open("wb") as handle:
                done = subprocess.run(command, cwd=WORK, env=environment, stdout=handle, stderr=subprocess.STDOUT, timeout=900, check=False)
            require(report_path.is_file() and observation_path.is_file(), "missing official/control recorder")
            report, observation = load(report_path), load(observation_path)
            report, observation = normalize_recorders(report, observation, pristine if not kill else expected[1])
            write_json(OUT / (name + ".canonical.official.json"), report)
            write_json(OUT / (name + ".canonical.observation.json"), observation)
            if expected is None:
                expected_ids = contracts["effective_expected_ids"]
                require(bool(expected_ids) and all(any(node_matches(n, s) for s in tests) for n in expected_ids), "baseline collected unrelated/empty node set")
                require(all(any(node_matches(n, s) for n in expected_ids) for s in tests), "literal selector did not collect")
            else:
                expected_ids = expected[0]
            require(set(expected_ids) == set(trial_contract.get("expected_ids", contracts["effective_expected_ids"])), "trial exact reviewed IDs differ")
            problems = qualify(report, observation, done.returncode, expected_ids, kill=kill, contract=trial_contract, semantic_approved=True)
            _, causal = causal_failures([x for x in observation["calls"] if x["outcome"] == "failed"], trial_contract, semantic_approved=True)
            record = {"name": name, "selectors": tests, "expected_node_ids": sorted(expected_ids), "pytest_exit": done.returncode,
                      "outcomes": report["outcomes"], "problems": problems, "causal_classification": causal,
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
                    record["trial"] = trial(item["id"] + "-r" + str(round_number), item["tests"], (expected_ids, expected_inventory), kill=True, mutant=item["id"])
                    record["killed"] = True
                finally:
                    for name, data in originals.items():
                        (WORK / name).write_bytes(data)
                    identity(pristine)
                    record["restored_all_source_exact"] = True
                    write_json(OUT / "result.json", result)
                print("SI2-MUTATION " + item["id"] + " round " + str(round_number) + " causally-qualified/restored", flush=True)
            round_result["restored_baseline"] = trial("restored-r" + str(round_number), selectors, (baseline_ids, pristine))
            write_json(OUT / "result.json", result)
        require(len(result["rounds"]) == 2 and all(len(r["mutations"]) == 44 and all(m["killed"] for m in r["mutations"]) for r in result["rounds"]), "incomplete44x2")
        result["status"] = "STRICT_LINUX_44X2_GREEN"
        code = 0
    except BaseException as exc:
        result["status"] = "RED_OR_UNQUALIFIED"
        result["failure_type"] = type(exc).__name__
        result["failure"] = str(exc)
        (OUT / "controller-failure.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        try:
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
        print("SI2-CONTROLLER-RESULT " + __import__("json").dumps(result), flush=True)
    return code

if __name__ == "__main__":
    raise SystemExit(main())
