"""Throwaway: mutate the release-age files one at a time, run test_lock.py, restore byte-exactly."""
import json, subprocess, sys
from pathlib import Path
ROOT = Path("C:/Users/NSDAA/CRYPTO")
PY = ROOT / ".venv/Scripts/python.exe"
POLICY, AGES, MAN = ROOT/"deps/release-policy.json", ROOT/"deps/release-ages.json", ROOT/"deps/lock-manifest.json"
def load(p): return json.loads(p.read_text(encoding="utf-8"))
def dump(p, d, indent): p.write_text(json.dumps(d, indent=indent) + "\n", encoding="utf-8", newline="\n")
def m1(): d = load(POLICY); d["accepted_by_user"] = False; d["accepted_on"] = None; dump(POLICY, d, 2)
def m2(): d = load(AGES); d["scope_status"] = "NOT RATIFIED. " + d["scope_status"]; dump(AGES, d, 1)
def m3(): d = load(AGES); d["wheels"][0]["upload_time"] = "2026-10-08T10:00:00.000000Z"; dump(AGES, d, 1)
def m4(): d = load(MAN); d.pop("uploaded_prior_to"); dump(MAN, d, 2)
def m5(): d = load(POLICY); d["min_release_age_days"] = 14; dump(POLICY, d, 2)
def m6(): d = load(MAN); d["uploaded_prior_to"] = "2026-10-07T00:00:00Z"; dump(MAN, d, 2)
def m7(): d = load(POLICY); d["young_pins"] = ["fastapi==0.142.2"]; dump(POLICY, d, 2)
orig = {p: p.read_bytes() for p in (POLICY, AGES, MAN)}
try:
    for name, fn in [("M1 policy not accepted", m1), ("M2 ages NOT RATIFIED", m2), ("M3 one young upload time", m3),
                     ("M4 manifest without cutoff", m4), ("M5 policy 14 days", m5), ("M6 manifest cutoff off by a day", m6),
                     ("M7 young_pins lists a wheel", m7)]:
        fn()
        r = subprocess.run([str(PY), "-m", "pytest", "-p", "no:cacheprovider", "-q", "-x", "tests/unit/scaffold/test_lock.py"],
                           capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        failed = [l for l in r.stdout.splitlines() if l.startswith("FAILED")]
        print(f"{name}: {'KILLED' if r.returncode != 0 else 'SURVIVED'} {failed[:1]}")
        for p, b in orig.items(): p.write_bytes(b)
finally:
    for p, b in orig.items(): p.write_bytes(b)
print("restored:", all(p.read_bytes() == b for p, b in orig.items()))
