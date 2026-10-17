"""Scratch probe: does `docker start --attach` give the container's exit code? (L1, through linux_gate)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import linux_gate as g

spec = g.ContainerSpec(image=g.base_index_reference(), platform="linux/arm64",
    command=("python", "-c", "import platform,sys; print('machine', platform.machine(), platform.libc_ver(), sys.version); raise SystemExit(7)"),
    labels=g._labels("probe", "start"), env=(("HOME", "/nonexistent"),))
out = g.run_container(spec, Path(__file__).with_name("probe_start.log"), 300)
print("exit", out.exit_code, "timed_out", out.timed_out)
print(Path(__file__).with_name("probe_start.log").read_text(encoding="utf-8"))
