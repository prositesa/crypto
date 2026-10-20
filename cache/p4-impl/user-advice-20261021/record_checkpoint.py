"""Record a bounded SAME-project checkpoint in the existing handoff and SAME memory.
Reuses reviewed atomic/backup utilities; changes ONLY the three fixed shared files.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
OLD = ROOT / ".cache/p4-impl/R11/resume-20261019/post-risk-projection-guard-source-claim-helper-v1/record_claim_final.py"
assert hashlib.sha256(OLD.read_bytes()).hexdigest() == "8185ce9cc6d303e7b99dccc31aed1caebbd9559c938165bae5a8f22672315e9b"
spec = importlib.util.spec_from_file_location("checkpoint_atomic_utils", OLD)
assert spec and spec.loader
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--self-sha", required=True)
    args = parser.parse_args()
    u.saved(Path(__file__), args.self_sha)
    data = json.loads(u.saved(args.input))
    assert data["schema"] == "same-project-fixed-shared-checkpoint-input-v1"
    head = data["head"]
    assert u.git("rev-parse", "HEAD") == u.git("rev-parse", "origin/main") == head
    dirty = set(u.git("diff", "--name-only", "HEAD").splitlines())
    assert dirty == set(data["expectedDirtyPaths"])
    assert not u.git("ls-files", "--others", "--exclude-standard")
    for row in data["evidence"]:
        raw = u.saved(row["path"], row["sha256"])
        assert len(raw) == row["bytes"]
    paths = [ROOT / "docs/HANDOFF.md", u.MEMORY / "MEMORY.md", u.MEMORY / "project_ai-trader-desktop.md"]
    old = [u.regular(p).read_bytes() for p in paths]
    assert [u.sha(x) for x in old] == data["expectedSharedHashes"]
    note = data["note"].encode()
    marker = data["marker"].encode()
    assert note.startswith(b"- " + marker) and all(marker not in raw for raw in old)
    assert note.endswith(b"\n\n")
    pos = old[0].index(b"\n", old[0].index(b"\n## Now (") + 1) + 1
    handoff = old[0][:pos] + b"\n" + note + old[0][pos:]
    boards = [x for x in handoff.splitlines(keepends=True) if x.startswith(b"| P4 chunk B ")]
    assert len(boards) == 1
    board = boards[0]
    before, after = data["boardBefore"].encode(), data["boardAfter"].encode()
    assert board.count(before) == 1 and b"|" not in after
    handoff = handoff.replace(board, board.replace(before, after, 1), 1)
    updates = [handoff]
    for raw in old[1:]:
        pos = raw.index(b"CURRENT ")
        updates.append(raw[:pos] + data["current"].encode() + b"\n" + note + raw[pos:])
    backup = HERE / ("checkpoint-before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    backup.mkdir(exist_ok=False)
    records = []
    for i, (p, before_raw, after_raw) in enumerate(zip(paths, old, updates, strict=True)):
        out = backup / (str(i) + "-" + p.name)
        u.write_exclusive(out, before_raw)
        records.append({"path": str(p), "before": u.sha(before_raw), "after": u.sha(after_raw), "backup": str(out)})
    u.write_exclusive(backup / "manifest.json", (json.dumps(records, indent=2) + "\n").encode())
    assert all(p.read_bytes() == raw for p, raw in u.SAVED.items())
    assert all(p.read_bytes() == raw for p, raw in zip(paths, old, strict=True))
    assert u.git("rev-parse", "HEAD") == head
    assert set(u.git("diff", "--name-only", "HEAD").splitlines()) == dirty
    completed = []
    try:
        for p, before_raw, after_raw in zip(paths, old, updates, strict=True):
            assert all(q.read_bytes() == (updates[i] if i < len(completed) else old[i]) for i, q in enumerate(paths))
            u.atomic_shared(p, before_raw, after_raw)
            completed.append(str(p))
            u.write_exclusive(backup / ("progress-" + str(len(completed)) + ".json"), (json.dumps({"completed": completed}) + "\n").encode())
    except BaseException as exc:
        u.write_exclusive(backup / "failure.json", (json.dumps({"completed": completed, "errorType": type(exc).__name__, "manualRecoveryRequired": True}) + "\n").encode())
        raise
    assert all(p.read_bytes() == raw for p, raw in zip(paths, updates, strict=True))
    assert all(p.read_bytes() == raw for p, raw in u.SAVED.items() if p not in paths)
    assert set(u.git("diff", "--name-only", "HEAD").splitlines()) == dirty | {"docs/HANDOFF.md"}
    output = ROOT / data["output"]
    assert output.parent == HERE and not output.exists()
    receipt = {"schema": "same-project-fixed-shared-checkpoint-v1", "at": datetime.now(timezone.utc).isoformat(),
        "headBeforeCheckpoint": head, "assistant": "Codex01a15a21", "machine": "win-naji",
        "evidence": data["evidence"], "files": records, "marker": data["marker"], "helper_sha256": args.self_sha,
        "productFilesUnchangedByHelper": True, "commitAndSyncPending": True}
    u.write_exclusive(output, (json.dumps(receipt, indent=2) + "\n").encode())
    print(json.dumps({"receipt": str(output), "sha256": u.sha(output.read_bytes()), "commitAndSyncPending": True}))
if __name__ == "__main__":
    main()
