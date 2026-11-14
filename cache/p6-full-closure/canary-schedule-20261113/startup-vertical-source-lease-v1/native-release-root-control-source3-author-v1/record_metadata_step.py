from pathlib import Path
import ast
import hashlib
import json
from datetime import UTC, datetime

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-native-release-facts"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "native-release-root-control-source3-author-v1"
C = E / "checkpoint-002-public-metadata-source2"
files = ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py",
         "tests/unit/scaffold/test_linux_gate_router.py"]
sha = lambda b: hashlib.sha256(b).hexdigest()
old = {n: (E / "checkpoint-000-before-source3" / n).read_bytes() for n in files}
cur = {n: (W / n).read_bytes() for n in files}


def functions(data):
    text = data.decode("utf-8")
    lines = text.splitlines(keepends=True)
    return {x.name: "".join(lines[x.lineno - 1:x.end_lineno]) for x in ast.parse(text).body
            if isinstance(x, (ast.FunctionDef, ast.ClassDef))}


a, b = functions(old[files[0]]), functions(cur[files[0]])
modified = sorted(n for n in a if a[n] != b[n])
assert modified == ["_role_fresh_artifacts", "_router_role_run"]
inverse = cur[files[0]].decode("utf-8")
start = inverse.index("_PUBLIC_SOURCE_FILE_LIMIT: Final")
end = inverse.index("def _role_host_artifact", start)
inverse = inverse[:start] + inverse[end:]
for n in modified:
    inverse = inverse.replace(b[n], a[n], 1)
assert inverse.encode("utf-8") == old[files[0]]
assert cur[files[1]] == old[files[1]]
assert cur[files[2]].startswith(old[files[2]])
oldtests, newtests = functions(old[files[2]]), functions(cur[files[2]])
assert all(newtests[n] == value for n, value in oldtests.items())
selectors = [files[2] + "::" + n for n in newtests if n not in oldtests and n.startswith("test_")]
claim = json.loads((B / "native-release-root-control-source3-claim-v1/CLAIM.json").read_text(encoding="utf-8"))
effective = claim["effective5"]
assert all(sha((R / n).read_bytes()) == pin for n, pin in effective.items())
product = json.loads((E / "CURRENT_BEFORE_PRODUCT9_PINS.json").read_text(encoding="utf-8"))["product9"]
assert all(sha((W / n).read_bytes()) == pin for n, pin in product.items())
for n in files:
    target = C / n
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(cur[n])
proof = {
    "status": "PUBLIC_METADATA_SOURCE2_STATIC_PASS_FULL_SOURCE3_OPEN",
    "source3": {n: sha(value) for n, value in cur.items()},
    "gate_modified_original_functions": modified,
    "whole_gate_finite_byte_inverse_exact": True,
    "all_original_scaffold_named_defs_exact": len(oldtests), "root_control_held": True,
    "product9_current_before_pins_held": product, "effective5": effective,
    "new_test_selectors": selectors,
    "static_result_sha256": sha((E / "static-002-public-metadata/RESULT.json").read_bytes()),
    "data20_result_sha256": sha((E / "PUBLIC_METADATA_DATA_RESULT.json").read_bytes()),
    "all_runtime": "UNRUN", "prior_static_and_harness_RED_refusals": "PRESERVED",
    "proof_preflight_refusals": "First byte-inverse preflight and second historical CP9 fixture pin refusal preserved; current source10 pins verified against actual beforeHEAD bcf0, no source waiver.",
}
(E / "PUBLIC_METADATA_SOURCE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(E / "PUBLIC_METADATA_SELECTORS.json").write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8")
now = datetime.now(UTC).isoformat()
cp = {"at": now, "status": proof["status"], "source3": proof["source3"],
      "claim_sha256": "cf4aab1912c6d3a3f881b1600d579415db024bb4276a6b7d2bd19ee1fccb5071",
      "proof_sha256": sha((E / "PUBLIC_METADATA_SOURCE_PROOF.json").read_bytes()),
      "static_sha256": proof["static_result_sha256"], "data_sha256": proof["data20_result_sha256"],
      "full_source3": "OPEN", "runtime": "UNRUN"}
