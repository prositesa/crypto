"""REVIEW BEFORE EXECUTION: one offline genuine-fixture Linux diagnostic.

No pytest run, assertion/oracle replacement, production edit or environment/key
read. The original gate snapshots/installs normally; ContainerSpec is explicitly
network=False. The child calls only the existing genuine _runtime fixture and
read-only configuration helpers, then reports bounded identity facts.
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
FREEZE = HERE / "focused-repair-before.json"
FREEZE_SHA = "07e443f6fd6fa401c4b4cd7be2d8c10dce25386b7d9f2aff3e6344d1f55791ab"
RUN = HERE / "native-fee-diagnostic-0001"
MARKER = "R11-FEE-DIAGNOSTIC "

# Exact existing originals; no fake result, module substitution or test run.
CHILD = r'''
import json
from tests.unit.ctl.test_paper_fee_wiring import BTC, _runtime
from trader.risk import paper_config as custody

runtime = _runtime()
owner = runtime.configuration
assert owner is not None
repository = runtime.clock_bundle.repository
root = repository._capture_root()
binding = owner._binding
assert type(binding) is custody._NativeBinding
view = owner.capture()
activation = view.activation
assert activation is not None
links = []
for link, storage, name, expected in binding.links:
    wrapper_same = link.storage is storage and link.name is name and link.expected is expected
    current_same = storage.get(name, custody._NATIVE_ABSENT) is expected
    if not wrapper_same or not current_same:
        links.append({"name": name, "held_link_fields_same": wrapper_same,
                      "original_storage_value_same": current_same})
assert len(links) <= 64
direct = {"returned": False}
try:
    owner._check_fee_model(root, activation.payload.selection,
                           activation.final_time.activation_utc_ns, ())
except Exception as exc:
    # Fixed messages only; do not print arbitrary exception values or records.
    allowed = {
        "owned fee model original association changed",
        "owned fee model has no active configuration",
        "owned fee model has no native activation association",
        "owned fee source constructors changed",
        "owned fee model original selection is absent",
        "owned fee model changed during validation",
    }
    direct = {"exception_type": type(exc).__name__,
              "message": str(exc) if str(exc) in allowed else "<redacted>"}
else:
    direct = {"returned": True}
fee_is_none = owner.fee_rates(BTC) is None
same_root = repository._capture_root() is root
result = {
    "fixture": "tests.unit.ctl.test_paper_fee_wiring._runtime original",
    "transport": "test_paper_config_wiring.NativeTimeTransport time-only seam",
    "actual_owner_type": type(owner).__name__,
    "activation_present": True,
    "original_binding_current": custody._binding_current(binding),
    "original_risk_slots_current": custody._risk_slots_current(binding.risk_slots),
    "link_count": len(binding.links), "link_mismatches": links,
    "direct_original_fee_check": direct, "owner_fee_rates_is_none": fee_is_none,
    "same_repository_root_after_read_checks": same_root,
    "financial_evaluation_commit_or_test_execution": False,
}
assert same_root
print("R11-FEE-DIAGNOSTIC " + json.dumps(result, sort_keys=True), flush=True)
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
    assert len(pins) == 965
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
        labels=gate._labels("R11-MODEL-FEES-DIAGNOSTIC", "native-fee-read"),
    )
    create = gate.create_args(spec, "reviewed-placeholder")
    assert spec.network is False and create[create.index("--network") + 1] == "none"
    RUN.mkdir()
    outcome = gate.run_container(spec, RUN / "diagnostic.log", timeout_s=300, echo=False)
    raw = outcome.log.read_bytes()
    markers = [line.removeprefix(MARKER) for line in raw.decode("utf-8").splitlines() if line.startswith(MARKER)]
    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    result = {
        "schema": "same-r11-offline-native-fee-diagnostic-v1",
        "scope": "One original genuine runtime fixture and read-only identity checks, no test/economic oracle or source repair.",
        "freeze_sha256": sha(freeze_bytes), "source_files": len(pins),
        "all965_source_bytes_exact_before_after": before == after == pins,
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
                      "exit": outcome.exit_code, "all965_exact": result["all965_source_bytes_exact_before_after"],
                      "diagnostic": result["diagnostic"]}))
    assert before == after == pins
    assert outcome.exit_code == 0 and not outcome.timed_out and len(markers) == 1
    assert outcome.result is not None
    assert set(outcome.result["steps"]) == {"snapshot", "install", "run"}
    assert all(step["exit"] == 0 for step in outcome.result["steps"].values())


if __name__ == "__main__":
    main()
