"""Write the MANIFEST rows that adopting this packet would need (a proposal; nothing is applied).

Usage: python -I manifest_rows.py PACKET_DIR

Reads the tracked src/trader_safebox/data/MANIFEST.toml of the worktree and this packet's
source/, and writes PACKET_DIR/manifest-proposed.toml: the tracked file rows, plus one FILE row
for every packet file under src/trader_safebox, tests/safebox or tests/invariants (the trees the
frozen test_boundary.py lists), sorted by path, with the tracked lock rows unchanged. The tracked
MANIFEST is never written. Also writes PACKET_DIR/manifest-proposed.json with the added rows.
"""

import hashlib
import json
import sys
import tomllib
from pathlib import Path

WORKTREE = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f")
TRACKED = WORKTREE / "src" / "trader_safebox" / "data" / "MANIFEST.toml"
TREES = ("src/trader_safebox/", "tests/safebox/", "tests/invariants/")


def main() -> int:
    packet = Path(sys.argv[1]).resolve()
    source = packet / "source"
    raw = TRACKED.read_bytes()
    document = tomllib.loads(raw.decode("utf-8"))
    header = raw.decode("utf-8").split("[[file]]", 1)[0]
    rows = {row["path"]: row for row in document["file"]}
    added = {}
    for path in sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        relative = path.relative_to(source).as_posix()
        if not relative.startswith(TREES):
            continue
        if relative in rows:
            print(f"refused: {relative} already has a tracked row")
            return 2
        added[relative] = {
            "path": relative,
            "kind": "FILE",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    rows.update(added)
    parts = [header.rstrip("\n") + "\n"]
    for relative in sorted(rows):
        row = rows[relative]
        parts.append("\n[[file]]\n")
        parts.append(f'path = "{row["path"]}"\n')
        parts.append(f'kind = "{row["kind"]}"\n')
        if "bound" in row:
            parts.append(f'bound = "{row["bound"]}"\n')
        parts.append(f'sha256 = "{row["sha256"]}"\n')
    for lock in document["lock"]:
        hashes = ", ".join(f'"{digest}"' for digest in lock["sha256"])
        parts.append("\n[[lock]]\n")
        parts.append(f'name = "{lock["name"]}"\n')
        parts.append(f'version = "{lock["version"]}"\n')
        parts.append(f"sha256 = [{hashes}]\n")
    text = "".join(parts)
    reparsed = tomllib.loads(text)
    assert reparsed["format"] == document["format"]
    assert reparsed["lock"] == document["lock"]
    assert {row["path"] for row in reparsed["file"]} == set(rows)
    (packet / "manifest-proposed.toml").write_text(text, encoding="utf-8", newline="\n")
    summary = {
        "tracked_manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "proposed_manifest_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "added_rows": list(added.values()),
        "applied_to_tracked_tree": False,
    }
    (packet / "manifest-proposed.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"added": len(added), "rows": len(rows)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
