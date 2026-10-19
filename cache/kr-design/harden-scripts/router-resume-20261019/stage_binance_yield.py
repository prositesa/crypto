"""Stage reviewed Binance-only scheduling delta and source-pin-only replay updates."""
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RECORDER = REPO / ".cache/recorder"
OLD = {
    "xv_tops.py": "99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a",
    "tests/test_ready_queue.py": "0ba6f939ed5f5ff6354de33f1abae559ef8c83a435cac4548e3fb1b8b317bca8",
    "xv_replay.py": "819951b2c7624429bc442e66abaf6b14547e07b5d73213369aa4a61fae22d842",
    "xv_split_replay.py": "9bce66434ac39a5b0f9ee99a74bcded78fa210f676f8aa5bc854044f831b7d50",
}
NEW = {
    "xv_tops.py": ("diagnostics/binance-yield-work/xv_tops.py", "87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03"),
    "tests/test_ready_queue.py": ("diagnostics/binance-yield-work/test_ready_queue.py", "05268e5181d1d0426b3f17152c2656f5ff19badd370a0ad143acc465f7c7b69f"),
    "xv_replay.py": ("harness-work/xv_replay.py", "360e280587c9e7540540766560e90f5f527350ca1ecd5c6f970a40344416878b"),
    "xv_split_replay.py": ("split-replay-work/xv_split_replay.py", "3999a859f1ec3ad8ee6b9e249b5201f573a5498e94f90691ced33547d78758d3"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    manifest_path = REPO / ".cache/sync-router/manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["auto_deploy"] is False
    for name, old in OLD.items():
        assert sha((RECORDER / name).read_bytes()) == old, "unexpected canonical bytes: " + name
        source, expected = NEW[name]
        assert sha((HERE / source).read_bytes()) == expected, "unexpected reviewed bytes: " + name
    assert sha((HERE / "split-replay-work/test_xv_split_replay.py").read_bytes()) == "84a4e1962f59842766a7530f99245cfda57c380a06c1fd98c37ff488dcaaf987"
    original = (RECORDER / "xv_tops.py").read_text(encoding="utf-8")
    expected = original.replace("    counts = COUNTS.setdefault(venue, [0, 0])\n",
                                "    counts = COUNTS.setdefault(venue, [0, 0])\n    yield_every = 16 if venue == \"binance\" else 64\n")
    expected = expected.replace("                        if received_since_yield >= 64:\n",
                                "                        if received_since_yield >= yield_every:\n")
    assert (HERE / NEW["xv_tops.py"][0]).read_bytes() == expected.encode(), "source delta is larger than reviewed"
    backup = HERE / "pre-binance16"
    backup.mkdir(exist_ok=False)
    for name, (source, _) in NEW.items():
        saved = backup / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes((RECORDER / name).read_bytes())
        (RECORDER / name).write_bytes((HERE / source).read_bytes())
    (backup / "manifest.json").write_bytes(manifest_path.read_bytes())
    wrapper = REPO / ".cache/sync-router/docker_split_replay_unittest.py"
    raw = wrapper.read_bytes()
    (backup / wrapper.name).write_bytes(raw)
    old = b'RESUME / "split-work/xv_tops.py"'
    assert raw.count(old) == 1
    updated = raw.replace(old, b'RESUME / "diagnostics/binance-yield-work/xv_tops.py"')
    assert wrapper.read_bytes() == raw
    wrapper.write_bytes(updated)
    receipt = {"at_utc": dt.datetime.now(dt.UTC).isoformat(), "old": OLD,
        "new": {name: expected for name, (_, expected) in NEW.items()},
        "router_modified": False, "auto_deploy": False}
    (HERE / "binance16-staging.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Staged Binance-only16/two pin-only replay updates/self-contained tests; prior bytes preserved")


if __name__ == "__main__":
    main()
