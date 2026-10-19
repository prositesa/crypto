"""Stage the frozen, reviewed split group; preserve exact pre-migration bytes locally.

This changes local cache only. Router writes are exclusively sync_state.py deploy.
Automatic deployment remains held until the dependent migration is finished.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
WORK = HERE / "split-work"
DEST = REPO / ".cache/recorder"
MANIFEST = REPO / ".cache/sync-router/manifest.json"
OLD = {
    "xv_tops.py": "46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859",
    "start-recorder.sh": "50aae88d641e0d3e44ed26f94de07c1bbcc455f70b4b2a65d0eba15660071aad",
    "restart-recorder.sh": "aae4b17e43ebafed2e0c33ec00daf95f76c690fe80b817f6b1212a93f3518176",
}
NEW = {
    "xv_tops.py": "99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a",
    "start-recorder.sh": "10c11650d449c2c45570f05c20aa7766dd6ada3d33fbd0ab317e98024e4cf12a",
    "restart-recorder.sh": "22ac23259f3775fbe209c556aeeee58bd922402068c717f2009f3ecdbce267ee",
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    validation = json.loads((WORK / "validation.json").read_bytes())
    assert validation["sources"] == NEW
    manifest_raw = MANIFEST.read_bytes()
    manifest = json.loads(manifest_raw)
    assert manifest["auto_deploy"] is False
    tape = (DEST / "tape_recorder.py").read_bytes()
    payloads = {**NEW, **validation["changed_tests_and_fixture"]}
    assert len(payloads) == 9
    for name, expected in payloads.items():
        assert sha((WORK / name).read_bytes()) == expected, name
    for name, expected in OLD.items():
        assert sha((DEST / name).read_bytes()) == expected, f"unexpected old source: {name}"
    backup = HERE / "pre-split"
    backup.mkdir(exist_ok=False)
    receipt = {"at_utc": dt.datetime.now(dt.UTC).isoformat(), "sources": {},
               "test_evidence": "split-work/validation.json", "router_modified": False}
    for name in payloads:
        original = DEST / name
        if original.exists():
            saved = backup / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            raw = original.read_bytes()
            saved.write_bytes(raw)
            assert saved.read_bytes() == raw
        target = DEST / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((WORK / name).read_bytes())
        assert sha(target.read_bytes()) == payloads[name]
        receipt["sources"][name] = payloads[name]
    (backup / "manifest.json").write_bytes(manifest_raw)
    # The new starter requires the new xv CLI. Install it without restarting until
    # xv's own self-check passes as the last changed live source in this group.
    by_name = {row["name"]: row for row in manifest["entries"]}
    assert manifest["entries"].index(by_name["restart_recorder"]) < manifest["entries"].index(by_name["start_recorder"]) < manifest["entries"].index(by_name["xv_tops"])
    by_name["restart_recorder"]["restart"] = None
    by_name["start_recorder"]["restart"] = None
    by_name["xv_tops"]["restart"] = ["sh", "/data/recorder/restart-recorder.sh"]
    assert MANIFEST.read_bytes() == manifest_raw, "manifest changed concurrently"
    MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    assert (DEST / "tape_recorder.py").read_bytes() == tape, "tape source must remain unchanged"
    (HERE / "split-staging-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Staged reviewed split3 + five tests + one fixture; original bytes preserved; auto-deploy held")


if __name__ == "__main__":
    main()
