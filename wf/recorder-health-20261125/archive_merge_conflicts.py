"""Archive exact Git conflict stages and current bytes before document resolution."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
root = Path(sys.argv[1]).resolve(strict=True)
area = Path(sys.argv[2]).resolve()
canon = Path("C:/Users/NSDAA/CRYPTO").resolve()
assert root.is_relative_to(canon) and area.is_relative_to(canon)
area.mkdir(parents=True, exist_ok=True)


def git(*args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, timeout=30).stdout


def save_exact(path, body):
    if path.exists():
        assert path.read_bytes() == body, "preserved conflict bytes changed"
    else:
        with path.open("xb") as stream:
            stream.write(body)
    assert path.read_bytes() == body


rows = []
for entry in git("ls-files", "-u", "-z").split(b"\0"):
    if not entry:
        continue
    fields, name = entry.split(b"\t", 1)
    mode, blob, stage = fields.decode().split()
    relative = name.decode("utf-8")
    assert relative in {"docs/HANDOFF.md", "docs/spec/lessons.md"}
    body = git("cat-file", "blob", blob)
    saved = area / (relative.replace("/", "__") + ".stage-" + stage)
    save_exact(saved, body)
    rows.append({"path": relative, "stage": int(stage), "mode": mode,
                 "blob": blob, "saved": str(saved),
                 "sha256": hashlib.sha256(body).hexdigest()})
for relative in sorted({row["path"] for row in rows}):
    body = (root / relative).read_bytes()
    saved = area / (relative.replace("/", "__") + ".conflicted")
    save_exact(saved, body)
    lines = body.decode("utf-8").splitlines()
    active = False
    print(relative)
    for line in lines:
        if line.startswith("<<<<<<<"):
            active = True
        if active:
            print(line)
        if line.startswith(">>>>>>>"):
            active = False
data = {"root": str(root), "head": git("rev-parse", "HEAD").decode().strip(),
        "merge_head": git("rev-parse", "MERGE_HEAD").decode().strip(), "stages": rows}
save_exact(area / "stages.json", (json.dumps(data, indent=2) + "\n").encode())
print("Archived exact raw stages and conflicted files:", area)
