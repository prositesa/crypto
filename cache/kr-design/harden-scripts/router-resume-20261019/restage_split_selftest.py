"""Stage the reviewed10s selftest workload; full120 gates and source pin are unchanged."""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
OLD = "dd7c89c9535dfe9a5497c9887379f1328e5988bb0984584608fc0d6fb7823357"
NEW = "9bce66434ac39a5b0f9ee99a74bcded78fa210f676f8aa5bc854044f831b7d50"
TEST = "9e0695d895f520c0a4f2fc7704ba6d2d1c83250540d0b896191e192af1c36c3c"


def main():
    path = REPO / ".cache/recorder/xv_split_replay.py"
    original = path.read_bytes()
    assert hashlib.sha256(original).hexdigest() == OLD
    raw = (HERE / "split-replay-work/xv_split_replay.py").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == NEW
    assert hashlib.sha256((HERE / "split-replay-work/test_xv_split_replay.py").read_bytes()).hexdigest() == TEST
    backup = HERE / "harness-history/split-012s-staged.py"
    assert not backup.exists()
    backup.write_bytes(original)
    path.write_bytes(raw)
    print("Staged reviewed10s60000-frame selftest, identical full120s gates; prior0.12s bytes preserved")


if __name__ == "__main__":
    main()
