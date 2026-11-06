"""Closed pinned peer DATA component driver. Final source pins and review required."""

from pathlib import Path
import ast
import builtins
import hashlib
from types import ModuleType
import json
import os
import stat
import subprocess
import sys
import time
import zipfile

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = (
    ROOT
    / ".cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/unknown-hold-contract-remedy-v2/v2/native-peer-contract-v2-driver"
)
ARCHIVE = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/unknown-hold-contract-remedy-v2/v2/FROZEN-41799C8D9"
HEAD = "41799c8d9a002fc9c2df518b2fafd9f3ed2b7880"
ZIP_PIN = "21bba6ad0f9b3f09a71cf403f88f8d13234a7fd17ec5189db80d8c23408b8073"
MANIFEST_PIN = "ba14ad5013623ca1d19d014c7e0b1e2b814e85ef6432be597d9ba69934c2088a"
FILE_COUNT = 2149
IMAGE = "trader-linux-test:c4c2f8cdce5c"
IMAGE_ID = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
LABEL = "P5-E2-PEER-CONTRACT-V2-4179"
TEST = "tests/unit/adapters/test_gate_face_send_window.py"
TEST_PIN = "328468401ebfc44eebf69fc4170832f75a27aad10cf755d5cf365f79372432d7"
INNER_PIN = "79bf6afb6e0a8acd43b3f5df338e8991523b6572a8d9d8842a3ef6f8c992ab49"
CASES = ("ack", "terminal_late", "unknown_hold", "foreign", "corrupt")
FALSE_FIELDS = (
    "actual_safebox_guard",
    "actual_core_uid1001",
    "clock_epoch_proof",
    "factory_accepted",
    "live_accepted",
    "phase_accepted",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def docker(*args):
    return subprocess.check_output(("docker", *args), encoding="utf-8").strip()


def capture_source():
    assert ARCHIVE is not None and HEAD and ZIP_PIN and MANIFEST_PIN and (FILE_COUNT > 0), (
        "FINAL_ROOT_SOURCE_BINDING_REQUIRED"
    )
    assert ARCHIVE.resolve().is_relative_to(ROOT.resolve())
    assert sha(ARCHIVE / "producer-inventory.json") == MANIFEST_PIN
    value = json.loads((ARCHIVE / "producer-inventory.json").read_text(encoding="utf-8"))
    assert set(value) == {"head", "files", "archive_sha256"}
    assert value["head"] == HEAD and value["archive_sha256"] == ZIP_PIN
    assert len(value["files"]) == FILE_COUNT and value["files"][TEST] == TEST_PIN
    assert sha(ARCHIVE / "frozen.zip") == ZIP_PIN
    entries = subprocess.check_output(("git", "ls-tree", "-rz", HEAD), cwd=ROOT).split(b"\x00")
    blobs = {}
    for entry in entries:
        if not entry:
            continue
        fields, name = entry.split(b"\t", 1)
        mode, kind, oid = fields.decode("ascii").split()
        assert kind == "blob" and mode in {"100644", "100755"}
        decoded = name.decode("utf-8")
        assert decoded not in blobs
        blobs[decoded] = oid
    assert set(blobs) == set(value["files"])
    with zipfile.ZipFile(ARCHIVE / "frozen.zip") as bundle:
        members = bundle.infolist()
        assert len({member.filename for member in members}) == len(members)
        assert bundle.comment.decode("ascii") == HEAD
        assert {member.filename for member in members if not member.is_dir()} == set(blobs)
        for name, oid in blobs.items():
            data = bundle.read(name)
            assert (
                hashlib.sha1(
                    b"blob " + str(len(data)).encode() + b"\x00" + data, usedforsecurity=False
                ).hexdigest()
                == oid
            )
            assert hashlib.sha256(data).hexdigest() == value["files"][name]
    return value


def identities(manifest):
    assert ARCHIVE is not None
    source = ARCHIVE / "source"
    assert source.is_dir() and (not source.is_symlink())
    files = set()
    for current, directories, leaves in os.walk(source, followlinks=False):
        parent = Path(current)
        assert all((not (parent / name).is_symlink() for name in directories))
        for name in leaves:
            path = parent / name
            info = path.lstat()
            relative = path.relative_to(source).as_posix()
            assert stat.S_ISREG(info.st_mode) and (not path.is_symlink()) and (info.st_nlink == 1)
            assert relative in manifest["files"] and sha(path) == manifest["files"][relative]
            files.add(relative)
    assert files == set(manifest["files"])
    assert sha(ARCHIVE / "frozen.zip") == ZIP_PIN
    assert sha(ARCHIVE / "producer-inventory.json") == MANIFEST_PIN
    assert sha(HERE / "peer_inner.py") == INNER_PIN
    return True


def report_valid(report):
    if type(report) is not dict or set(report) != {
        "status",
        "test_sha256",
        "source_result",
        "scratch_removed",
        "arm_accepted",
        "image_accepted",
        "phase_accepted",
    }:
        return False
    if (
        report["status"] != "NATIVE_ORDER_MACHINE_PEER_CONTRACT_V2_DATA_ONLY_PASS"
        or report["test_sha256"] != TEST_PIN
        or report["scratch_removed"] is not True
    ):
        return False
    if not all(
        (report[key] is False for key in ("arm_accepted", "image_accepted", "phase_accepted"))
    ):
        return False
    result = report["source_result"]
    if type(result) is not dict or set(result) != {
        "format",
        "results",
        "accepted",
        "phase_accepted",
        "guard_or_factory_accepted",
    }:
        return False
    if result["format"] != "native-order-machine-peer-contract-data.v2" or not all(
        (
            result[key] is False
            for key in ("accepted", "phase_accepted", "guard_or_factory_accepted")
        )
    ):
        return False
    rows = result["results"]
    if type(rows) is not list or len(rows) != len(CASES):
        return False
    for case, row in zip(CASES, rows, strict=True):
        if type(row) is not dict or set(row) != {
            "case",
            "passed",
            "native_peer_uid",
            "request_sha256",
            "child_reaped",
            "socket_directory_removed",
            *FALSE_FIELDS,
        }:
            return False
        digest = row["request_sha256"]
        if row["case"] != case or any(
            (row[key] is not True for key in ("passed", "child_reaped", "socket_directory_removed"))
        ):
            return False
        if (
            type(row["native_peer_uid"]) is not int
            or row["native_peer_uid"] != 1010
            or (not all((row[key] is False for key in FALSE_FIELDS)))
        ):
            return False
        if (
            type(digest) is not str
            or len(digest) != 64
            or any((character not in "0123456789abcdef" for character in digest))
        ):
            return False
    return True


def main():
    assert sys.argv[1:] == [], "NO_COMMAND_PATH_FD_OR_TARGET_ARGUMENTS"
    manifest = capture_source()
    assert identities(manifest)
    assert ARCHIVE is not None
    source = ARCHIVE / "source"
    tree = ast.parse((source / TEST).read_text(encoding="utf-8"))
    assert any(
        (
            isinstance(node, ast.FunctionDef) and node.name == "_root_native_gate_data_cases"
            for node in tree.body
        )
    )
    declaration = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                (
                    isinstance(target, ast.Name) and target.id == "_ROOT_NATIVE_GATE_CASES"
                    for target in node.targets
                )
            )
        )
    )
    assert ast.literal_eval(declaration.value) == CASES
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and (node.func.attr == "parametrize")
        ):
            names = ast.literal_eval(node.args[0])
            names = names.split(",") if isinstance(names, str) else names
            assert "request" not in [name.strip() for name in names]
    assert docker("image", "inspect", IMAGE, "--format", "{{.Id}}") == IMAGE_ID
    own_filter = "label=trader.linux-gate.label=" + LABEL
    assert not docker("ps", "-aq", "--filter", own_filter)
    output = HERE / LABEL
    output.mkdir(exist_ok=False)
    sys.dont_write_bytecode = True
    # Compile the exact captured and hashed bytes; never reopen a loader path or read pyc.
    gate_name = "peer_original_frozen_gate"
    assert gate_name not in sys.modules
    gate_path = source / "scripts/linux_gate.py"
    gate_bytes = gate_path.read_bytes()
    assert hashlib.sha256(gate_bytes).hexdigest() == manifest["files"]["scripts/linux_gate.py"]
    gate_tree = ast.parse(gate_bytes)
    for node in gate_tree.body:
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] in sys.stdlib_module_names for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None
            assert node.module.split(".")[0] in sys.stdlib_module_names
    def host_import(name, globals=None, locals=None, fromlist=(), level=0):
        # Only the trusted host stdlib may be imported by executed gate code.
        if level != 0 or name.split(".")[0] not in sys.stdlib_module_names:
            raise ImportError("CAPTURED_HOST_GATE_NONSTDLIB_IMPORT_REFUSED")
        return builtins.__import__(name, globals, locals, fromlist, level)

    gate = ModuleType(gate_name)
    gate.__file__ = str(gate_path)
    gate.__dict__["__builtins__"] = dict(vars(builtins), __import__=host_import)
    sys.modules[gate_name] = gate
    try:
        exec(compile(gate_bytes, str(gate_path), "exec"), gate.__dict__)
    except BaseException:
        del sys.modules[gate_name]
        raise
    code = (HERE / "peer_inner.py").read_text(encoding="utf-8")
    command = (gate.VENV_PYTHON, "-I", "-B", "-c", code)
    container = gate.ContainerSpec(
        image=IMAGE,
        command=gate.inner_command("run", rest=command),
        user="0:0",
        mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH)),
        labels=(
            (gate.LABEL_KEY, "1"),
            (gate.LABEL_KEY + ".label", LABEL),
            (gate.LABEL_KEY + ".step", "native-peer5"),
        ),
    )
    result = {
        "state": "RUNNING_DATA_COMPONENT_ONLY",
        "head": HEAD,
        "source_files": FILE_COUNT,
        "source_zip_sha256": ZIP_PIN,
        "manifest_sha256": MANIFEST_PIN,
        "image_before": IMAGE_ID,
        "driver_sha256": sha(Path(__file__)),
        "inner_sha256": INNER_PIN,
        "all_git_blobs_match": True,
        "accepted": False,
        "arm_accepted": False,
        "phase_accepted": False,
    }
    result_path = output / "result.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    completed = None
    failures = []
    checks = {}
    started = time.perf_counter()
    try:
        completed = gate.run_container(container, output / "raw.log", 180)
    except BaseException as error:
        failures.append({"stage": "original_gate_run", "class": type(error).__name__})
    finally:
        for name, operation in (
            ("source_after", lambda: identities(manifest)),
            ("image_after", lambda: docker("image", "inspect", IMAGE, "--format", "{{.Id}}")),
            ("owned_containers_after", lambda: docker("ps", "-aq", "--filter", own_filter)),
        ):
            try:
                checks[name] = operation()
            except BaseException as error:
                failures.append({"stage": name, "class": type(error).__name__})
    native = completed.result if completed is not None else None
    reports = []
    raw = output / "raw.log"
    for line in (
        raw.read_text(encoding="utf-8", errors="replace").splitlines() if raw.exists() else []
    ):
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if (
                type(value) is dict
                and value.get("status") == "NATIVE_ORDER_MACHINE_PEER_CONTRACT_V2_DATA_ONLY_PASS"
            ):
                reports.append(value)
    qualified = (
        completed is not None
        and type(completed.exit_code) is int
        and (completed.exit_code == 0)
        and (not completed.timed_out)
        and (not failures)
        and (
            checks == {"source_after": True, "image_after": IMAGE_ID, "owned_containers_after": ""}
        )
        and (type(native) is dict)
        and (set(native) == {"started_utc", "machine", "python", "max_rss_kib", "steps"})
        and (native["machine"] == "x86_64")
        and (native["python"] == "3.14.8")
        and (set(native["steps"]) == {"snapshot", "install", "run"})
        and all(
            (
                type(step.get("exit")) is int and step["exit"] == 0
                for step in native["steps"].values()
            )
        )
        and (native["steps"]["snapshot"].get("files") == FILE_COUNT)
        and (native["steps"]["snapshot"].get("skipped") == 0)
        and (len(reports) == 1)
        and report_valid(reports[0])
    )
    result.update(
        state="QUALIFIED_NATIVE_PEER_DATA_ONLY" if qualified else "RED_OR_UNQUALIFIED",
        qualified=qualified,
        seconds=time.perf_counter() - started,
        native=native,
        reports=reports,
        failures=failures,
        checks=checks,
        exit=completed.exit_code if completed is not None else None,
        timed_out=completed.timed_out if completed is not None else None,
        raw_sha256=sha(raw) if raw.exists() else None,
    )
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result), flush=True)
    return 0 if qualified else 1


if __name__ == "__main__":
    raise SystemExit(main())