(C / "CHECKPOINT.json").write_text(json.dumps(cp, indent=2) + "\n", encoding="utf-8")
addendum = {
    "at": now, "status": "BEFORE_NONROOT_PRODUCER_EDIT_CUSTODY_PATH_RECIPE_PENDING",
    "authority": "Root explicit P5 source-only addendum message 2026-11-14; exact parent record pending",
    "exact3": files, "locks": {n: sha((W / n).read_bytes()) for n in
                               ("requirements.lock", "requirements-dev.lock", "pyproject.toml")},
    "backend": {"requirement": "setuptools==84.0.0",
                "sha256": "51a52592b3b99e102b609654876bd65f19f999935166d1352678931132b0c670"},
    "native_uid": 1000, "target": "FUTURE actual aarch64 CP314 glibc2.41 trader-test .3",
    "original_build_api": ["snapshot_of", "offline_project_wheel", "qualify_project", "pack_bundle"],
    "fixed_download": ["python", "-I", "-m", "pip", "--isolated", "download", "--require-hashes",
                       "--only-binary=:all:", "--no-deps", "--dest", "<fixed runtime-wheels>",
                       "-r", "<admitted requirements.lock>"],
    "controller_seconds": 180, "unchanged_builder_max_seconds": 300, "outer_expiry_wins": True,
    "path_issue": "Existing protected run/source0700 cannot be traversed by UID1000. Root resolving original /data/s private mechanism before producer code; no chmod711/chroot/Root cachedvenv import.",
    "no_network_build_or_native_run": True,
}
(E / "ADDENDUM_BEFORE_PRODUCER_EDIT.json").write_text(json.dumps(addendum, indent=2) + "\n", encoding="utf-8")
cp_pin = sha((C / "CHECKPOINT.json").read_bytes())
add_pin = sha((E / "ADDENDUM_BEFORE_PRODUCER_EDIT.json").read_bytes())
p = W / "docs/HANDOFF.md"
lines = p.read_text(encoding="utf-8").splitlines()
current = [i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "NATIVE_RELEASE_L10_PRODUCER_CURRENT" in line]
assert len(current) == 1
lines[current[0]] = (
    f"ANSWER {now} TO ROOT / CODEX-P5: NATIVE_RELEASE_L10_PRODUCER_CURRENT PUBLIC_METADATA_SOURCE2_BOUNDED_STATIC_PASS; fullSOURCE3 OPEN. "
    "P5grante188/claimcf4a/packscope93aca; ownclaimbcf0/mainfb3 beforecode. Originalsync terminal exit1 LOCK_HELD/nooverride09657c38/mirrorUNCONFIRMED. "
    "Complete NUL tree/index metadata, portable path/type/hostalias/prefix/index guards, two-pass deniedname/OIDalias filtering BEFOREcontent; OLDentry BEFOREstaging/venv/write_pack and directfresh BEFOREfullarchive; original all-public v2 semantics held. "
    "Public literalOIDloader plus unchangedwrite_pack over public-only snapshot implemented, not yet connected to Rootcase. "
    f"CP {cp_pin} B/native-release-root-control-source3-author-v1/checkpoint-002-public-metadata-source2; finiteARTIFICIAL20 PASS/no realGit/blob/privatepath/runtime; Ruff/format/strictMypy3 PASS {proof['static_result_sha256']}. "
    "InitialstaticRED3+type1, harnessmissingconstant, hostformatlaunch and proofpreflight refusals preserved/corrected without waiver. WholeGate finitebyteinverse exact excepttwo guards; alloldscaffoldnameddefs exact; Rootscript/product9+pinheld/155PASSb612+PGf4 reused/no replay. "
    f"BEFOREproduceredit ADDENDUM {add_pin} captures actual lock ec4bc709/dev33182beb/backend84.0.0 hash51a52592/currentpyprojectce02 and fixednonRootbuilder180outerbound. "
    "Root resolving concrete0700run/privatebuildpath recipe; no producer code before pathrelease. REMAINING dedicatednativecourier/currentrealbundle/backend+ARMwheelhouse/RootHOLD/results/controls/integratedreview/currentgates; actualnetwork/build/SSH/nativeRootwindow UNGRANTED. No canonical/P5overwrites; fullL10/P6 OPEN."
)
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 L10 bundle and manifest |")]
assert len(rows) == 1
lines[rows[0]] = (
    "| P6 L10 bundle and manifest | RootP6Codex01a1d35d-6f16 / p6_sse_fixture_fix source3+ownHF / win-naji; [Draft201](https://github.com/prositesa/crypto/pull/201) depends196 | "
    f"Public metadata source2 boundedARTIFICIAL20 PASS/Ruff-format-strictMypy3 PASS CP{cp_pin[:12]}. Earlyoldroute deny/publicOID snapshotdone; Rootscript/product9+pin/155PASSheld. "
    f"Beforeedit nonRootproducer ADDENDUM{add_pin[:12]} actual2locks/backend84/180outer; privatebuildpath recipe pendingRoot. FullSOURCE3 OPEN: dedicatednativecourier/realbundle/RootHOLD/results/controls/review/gates. No runtime/build/SSH/window/fullL10-P6acceptance. |"
)
summary = "- الحزمة الأصلية L10: أضيف منع مبكر للأسماء المحمية ونسخها المطابقة قبل قراءة المحتوى، ونجحت٢٠ ضابطًا ببيانات صناعية والفحوص الثابتة للملفات الثلاثة. مسار Root وحزمة البرنامج واعتمادات ARM الفعلية ما زالت قيد التنفيذ؛ لا قبول تشغيل أو إغلاق للمرحلة."
matches = [i for i, line in enumerate(lines) if line.startswith("- الحزمة الأصلية L10:")]
if matches:
    lines[matches[0]] = summary
else:
    lines.insert(98, summary)
p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"checkpoint": cp_pin, "proof": cp["proof_sha256"], "addendum": add_pin,
                  "source3": proof["source3"], "newselectors": len(selectors)}))
