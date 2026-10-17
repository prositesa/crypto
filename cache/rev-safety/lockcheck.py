"""Independent re-check of the lock files (scratch)."""
import importlib.metadata as md
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO")


def canon(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def parse(path):
    text = path.read_text(encoding="utf-8")
    out = {}
    cur = None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"^([A-Za-z0-9._-]+)==([^\s\\]+)", s)
        if m:
            cur = canon(m.group(1))
            out[cur] = {"version": m.group(2), "hashes": [], "line": s}
        h = re.findall(r"--hash=([a-z0-9]+):([0-9a-f]+)", s)
        for algo, digest in h:
            out[cur]["hashes"].append((algo, digest))
    return out


files = [ROOT / "requirements.lock", ROOT / "requirements-dev.lock", *sorted((ROOT / "deps/locks").glob("*.lock"))]
allp = {}
for f in files:
    p = parse(f)
    bad = [n for n, v in p.items() if len(v["hashes"]) != 1 or v["hashes"][0][0] != "sha256" or len(v["hashes"][0][1]) != 64]
    print(f.name, len(p), "pins; non-single-sha256:", bad)
    for n, v in p.items():
        key = (v["version"], tuple(v["hashes"]))
        allp.setdefault(n, set()).add(key)
print("packages with >1 distinct (version,hash) across locks:", [n for n, s in allp.items() if len(s) > 1])

dev = parse(ROOT / "requirements-dev.lock")
inst = {canon(d.metadata["Name"]): d.version for d in md.distributions()}
extra = sorted(set(inst) - set(dev))
missing = sorted(set(dev) - set(inst))
diff = {n: (inst[n], dev[n]["version"]) for n in dev if n in inst and inst[n] != dev[n]["version"]}
print("installed-not-locked:", extra, "locked-not-installed:", missing, "version diffs:", diff)

# manifest vs locks
man = json.loads((ROOT / "deps/lock-manifest.json").read_text(encoding="utf-8"))
for name, rows in man["locks"].items():
    lp = parse(ROOT / name)
    mism = [r["name"] for r in rows if r["name"] not in lp or lp[r["name"]]["version"] != r["version"] or lp[r["name"]]["hashes"][0][1] != r["sha256"]]
    cnt_ok = len(rows) == len(lp)
    print("manifest", name, "rows", len(rows), "count matches lock:", cnt_ok, "mismatches:", mism)

# release ages file vs lock
ages = json.loads((ROOT / "deps/release-ages.json").read_text(encoding="utf-8"))
print("release-ages top keys:", list(ages)[:6] if isinstance(ages, dict) else type(ages))

# pyproject pins vs lock
py = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
reqs = list(py["project"]["dependencies"])
for g, rs in py["project"]["optional-dependencies"].items():
    reqs += rs
unpinned = [r for r in reqs if "==" not in r]
print("pyproject requirement specs not exact ==:", unpinned)
for r in reqs:
    m = re.match(r"^([A-Za-z0-9._-]+)==(.+)$", r)
    if m and canon(m.group(1)) in dev and dev[canon(m.group(1))]["version"] != m.group(2):
        print("PIN MISMATCH", r, dev[canon(m.group(1))]["version"])
# non-wheel / URL / editable lines?
for f in files:
    for line in f.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#") and not s.startswith("--") and "==" not in s:
            print("ODD LINE", f.name, s)
        if re.search(r"https?://|git\+|file:|-e |--index-url|--extra-index|--find-links|--trusted-host", s):
            print("URL/INDEX OPTION", f.name, s)
