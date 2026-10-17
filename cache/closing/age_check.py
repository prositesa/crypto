"""Independent cooldown check (throwaway, .cache): every locked pin against deps/release-ages.json. Offline."""
import datetime as dt
import json
import pathlib
import re

root = pathlib.Path("C:/Users/NSDAA/CRYPTO")
cutoff = dt.datetime(2026, 10, 6, tzinfo=dt.timezone.utc)
ref = dt.datetime(2026, 10, 9, tzinfo=dt.timezone.utc)
ages = json.loads((root / "deps/release-ages.json").read_text(encoding="utf-8"))["wheels"]
by_hash = {r["sha256"]: r for r in ages}
manifest = json.loads((root / "deps/lock-manifest.json").read_text(encoding="utf-8"))
policy = json.loads((root / "deps/release-policy.json").read_text(encoding="utf-8"))


def norm(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


locks = {"runtime": root / "requirements.lock", "dev": root / "requirements-dev.lock"}
for p in sorted((root / "deps/locks").glob("*.lock")):
    locks[p.stem] = p

pin_re = re.compile(r"^([A-Za-z0-9_.-]+)==(\S+)")
hash_re = re.compile(r"--hash=sha256:([0-9a-f]{64})")
allpins: dict[tuple[str, str], list[str]] = {}
youngest = None
problems = []
per_lock = {}
for name, path in locks.items():
    cur = None
    pins = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        m = pin_re.match(s)
        if m:
            cur = [norm(m.group(1)), m.group(2), []]
            pins.append(cur)
            continue
        h = hash_re.search(s)
        if h and cur is not None:
            cur[2].append(h.group(1))
    per_lock[name] = len(pins)
    for n, v, hs in pins:
        allpins[(n, v)] = hs
        if len(hs) != 1:
            problems.append(f"{name}: {n}=={v} has {len(hs)} hashes")
            continue
        rec = by_hash.get(hs[0])
        if rec is None:
            problems.append(f"{name}: {n}=={v} has no age record for its hash")
            continue
        if norm(rec["name"]) != n or rec["version"] != v:
            problems.append(f"{name}: {n}=={v} record mismatch {rec['name']} {rec['version']}")
        t = dt.datetime.fromisoformat(rec["upload_time"].replace("Z", "+00:00"))
        if rec.get("yanked"):
            problems.append(f"{name}: {n}=={v} yanked")
        if t > cutoff:
            problems.append(f"{name}: {n}=={v} uploaded {t} AFTER cutoff")
        if youngest is None or t > youngest[0]:
            youngest = (t, n, v)
print("per-lock pins:", per_lock)
print("distinct (name,version):", len(allpins), " distinct names:", len({n for n, _ in allpins}))
print("age records:", len(ages), " all index_sha256_matches_lock:", all(r["index_sha256_matches_lock"] for r in ages))
print("records not used by any lock:", len(set(by_hash) - {h for hs in allpins.values() for h in hs}))
print("youngest locked wheel:", youngest[1], youngest[2], youngest[0].isoformat(),
      "age at ref instant (days): %.2f" % ((ref - youngest[0]).total_seconds() / 86400))
print("problems:", problems or "none")
print("manifest uploaded_prior_to:", manifest["uploaded_prior_to"], " python:", manifest["python"])
print("policy:", {k: policy[k] for k in ("min_release_age_days", "uploaded_prior_to", "age_reference_date", "accepted_by_user", "accepted_on", "young_pins")})
want = {"pydantic": "2.13.5", "fastapi": "0.142.2", "sqlalchemy": "2.1.3", "pyside6": "6.11.2", "pydantic-core": "2.46.5",
        "pycparser": "3.0", "opentelemetry-api": "1.45.0", "iniconfig": "2.3.0", "pyside6-addons": "6.11.2",
        "pyside6-essentials": "6.11.2", "shiboken6": "6.11.2"}
have: dict[str, set[str]] = {}
for (n, v) in allpins:
    have.setdefault(n, set()).add(v)
print("moved pins as claimed:", {k: (have.get(k) == {v}) for k, v in want.items()})
print("left pins absent:", {k: k not in have for k in ("pyside6-pdf", "pyside6-webengine")})
print("hypothesis:", have.get("hypothesis"))
