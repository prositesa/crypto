"""One pinned local Linux focused run; no benchmark or router invocation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
EXPECTED = {
    HERE / "xv_tops.py": "1879524f441f9e323f61a8b791be750a81bd73d82b9caab42419f736639d878d",
    HERE / "baseline-xv_tops.py": "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a",
    HERE.parent / "websockets_callback_model.py": "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855",
    ROOT / ".cache/recorder/xv_replay.py": "500c869ff85cc09b2b12a67e298313e22831fbeef09c7c7f338409c6a089c634",
    ROOT / ".cache/recorder/xv_replay_frames.json": "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    for path, expected in EXPECTED.items():
        if sha(path) != expected:
            raise ValueError("frozen input differs: " + str(path))
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in [*EXPECTED,
              HERE / "xv_observed_replay.py", HERE / "test_xv_observed_replay.py", Path(__file__)]}
    canonical = [ROOT / ".cache/recorder" / name for name in
                 ("xv_tops.py", "tape_recorder.py", "start-recorder.sh", "restart-recorder.sh")]
    canonical_before = {p.name: sha(p) for p in canonical}
    relative = HERE.relative_to(ROOT).as_posix()
    argv = ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only",
            "--mount", f"type=bind,src={ROOT / '.cache/recorder'},dst=/repo/.cache/recorder,readonly",
            "--mount", f"type=bind,src={HERE.parent},dst=/repo/{HERE.parent.relative_to(ROOT).as_posix()},readonly",
            "--mount", f"type=bind,src={ROOT / '.venv/Lib/site-packages/websockets'},dst=/vendor/websockets,readonly",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--workdir", "/repo",
            "--env", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "python", "-I", "-B",
            f"/repo/{relative}/test_xv_observed_replay.py", "-v"]
    receipt = {"scope": "functional controls only; no120s/native or capacity acceptance",
               "image": IMAGE, "inputs": inputs, "argv": argv, "started_rt_ns": time.time_ns()}
    proc = subprocess.run(argv, capture_output=True, timeout=60)
    receipt.update(finished_rt_ns=time.time_ns(), exit_code=proc.returncode,
                   stdout=proc.stdout.decode("utf-8", errors="replace"),
                   stderr=proc.stderr.decode("utf-8", errors="replace"),
                   inputs_unchanged=inputs == {name: sha(ROOT / name) for name in inputs},
                   canonical_before=canonical_before,
                   canonical_after={p.name: sha(p) for p in canonical})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = HERE / ("whole-pipeline-controls-" + stamp + ".json")
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(output), "receipt_sha256": sha(output),
                      "exit_code": proc.returncode, "inputs_unchanged": receipt["inputs_unchanged"],
                      "canonical_unchanged": receipt["canonical_before"] == receipt["canonical_after"],
                      "stdout": receipt["stdout"], "stderr": receipt["stderr"]}))
    return proc.returncode if receipt["inputs_unchanged"] and receipt["canonical_before"] == receipt["canonical_after"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
