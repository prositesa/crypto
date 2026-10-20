"""Prepare pinned next-risk finite inputs/config only; never launch tests or import product."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EXPECTED_HEAD = "8c80da5fa15ba322b9a4a87b59682dd424935c98"
PLAN_NAME = "next-risk-projection-runtime-plan-v1.json"
COMMANDS_NAME = "next-risk-projection-runtime-commands-v2.json"
FINAL_PINS_NAME = "next-risk-projection-runtime-final-cache-pins-v2.json"
STATIC_SELECTORS_NAME = "next-risk-projection-runtime-static-selectors-v3.json"
FREEZE_NAME = "next-risk-projection-actual-freeze-v3.json"
CANONICAL_NAME = "next-risk-projection-canonical945-v3.json"
ADOPTION_NAME = "next-risk-projection-root-adoption-v2.json"
APPLICATION_NAME = "next-risk-projection-application-receipt-v3.json"
INPUT_DIR = HERE / "next-risk-projection-runtime-inputs-v2"
CONFIG_PATH = HERE / "next-risk-projection-finite-config-v2.json"
COMMAND_PATH = HERE / "next-risk-projection-finite-commands-v2.json"
RECEIPT_PATH = HERE / "next-risk-projection-finite-preparation-v2.json"
MAKER_STDOUT = HERE / "next-risk-projection-input-generation-v2.stdout"
MAKER_STDERR = HERE / "next-risk-projection-input-generation-v2.stderr"
HELPER_PINS = {
    "paper-config-runtime-proof-candidate-v2/paper_config_proof.py": "f72ccb9c67a21f9f23facc70f7057a296ca414d3a606145afa93c97cfddecc0f",
    "paper-config-runtime-proof-candidate-v2/make_inputs.py": "1289afef8968f20571fdcefe92fbe70bdf3a5eba8ab8db9dd2af8a381517e668",
    "paper-config-runtime-proof-candidate-v2/read_proof.py": "8605c28f0c4a9e52a477202ffcae55c9bf49acafb6a8bc9aee9f91483f6212e0",
    "run_paper_config_dispatch_finite.py": "403138c2e39e2e19a79a139a3411eefa8198b19f224258d0aa3582198b6e21b1",
    PLAN_NAME: "f5e5b5cdcf6ad6a4a990b5f5aede3add9d4d7402fc62aed2d1b8aacdf1c49aee",
    COMMANDS_NAME: "7afd2eee4be53898e46899e91657f15f335f4748446d872f498351bd8e358dd1",
    FINAL_PINS_NAME: "d6a3c791ccff8a16b1d45fa6236992f0fb6dd76536055105b6b7345bf7b21bc6",
    STATIC_SELECTORS_NAME: "3c625cbcaf53127ff1db1c8bb6cf3dbc78d3eae024dd00e370b2faa6bfdaa31e",
}
MODEL_ORIGINS = {
    "trader_domain.risk_limits": "src/trader_domain/risk_limits.py",
    "trader_domain.contract_family": "src/trader_domain/contract_family.py",
    "trader_domain.exchange_models": "src/trader_domain/exchange_models.py",
    "trader.config.keys": "src/trader/config/keys.py",
    "trader.config.registry": "src/trader/config/registry.py",
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    path = Path(path).absolute()
    assert path.is_relative_to(ROOT)
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), str(path)
    assert path.resolve(strict=True) == path, str(path)
    return path


def pinned(path, expected):
    assert type(expected) is str and len(expected) == 64
    raw = regular(path).read_bytes()
    assert sha(raw) == expected, str(path)
    return raw


def relative_name(name):
    assert type(name) is str and "\\" not in name and ":" not in name
    relative = PurePosixPath(name)
    assert not relative.is_absolute() and ".." not in relative.parts
    assert relative.as_posix() == name and name not in ("", ".")
    return name


def git(*args):
    done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True)
    return done.stdout.decode("utf-8").strip()


def write_json(path, value):
    raw = (json.dumps(value, indent=2) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(raw)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-sha", required=True)
    parser.add_argument("--canonical-sha", required=True)
    parser.add_argument("--adoption-sha", required=True)
    parser.add_argument("--application-sha", required=True)
    parser.add_argument("--self-sha", required=True)
    args = parser.parse_args()
    dynamic_pins = {
        FREEZE_NAME: args.freeze_sha,
        CANONICAL_NAME: args.canonical_sha,
        ADOPTION_NAME: args.adoption_sha,
        APPLICATION_NAME: args.application_sha,
        Path(__file__).name: args.self_sha,
    }
    pins = HELPER_PINS | dynamic_pins
    originals = {name: pinned(HERE / name, digest) for name, digest in pins.items()}
    freeze = json.loads(originals[FREEZE_NAME])
    canonical = json.loads(originals[CANONICAL_NAME])
    application = json.loads(originals[APPLICATION_NAME])
    adoption = json.loads(originals[ADOPTION_NAME])
    plan = json.loads(originals[PLAN_NAME])
    templates = json.loads(originals[COMMANDS_NAME])
    final = json.loads(originals[FINAL_PINS_NAME])
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == EXPECTED_HEAD
    assert freeze["head"] == freeze["originMain"] == EXPECTED_HEAD
    assert freeze["count"] == 945 and len(freeze["files"]) == 945
    assert freeze["adoption_sha256"] == args.adoption_sha
    assert freeze["canonicalFile"] == ".cache/p4-impl/R11/resume-20261019/" + CANONICAL_NAME
    assert freeze["canonical_sha256"] == args.canonical_sha
    assert (
        freeze["knownRedSha256"]
        == "91cdbce1d3ec3aec93ddf8e2f4dad34dddaecf266f5f228c6f9667d68f067bdb"
    )
    assert type(canonical) is dict and len(canonical) == 945
    assert {name: row["sha256"] for name, row in freeze["files"].items()} == canonical
    assert application["freeze_sha256"] == args.freeze_sha
    assert application["canonical_sha256"] == args.canonical_sha
    assert application["adoption_sha256"] == args.adoption_sha
    assert adoption["claimHead"] == EXPECTED_HEAD
    assert application["head"] == EXPECTED_HEAD
    owned = {row["canonical"]: row for row in final["finalCacheCandidatePins"]}
    assert len(owned) == 5
    assert (
        application["actual5MatchCandidates"] is True
        and application["other940FilesUnchanged"] is True
    )
    assert set(application["changedPaths"]) == set(freeze["actualChangedPaths"]) == set(owned)
    assert {row["target"]: row["after"] for row in adoption["apply"]} == {
        name: row["sha256"] for name, row in owned.items()
    }
    assert set(git("diff", "--name-only", "HEAD").splitlines()) == set(owned)
    for name, row in owned.items():
        assert canonical[name] == row["sha256"]
        assert freeze["files"][name]["bytes"] == row["bytes"]
    for leg in ("windows", "linux"):
        for module, name in MODEL_ORIGINS.items():
            assert plan["originMaps"][leg]["production"][module] == name
        assert (
            plan["originMaps"][leg]["auxiliary"]["tests.unit.risk.support"]
            == "tests/unit/risk/support.py"
        )
        for group in ("production", "auxiliary"):
            for name in plan["originMaps"][leg][group].values():
                assert relative_name(name) in canonical

    def inventory():
        values = {}
        for name, digest in canonical.items():
            raw = regular(ROOT / relative_name(name)).read_bytes()
            assert len(raw) == freeze["files"][name]["bytes"]
            assert sha(raw) == digest, name
            values[name] = digest
        return values

    before = inventory()
    outputs = [INPUT_DIR, CONFIG_PATH, COMMAND_PATH, RECEIPT_PATH, MAKER_STDOUT, MAKER_STDERR]
    for leg in ("windows", "linux"):
        outputs.extend(
            HERE / ("next-risk-projection-finite-" + leg + "-v2" + suffix)
            for suffix in (".stdout", ".stderr", "-result.json")
        )
        outputs.append(HERE / ("next-risk-projection-" + leg + "-readback-v2"))
    outputs.extend(
        [
            HERE / "next-risk-projection-windows-v2.xml",
            ROOT / ".cache/pcrpw2",
            ROOT / ".cache/pcrpw2-pyc",
        ]
    )
    assert all(not path.exists() for path in outputs), (
        "all v1 outputs/temp directories must be unused"
    )
    maker = HERE / "paper-config-runtime-proof-candidate-v2/make_inputs.py"
    maker_command = [
        sys.executable,
        "-I",
        str(maker),
        "--canonical",
        str(HERE / CANONICAL_NAME),
        "--canonical-sha",
        args.canonical_sha,
        "--plan",
        str(HERE / PLAN_NAME),
        "--plan-sha",
        HELPER_PINS[PLAN_NAME],
        "--out",
        str(INPUT_DIR),
    ]
    done = subprocess.run(maker_command, cwd=ROOT, capture_output=True, check=False, timeout=60)
    with MAKER_STDOUT.open("xb") as stream:
        stream.write(done.stdout)
    with MAKER_STDERR.open("xb") as stream:
        stream.write(done.stderr)
    assert done.returncode == 0, (
        "maker failed; preserve all v1 outputs and create a versioned retry"
    )
    result = json.loads(done.stdout)
    assert result["inputsOnly"] is True and result["runtimeTestsRun"] is False
    input_pins = {}
    for leg in ("windows", "linux"):
        path = INPUT_DIR / (leg + "-inputs.json")
        raw = regular(path).read_bytes()
        actual = json.loads(raw)
        assert sha(raw) == result["files"][leg]["sha256"]
        expected = {
            "schema": "r11-paper-config-supplement-inputs-v1",
            "leg": leg,
            "canonical": canonical,
            "canonical_path": str(HERE / CANONICAL_NAME)
            if leg == "windows"
            else "/src/" + (HERE / CANONICAL_NAME).relative_to(ROOT).as_posix(),
            "canonical_sha256": args.canonical_sha,
            "plan_sha256": HELPER_PINS[PLAN_NAME],
            "plugin_sha256": HELPER_PINS[
                "paper-config-runtime-proof-candidate-v2/paper_config_proof.py"
            ],
            "source_root": str(ROOT) if leg == "windows" else "/src",
            "runtime_root": str(ROOT) if leg == "windows" else "/work",
            "platform": "win32" if leg == "windows" else "linux",
            "selectors": plan["selectors"][leg],
            "test_modules": list(
                dict.fromkeys(node.split("::", 1)[0] for node in plan["selectors"][leg])
            ),
            "expected_deselection": plan["deselection"][leg],
            **plan["originMaps"][leg],
        }
        assert actual == expected
        input_pins[path.relative_to(HERE).as_posix()] = sha(raw)
    config = deepcopy(templates["launcherConfigTemplate"])
    config["schema"] = "same-r11-next-risk-projection-finite-config-v2"
    config["canonical_file"] = CANONICAL_NAME
    config["canonical_sha256"] = args.canonical_sha
    config["freeze_sha256"] = args.freeze_sha
    config["helper_pins"] = pins | input_pins
    config["scope"] = (
        "Finite configured risk-model custody only; no effective policy, ENTRY or complete R11 claim."
    )
    replacements = {
        "<ACTUAL_FRESH_WINDOWS_INPUT_SHA256>": input_pins[
            "next-risk-projection-runtime-inputs-v2/windows-inputs.json"
        ],
        "<ACTUAL_FRESH_LINUX_INPUT_SHA256>": input_pins[
            "next-risk-projection-runtime-inputs-v2/linux-inputs.json"
        ],
    }
    for leg in ("windows", "linux"):
        command = config["legs"][leg]["command"]
        command = [
            next((arg.replace(old, new) for old, new in replacements.items() if old in arg), arg)
            for arg in command
        ]
        assert command[-len(plan["selectors"][leg]) :] == plan["selectors"][leg]
        assert not any("<" in arg or ">" in arg for arg in command)
        assert (
            "--paper-config-proof-inputs-sha="
            + replacements["<ACTUAL_FRESH_" + leg.upper() + "_INPUT_SHA256>"]
            in command
        )
        if leg == "linux":
            assert command[command.index("--label") + 1] == "R11-PAPER-RISK-PROJECTION-FOCUSED"
            assert command[command.index("-c") + 1] == "/work/pyproject.toml"
            assert "--rootdir=/work" in command
        config["legs"][leg]["command"] = command
    assert inventory() == before
    for name, original in originals.items():
        assert regular(HERE / name).read_bytes() == original, name
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == EXPECTED_HEAD
    config_raw = write_json(CONFIG_PATH, config)
    commands = {
        "schema": "same-r11-next-risk-projection-generated-commands-v2",
        "config": {"path": str(CONFIG_PATH), "sha256": sha(config_raw)},
        "launch": {
            leg: [
                "C:/Python314/python.exe",
                "-I",
                str(HERE / "run_paper_config_dispatch_finite.py"),
                str(CONFIG_PATH),
                leg,
            ]
            for leg in ("windows", "linux")
        },
        "readback": deepcopy(templates["readbackCommands"]),
        "testsRunByPreparation": False,
        "acceptance": plan["evidenceAcceptance"],
    }
    for leg in ("windows", "linux"):
        commands["readback"][leg] = [
            next((arg.replace(old, new) for old, new in replacements.items() if old in arg), arg)
            for arg in commands["readback"][leg]
        ]
    command_raw = write_json(COMMAND_PATH, commands)
    receipt = {
        "schema": "same-r11-next-risk-projection-finite-preparation-v2",
        "scope": "Cache inputs/config generation only, never product import, test collection or launch.",
        "head": EXPECTED_HEAD,
        "all945BeforeAfterExact": inventory() == before,
        "inputs": input_pins,
        "source5": {name: row["sha256"] for name, row in owned.items()},
        "originFiles": {
            module: {"path": name, "sha256": canonical[name]}
            for module, name in MODEL_ORIGINS.items()
        },
        "inputPins": pins,
        "maker": {
            "command": maker_command,
            "exit": done.returncode,
            "stdout_sha256": sha(done.stdout),
            "stderr_sha256": sha(done.stderr),
        },
        "config": {"path": str(CONFIG_PATH), "sha256": sha(config_raw)},
        "commands": {"path": str(COMMAND_PATH), "sha256": sha(command_raw)},
        "inputsAndHelpersUnchanged": all(
            regular(HERE / name).read_bytes() == original for name, original in originals.items()
        ),
        "generatedInputsUnchanged": all(
            sha(regular(HERE / name).read_bytes()) == digest for name, digest in input_pins.items()
        ),
        "productImported": False,
        "testsCollected": False,
        "testsRun": False,
        "launcherRun": False,
        "requiresRootCanonical5StaticsAndHYGBeforeInvocation": True,
        "requiresOuterExitGateAndReadbackBeforeAnyAcceptance": True,
    }
    assert (
        receipt["all945BeforeAfterExact"]
        and receipt["inputsAndHelpersUnchanged"]
        and receipt["generatedInputsUnchanged"]
    )
    receipt_raw = write_json(RECEIPT_PATH, receipt)
    print(
        json.dumps(
            {
                "preparedOnly": True,
                "testsRun": False,
                "receipt": str(RECEIPT_PATH),
                "sha256": sha(receipt_raw),
                "config_sha256": sha(config_raw),
            }
        )
    )


if __name__ == "__main__":
    main()
