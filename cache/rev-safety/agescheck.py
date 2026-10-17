import json
import re
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO")


def canon(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def parse(path):
    out = {}
    cur = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        s = line.strip()
        m = re.match(r"^([A-Za-z0-9._-]+)==([^\s\\]+)", s)
        if m:
            cur = canon(m.group(1))
            out[cur] = [m.group(2), None]
        h = re.search(r"--hash=sha256:([0-9a-f]{64})", s)
        if h and cur:
            out[cur][1] = h.group(1)
    return out


lock = {**parse(ROOT / "requirements-dev.lock"), **parse(ROOT / "deps/locks/ui-shell.lock")}
ages = json.load(open(ROOT / "deps/release-ages.json", encoding="utf-8"))
bad = []
for a in ages:
    n = canon(a["name"])
    if n not in lock or lock[n][0] != a["version"] or lock[n][1] != a["sha256"]:
        bad.append(n)
print("rows", len(ages), "mismatch vs lock:", bad)
print("yanked:", [a["name"] for a in ages if a["yanked"]])
print("index flag false:", [a["name"] for a in ages if not a["index_sha256_matches_lock"]])
print("locked but absent from ages:", sorted(set(lock) - {canon(a["name"]) for a in ages}))
young = sorted(((a["upload_time"], a["name"], a["version"]) for a in ages), reverse=True)[:12]
print("youngest 12:", young)
