"""Finalize cache receipts only, with no native/source/Gate/Docker execution."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOUND = Path("C:/Users/NSDAA/CRYPTO/.cache/clock-ir23-d2/bound")
OLD = Path("C:/Users/NSDAA/CRYPTO/.cache/clock-ir23-d/bound")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


def write(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def main():
    expected = {
        "runner.py",
        "container_driver.py",
        "frozen_inputs.py",
        "requirements.json",
        "frozen-proof.json",
        "module-AST-proof.json",
        "PREPARED.json",
    }
    assert {p.name for p in BOUND.iterdir()} == expected
    deltas = {}
    patches = []
    for name, changed in (
        ("runner.py", {"diagnostic_judge"}),
        ("container_driver.py", {"worker", "diagnostic_judge"}),
    ):
        old = ast.parse((OLD / name).read_text(encoding="utf-8"))
        new = ast.parse((BOUND / name).read_text(encoding="utf-8"))
        a = {n.name: n for n in old.body if isinstance(n, ast.FunctionDef)}
        b = {n.name: n for n in new.body if isinstance(n, ast.FunctionDef)}
        assert set(b) - set(a) == {"packet_predicates", "packet_predicate_judge"}
        assert not set(a) - set(b)
        assert {n for n in a if dump(a[n]) != dump(b[n])} == changed
        for function in sorted(changed):
            patches.extend(
                difflib.unified_diff(
                    (ast.unparse(a[function]) + "\n").splitlines(keepends=True),
                    (ast.unparse(b[function]) + "\n").splitlines(keepends=True),
                    fromfile=name + "/BEFORE/" + function,
                    tofile=name + "/CURRENT/" + function,
                )
            )
        deltas[name] = {
            "changed_old_functions": sorted(changed),
            "unchanged_old_functions": sorted(set(a) - changed),
            "new_functions": ["packet_predicates", "packet_predicate_judge"],
            "old_sha256": sha(OLD / name),
            "current_sha256": sha(BOUND / name),
        }
        helper = ast.parse((HERE / "packet_helper.py").read_text(encoding="utf-8"))
        for function in ("packet_predicates", "packet_predicate_judge"):
            exact = next(
                n for n in helper.body if isinstance(n, ast.FunctionDef) and n.name == function
            )
            assert dump(b[function]) == dump(exact)
    (HERE / "AST-delta.patch").write_bytes("".join(patches).encode("utf-8"))
    requirements = load(BOUND / "requirements.json")
    before = load(OLD / "requirements.json")
    assert {k for k in requirements if requirements[k] != before[k]} == {"expected_step"}
    assert (
        sha(Path(requirements["inspector_path"]))
        == "71c73a4e42111520269089d9447c4031f442bb5fa1c241d6d6374607a7c9ebf6"
    )
    proof = load(HERE / "AST-D2-rebind-proof.json")
    assert (
        proof[
            "whole_runner_driver_AST_exact_after_claimed_packet_capture_judge_and_binding_normalization"
        ]
        is True
    )
    assert (
        proof["whitelist_expansion"] is False
        and proof["reason_codes"] == 77
        and proof["function_ranges"] == 208
    )
    assert proof["remote_EOF206_unobserved"] is True
    assert len(proof["fixed_paths"]) == 5
    data = load(HERE / "DATA-schema-proof.json")
    assert (
        data["positive_schema_cases"] == 3
        and data["negative_schema_cases"] == 56
        and data["capture_NOT_executed"] is True
    )
    assert data["source_helper_sha256"] == sha(HERE / "packet_helper.py")
    for name in ("ruff-final.txt", "mypy-final.txt"):
        text = (HERE / name).read_text(encoding="utf-8")
        assert (
            "All checks passed!"
            if name.startswith("ruff")
            else "Success: no issues found in 2 source files"
        ) in text
    for path in [*BOUND.glob("*.py"), *HERE.glob("*.py")]:
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf") and b"\r" not in raw
        compile(raw.decode("utf-8"), str(path), "exec")
    assert (
        sha(BOUND.parent / "frozen.zip")
        == "c7e6759943ae6a4f9d5a8b7e8147a84a0afac1c0619c2e6a6d65fe8e875abd01"
    )
    assert (
        sha(BOUND.parent / "manifest.json")
        == "98fbc9d220e2e322e4f7f0f50acdb8edaf240dd9c9d844196a72d48d95ad1ff8"
    )
    write(
        HERE / "AST-exact-delta.json",
        {
            "functions": deltas,
            "all_other_original_functions_exact": True,
            "whole_module_after_exact_reverse_claimed_nodes_and_binding_held": True,
            "requirements_only_step_changed": True,
            "resource_inspector_and_conjunctions_held": True,
            "UTF8_LF_compile_all": True,
            "new_helper_AST_equal_in_both_runners": True,
        },
    )
    prepared = load(BOUND / "PREPARED.json")
    ready = {
        "state": "STRICT_V5_IR23_PACKET_PREDICATE_DIAGNOSTIC_PREPARED_NATIVE_UNRUN",
        "qualified": False,
        "native_executed": False,
        "phase_ready": False,
        "claim_sha256": sha(HERE / "CLAIM.json"),
        "PREPARED": str(BOUND / "PREPARED.json"),
        "PREPARED_sha256": sha(BOUND / "PREPARED.json"),
        "execute_argv": prepared["execute_argv"],
        "margin": prepared["command_margin"],
        "binding": prepared["binding"],
        "delta": "Only source-pinned single _receive frame postmortem eight booleans, one worker report field and closed diagnostic_judge key/validation. All other old functions exact; whole modules restored by removing these exact additions plus binding normalization.",
        "metadata": {
            "OBSERVED": data["fields"],
            "UNAVAILABLE": "predicates=null on any failed strict guard; never invent false/native facts",
            "source_and_code": "e585, exact namespace[_receive].__code__ identity, firstline356/failingline362, single match/full trace scanned within64",
            "type_guards": "raw exactbytes, rights exactlist, flags exactint uint32",
            "reads": "only existing raw/rights/flags; no enumeration/copy/dump of f_locals",
            "never_emitted": "payload/length/count/flags integers/ancillary elements/FDs/address/args/extra paths",
            "remote_EOF206": "UNOBSERVED",
        },
        "held": "77literal reasons/208ranges/fivepaths/context4/frame8/scan64; sourcec075/2031/ZIPc7e/helper4b0d/teste585; resource71c73/defaultcaps/netnone4g/5/45/300/6slotswait7200/SRCRO/privateRWrootfs/FDprocessmount/custody/onlyowned64IDremove and all passed/driver/proof conjunctions unchanged. Original failure reraised nonzero, qualifiedfalse.",
        "statics": [
            {"tool": "locked Ruff E9/F --isolated --no-cache", "exit": 0},
            {
                "tool": "strict mypy narrow capture and combined diagnostic judge",
                "files": 2,
                "exit": 0,
            },
            {"tool": "pure DATA closed metadata schema", "positive": 3, "negative": 56, "exit": 0},
            {"tool": "AST/sourceZIP/selectors/reserved-request/UTF8LF/compile", "exit": 0},
        ],
        "historical_static": "mypy-first.txt retains initial three redundant casts; removed only redundant annotations before final source freeze. No broad style lint replay.",
        "prior_actual_failure_preserved": {
            "result_sha256": "ae69622dd092f4b8106fcfa197803ffebceff85b78861e6c3349f848018549ba",
            "raw_sha256": "9c96ae05b69951f5250e318d33254124ef8ccb2185e0466be0f0dc072a34b96b",
            "cause": "compound packet predicate still UNKNOWN until ROOT actualdiagnostic",
            "peer_UID1120_unproved": True,
            "negative_unrun": True,
        },
        "cache_artifacts": {
            p.name: sha(p) for p in HERE.iterdir() if p.is_file() and p.name != "READY.json"
        },
        "bound_artifacts": {p.name: sha(p) for p in BOUND.iterdir() if p.is_file()},
        "next": "ROOT first actual packet-only predicate diagnostic; same integrated review later. No source patch, no native run by author, no productIR/Root/P0/target/release/phase acceptance.",
    }
    write(HERE / "READY.json", ready)
    print(
        json.dumps(
            {
                "READY": str(HERE / "READY.json"),
                "READY_sha256": sha(HERE / "READY.json"),
                "PREPARED_sha256": sha(BOUND / "PREPARED.json"),
                "runner_sha256": sha(BOUND / "runner.py"),
                "inner_sha256": sha(BOUND / "container_driver.py"),
                "AST_proof_sha256": sha(HERE / "AST-exact-delta.json"),
                "margin": prepared["command_margin"],
                "execute_argv": prepared["execute_argv"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
