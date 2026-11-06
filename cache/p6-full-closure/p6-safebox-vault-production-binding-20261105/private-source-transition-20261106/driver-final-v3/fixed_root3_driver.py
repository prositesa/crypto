"""Fixed, execution-disabled proposal; no general Root or selector interface."""
from pathlib import Path
import argparse
import ast
import contextlib
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import types
import zipfile

BASE = Path(__file__).parent.parent
FROZEN = BASE / "source-remedy-v2/frozen"
HEAD = "4fed850bab88ee512f2ea013b32821a5801f3cfb"
READY_SHA = "bee805dd2c6c0c93a6c6e85ca76e147584ec80e166bfc8246daca9e5f5d19f9c"
FREEZE_SHA = "65b047c939b2fde368ec1af497c708b62fdcea7a66cec42826db57b9e00cc2b5"
ZIP_SHA = "5fe281f4bfee17d5dac4783f6d3ff1b0745af6078e41b23e450f5c5b9ed8a61c"
REPO = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source")
EXECUTION_AUTHORIZED = True
SELECTOR_PINS = {'ordinary50': 'b7e6edfdd30483c8800c2e7bbf5e4978cc252b8a1d10903cca2f75ce4f849af9', 'affected10': '36b7057e489281703f8eb7f337408756a7aa3643986568877403a781e08d6727'}
IMAGE = "trader-linux-test:c4c2f8cdce5c"
IMAGE_ID = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
ROOT_CASES = {"borrower": "_root_source_borrower_native_case", "unknown-work": "_root_source_unknown_work_native_case", "complete": "_root_source_complete_native_case"}
DENIALS = {"pid1_or_installed_factory_accepted": False, "router_or_arm_accepted": False, "private_core_source_producer_accepted": False, "sbox_import_init_slot_accepted": False, "deployment_or_phase_accepted": False}
MARKER_KEYS = {"status", "helper", "native_root_uid", "pid", *DENIALS}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=REPO)

def load_basis():
    assert sha(FROZEN / "SOURCE_READY.json") == READY_SHA
    assert sha(FROZEN / "FREEZE.json") == FREEZE_SHA
    assert sha(FROZEN / "source.zip") == ZIP_SHA
    ready = json.loads((FROZEN / "SOURCE_READY.json").read_text(encoding="utf-8"))
    frozen = json.loads((FROZEN / "FREEZE.json").read_text(encoding="utf-8"))
    assert ready["head"] == frozen["head"] == HEAD
    assert ready["freeze_sha256"] == FREEZE_SHA
    assert ready["zip_sha256"] == frozen["zip_sha256"] == ZIP_SHA
    actual = {}
    for row in git("ls-tree", "-r", "-z", HEAD).split(b"\0"):
        if row:
            header, path = row.split(b"\t", 1)
            mode, kind, oid = header.decode().split()
            assert kind == "blob" and mode in {"100644", "100755"}
            actual[path.decode()] = oid
    assert actual == frozen["git_blob_oids"]
    assert set(actual) == set(frozen["manifest"])
    with zipfile.ZipFile(FROZEN / "source.zip") as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        expected_directories = {parent.as_posix() + "/" for name in actual for parent in Path(name).parents if parent.as_posix() != "."}
        assert set(names) == set(actual) | expected_directories
        for name, oid in actual.items():
            assert not Path(name).is_absolute() and ".." not in Path(name).parts
            info = archive.getinfo(name)
            assert not stat.S_ISLNK(info.external_attr >> 16)
            data = archive.read(name)
            assert hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == oid
            assert hashlib.sha256(data).hexdigest() == frozen["manifest"][name]
    return frozen

def source_identity(frozen, source):
    expected = set(frozen["manifest"]) | {".git/HEAD"}
    observed = set()
    problems = []
    for path in source.rglob("*"):
        name = path.relative_to(source).as_posix()
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            problems.append("symlink:" + name)
        elif stat.S_ISDIR(info.st_mode):
            if not any(item.startswith(name + "/") for item in expected):
                problems.append("extra-directory:" + name)
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            problems.append("non-single-regular:" + name)
        else:
            observed.add(name)
    if observed != expected:
        problems.append("exact-source-set")
    for name, digest in frozen["manifest"].items():
        if sha(source / name) != digest:
            problems.append("source:" + name)
    if (source / ".git/HEAD").read_bytes() != (HEAD + "\n").encode():
        problems.append("declared-non-Git-HEAD-projection")
    # Recheck immutable manifest and archive, not only mutable dictionary contents.
    if sha(FROZEN / "SOURCE_READY.json") != READY_SHA or sha(FROZEN / "FREEZE.json") != FREEZE_SHA or sha(FROZEN / "source.zip") != ZIP_SHA:
        problems.append("pinned-basis")
    return problems

