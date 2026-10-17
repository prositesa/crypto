"""Independent audit of the Linux locks against HEAD's locks, the manifest and release-ages.json."""
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(sys.argv[1])
DROPPED = {"pywin32", "colorama", "pyside6", "pyside6-essentials", "pyside6-addons", "shiboken6"}
CUTOFF = datetime(2026, 10, 12, tzinfo=timezone.utc)


def canon(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def parse(text):
    out = {}
    cur = None
    for raw in text.splitlines():
        s = raw.strip()
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+)", s)
        if m:
            cur = canon(m[1])
            out[cur] = [m[2], []]
        for h in re.findall(r"--hash=sha256:([0-9a-f]{64})", s):
            out[cur][1].append(h)
    return out


def head(path):
    done = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{path}"], capture_output=True,
                          text=True, encoding="utf-8")
    return done.stdout if done.returncode == 0 else None


problems = []
keys = ["requirements.lock", "requirements-dev.lock"] + [
    f"deps/locks/{p.name}" for p in sorted((ROOT / "deps/locks").glob("*.lock"))]
head_keys = keys + ["deps/locks/ui-shell.lock"]
now = {k: parse((ROOT / k).read_text("utf-8")) for k in keys}
for k in head_keys:
    old = head(k)
    if old is None:
        print("HEAD has no", k)
        continue
    oldp = parse(old)
    if k not in now:
        print(f"{k}: deleted (HEAD had {len(oldp)} pins: {sorted(oldp)[:8]}...)")
        continue
    exp = {n: v[0] for n, v in oldp.items() if n not in DROPPED}
    got = {n: v[0] for n, v in now[k].items()}
    if exp != got:
        problems.append(f"{k}: set differs: missing {sorted(set(exp)-set(got))} new {sorted(set(got)-set(exp))} "
                        f"moved {[(n, exp[n], got[n]) for n in set(exp)&set(got) if exp[n]!=got[n]]}")
    dropped_here = sorted(set(oldp) & DROPPED)
    print(f"{k}: HEAD {len(oldp)} pins, now {len(got)}; dropped {dropped_here}")

manifest = json.loads((ROOT / "deps/lock-manifest.json").read_text("utf-8"))
wheels_in_manifest = {}
for k, rows in manifest["locks"].items():
    for row in rows:
        arches = sorted(w["arch"] for w in row["wheels"])
        if arches not in (["any"], ["aarch64", "x86_64"]):
            problems.append(f"{k}: {row['name']} arches {arches}")
        for w in row["wheels"]:
            wheels_in_manifest[w["wheel"]] = (row["name"], row["version"], w["sha256"], w["arch"])
            fn = w["wheel"]
            if w["arch"] != "any":
                m = re.search(r"manylinux_2_(\d+)_(x86_64|aarch64)", fn)
                legacy = re.search(r"manylinux2014_(x86_64|aarch64)", fn)
                if not m and not legacy:
                    problems.append(f"{fn}: no manylinux tag")
                elif m and int(m[1]) > 41:
                    problems.append(f"{fn}: glibc 2.{m[1]}")
                if "cp314t" in fn or "musllinux" in fn or "win" in fn.split("-")[-1]:
                    problems.append(f"{fn}: refused tag")
binary = sorted({v[0] for v in wheels_in_manifest.values() if v[3] != "any"})
print("binary packages:", binary)
print("wheel files in manifest:", len(wheels_in_manifest))

# group locks are subsets of the dev lock (so the two images prove every hash)
dev = now["requirements-dev.lock"]
for k, pins in now.items():
    for n, (v, hs) in pins.items():
        if n not in dev:
            problems.append(f"{k}: {n} not in the dev lock")
        elif dev[n][0] != v or sorted(dev[n][1]) != sorted(hs):
            problems.append(f"{k}: {n} differs from the dev lock")
        if len(hs) not in (1, 2):
            problems.append(f"{k}: {n} has {len(hs)} hashes")

ages = json.loads((ROOT / "deps/release-ages.json").read_text("utf-8"))["wheels"]
by_wheel = {r["wheel"]: r for r in ages}
for fn, (n, v, sha, arch) in sorted(wheels_in_manifest.items()):
    r = by_wheel.get(fn)
    if r is None:
        problems.append(f"release-ages: no record for {fn}")
        continue
    if r["sha256"] != sha or r["name"] != n or r["version"] != v:
        problems.append(f"release-ages: {fn} record differs from the manifest")
    up = datetime.fromisoformat(r["upload_time"].replace("Z", "+00:00"))
    if up >= CUTOFF:
        problems.append(f"release-ages: {fn} uploaded {r['upload_time']} not before the cutoff")
    if r.get("yanked"):
        problems.append(f"release-ages: {fn} yanked")
extra = sorted(set(by_wheel) - set(wheels_in_manifest))
if extra:
    problems.append(f"release-ages: records without a locked wheel: {extra}")
youngest = max(ages, key=lambda r: r["upload_time"])
print("youngest:", youngest["wheel"], youngest["upload_time"])
print("PROBLEMS:" if problems else "NO PROBLEMS")
for p in problems:
    print(" -", p)
