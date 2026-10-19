"""Hold the existing sync lock while staging the reviewed one-line counter fix."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
WORK = HERE / "diagnostics/report-counter-work"
sys.path.insert(0, str(REPO / "scripts"))
import sync_state as sync


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    receipt_path = HERE / "report-counter-staging.json"
    assert not receipt_path.exists()
    host = sync.Host()
    ctx = sync.make_context(REPO, runner=host.runner, environ=host.environ,
                            home=host.home, system=host.system)
    assert ctx.repo == REPO and ctx.machine == "win-naji"
    with sync.held_lock(ctx, 60):
        manifest_path = REPO / ".cache/sync-router/manifest.json"
        original = manifest_path.read_bytes()
        assert original == (WORK / "previous/sync-router/manifest.json").read_bytes()
        manifest = json.loads(original)
        assert manifest["auto_deploy"] is True
        inventory = json.loads((WORK / "staging-inventory.json").read_bytes())
        expected_targets = {
            ".cache/recorder/xv_tops.py", ".cache/recorder/xv_replay.py",
            ".cache/recorder/xv_split_replay.py", ".cache/recorder/tests/test_report_counter.py",
            ".cache/sync-router/docker_replay_unittest.py",
            ".cache/sync-router/docker_split_replay_unittest.py",
        }
        rows = inventory["staging"]
        assert {Path(row["canonical_target"]).as_posix() for row in rows} == expected_targets
        for name, facts in inventory["preserved_inputs"].items():
            assert digest(Path(name).read_bytes()) == facts["sha256"], name
        for row in rows:
            src, dst = REPO / row["shadow"], REPO / row["canonical_target"]
            assert src.resolve().is_relative_to(WORK)
            assert dst.resolve().is_relative_to(REPO / ".cache")
            assert digest(src.read_bytes()) == row["sha256"]
        assert not (REPO / ".cache/recorder/tests/test_report_counter.py").exists()
        old = (REPO / ".cache/recorder/xv_tops.py").read_bytes()
        token = b"    COUNTS[venue] = [0, 0]\n"
        assert old.count(token) == 1
        assert (WORK / "xv_tops.py").read_bytes() == old.replace(
            token, b"    COUNTS.setdefault(venue, [0, 0])[:] = [0, 0]\n")
        for name, facts in inventory["harness_pin_only_proofs"].items():
            before = (REPO / ".cache/recorder" / name).read_bytes()
            after = (WORK / "harness" / name).read_bytes()
            assert digest(before) == facts["old_sha256"]
            assert before.replace(inventory["old_production_sha256"].encode(),
                                  inventory["new_production_sha256"].encode()) == after
        # The watcher reads auto_deploy and deploys under this SAME lock. Holding
        # it closes the staging race without disabling or replacing the watcher.
        manifest["auto_deploy"] = False
        manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
        for row in rows:
            (REPO / row["canonical_target"]).write_bytes((REPO / row["shadow"]).read_bytes())
        receipt = {"at_utc": dt.datetime.now(dt.UTC).isoformat(), "staging": rows,
                   "previous_manifest_sha256": digest(original), "auto_deploy": False,
                   "router_modified": False, "source_delta": "in-place report counter reset only"}
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Reviewed counter fix staged under shared sync lock; auto-deploy held; router unchanged")


if __name__ == "__main__":
    main()
