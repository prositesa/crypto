"""REVIEW BEFORE EXECUTION: one offline genuine-fixture Linux diagnostic.

No pytest run, assertion/oracle replacement, production edit or environment/key
read. The original gate snapshots/installs normally; ContainerSpec is explicitly
network=False. The child calls only the existing genuine _runtime fixture and
read-only StageA; finite private scalar mutations are restored before exit.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


sys.dont_write_bytecode = True
ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
FREEZE = HERE.parent / "risk-config-source-v1/fullgate-before.json"
FREEZE_SHA = "bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859"
RUN = HERE / "old-native-stage-a-diagnostic-0001"
MARKER = "R11-STAGE-A-CONFIG-DIAGNOSTIC "

# Exact existing originals; no fake result, module substitution or test run.
CHILD = r'''
import json
from tests.unit.ctl.test_stage_a_wiring import _world
from trader.risk.paper_config import PaperConfigurationOwner, _ConfigActive
from trader_domain.risk_intent import RiskBook

world = _world()
owner = world.runtime.configuration
assert owner is not None
repository = world.repository
root = repository._capture_root()
active = root.books[RiskBook.PAPER].virtual.config
assert type(active) is _ConfigActive
binding = owner._binding
assert binding is not None
registered, selected = binding.risk_selection.method, active.activation.payload.risk_selection.method
assert registered is not selected
original = PaperConfigurationOwner.risk_selection(owner)
assert original is not None
requests = tuple(world.http.requests)
before_a, before_b = registered.kelly_recent_trades, selected.kelly_recent_trades
assert before_a == before_b
try:
    vars(registered)["kelly_recent_trades"] = before_a + 1
    vars(selected)["kelly_recent_trades"] = before_b + 1
    assert registered == selected
    getter_refused = PaperConfigurationOwner.risk_selection(owner) is None
    assert getter_refused
    sample = world.source.collect_stage_a(world.intent())
    bypass_reproduced = sample.method.kelly_recent_trades == before_a + 1
    assert bypass_reproduced
    assert sample.derived.cvar_model.method == sample.method
    assert repository._capture_root() is root
    assert tuple(world.http.requests) == requests
    assert world.streams.connect_attempts == 0
finally:
    vars(registered)["kelly_recent_trades"] = before_a
    vars(selected)["kelly_recent_trades"] = before_b
restored = PaperConfigurationOwner.risk_selection(owner)
assert restored is not None and restored.method == original.method
assert repository._capture_root() is root
print("R11-STAGE-A-CONFIG-DIAGNOSTIC " + json.dumps({
    "fixture": "original tests.unit.ctl.test_stage_a_wiring._world",
    "genuine_native_factory_with_synthetic_HTTP_and_actual_SystemClock": True,
    "guarded_reader_refused_mutated_original_and_active_methods": getter_refused,
    "actual_old_StageA_accepted_same_unpublished_mutation": bypass_reproduced,
    "consumed_method_and_derived_model_match": True,
    "root_identity_preserved_during_read_diagnostic": True,
    "both_original_scalar_objects_restored_and_guarded_reader_available": True,
    "additional_transport_requests_or_stream_connections": False,
    "source_or_test_file_edit_or_pytest_execution": False,
    "fixture_initializes_only_in_memory_PAPER_genesis_config": True,
    "order_evaluation_or_order_commit_after_fixture_creation": False
},sort_keys=True), flush=True)
'''


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-reviewed", action="store_true", required=True)
    parser.parse_args()
    if RUN.exists():
        raise ValueError("preserve prior diagnostic; never overwrite or repeat it")
    freeze_bytes = FREEZE.read_bytes()
    assert sha(freeze_bytes) == FREEZE_SHA
    freeze = json.loads(freeze_bytes)
    pins = freeze["pins"]
    assert len(pins) == 966
    tracked = set(filter(None, subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "ls-files", "-z"], cwd=ROOT
    ).decode().split("\0")))
    tracked.update(("tests/unit/risk/test_paper_fee_model.py", "tests/unit/ctl/test_paper_fee_wiring.py"))
    assert tracked == set(pins)
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    assert before == pins
    sys.path.insert(0, str(ROOT))
    from scripts import linux_gate as gate

    # Existing image only: never build/pull or use the CLI run's network=True.
    tag, key = gate.runner_tag("amd64")
    assert gate._image_exists(tag), "existing pinned offline runner image required"
    spec = gate.ContainerSpec(
        image=tag,
        command=gate.inner_command("run", rest=(gate.VENV_PYTHON, "-c", CHILD)),
        network=False,
        mounts=(gate.source_mount(ROOT), gate.Mount(target=gate.SCRATCH)),
        env=(),
        labels=gate._labels("R11-STAGE-A-CONFIG-DIAGNOSTIC", "original-stage-a-read"),
    )
    create = gate.create_args(spec, "reviewed-placeholder")
    assert spec.network is False and create[create.index("--network") + 1] == "none"
    RUN.mkdir()
    outcome = gate.run_container(spec, RUN / "diagnostic.log", timeout_s=300, echo=False)
    raw = outcome.log.read_bytes()
    markers = [line.removeprefix(MARKER) for line in raw.decode("utf-8").splitlines() if line.startswith(MARKER)]
    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    result = {
        "schema": "same-r11-offline-actual-old-stage-a-config-gap-diagnostic-v1",
        "scope": "One original genuine StageA fixture, finite same-scalar mutation restored in isolated memory; no source repair or test/economic oracle substitution.",
        "freeze_sha256": sha(freeze_bytes), "source_files": len(pins),
        "all966_source_bytes_exact_before_after": before == after == pins,
        "image": tag, "image_key": key, "network": False,
        "host_default_network_run_cli_used": False,
        "no_added_container_env": spec.env == (),
        "container_exit": outcome.exit_code, "timed_out": outcome.timed_out,
        "gate_result": outcome.result, "raw_log_sha256": sha(raw),
        "diagnostic_markers": len(markers),
        "diagnostic": json.loads(markers[0]) if len(markers) == 1 else None,
    }
    receipt = RUN / "receipt.json"
    receipt.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(receipt), "sha256": sha(receipt.read_bytes()),
                      "exit": outcome.exit_code, "all966_exact": result["all966_source_bytes_exact_before_after"],
                      "diagnostic": result["diagnostic"]}))
    assert before == after == pins
    assert outcome.exit_code == 0 and not outcome.timed_out and len(markers) == 1
    assert outcome.result is not None
    assert set(outcome.result["steps"]) == {"snapshot", "install", "run"}
    assert all(step["exit"] == 0 for step in outcome.result["steps"].values())


if __name__ == "__main__":
    main()
