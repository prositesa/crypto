"""Local-only manifest test leg for the reviewed observation candidate.

Root may copy this wrapper to .cache/sync-router after review. The focused tests
stay in their existing shadow evidence folder; they are not recorder runtime files.
"""
from pathlib import Path
import hashlib
import subprocess
import sys

PATH = Path(__file__).resolve()
if PATH.parent.name == "observability-work":
    ROOT = PATH.parents[6]
elif PATH.parent.name == "sync-router":
    ROOT = PATH.parents[2]
else:
    raise ValueError("unexpected local wrapper location")
REL = Path(".cache/kr-design/harden-scripts/router-resume-20261019/diagnostics")
OBS = ROOT / REL / "observability-work"
PINS = {"xv_tops.py": "1879524f441f9e323f61a8b791be750a81bd73d82b9caab42419f736639d878d",
        "baseline-xv_tops.py": "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a",
        "test_binance_observations.py": "1f25e9d8900508ab65f44b82f7c1ab13dac4f07b91f0a54c6eafedf5cd3ab93e"}
for name, expected in PINS.items():
    if hashlib.sha256((OBS / name).read_bytes()).hexdigest() != expected:
        raise ValueError("reviewed observation input differs: " + name)
model = ROOT / REL / "websockets_callback_model.py"
if hashlib.sha256(model.read_bytes()).hexdigest() != "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855":
    raise ValueError("reviewed real17.2 fixture/model loader differs")
recorder = ROOT / ".cache/recorder"
if (recorder / "xv_tops.py").read_bytes() != (OBS / "xv_tops.py").read_bytes():
    raise ValueError("canonical source must exactly equal the reviewed observation source before this test leg")
if hashlib.sha256((recorder / "xv_replay_frames.json").read_bytes()).hexdigest() != "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f":
    raise ValueError("genuine capture bundle differs")
package = ROOT / ".venv/Lib/site-packages/websockets"
if not (package / "version.py").is_file():
    raise ValueError("existing local pinned websockets source package is unavailable")
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
argv = ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only",
        "--mount", f"type=bind,src={recorder},dst=/repo/.cache/recorder,readonly",
        "--mount", f"type=bind,src={ROOT / REL},dst=/repo/{REL.as_posix()},readonly",
        "--mount", f"type=bind,src={package},dst=/vendor/websockets,readonly",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--workdir", "/repo",
        "--env", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "python", "-I", "-B",
        f"/repo/{REL.as_posix()}/observability-work/test_binance_observations.py", "-v"]
raise SystemExit(subprocess.run(argv, timeout=60).returncode)
