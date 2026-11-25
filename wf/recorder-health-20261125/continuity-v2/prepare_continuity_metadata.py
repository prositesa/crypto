"""INACTIVE clone: prepare evidence only after all four actual GREEN legs and merge.

This retains the original canonical-main source contract. It does not materialize
Git blobs as alternate deploy inputs, alter active metadata, or deploy anything.
"""

import argparse
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
WF = CANON / "_wf/recorder-health-20261125"
HEAD = "6baca9d381f7fab84c01155a2812d312f51a47c0"
BASE = "62abd01b8104471fefcca1ac868e94a366d389b4"
ENGINE_SHA = "3e8c85a88a46addb1671972b2d8a698e30fab47166196ae8c44b9c8751b3ba73"
CHANGED = {
    "deploy/router/venues.py": "e18120cbbd70f4496358d869434ef21599e038164e8dd7920261f0dcb59a42db",
    "deploy/router/tape_recorder.py": "adf41be3bb3fe04dd5ef62be016dac3b02af225d5746eb0ee5ef563c6de95e19",
}
HELPERS = {
    ".cache/venues/start-venues.sh": "685b46ca56df8166c77b7b4e7aa51bb86b8e14ab9219072994e1caa88e9cd7ac",
    ".cache/venues/restart-venues.sh": "34b8861e13d8b3a64563f6cb281fb19657a402e416d55ad8c9d6b2201c6f869f",
    "deploy/router/restart_tape_recorder.py": "6e6cd76abae781222dbb9e011f61652b1bd0f9a916573bbff8ab9044dbd85434",
}
LABELS = [
    (f"QUAL-CONTINUITY-6BACA-{target}-{leg}-20261125", actual, leg)
    for target, actual in (("X86", "x86"), ("NATIVE", "test3"))
    for leg in ("A", "B")
]
SELECTED = ["venues", "tape_recorder"]
CAPTURE = WF / "venues-legacy-20261125/capture_venues_owner.py"
CAPTURE_SHA = "f158b50466f992706aa44093236f0a296768dc40493e1ccab0c308aa7bf1de9f"
TEMPLATE = WF / "venues-legacy-20261125/venues_owner_observation.py"
TEMPLATE_SHA = "b8228ad81e340a8955b16f017e6de3d5a96d1b08c40beccfe212babb4e2f7dff"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def binding(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha(path)}


def read(path):
    value = json.loads(Path(path).read_bytes())
    require(isinstance(value, dict), "JSON object required: " + str(path))
    return value


def contained(path):
    original = Path(path)
    require(not original.is_symlink() and not original.is_junction(), "linked evidence refused")
    resolved = original.resolve(strict=True)
    require(resolved.is_relative_to(CANON.resolve()), "evidence leaves canonical checkout")
    return resolved


def git(*args, binary=False):
    result = subprocess.run(
        ["git", "-C", str(CANON), *args], check=True, capture_output=True, timeout=30
    )
    return result.stdout if binary else result.stdout.decode("utf-8").strip()


def source_custody(merged_commit):
    require(re.fullmatch(r"[0-9a-f]{40}", merged_commit), "actual forty-hex merge commit required")
    require(git("branch", "--show-current") == "main", "original guard requires canonical main")
    require(
        not git("status", "--porcelain", "--untracked-files=no"),
        "canonical tracked changes: preserve other ownership; no stash/reset/source replacement",
    )
    git("merge-base", "--is-ancestor", HEAD, merged_commit)
    git("merge-base", "--is-ancestor", merged_commit, "HEAD")
    require(
        all(
            name == "AGENTS.md" or name.startswith("docs/")
            for name in git("diff", "--name-only", HEAD, "HEAD").splitlines()
        ),
        "code changed after qualification",
    )
    for relative, expected in CHANGED.items():
        raw = git("show", HEAD + ":" + relative, binary=True)
        require(
            hashlib.sha256(raw).hexdigest() == expected and (CANON / relative).read_bytes() == raw,
            "canonical source differs from exact qualified Git blob: " + relative,
        )
    require(sha(CANON / "scripts/sync_state.py") == ENGINE_SHA, "original dispatcher bytes changed")


