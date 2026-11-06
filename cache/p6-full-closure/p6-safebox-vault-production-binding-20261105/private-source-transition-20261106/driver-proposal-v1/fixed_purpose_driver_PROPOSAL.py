"""Execution-disabled fixed-purpose proposal. Root must review/rebind after remedy."""
from pathlib import Path
import argparse
import ast
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys

BASE = Path(__file__).parent.parent
READY = BASE / "source-ready-v1"
FROZEN_HEAD = "33e1f67259ebe3b9467f7294b5c83039fad7a7e5"
EXECUTION_AUTHORIZED = False
IMAGE = "trader-linux-test:c4c2f8cdce5c"
IMAGE_ID = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
CASES = {
    "borrower": "_root_source_borrower_native_case",
    "unknown-work": "_root_source_unknown_work_native_case",
    "complete": "_root_source_complete_native_case",
}
DENIALS = {
    "pid1_or_installed_factory_accepted": False,
    "router_or_arm_accepted": False,
    "private_core_source_producer_accepted": False,
    "sbox_import_init_slot_accepted": False,
    "deployment_or_phase_accepted": False,
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load_freeze():
    frozen = json.loads((READY / "FREEZE.json").read_text(encoding="utf-8"))
    assert frozen["head"] == FROZEN_HEAD
    assert sha(READY / "source.zip") == frozen["zip_sha256"]
    return frozen

def identities(frozen, source):
    problems = []
    for name, expected in frozen["manifest"].items():
        path = source / name
        if not path.is_file() or sha(path) != expected:
            problems.append(name)
    if sha(READY / "source.zip") != frozen["zip_sha256"]:
        problems.append("ZIP")
    if (source / ".git/HEAD").read_text(encoding="utf-8").strip() != FROZEN_HEAD:
        problems.append("declared HEAD projection")
    return problems

def project_source(frozen, destination):
    # Never change the independently reviewed archive/source. One driver projection.
    destination.mkdir(exist_ok=False)
    original = Path(frozen["source"])
    for name in frozen["manifest"]:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original / name, target)
    (destination / ".git").mkdir()
    (destination / ".git/HEAD").write_bytes((FROZEN_HEAD + "\n").encode())
    assert not identities(frozen, destination)
    return destination

def load_gate(source, frozen):
    path = source / "scripts/linux_gate.py"
    assert sha(path) == frozen["manifest"]["scripts/linux_gate.py"]
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("private_source_original_gate", path)
    assert spec and spec.loader
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    assert gate.MEMORY_LIMIT == "4g"
    assert gate.SLOT_COUNT == 6
    assert gate.NATIVE_PLATFORM == "linux/amd64"
    return gate

def own_containers(label):
    return subprocess.check_output([
        "docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + label,
        "--format", "{{.ID}} {{.State}}",
    ], text=True).strip()

def root_payload(helper):
    assert helper in CASES.values()
    return """import json,os,sys\nfrom pathlib import Path\nsys.dont_write_bytecode=True\nsys.path.insert(0,'/work')\nfrom tests.unit.deploy import test_supervisor as owned\nassert os.getresuid()==(0,0,0)\nassert not Path('/data/vault').exists()\nassert not Path('/data/root-control').exists()\nhelper=""" + repr(helper) + """\nassert helper in """ + repr(tuple(CASES.values())) + """\ngetattr(owned,helper)(Path('/data/public-source-fixture'))\nprint(json.dumps({'status':'PRIVATE_SOURCE_ROOT_HELPER_ONLY_PASS','helper':helper,'native_root_uid':list(os.getresuid()),'pid':os.getpid(),**""" + repr(DENIALS) + """}),flush=True)\n"""

