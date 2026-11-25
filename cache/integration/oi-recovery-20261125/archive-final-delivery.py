"""Owned local evidence packaging only; no product imports, tests or production access."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
RUNLOGS = CANON / ".cache/integration/run-logs"
WF = CANON / "_wf/recorder-health-20261125"
HEAD = "e379c2d07905d1d5e20f5fb135d6d48e434e78cc"
TARGETS = [
    ("oi-source", Path("C:/Users/NSDAA/.codex/worktrees/binance-oi-recovery-20261125/CRYPTO"),
     "1a66d88ec26cb4d0ad334dff9338720380244ea3", "refs/heads/codex/binance-oi-recovery-20261125"),
    ("oi-negative-never-merge", CANON / ".cache/integration/inputs/oi-stale-negative-20261125",
     "fa47aa2f75c023f0e76e76d29b030aaa7e5644b3", "refs/heads/codex/oi-stale-negative-never-merge-20261125"),
]

def digest(body):
    return hashlib.sha256(body).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

def git(*arguments, cwd=CANON):
    result = subprocess.run(["git", "-C", str(cwd), *arguments], capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError((arguments, result.returncode, result.stderr.decode(errors="replace")))
    return result.stdout

def bound(path):
    body = path.read_bytes()
    return {"path": str(path), "bytes": len(body), "sha256": digest(body)}

payloads = {}
sources = {}

def add(name, body, origin):
    assert name and not name.startswith("/") and ".." not in name.split("/")
    assert name not in payloads, name
    payloads[name] = body
    sources[name] = {"origin": origin, "bytes": len(body), "sha256": digest(body)}

def add_file(path, name=None, expected=None):
    path = path.resolve(strict=True)
    assert path.is_file() and not path.is_symlink()
    body = path.read_bytes()
    if expected is not None:
        assert digest(body) == expected, str(path)
    if name is None:
        if path.is_relative_to(AREA):
            name = "oi-area/" + path.relative_to(AREA).as_posix()
        elif path.is_relative_to(RUNLOGS):
            name = "original-run-logs/" + path.name
        elif path.is_relative_to(WF):
            name = "workflow/" + path.relative_to(WF).as_posix()
        else:
            raise AssertionError("Unapproved archive source: " + str(path))
    if name in payloads:
        assert payloads[name] == body
        return
    add(name, body, str(path))

registry_raw = git("worktree", "list", "--porcelain").decode()
registry = []
for block in registry_raw.strip().split("\n\n"):
    row = {}
    for line in block.splitlines():
        key, _, value = line.partition(" ")
        row[key] = value
    registry.append(row)

process_path = AREA / "cleanup-exact-path-process-recheck.json"
process = read(process_path)
assert process["matching_processes"] == []
assert process["root_declared_terminal_owned_worktrees"] is True
cleanup_candidates = []
for label, root, expected_head, expected_ref in TARGETS:
    resolved = root.resolve(strict=True)
    assert str(resolved).casefold() == str(root.absolute()).casefold(), str(root)
    assert not root.is_symlink() and not root.is_junction()
    expected_norm = os.path.normcase(str(resolved))
    selected = [r for r in registry if os.path.normcase(str(Path(r["worktree"]).resolve())) == expected_norm]
    assert len(selected) == 1
    assert selected[0]["HEAD"] == expected_head and selected[0]["branch"] == expected_ref
    assert "locked" not in selected[0]
    nested = [r["worktree"] for r in registry if Path(r["worktree"]).resolve().is_relative_to(resolved)
              and os.path.normcase(str(Path(r["worktree"]).resolve())) != expected_norm]
    assert nested == [], nested
    assert git("rev-parse", "HEAD", cwd=root).decode().strip() == expected_head
    assert git("symbolic-ref", "HEAD", cwd=root).decode().strip() == expected_ref
    assert git("status", "--porcelain=v1", "--untracked-files=all", cwd=root) == b""
    assert git("show-ref", "--verify", "--hash", expected_ref).decode().strip() == expected_head
    git("cat-file", "-e", expected_head + "^{commit}")
    ignored = []
    for raw in git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", cwd=root).split(b"\0"):
        if not raw:
            continue
        relative = Path(os.fsdecode(raw))
        assert relative.parts[0] == ".cache", str(relative)
        path = root / relative
        assert not path.is_symlink() and not path.is_junction()
        assert path.resolve(strict=True).is_relative_to(resolved)
        body = path.read_bytes()
        name = "owned-worktrees/" + label + "/" + relative.as_posix()
        add(name, body, str(path))
        ignored.append({"path": str(relative), "bytes": len(body), "sha256": digest(body), "member": name})
    cleanup_candidates.append({"label": label, "path": str(root), "resolved_path": str(resolved),
        "head": expected_head, "retained_branch": expected_ref, "tracked_and_untracked_clean": True,
        "registered_nested_worktrees": nested, "ignored_inputs_archived": ignored,
        "active_job_basis": "Root terminal ownership declaration + four terminal qualifications + exact-path local command-line recheck",
        "process_recheck": bound(process_path), "global_process_census_claim": False})

delivery_path = AREA / "release-220-delivery.json"
delivery = read(delivery_path)
assert digest(delivery_path.read_bytes()) == "be876c2d64ccd5a518bd132fe409bc15b3c523b6b21ca58daa29c4e5bc2ab311"
add_file(delivery_path)
for item in delivery["artifacts"].values():
    path = Path(item["path"])
    assert path.resolve().is_relative_to(AREA)
    add_file(path, expected=item["sha256"])
for item in delivery["workflow_bindings"].values():
    add_file(Path(item["path"]), expected=item["sha256"])

nested_archives = []
def add_original_archive(path, expected):
    body = path.read_bytes()
    assert digest(body) == expected, str(path)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        assert archive.testzip() is None
        names = archive.namelist()
        assert len(names) == len(set(names))
    add_file(path, expected=expected)
    nested_archives.append({"path": str(path), "bytes": len(body), "sha256": expected,
                            "member_count": len(names), "CRC_verified": True})

for qualification in delivery["source"]["qualifications"]:
    result_path = Path(qualification["result"]["path"])
    receipt_path = Path(qualification["receipt"]["path"])
    result = read(result_path)
    add_file(result_path, "qualifications/" + result["label"] + "/result.json", qualification["result"]["sha256"])
    add_file(receipt_path, "qualifications/" + result["label"] + "/receipt.json", qualification["receipt"]["sha256"])
    add_original_archive(Path(result["archive"]), result["archive_sha256"])

failed_native = delivery["source"]["original_native_B_failure_preserved"]
if failed_native:
    path = Path(failed_native["path"])
    result = read(path)
    add_file(path, "preserved-original-native-B/result.json", failed_native["sha256"])
    add_file(Path(result["receipt"]), "preserved-original-native-B/receipt.json")
    add_original_archive(Path(result["archive"]), result["archive_sha256"])

legacy_manifest_path = AREA / "terminal-diag-legacy-manifest.json"
legacy = read(legacy_manifest_path)
assert legacy["archive_sha256"] == "07fd80759829537032abd2d32ee3b6dc5d3029c420fc29dfc5e043a9068844e7"
add_file(legacy_manifest_path)
add_original_archive(Path(legacy["archive"]), legacy["archive_sha256"])
for name in ("deployment-execution-owner.json", "cleanup-exact-path-process-observation.json",
             "cleanup-exact-path-process-recheck.json", "design-readonly.json", "reload-design.json",
             "reload-source-delivery.json", "source-reconciliation-audit.json", "producer-tests-static-ready.json",
             "priority-httpclose-static-ready.json", "native-b-identical-retry-decision.json",
             "native-relocation-cause.json", "native-retry-metadata-rebind.json", "review-3722182.json",
             "review-9ecbf8.json", "metadata-activation-review-e379c2.json"):
    if (AREA / name).exists():
        add_file(AREA / name)
for path in sorted(AREA.glob("official-deploy-r[123]*")):
    if path.is_file():
        add_file(path)
usage = WF / "verify_oi_deployment.usage.json"
if usage.exists():
    add_file(usage)

git_sources = []
for relative in ("deploy/router/tape_recorder.py", "deploy/router/restart_tape_recorder.py",
                 "tests/unit/scaffold/test_tape_statistics_recovery.py", "tests/unit/deploy/test_tape_recorder_restart.py"):
    spec = HEAD + ":" + relative
    body = git("cat-file", "blob", spec)
    blob = git("rev-parse", spec).decode().strip()
    name = "qualified-git-source/" + relative
    add(name, body, "git:" + spec)
    git_sources.append({"commit": HEAD, "path": relative, "blob": blob, "sha256": digest(body), "member": name})

facts = {"kind": "OWNED_OI_FINAL_ARCHIVE_NOT_QUALIFICATION", "delivery_sha256": bound(delivery_path)["sha256"],
         "all73_delivery_artifacts_included": len(delivery["artifacts"]) == 73,
         "source4_actual_Git_blobs": git_sources, "nested_original_archives": nested_archives,
         "early07fd_archive_preserved": True, "cleanup_candidates": cleanup_candidates,
         "no_conversations_or_codex_sessions": True, "production_reads_or_effects": False,
         "unrelated_large_caches_included": False, "payload_members": sources}
manifest_body = (json.dumps(facts, indent=2) + "\n").encode()
archive_path = RUNLOGS / "OI-RECOVERY-FINAL-DELIVERY-20261125.zip"
with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for name, body in sorted(payloads.items()):
        archive.writestr(name, body)
    archive.writestr("PACKAGE-MANIFEST.json", manifest_body)
with zipfile.ZipFile(archive_path) as archive:
    names = archive.namelist()
    assert len(names) == len(set(names)) == len(payloads) + 1
    assert archive.testzip() is None
    assert archive.read("PACKAGE-MANIFEST.json") == manifest_body
    for name, expected in sources.items():
        body = archive.read(name)
        assert len(body) == expected["bytes"] and digest(body) == expected["sha256"], name
verification = {"status": "VERIFIED_BYTE_AND_CRC_OWNED_FINAL_PACKAGE_NOT_QUALIFICATION",
    "archive": bound(archive_path), "manifest_sha256": digest(manifest_body),
    "verified_member_count": len(names), "payload_member_count": len(payloads),
    "all_member_bytes_and_sha256_verified": True, "CRC_verified": True,
    "nested_original_archives": nested_archives, "source4_actual_Git_blobs": git_sources,
    "cleanup_candidates": cleanup_candidates, "delivery_sha256": bound(delivery_path)["sha256"],
    "early07fd_archive_preserved": True, "no_production_reads_or_effects": True}
verification_path = AREA / "final-package-verification.json"
with verification_path.open("xb") as stream:
    stream.write((json.dumps(verification, indent=2) + "\n").encode())
assert read(verification_path)["archive"] == verification["archive"]
print(json.dumps({"archive": verification["archive"], "verified_members": len(names),
                  "nested_archives": len(nested_archives), "source_blobs": len(git_sources),
                  "ignored_inputs_archived": sum(len(c["ignored_inputs_archived"]) for c in cleanup_candidates),
                  "verification": bound(verification_path)}))