def load_workflow(path, expected, name):
    require(sha(path) == expected, "reviewed workflow input changed: " + str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "workflow loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def qualify(guard):
    result_paths, evidence = [], []
    for label, target, leg in LABELS:
        result_path = CANON / ".cache/integration/qualifications" / label / "result.json"
        result = read(result_path)  # Missing/RUNNING/RED is a refusal, never a fabricated pass.
        relative = result_path.relative_to(CANON).as_posix()
        require(
            guard.qualification(relative, HEAD) == ("x86" if target == "x86" else "native", leg),
            "original qualification validator returned other leg",
        )
        require(
            result.get("base") == BASE
            and result.get("target") == target
            and result.get("leg") == leg,
            "actual qualification target/base/leg differs",
        )
        require(
            result.get("exit") == 0 and result.get("worktree_removed") is True,
            "qualification not terminal/cleaned",
        )
        require(not Path(result["frozen"]).exists(), "owned frozen input still exists")
        receipt_path = contained(result["receipt"])
        receipt = read(receipt_path)
        require(
            receipt.get("state") == "TERMINAL"
            and receipt.get("exit") == 0
            and receipt.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED",
            "actual receipt not clean terminal",
        )
        require(
            receipt.get("label") == label
            and receipt.get("before", {}).get("head") == HEAD
            and receipt.get("after", {}).get("head") == HEAD
            and receipt.get("scope", {}).get("leg") == leg
            and receipt.get("scope", {}).get("required") == result.get("required"),
            "actual receipt/source/scope differs",
        )
        keys = (
            "head",
            "tree",
            "status_porcelain",
            "tracked_files",
            "tracked_index_sha256",
            "detached",
        )
        require(
            all(
                receipt[side].get(key) == result[side].get(key)
                for side in ("before", "after")
                for key in keys
            ),
            "receipt/result frozen inputs differ",
        )
        archive_path = contained(result["archive"])
        require(
            archive_path.is_relative_to((CANON / ".cache/integration/run-logs").resolve())
            and sha(archive_path) == result["archive_sha256"],
            "original archive binding differs",
        )
        with zipfile.ZipFile(archive_path) as saved:
            require(saved.testzip() is None, "original archive CRC differs")
        result_paths.append(relative)
        evidence.append(
            {
                "label": label,
                "target": target,
                "leg": leg,
                "result": binding(result_path),
                "receipt": binding(receipt_path),
                "archive": binding(archive_path),
                "archive_crc_verified": True,
                "frozen_removed_observed": True,
            }
        )
    return result_paths, evidence


def config_path(tree):
    node = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "CONFIG" for target in node.targets)
    )
    require(
        isinstance(node.value, ast.BinOp)
        and isinstance(node.value.right, ast.Constant)
        and isinstance(node.value.right.value, str),
        "original CONFIG shape changed",
    )
    return node, contained(CANON / node.value.right.value)


