"""Stage source-pinned reviewed replay tools only; neither entry restarts live services."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RECORDER = REPO / ".cache/recorder"
MANIFEST = REPO / ".cache/sync-router/manifest.json"
BASELINE_SHA = "819951b2c7624429bc442e66abaf6b14547e07b5d73213369aa4a61fae22d842"
OLD_BASELINE_SHA = "ee83c797690151d12e5d0bfaada9bce883c9b9d80fa4447e679de35e7fffd9be"


def main():
    mode = sys.argv[1]
    assert mode in {"baseline", "split"}
    manifest_raw = MANIFEST.read_bytes()
    manifest = json.loads(manifest_raw)
    assert manifest["auto_deploy"] is False
    if mode == "baseline":
        name = "xv_replay.py"
        raw = (HERE / "harness-work" / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == BASELINE_SHA
        old = (RECORDER / name).read_bytes()
        assert hashlib.sha256(old).hexdigest() == OLD_BASELINE_SHA
        backup = HERE / "pre-split" / name
        assert not backup.exists()
        backup.write_bytes(old)
        (RECORDER / name).write_bytes(raw)
        print("Staged source-pin-only baseline harness; prior bytes preserved")
    else:
        name = "xv_split_replay.py"
        expected = sys.argv[2]
        assert len(expected) == 64
        raw = (HERE / "split-replay-work" / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected
        assert not (RECORDER / name).exists()
        assert not any(row["name"] == "xv_split_replay" for row in manifest["entries"])
        assert (REPO / ".cache/sync-router/docker_split_replay_unittest.py").is_file()
        (RECORDER / name).write_bytes(raw)
        manifest["entries"].append({"name": "xv_split_replay", "src": "cache/recorder/" + name,
            "dst": "/data/recorder/" + name, "mode": "0644",
            "test": {"argv": ["{python}", "-I", "../sync-router/docker_split_replay_unittest.py"], "cwd": "cache/recorder"},
            "after": ["/data/recorder/venv/bin/python", "-I", "/data/recorder/" + name, "--selftest"],
            "restart": None})
        assert MANIFEST.read_bytes() == manifest_raw
        MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
        print("Staged reviewed simultaneous split harness; no live restart")


if __name__ == "__main__":
    main()
