from __future__ import annotations

import ast
import fnmatch
import hashlib
import json
import runpy

x = runpy.run_path("_wf/codex-01a187fc/p5_snapshot_integration_evidence.py")
git, work, evidence, save = x["git"], x["WORK"], x["EVIDENCE"], x["save"]
quality, qualified = x["QUALITY"], x["FILTER"]
allowed = {"AGENTS.md", "docs/HANDOFF.md", "scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate.py"}
protected = "deploy/router/bootstrap.toml"


def tree(ref: str) -> dict[str, tuple[str, str]]:
    rows = {}
    for row in git("ls-tree", "-r", "-z", ref).stdout.split(b"\0"):
        if row:
            header, path = row.split(b"\t", 1)
            mode, kind, oid = header.decode().split()
            assert kind == "blob"
            rows[path.decode("utf-8")] = (mode, oid)
    return rows


def index() -> dict[str, tuple[str, str]]:
    rows = {}
    for row in git("ls-files", "--stage", "-z").stdout.split(b"\0"):
        if row:
            header, path = row.split(b"\t", 1)
            mode, oid, stage = header.decode().split()
            assert stage == "0"
            rows[path.decode("utf-8")] = (mode, oid)
    return rows


base, current = tree(quality), index()
assert len(base) == len(current) == 2564
changed = {p for p in base.keys() | current.keys() if base.get(p) != current.get(p)}
assert changed == allowed, changed
assert base[protected] == current[protected] == ("100644", "007735c8c2f6a76bc7e5788597dbf8b32228b47f")
for path, expected in [("scripts/linux_gate.py", "EXPECTED_linux_gate.bin"), ("tests/unit/scaffold/test_linux_gate.py", "EXPECTED_test_linux_gate.bin")]:
    raw = (work / path).read_bytes()
    assert raw == (evidence / expected).read_bytes()
    assert x["oid"](raw) == current[path][1]
    compile(raw, path, "exec", dont_inherit=True)
runner = x["definitions"]((work / "scripts/linux_gate.py").read_bytes())
secret_names = ast.literal_eval(runner["SECRET_NAMES"].value)
secret_dirs = ast.literal_eval(runner["SECRET_DIRS"].value.args[0])


def refused(name: str) -> bool:
    parts = name.split("/")
    return (
        name == protected or any(part.lower() in secret_dirs for part in parts[:-1])
        or any(fnmatch.fnmatchcase(parts[-1].lower(), pat) for pat in secret_names)
    )


manifest = []
for name, (mode, oid) in sorted(current.items()):
    row = {"name": name, "mode": mode, "git_oid": oid}
    # All name-only refusals precede Path construction, stat, read and hashing.
    if refused(name):
        row["physical"] = "UNREAD_UNQUALIFIED"
        manifest.append(row)
        continue
    path = work / name
    assert not path.is_symlink(), name
    raw = path.read_bytes()
    assert x["oid"](raw) == oid, name
    row["physical_sha256"] = hashlib.sha256(raw).hexdigest()
    row["bytes"] = len(raw)
    manifest.append(row)
assert [r["name"] for r in manifest if "physical" in r] == [protected]
assert sum("physical_sha256" in r for r in manifest) == 2563
manifest_raw = (json.dumps(manifest, indent=2) + "\n").encode()
save("INTEGRATED_PUBLIC_MANIFEST.json", manifest_raw)
old_tests = x["definitions"](x["blob"](quality, "tests/unit/scaffold/test_linux_gate.py"))
new_tests = x["definitions"]((work / "tests/unit/scaffold/test_linux_gate.py").read_bytes())
assert all(x["same"](node, new_tests[name]) for name, node in old_tests.items())
added = {name: x["cases"](node) for name, node in new_tests.items() if name not in old_tests and isinstance(node, ast.FunctionDef) and name.startswith("test_")}
assert sum(added.values()) == 7
for path in ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate.py"):
    before = x["blob"](quality, path)
    actual = (work / path).read_bytes()
    filtered_before = x["blob"](qualified + "^", path)
    filtered_after = x["blob"](qualified, path)
    if path.endswith("test_linux_gate.py"):
        assert before == filtered_before and actual == filtered_after
    else:
        a, b = x["definitions"](before), x["definitions"](actual)
        old = x["raw_definition"](before, a["snapshot"])
        new = x["raw_definition"](actual, b["snapshot"])
        assert actual.replace(new, old, 1) == before
        assert new == x["raw_definition"](filtered_after, x["definitions"](filtered_after)["snapshot"])
        assert old == x["raw_definition"](filtered_before, x["definitions"](filtered_before)["snapshot"])
result = {
    "status": "SOURCE_ONLY_INTEGRATION_IDENTITY_PROVEN",
    "base_quality": quality, "source_prerequisite": qualified,
    "changed_paths_vs_quality": sorted(changed),
    "both_code_deltas_exact_isolated_qualified_patch": True,
    "all_other_tracked_modes_OIDs_exact_f488": 2560,
    "physical_public_files_exact_index": 2563,
    "protected": {"name": protected, "git_mode_oid": list(current[protected]), "physical": "UNREAD_UNQUALIFIED"},
    "all_f488_other_product_test_bytes_held": True,
    "unrelated_runner_bytes_exact_f488_after_snapshot_inverse": True,
    "old_scaffold_test_definitions_exact": len(old_tests),
    "new7": added,
    "new_test_reserved_request": False,
    "compile_only_changed2": "PASS_NO_IMPORTS",
    "public_manifest_sha256": x["sha"](manifest_raw),
    "new62quality_contract": "SOURCE_UNCHANGED_AND_UNRUN",
    "runtime": "No tests/PG/native/SSH/build/deploy by author; Root current defaultPG/full affected localA remains required.",
}
raw = (json.dumps(result, indent=2) + "\n").encode()
save("INTEGRATED_SOURCE_PROOF.json", raw)
print(json.dumps({"proof": str(evidence / "INTEGRATED_SOURCE_PROOF.json"), "sha256": x["sha"](raw), "code_oids": {p: current[p][1] for p in allowed if p.endswith(".py")}, "public": 2563, "metadata": 2564}, indent=2))