def make_guard_candidate(original, relative_config):
    """Permit exactly CONFIG plus the approved root AGENTS.md document predicate."""
    old_expression = "all(name.startswith('docs/') for name in changed)"
    new_expression = "all(name == 'AGENTS.md' or name.startswith('docs/') for name in changed)"
    tree = ast.parse(original)
    configs = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "CONFIG" for target in node.targets)
    ]
    require(len(configs) == 1, "one original CONFIG assignment required")
    assignment = configs[0]
    require(
        isinstance(assignment.value, ast.BinOp)
        and isinstance(assignment.value.left, ast.Name)
        and assignment.value.left.id == "CANON"
        and isinstance(assignment.value.op, ast.Div)
        and isinstance(assignment.value.right, ast.Constant),
        "original CONFIG shape changed",
    )
    old_predicate = ast.dump(ast.parse(old_expression, mode="eval").body, include_attributes=False)

    def doc_call(module):
        mains = [
            node
            for node in module.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        ]
        require(len(mains) == 1, "one original guard main required")
        matches = [
            node
            for node in ast.walk(mains[0])
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "require"
            and len(node.args) == 2
            and ast.dump(node.args[0], include_attributes=False) == old_predicate
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "code changed after qualification; new qualification needed"
        ]
        require(len(matches) == 1, "one exact original documentation predicate required")
        return matches[0]

    doc_call(tree)
    text = original.decode("utf-8")
    require(text.count(old_expression) == 1, "exact original predicate spelling changed")
    lines = text.splitlines(keepends=True)
    lines[assignment.lineno - 1 : assignment.end_lineno] = [
        "CONFIG = CANON / " + repr(relative_config) + "\n"
    ]
    candidate = "".join(lines).replace(old_expression, new_expression, 1).encode()
    expected = copy.deepcopy(tree)
    expected_config = expected.body[tree.body.index(assignment)]
    expected_config.value.right = ast.Constant(relative_config)
    doc_call(expected).args[0] = ast.parse(new_expression, mode="eval").body
    require(
        ast.dump(expected, include_attributes=False)
        == ast.dump(ast.parse(candidate), include_attributes=False),
        "guard delta exceeds CONFIG and the one exact root AGENTS.md document predicate",
    )
    return candidate


def owner_payload(known_runtime, known_status, manifest, prior_files):
    raw = known_runtime.read_bytes()
    status = read(known_status)
    require(
        status.get("code") == 0
        and status.get("output_sha256", status.get("packet_sha256"))
        == hashlib.sha256(raw).hexdigest(),
        "known-worker baseline has no actual SSH0/hash binding",
    )
    derive = load_workflow(CAPTURE, CAPTURE_SHA, "continuity_reference_capture")
    workers = [item for item in derive.derive_workers(json.loads(raw)) if item["name"] != "tape"]
    require(len(workers) == 12, "exact public7/XV5 baseline required")
    paths, before_hashes = [], {}
    for row in prior_files:
        relative = row["path"]
        src = (
            "cache/" + relative.removeprefix(".cache/")
            if relative.startswith(".cache/")
            else "repo/" + relative
        )
        matches = [entry for entry in manifest["entries"] if entry["src"] == src]
        require(len(matches) == 1, "one original manifest destination required: " + relative)
        path = matches[0]["dst"]
        paths.append([Path(path).name, path, 4 * 1024 * 1024])
        before_hashes[Path(path).name] = row["sha256"]
    for relative in (".cache/venues/start-venues.sh", ".cache/venues/restart-venues.sh"):
        name = Path(relative).name
        paths.append([name, "/data/archive/" + name, 65536])
        before_hashes[name] = HELPERS[relative]
    require(
        len(paths) == len({row[0] for row in paths}) == 14, "closed fourteen payload names required"
    )
    require(sha(TEMPLATE) == TEMPLATE_SHA, "reviewed owner template changed")
    original = TEMPLATE.read_text(encoding="utf-8")
    bindings = {
        "known_workers": workers,
        "source_paths": paths,
        "evidence": {
            "known_runtime": binding(known_runtime),
            "known_status": binding(known_status),
        },
        "venues_before": {},
    }
    source = original.replace("BINDINGS = None", "BINDINGS = " + repr(bindings), 1)
    source = source.replace(
        "for name, limit in (('venues.py', 262144), ('start-venues.sh', 65536), ('restart-venues.sh', 65536)):",
        "for name, source_path, limit in BINDINGS['source_paths']:",
        1,
    )
    source = source.replace("snapshot(ROOT / name, limit)", "snapshot(Path(source_path), limit)", 1)
    tape = """tape_lock = Path('/data/tape/.lock')
try:
    tape_raw, tape_lock_meta = snapshot(tape_lock, 4096)
    tape_text = tape_raw.decode('ascii').strip()
    if not tape_text.isascii() or not tape_text.isdecimal() or not 1 < int(tape_text) < 2**31:
        raise ValueError('current tape lifetime lock does not contain a valid PID')
    tape_worker = process(int(tape_text), tape_lock)
except (OSError, ValueError, UnicodeError) as exc:
    tape_worker = error(exc)
    tape_lock_meta = error(exc)
"""
    source = source.replace("preservation = []\n", tape + "preservation = []\n", 1)
    source = source.replace(
        "'kind': 'VENUES_BOUNDED_READONLY_RUNTIME'", "'kind': 'CONTINUITY_OWNER_READONLY'", 1
    )
    source = source.replace(
        "'venues_enabled': enabled,",
        "'tape_worker': tape_worker, 'tape_lock': tape_lock_meta, 'known_role_slots': 14, 'venues_enabled': enabled,",
        1,
    )
    source = source.replace(
        "two resource owner slots and13known-worker preservation",
        "two venues resources, current tape owner and12public/XV preservation",
        1,
    )
    old_functions = [
        ast.dump(node, include_attributes=False)
        for node in ast.parse(original).body
        if isinstance(node, ast.FunctionDef)
    ]
    new_functions = [
        ast.dump(node, include_attributes=False)
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef)
    ]
    require(old_functions == new_functions, "original owner helper functions changed")
    return source.encode(), before_hashes


