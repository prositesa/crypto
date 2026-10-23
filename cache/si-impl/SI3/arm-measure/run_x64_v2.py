"""SB-ARM: time the single global scope-law tripwire case on x64 (host side, cache only). v2.

v2 = v1 with inner_x64_v2.py (adds call CPU time and /proc/loadavg) and no leg-B tail.

x64 ONLY (gate image b04f04597a1f = trader-linux-test:c4c2f8cdce5c), network none. No ARM job is
started here, no budget is changed, nothing tracked is written. Each run is one container that
takes one of the six shared slots (the host-wide semaphore of scripts/linux_gate.py: the
container name trader-linux-slot-N), with the flags of the closed ARM single harness (read-only
root, uid 1000, 512m, cap-drop ALL, no-new-privileges, /tmp tmpfs 512 MiB, tree read-only at
/prototype, control read-only at /control) but --platform linux/amd64 and the x64 gate image.

The schedule interleaves the variants so that load drift on the shared Docker host spreads over
all of them; the running slot containers are recorded before and after every run.

usage: run_x64.py OUT_DIR [smoke]   (smoke: one red981 SUPPRESS run, a harness check only)
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREES = HERE / "trees"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
SLOT_COUNT = 6
SLOT_PREFIX = "trader-linux-slot-"
HARD_BUDGET_S = 300
TRIPWIRES = "tests/architecture/test_tripwires.py"
NODES = {
    "SCOPE": f"{TRIPWIRES}::test_step_1b_scope_law_holds_in_src",
    "CLOCK": f"{TRIPWIRES}::test_no_host_clock_read_outside_the_clock_module",
    "HYG": f"{TRIPWIRES}::test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "SUPPRESS": f"{TRIPWIRES}::test_no_code_rule_is_silenced_with_noqa_in_src",
}
VARIANTS = ("red981", "pre-bypass", "bypass", "head", "work")
ENV = {
    "A": ["HYPOTHESIS_PROFILE=gate", "LC_ALL=C", "PYTHONUTF8=0"],
    "B": ["HYPOTHESIS_PROFILE=gate", "LC_ALL=C.UTF-8", "LANG=C.UTF-8", "PYTHONUTF8=1", "TZ=UTC"],
}


def schedule() -> list[tuple[str, str, str]]:
    runs: list[tuple[str, str, str]] = []
    for _round in range(3):
        runs += [(variant, "SCOPE", "A") for variant in VARIANTS]
        runs += [("red981", cohort, "A") for cohort in ("CLOCK", "HYG", "SUPPRESS")]
    return runs


def docker(*args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, check=False, timeout=timeout
    )


def running() -> list[str]:
    return sorted(docker("ps", "--format", "{{.Names}}").stdout.split())


def create_args(name: str, variant: str, cohort: str, leg: str, control: Path) -> list[str]:
    args = [
        "create", "--name", name, "--rm", "--pull=never", "--label", "sbarm.task=SB-ARM-x64-v2",
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "512m", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--mount", f"type=bind,source={TREES / variant},target=/prototype,readonly",
        "--mount", f"type=bind,source={control},target=/control,readonly",
        "--workdir", "/prototype",
    ]  # fmt: skip
    for item in ENV[leg]:
        args += ["--env", item]
    utf8 = "0" if leg == "A" else "1"
    args += ["--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "-X", f"utf8={utf8}"]
    return [*args, "/control/inner_x64_v2.py", leg, variant, NODES[cohort]]


def acquire(args_for: object) -> tuple[str, list[str], float]:
    waited = 0.0
    while True:
        for index in range(SLOT_COUNT):
            name = f"{SLOT_PREFIX}{index}"
            args = args_for(name)  # type: ignore[operator]
            done = docker(*args)
            if done.returncode == 0:
                return name, args, waited
            if "already in use" not in done.stderr:
                raise RuntimeError(f"docker create failed: {done.stderr.strip()}")
        time.sleep(10)
        waited += 10
        if waited > 7200:
            raise RuntimeError("no free slot after 7200 s")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=False)
    control = out / "control"
    control.mkdir()
    shutil.copyfile(HERE / "inner_x64_v2.py", control / "inner_x64_v2.py")
    for variant in VARIANTS:
        shutil.copyfile(TREES / f"pins-{variant}.json", control / f"pins-{variant}.json")
    control_pins = {p.name: sha(p.read_bytes()) for p in sorted(control.iterdir())}
    (out / "control-pins.json").write_text(json.dumps(control_pins, indent=1) + "\n", "utf-8")
    receipts = []
    plan = schedule() if sys.argv[2:] != ["smoke"] else [("red981", "SUPPRESS", "A")]
    for sequence, (variant, cohort, leg) in enumerate(plan, start=1):
        tag = f"{sequence:02d}-{variant}-{cohort}-{leg}"
        run_dir = out / "raw" / tag
        run_dir.mkdir(parents=True)
        before = running()
        name, args, waited = acquire(
            lambda n, v=variant, c=cohort, lg=leg: create_args(n, v, c, lg, control)
        )
        killed = threading.Event()

        def on_timeout(slot: str = name) -> None:
            killed.set()
            docker("kill", slot)

        timer = threading.Timer(HARD_BUDGET_S, on_timeout)
        start = time.perf_counter_ns()
        timer.start()
        done = subprocess.run(
            ["docker", "start", "--attach", name], capture_output=True, check=False
        )
        elapsed_ns = time.perf_counter_ns() - start
        timer.cancel()
        after = running()
        (run_dir / "stdout.txt").write_bytes(done.stdout)
        (run_dir / "stderr.txt").write_bytes(done.stderr)
        receipt = {
            "sequence": sequence,
            "variant": variant,
            "cohort": cohort,
            "leg": leg,
            "slot": name,
            "slot_wait_s": waited,
            "command": ["docker", *args],
            "image": IMAGE,
            "exit": done.returncode,
            "timed_out": killed.is_set(),
            "host_seconds_start_attach": round(elapsed_ns / 1e9, 3),
            "running_before": before,
            "running_after": after,
            "stdout_sha256": sha(done.stdout),
            "stderr_sha256": sha(done.stderr),
        }
        (run_dir / "receipt.json").write_text(json.dumps(receipt, indent=1) + "\n", "utf-8")
        receipts.append(receipt)
        print(
            f"{tag}: exit {done.returncode} host {receipt['host_seconds_start_attach']} s "
            f"slot {name} running_before {len(before)}",
            flush=True,
        )
    (out / "receipts.json").write_text(json.dumps(receipts, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