def execute_root(case, frozen, source, output):
    if not EXECUTION_AUTHORIZED:
        raise RuntimeError("PROPOSAL_ONLY; source review/remedy and Root disposition required")
    helper = CASES[case]
    tree = ast.parse((source / "tests/unit/deploy/test_supervisor.py").read_text(encoding="utf-8"))
    assert any(isinstance(n, ast.FunctionDef) and n.name == helper for n in tree.body)
    label = "P6-PRIVATE-SOURCE-ROOT-" + case.upper() + "-" + FROZEN_HEAD[:9]
    assert not own_containers(label)
    before = identities(frozen, source)
    assert not before
    image_before = subprocess.check_output([
        "docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"
    ], text=True).strip()
    assert image_before == IMAGE_ID
    gate = load_gate(source, frozen)
    command = (gate.VENV_PYTHON, "-I", "-B", "-c", root_payload(helper))
    container = gate.ContainerSpec(
        image=IMAGE, user="0:0", command=gate.inner_command("run", rest=command),
        mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
                gate.Mount(target="/data")),
        labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", label),
                (gate.LABEL_KEY + ".step", "private-source-root-fixed")),
    )
    # Original run_container owns its timer, slot and --rm container lifecycle.
    outcome = None
    failure = None
    try:
        outcome = gate.run_container(container, output / "raw.log", 180)
    except BaseException as caught:
        failure = caught  # Retain original failure; never turn it into a pass.
    after = identities(frozen, source)
    image_after = subprocess.check_output([
        "docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"
    ], text=True).strip()
    removed = not own_containers(label)
    native = {} if outcome is None else outcome.result or {}
    markers = []
    log_path = output / "raw.log"
    text = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    for line in text.splitlines():
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict) and value.get("status") == "PRIVATE_SOURCE_ROOT_HELPER_ONLY_PASS":
                markers.append(value)
    expected = {"started_utc", "machine", "python", "max_rss_kib", "steps"}
    steps = native.get("steps", {})
    marker = markers[0] if len(markers) == 1 else {}
    qualified = (
        outcome is not None and failure is None
        and outcome.exit_code == 0 and not outcome.timed_out and not after and removed
        and image_after == image_before and set(native) == expected
        and native.get("machine") == "x86_64" and native.get("python") == "3.14.8"
        and set(steps) == {"snapshot", "install", "run"}
        and all(type(step.get("exit")) is int and step["exit"] == 0 for step in steps.values())
        and steps["snapshot"].get("files") == frozen["tracked_count"]
        and steps["snapshot"].get("skipped") == 0
        and marker.get("helper") == helper and marker.get("native_root_uid") == [0, 0, 0]
        and type(marker.get("pid")) is int and marker["pid"] > 0
        and all(marker.get(key) is False for key in DENIALS)
    )
    result = {"source_head": FROZEN_HEAD, "case": case, "qualified": qualified,
              "before": before, "after": after, "removed": removed,
              "native": native, "marker": marker, "image_before": image_before,
              "image_after": image_after, "log_sha256": sha(log_path) if log_path.exists() else None,
              "timed_out": None if outcome is None else outcome.timed_out,
              "exit": None if outcome is None else outcome.exit_code,
              "failure_type": None if failure is None else type(failure).__name__, **DENIALS}
    (output / "result.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
    if failure is not None:
        raise failure
    if not qualified:
        raise RuntimeError("RED_OR_UNQUALIFIED; preserve raw receipt, do not retry automatically")

def ordinary_command(source):
    selected = (BASE / "CURRENT_NEW48_SELECTORS.txt").read_text(encoding="utf-8").splitlines()
    # Names/count were independently AST checked; no arbitrary selectors accepted.
    assert len(selected) == len(set(selected))
    return ["C:/Python314/python.exe", "-I", "-B", str(source / "scripts/linux_gate.py"),
            "pytest", "--leg", "A", "--label", "P6-PRIVATE-SOURCE-NEW48-" + FROZEN_HEAD[:9],
            "--", *selected]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=("ordinary48", *CASES))
    args = parser.parse_args()
    if not EXECUTION_AUTHORIZED:
        raise SystemExit("PROPOSAL_ONLY: no execution; finish coherent source remedy and Root review")
    # Root review must also freeze separate ordinary/Root result locations before enabling.
    raise SystemExit("PROPOSAL_ONLY: final source/result pin rebind is deliberately incomplete")

if __name__ == "__main__":
    main()