def project(frozen, source):
    source.mkdir(exist_ok=False)
    with zipfile.ZipFile(FROZEN / "source.zip") as archive:
        for name in frozen["manifest"]:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))
    (source / ".git").mkdir()
    (source / ".git/HEAD").write_bytes((HEAD + "\n").encode())
    assert not source_identity(frozen, source)

@contextlib.contextmanager
def captured_gate(frozen, source):
    path = source / "scripts/linux_gate.py"
    captured = path.read_bytes()
    assert hashlib.sha256(captured).hexdigest() == frozen["manifest"]["scripts/linux_gate.py"]
    name = "private_source_exact_captured_gate"
    absent = object()
    previous = sys.modules.get(name, absent)
    previous_bytecode = sys.dont_write_bytecode
    module = types.ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    sys.dont_write_bytecode = True
    try:
        exec(compile(captured, str(path), "exec"), module.__dict__)
        assert module.MEMORY_LIMIT == "4g" and module.SLOT_COUNT == 6
        assert module.NATIVE_PLATFORM == "linux/amd64"
        yield module
    finally:
        sys.dont_write_bytecode = previous_bytecode
        if previous is absent:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        assert path.read_bytes() == captured

def image_id():
    return subprocess.check_output(["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True).strip()

def own_containers(label):
    return subprocess.check_output(["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + label, "--format", "{{.ID}} {{.State}}"], text=True).strip()

def payload(helper):
    assert helper in ROOT_CASES.values()
    return "import json,os,sys\nfrom pathlib import Path\nsys.dont_write_bytecode=True\nsys.path.insert(0,'/work')\nfrom tests.unit.deploy import test_supervisor as owned\nassert os.getresuid()==(0,0,0)\nassert not Path('/data/vault').exists()\nassert not Path('/data/root-control').exists()\nhelper=" + repr(helper) + "\ngetattr(owned,helper)(Path('/data/public-source-fixture'))\nprint(json.dumps({'status':'PRIVATE_SOURCE_ROOT_HELPER_ONLY_PASS','helper':helper,'native_root_uid':list(os.getresuid()),'pid':os.getpid(),**" + repr(DENIALS) + "}),flush=True)\n"

def check_after(name, callback, results, failures):
    try:
        results[name] = callback()
    except BaseException as error:
        failures.append({"check": name, "type": type(error).__name__})

def qualify_root(outcome, text, helper, frozen):
    native = outcome.result or {}
    markers = []
    for line in text.splitlines():
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict) and value.get("status") == "PRIVATE_SOURCE_ROOT_HELPER_ONLY_PASS":
                markers.append(value)
    assert len(markers) == 1
    marker = markers[0]
    assert set(marker) == MARKER_KEYS
    assert marker["helper"] == helper
    assert type(marker["pid"]) is int and marker["pid"] > 0
    assert type(marker["native_root_uid"]) is list and len(marker["native_root_uid"]) == 3
    assert all(type(uid) is int and uid == 0 for uid in marker["native_root_uid"])
    assert all(marker[key] is False for key in DENIALS)
    assert set(native) == {"started_utc", "machine", "python", "max_rss_kib", "steps"}
    assert native["machine"] == "x86_64" and native["python"] == "3.14.8"
    steps = native["steps"]
    assert set(steps) == {"snapshot", "install", "run"}
    assert all(type(step.get("exit")) is int and step["exit"] == 0 for step in steps.values())
    assert steps["snapshot"].get("files") == frozen["tracked_count"]
    assert steps["snapshot"].get("skipped") == 0
    assert outcome.exit_code == 0 and not outcome.timed_out
    return {"native": native, "marker": marker}

def checked_selectors(case, source):
    filename = "NEW50_SELECTORS.txt" if case == "ordinary50" else "AFFECTED_OLD10_SELECTORS.txt"
    path = BASE / "source-remedy-v2" / filename
    assert sha(path) == SELECTOR_PINS[case]
    selectors = path.read_text(encoding="utf-8").splitlines()
    assert selectors and len(selectors) == len(set(selectors))
    total = 0
    for selector in selectors:
        filename, function = selector.split("::")
        parameter = None
        if "[" in function:
            function, parameter = function.removesuffix("]").split("[", 1)
        tree = ast.parse((source / filename).read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
        count = 1
        literals = []
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                names = ast.literal_eval(decorator.args[0])
                names = names.split(",") if isinstance(names, str) else names
                assert "request" not in [name.strip() for name in names]
                assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                count *= len(decorator.args[1].elts)
                literals.extend(n.value for n in decorator.args[1].elts if isinstance(n, ast.Constant))
        if parameter is not None:
            assert parameter == "retire" and parameter in literals
            count = 1
        total += count
    assert total == (50 if case == "ordinary50" else 10)
    return selectors

def execute(case, frozen, source, output):
    if not EXECUTION_AUTHORIZED:
        raise RuntimeError("EXECUTION_DISABLED: Root mechanism/source disposition required")
    assert case in ROOT_CASES
    label = "P6-PRIVATE-SOURCE-" + case.upper() + "-" + HEAD[:9]
    before = source_identity(frozen, source)
    assert not before and not own_containers(label) and image_id() == IMAGE_ID
    failure = None
    outcome = None
    after = {}
    check_failures = []
    qualification = None
    try:
        with captured_gate(frozen, source) as gate:
            if case in ROOT_CASES:
                command = (gate.VENV_PYTHON, "-I", "-B", "-c", payload(ROOT_CASES[case]))
                spec = gate.ContainerSpec(image=IMAGE, user="0:0", command=gate.inner_command("run", rest=command), mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH), gate.Mount(target="/data")), labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", label), (gate.LABEL_KEY + ".step", "private-source-fixed-root")))
                timeout = 180
            else:
                selected = checked_selectors(case, source)
                spec = gate.leg_spec(IMAGE, label, "A", selected)
                timeout = gate.PYTEST_TIMEOUT_S
            outcome = gate.run_container(spec, output / "raw.log", timeout)
            text = (output / "raw.log").read_text(encoding="utf-8")
            if case in ROOT_CASES:
                qualification = qualify_root(outcome, text, ROOT_CASES[case], frozen)
            else:
                native = outcome.result or {}
                assert outcome.exit_code == 0 and not outcome.timed_out
                assert native.get("machine") == "x86_64" and native.get("python") == "3.14.8"
                steps = native["steps"]
                assert not gate.single_findings(steps)
                report = steps["pytest-A"]["report"]
                assert not report.get("skips") and not report.get("failures")
                expected = 50 if case == "ordinary50" else 10
                assert report.get("outcomes", {}).get("passed") == expected
                qualification = {"native": native, "expected_passed": expected}
    except BaseException as error:
        failure = error
    finally:
        # Each check runs even if another check, loader or runner raises.
        check_after("source", lambda: source_identity(frozen, source), after, check_failures)
        check_after("image", image_id, after, check_failures)
        check_after("containers", lambda: own_containers(label), after, check_failures)
        check_after("basis", load_basis, after, check_failures)
        if "basis" in after:
            after["basis"] = "PINNED_GIT_ZIP_EXACT_SET_VERIFIED"
        qualified = failure is None and qualification is not None and not check_failures and after.get("source") == [] and after.get("image") == IMAGE_ID and after.get("containers") == ""
        result = {"source_head": HEAD, "case": case, "qualified": qualified, "before": before, "after": after, "check_failures": check_failures, "failure_type": None if failure is None else type(failure).__name__, "qualification": qualification, "log_sha256": sha(output / "raw.log") if (output / "raw.log").exists() else None, **DENIALS}
        (output / "result.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
    if failure is not None:
        raise failure
    if not qualified:
        raise RuntimeError("RED_OR_UNQUALIFIED; no automatic retry")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=tuple(ROOT_CASES))
    args = parser.parse_args()
    frozen = load_basis()
    output = BASE / "root-native-4fed" / args.case
    output.parent.mkdir(exist_ok=True)
    output.mkdir(exist_ok=False)
    source = output / "source"
    project(frozen, source)
    execute(args.case, frozen, source, output)


if __name__ == "__main__":
    main()
