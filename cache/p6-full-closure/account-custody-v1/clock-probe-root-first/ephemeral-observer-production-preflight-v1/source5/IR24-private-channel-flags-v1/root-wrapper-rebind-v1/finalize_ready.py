"""Finish immutable receipts for already validated pure source packages; no native."""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


def write(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def main():
    claim = load(HERE / "CLAIM.json")
    assert (
        sha(HERE / "CLAIM.json")
        == "4325ee933a19de064b489ccfc2eda9f467352d4841587e994965669699f79436"
    )
    preparation = load(HERE / "PREPARATION.json")
    assert preparation["state"] == "TWO_PACKAGES_PREPARED_STATIC_PENDING_NATIVE_UNRUN"
    judge_source = ast.parse((HERE / "judges.py").read_text(encoding="utf-8"))
    judges = {n.name: n for n in judge_source.body if isinstance(n, ast.FunctionDef)}
    assert (
        sha(HERE / "judges.py")
        == "fed9a00ab6fbb5decf31e3a31a45aa4554e22e579be1df2010e003ae8f3f2e5f"
    )
    assert (
        sha(HERE / "retained-DATA-proof.json")
        == "dcbd147beda35fdf1c5b549df8beece7fabbddffdaa62bbd0453779a945ef473"
    )
    expected_files = {
        "runner.py",
        "container_driver.py",
        "frozen_inputs.py",
        "requirements.json",
        "frozen-proof.json",
        "module-AST-proof.json",
        "PREPARED.json",
    }
    packages = []
    counts = {}
    for kind, suffix in (("positive", "p"), ("negative", "n")):
        bound = CACHE / ("clock-ir24-" + suffix) / "bound"
        assert {p.name for p in bound.iterdir()} == expected_files
        prepared = load(bound / "PREPARED.json")
        assert prepared["qualified"] is False and prepared["native_executed"] is False
        assert prepared["source"]["head"] == claim["source"]
        assert prepared["source"]["archive_sha256"] == claim["archive_sha256"]
        assert prepared["source"]["manifest_sha256"] == claim["manifest_sha256"]
        assert sha(bound.parent / "frozen.zip") == claim["archive_sha256"]
        assert sha(bound.parent / "manifest.json") == claim["manifest_sha256"]
        before = load(CACHE / ("clock-ir23-" + suffix) / "bound/requirements.json")
        current = load(bound / "requirements.json")
        assert {key for key in current if current[key] != before[key]} == {
            "expected_head",
            "expected_archive_sha256",
            "expected_critical_pins",
        }
        assert {
            key
            for key in current["expected_critical_pins"]
            if current["expected_critical_pins"][key] != before["expected_critical_pins"][key]
        } == {"tests/unit/deploy/test_brain_clock_daemon_relay.py"}
        for filename, count in (("runner.py", 18), ("container_driver.py", 29)):
            tree = ast.parse((bound / filename).read_text(encoding="utf-8"))
            nodes = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
            assert len(nodes) == count
            assert not any(
                name.startswith("diagnostic_") or name.startswith("packet_predicate")
                for name in nodes
            )
            for name, node in judges.items():
                assert dump(nodes[name]) == dump(node)
            counts[kind + "/" + filename] = count
        packageproof = load(HERE / (kind + "-AST-source-proof.json"))
        assert (
            packageproof[
                "whole_runner_driver_AST_exact_after_ONLY_top_binding_and_embeddeddriver_restore"
            ]
            is True
        )
        assert (
            packageproof["whole_frozen_inputs_AST_exact_after_ONLY_two_origins_and_head_restore"]
            is True
        )
        assert packageproof["current_package_artifacts"] == {
            p.name: sha(p) for p in bound.iterdir()
        }
        packages.append(
            {
                "kind": kind,
                "PREPARED": str(bound / "PREPARED.json"),
                "PREPARED_sha256": sha(bound / "PREPARED.json"),
                "execute_argv": prepared["execute_argv"],
                "envelope_margin": prepared["envelope_command_margin"],
                "artifacts": packageproof["current_package_artifacts"],
            }
        )
    for path in [
        *HERE.glob("*.py"),
        *(CACHE / "clock-ir24-p/bound").glob("*.py"),
        *(CACHE / "clock-ir24-n/bound").glob("*.py"),
    ]:
        data = path.read_bytes()
        assert b"\r" not in data and not data.startswith(bytes((239, 187, 191)))
        compile(data.decode("utf-8"), str(path), "exec")
    assert "All checks passed!" in (HERE / "ruff.txt").read_text(encoding="utf-8")
    assert "Success: no issues found in 1 source file" in (HERE / "mypy.txt").read_text(
        encoding="utf-8"
    )
    ready = {
        "state": "IR24_REBOUND_TWO_ORIGINAL_STRICT_V5_PACKAGES_PREPARED_NATIVE_UNRUN",
        "qualified": False,
        "native_executed": False,
        "phase_ready": False,
        "source_head": claim["source"],
        "files": 2031,
        "archive_sha256": claim["archive_sha256"],
        "manifest_sha256": claim["manifest_sha256"],
        "source_test_sha256": claim["test_sha256"],
        "all_production_and_stagehashes_unchanged": True,
        "claim_sha256": sha(HERE / "CLAIM.json"),
        "packages": packages,
        "proof": "All original IR23 runner+driver function ASTs exact on BOTH packages; full modules restore after only top BINDING+embeddeddriver literal normalization. frozen_inputs whole AST restores after only named two origins+head literals. Typedjudges/passed/driver/proof/resource/custody/cleanup helpers unchanged. No diagnostics/locals metadata/source logic/prestage added.",
        "unchanged_function_counts": counts,
        "typed_DATA_reuse": {
            **preparation["typed_DATA4_89_reused_NOT_replayed"],
            "replayed": False,
            "copied_proof_sha256": sha(HERE / "retained-DATA-proof.json"),
            "all_judge_AST_and_bytes_exact": True,
        },
        "resource": "Exact71c73/defaultcaps/netnone/4g/5/45/300/slots6wait7200/SRCRO/privateRWrootfs/sixfile7dirnativecustody/heldFD-fullstamp-hash-postunlink/onlyowned64ID inspectOOM/remove+absence/fullsourceZIPimageinstrumentationFDprocessmount held.",
        "statics": [
            {
                "tool": "locked Ruff --no-cache --select E9,F allbound6 and ownedprepare/finalizer/judges",
                "exit": 0,
            },
            {"tool": "strict mypy typed judges exact retained bytes", "exit": 0},
            {
                "tool": "fullZIP2031/source/AST/literal selectors/reservedrequest/UTF8LF/compile",
                "exit": 0,
            },
        ],
        "preserved": "All IR23/18c p/n/d/d2 native failures and original source/static packets immutable; no repeat native/DATA4+89.",
        "native_order": "ROOT actual coldpositive first; inspect outcome before separately authorizing/executing negative. Both UNRUN by author.",
        "open": "Currentfc59 deliberate standalonecomponent only. Gate71/currentauthoritativegates/fullfactory/roles/target/P0/Phase6/SIZE/manualclassifier/SI925/release/deploy remain OPEN. Source/static PREPARED is not acceptance.",
        "artifacts": {
            p.name: sha(p) for p in HERE.iterdir() if p.is_file() and p.name != "READY.json"
        },
    }
    write(HERE / "READY.json", ready)
    print(
        json.dumps(
            {
                "READY": str(HERE / "READY.json"),
                "READY_sha256": sha(HERE / "READY.json"),
                "packages": [
                    {
                        "kind": p["kind"],
                        "PREPARED_sha256": p["PREPARED_sha256"],
                        "margin": p["envelope_margin"],
                        "execute_argv": p["execute_argv"],
                    }
                    for p in packages
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
