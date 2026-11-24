"""Git-object preflight for the exact Clock2/Source43/Source8 ordinary P6 joins."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib

C = Path("C:/Users/NSDAA/CRYPTO")
B9 = "b9f4383aabb7d1e8dd11b2e149edb893a3632bf4"
F240 = "f2402b80f09f614f7b59023e8e8e858cf2ea6e44"
SOURCE43 = "3a1850653ae8427754d727727fb45229eefcfbbb"
SOURCE8 = "a747cee9acc9f006a0274636fe15af9e68e99d52"
GATE = "scripts/linux_gate.py"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_json(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise RuntimeError("Require exact delivered source/review artifact")
    return json.loads(raw)


def apply_hunks(raw, patch):
    hunks = []
    for line in patch.splitlines(keepends=True):
        if line.startswith(b"@@ "):
            hunks.append(([], []))
        elif hunks:
            if line.startswith(b" "):
                hunks[-1][0].append(line[1:]); hunks[-1][1].append(line[1:])
            elif line.startswith(b"-"):
                hunks[-1][0].append(line[1:])
            elif line.startswith(b"+"):
                hunks[-1][1].append(line[1:])
            else:
                raise RuntimeError("Unexpected exact patch framing")
    if not hunks:
        raise RuntimeError("Require an actual source delta")
    for old, new in hunks:
        before, after = b"".join(old), b"".join(new)
        if raw.count(before) != 1:
            raise RuntimeError("Current source context is not unique/exact")
        raw = raw.replace(before, after, 1)
    return raw


parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
if git(args.repo, "rev-parse", "HEAD").decode().strip() != args.head:
    raise RuntimeError("Source HEAD moved")
incoming = git(args.repo, "rev-parse", "MERGE_HEAD").decode().strip()
clock_patch = git(args.repo, "diff", "--no-ext-diff", "--unified=3", F240, B9, "--", GATE)
extra = {}
if incoming == B9:
    review = C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/central-clock-v1/independent-review.json"
    checked_json(review, "07f076f4045b39cfc9a7310c1137bc1d9ed35576eb9015bf51fcc753ce929699")
    expected = {"scripts/linux_cli_incident_retire.py": git(args.repo, "show", B9 + ":scripts/linux_cli_incident_retire.py"),
                GATE: apply_hunks(git(args.repo, "show", args.head + ":" + GATE), clock_patch)}
    extra["gate_union"] = "Exact reviewed Clock2 hunks on inherited current Gate; not whole old incoming file"
elif incoming == SOURCE43:
    guard = checked_json(C / ".cache/integration/p6-activation-pipeline-01a20b61/final43-followup-repair-v1/source-guard.json",
                         "b9196f5e789f1201d332ac5270d1d1231032263e7482ce3c9a91b6d414219c96")
    checked_json(C / ".cache/integration/p6-activation-pipeline-01a20b61/final43-followup-repair-v1/independent-review.json",
                 "e449603b91789983c837884925b18f98b4e4bb828009836bf9f38641fc4779dc")
    pins = guard["files"]
    if len(pins) != 44:
        raise RuntimeError("Expected only43 source plus one released relay consumer")
    expected = {p: git(args.repo, "show", incoming + ":" + p) for p in pins}
    if any(sha(expected[p]) != digest for p, digest in pins.items()):
        raise RuntimeError("Actual incoming Source43 is not delivered source")
    extra["source43"] = "Exact44 reviewed incoming paths, including real Kernel/IMAGE/relay and original342-row MANIFEST"
elif incoming == SOURCE8:
    guard = checked_json(C / ".cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2/delivery/MANIFEST.json",
                         "06f55c7c02685adedc05a1495b603f46dbdd960a007e8d3b787e2d758963de36")
    checked_json(C / ".cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2/independent-review.json",
                 "750b325e6b05f5869060b6e208a2a5bbd43c520ad0cec6dcc20085f39927ab60")
    rows = guard["source_paths"]
    if len(rows) != 8:
        raise RuntimeError("Expected eight native case paths")
    expected = {row["path"]: git(args.repo, "show", incoming + ":" + row["path"]) for row in rows}
    if any(sha(expected[row["path"]]) != row["after_sha256"] for row in rows):
        raise RuntimeError("Incoming Source8 differs from delivered source")
    expected[GATE] = apply_hunks(expected[GATE], clock_patch)
    extra["gate_union"] = "Reviewed Source8 with only separately reviewed Clock2 exact hunks; disjoint43/controller/observer held"
    extra["final_cohort_binding"] = "OPEN until actual current source closure/wheel/Kernel/IMAGE binding and required qualification"
else:
    raise RuntimeError("No ownership/proof contract for this incoming source")
allowed = set(expected) | {"docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
changed = set(git(args.repo, "diff", "--cached", "--name-only", args.head).decode().splitlines())
if not changed <= allowed or not set(git(args.repo, "diff", "--name-only").decode().splitlines()) <= allowed:
    raise RuntimeError("Unexpected source/working path; preserve it")
for path, raw in expected.items():
    if (args.repo / path).read_bytes() != raw or git(args.repo, "show", ":" + path) != raw:
        raise RuntimeError("Actual merged source/index differs from exact contextual proof: " + path)
if incoming == SOURCE43:
    data = tomllib.loads((args.repo / "src/trader_safebox/data/MANIFEST.toml").read_text(encoding="utf-8"))
    # The ordinary pre-gate independently verifies the complete manifest; no private/bootstrap input is opened here.
    extra["manifest_parses"] = bool(data)
result = {"status": "EXACT_REVIEWED_CONTEXTUAL_MERGE", "prior": args.head, "incoming": incoming,
          "files": {path: sha(raw) for path, raw in expected.items()}, "other_source_paths_held": True,
          "extra": extra, "runtime_native_phase_acceptance": False}
out = C / ".cache/integration/p6-phase-join-01a20b61" / ("coherent-merge-" + incoming[:12])
out.mkdir(parents=True, exist_ok=True)
dest = out / "SOURCE-PROOF.json"; raw = (json.dumps(result, indent=2) + "\n").encode()
if dest.exists() and dest.read_bytes() != raw:
    raise RuntimeError("Preserve earlier merge proof")
if not dest.exists():
    dest.write_bytes(raw)
print(json.dumps({"status": result["status"], "files": len(expected), "artifact": str(dest), "sha256": sha(raw)}))