def write_new(area, name, value):
    raw = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + "\n").encode()
    path = area / name
    with path.open("xb") as stream:
        stream.write(raw)
    require(path.read_bytes() == raw, "candidate readback differs")
    return binding(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", type=Path, required=True)
    parser.add_argument("--merged-commit", required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--review-sha256", required=True)
    parser.add_argument("--known-runtime", type=Path, required=True)
    parser.add_argument("--known-ssh-status", type=Path, required=True)
    args = parser.parse_args()
    source_custody(
        args.merged_commit
    )  # All missing-GREEN/custody refusals precede candidate writes.
    area = args.area.resolve(strict=True)
    require(
        area.is_relative_to((CANON / ".cache/integration").resolve()),
        "release area must be owned canonical integration metadata",
    )
    guard_path = CANON / ".cache/sync-router/public_release_receipts.py"
    manifest_path = CANON / ".cache/sync-router/manifest.json"
    guard_raw, manifest_raw = guard_path.read_bytes(), manifest_path.read_bytes()
    guard_tree = ast.parse(guard_raw)
    _, previous_path = config_path(guard_tree)
    require(
        area != previous_path.parent,
        "new release must not overwrite the historical current release",
    )
    previous = read(previous_path)
    require(
        previous.get("status") == "ALL4_GREEN_SOURCE_REVIEW_CLOSED_AND_MERGED",
        "current previous release is not terminal",
    )
    guard = load_workflow(
        guard_path, hashlib.sha256(guard_raw).hexdigest(), "continuity_original_guard"
    )
    qualifications, receipts = qualify(guard)
    review_path = contained(args.review)
    review = read(review_path)
    require(
        sha(review_path) == args.review_sha256
        and review.get("head") == HEAD
        and review.get("status") == "CLOSED0_SOURCE_REVIEW_ONLY"
        and review.get("findings") == [],
        "source C0 review differs",
    )
    prior_files = previous["files"]
    require(
        len(prior_files) == len({row["path"] for row in prior_files}) == 12
        and {row["path"] for row in prior_files} == guard.PAYLOAD,
        "original complete twelve-file catalogue differs",
    )
    for row in prior_files:
        require(
            sha(CANON / row["path"]) == CHANGED.get(row["path"], row["sha256"]),
            "source changed outside exact two payloads",
        )
    require(
        all(sha(CANON / path) == expected for path, expected in HELPERS.items()),
        "unchanged restart/start helper differs",
    )
    manifest = json.loads(manifest_raw)
    require(
        manifest["auto_deploy"] is False and len(manifest["entries"]) == 21,
        "original manifest shape differs",
    )
    document = copy.deepcopy(manifest)
    selected = {row["name"]: row for row in document["entries"] if row["name"] in SELECTED}
    require(list(selected) == SELECTED, "original selected order differs")
    for name, relative in zip(SELECTED, CHANGED):
        entry = selected[name]
        require(
            entry["src"] == "repo/" + relative
            and entry["test"]
            == {
                "argv": ["{python}", "-I", "public_release_receipts.py"],
                "cwd": "cache/sync-router",
            },
            "official source/test contract differs",
        )
        entry["after"] = [
            "/data/recorder/venv/bin/python",
            "-I",
            "-c",
            "import hashlib,pathlib; p=pathlib.Path("
            + repr(entry["dst"])
            + "); b=p.read_bytes(); assert hashlib.sha256(b).hexdigest()=="
            + repr(CHANGED[relative])
            + "; compile(b,str(p),'exec')",
        ]
    require(
        selected["venues"]["restart"] == ["sh", "/data/archive/restart-venues.sh"],
        "original venues restarter differs",
    )
    selected["tape_recorder"]["restart"] = [
        "/data/recorder/venv/bin/python",
        "-I",
        "/data/recorder/restart_tape_recorder.py",
        "FRESH_TAPE_PID_REQUIRED",
    ]
    for old, new in zip(manifest["entries"], document["entries"]):
        require(old == new or old["name"] in SELECTED, "unselected entry changed")
    relative_config = (area / "qualified-release.json").relative_to(CANON).as_posix()
    candidate_guard = make_guard_candidate(guard_raw, relative_config)
    observer, before_hashes = owner_payload(
        args.known_runtime, args.known_ssh_status, manifest, prior_files
    )
    files = [
        {"path": row["path"], "sha256": CHANGED.get(row["path"], row["sha256"])}
        for row in prior_files
    ]
    pending = {
        "format": 1,
        "status": "PREPARED_ONLY_UNRUN_ALL4_ACTUAL_GREEN_AND_MERGED",
        "qualified_head": HEAD,
        "merged_commit": args.merged_commit,
        "qualifications": qualifications,
        "review": {"path": review_path.relative_to(CANON).as_posix(), "sha256": args.review_sha256},
        "files": files,
    }
    require(
        guard_path.read_bytes() == guard_raw and manifest_path.read_bytes() == manifest_raw,
        "current metadata moved during preparation",
    )
    proof = {
        "head": HEAD,
        "base": BASE,
        "merged_commit": args.merged_commit,
        "original_guard": {
            "path": str(guard_path),
            "bytes": len(guard_raw),
            "sha256": hashlib.sha256(guard_raw).hexdigest(),
        },
        "original_manifest": {
            "path": str(manifest_path),
            "bytes": len(manifest_raw),
            "sha256": hashlib.sha256(manifest_raw).hexdigest(),
        },
        "previous_release": binding(previous_path),
        "original_engine": binding(CANON / "scripts/sync_state.py"),
        "source_custody": "Original canonical clean main/exact committed source; no alternate materializer or guard relaxation",
        "actual_four_qualification_bindings": receipts,
        "source_review": binding(review_path),
        "selected_deploy_order": SELECTED,
        "unchanged_entries": 19,
        "unchanged_payloads": 10,
        "unchanged_helpers": [
            {"path": path, "sha256": expected} for path, expected in HELPERS.items()
        ],
        "owner_template": binding(TEMPLATE),
        "reference_capture": binding(CAPTURE),
        "owner_before_expected_sha256": before_hashes,
        "preparer": binding(Path(__file__)),
        "production_changed": False,
        "activation_executed": False,
    }
    for name in (
        "public_release_receipts.candidate.py",
        "manifest.candidate.json",
        "qualified-release.pending.json",
        "continuity-owner-observer.py",
        "metadata-candidate-proof.json",
    ):
        require(not (area / name).exists(), "preserve existing candidate metadata: " + name)
    proof["candidate_guard"] = write_new(
        area, "public_release_receipts.candidate.py", candidate_guard
    )
    proof["candidate_manifest"] = write_new(area, "manifest.candidate.json", document)
    proof["pending_release"] = write_new(area, "qualified-release.pending.json", pending)
    proof["owner_observer"] = write_new(area, "continuity-owner-observer.py", observer)
    write_new(area, "metadata-candidate-proof.json", proof)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
