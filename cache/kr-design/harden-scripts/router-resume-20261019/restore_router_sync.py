"""Restore the user's existing automatic deployment after reviewed staging is installed.

This metadata change itself installs/restarts nothing. Live timing acceptance remains open.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def main():
    verification = json.loads((HERE / "binance16-final-artifact-hashes.json").read_bytes())
    assert verification["all_match"] and verification["ssh_exit"] == 0 and len(verification["entries"]) == 12
    assert json.loads((HERE / "binance16-deploy.json").read_bytes())["exit"] == 0
    assert json.loads((HERE / "arm64-replay/binance16/receipt.json").read_bytes())["scoped_pipeline_pass"]
    path = REPO / ".cache/sync-router/manifest.json"
    original = path.read_bytes()
    manifest = json.loads(original)
    assert manifest["auto_deploy"] is False
    rows = {row["name"]: row for row in manifest["entries"]}
    for name in ("start_venues", "venues_enabled", "venues"):
        rows[name]["restart"] = ["sh", "/data/archive/restart-venues.sh"]
    for name in ("start_recorder", "tape_recorder", "xv_tops"):
        rows[name]["restart"] = ["sh", "/data/recorder/restart-recorder.sh"]
    rows["xv_split_replay"]["after"] = ["/data/recorder/venv/bin/python", "-I", "-B", "/data/recorder/xv_split_replay.py", "--selftest"]
    manifest["auto_deploy"] = True
    saved = HERE / "manifest-after-binance16-before-restore.json"
    assert not saved.exists()
    saved.write_bytes(original)
    assert path.read_bytes() == original
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print("Normal restart metadata and user-approved auto-deploy restored; payloads unchanged;24h/live acceptance remains incomplete")


if __name__ == "__main__":
    main()
