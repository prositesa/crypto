"""Restore normal metadata after the reviewed counter payloads match all router files."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def main():
    verification = json.loads((HERE / "report-counter-final-artifact-hashes.json").read_bytes())
    assert verification["all_match"] and len(verification["entries"]) == 12
    assert json.loads((HERE / "report-counter-capture-deploy.json").read_bytes())["exit"] == 0
    native = json.loads((HERE / "native-selftest/report-counter-capture/result.json").read_bytes())
    assert native["pipeline_pass"] and not native["problems"] and not native["errors"]
    path = REPO / ".cache/sync-router/manifest.json"
    original = path.read_bytes()
    manifest = json.loads(original)
    assert manifest["auto_deploy"] is False
    normal = json.loads((HERE / "manifest-before-counter-native-capture.json").read_bytes())
    row = next(row for row in manifest["entries"] if row["name"] == "xv_split_replay")
    expected = next(row for row in normal["entries"] if row["name"] == "xv_split_replay")
    assert "crypto-xv-counter-selftest" in row["after"][-1]
    row["after"] = expected["after"]
    assert manifest == normal, "unexpected concurrent manifest changes"
    manifest["auto_deploy"] = True
    backup = HERE / "manifest-before-counter-sync-restore.json"
    assert not backup.exists()
    backup.write_bytes(original)
    assert path.read_bytes() == original
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print("Normal native after-check and approved auto-deploy restored; source payloads unchanged; prior nativeFAIL/liveRED retained")


if __name__ == "__main__":
    main()
