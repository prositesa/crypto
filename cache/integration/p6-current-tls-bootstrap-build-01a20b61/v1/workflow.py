"""One original public bootstrap BUILD; no product import, install or native call."""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607, T201, SLF001 -- Original Gate metadata/build APIs; owned Git workflow.
import argparse
import base64
import csv
import fnmatch
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

sys.dont_write_bytecode = True
CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
WORK = CANON / ".claude/worktrees/p6-current-tls-bootstrap-build-01a20b61"
OUT = AREA / "artifacts"
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
PREFIX = "src/trader_safebox/"
DIST = "trader_safebox_bootstrap-0.dist-info/"
TOOLS = {".gitignore", "scripts/linux_gate.py", "scripts/deploy/build_sbox_bootstrap.py"}
MAX_FILE = 8 * 1024 * 1024
GIT_OID_LENGTH = 40
ZIP_UNIX_CREATOR = 3
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def require(value: object, reason: str) -> None:
    if not value:
        raise RuntimeError(reason)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*arguments: str, cwd: Path = WORK, data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-C", str(cwd), *arguments],
        input=data,
        check=True,
        capture_output=True,
        env=ENV,
    ).stdout


def write(name: str, raw: bytes) -> None:
    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(raw)


def dump(name: str, value: object) -> None:
    write(name, (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8"))


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "Original host tool unavailable")
    if spec is None or spec.loader is None:
        raise RuntimeError("Original host tool unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def ident(path: Path) -> dict[str, Any]:
    return {
        "head": git("rev-parse", "HEAD", cwd=path).decode().strip(),
        "tree": git("rev-parse", "HEAD^{tree}", cwd=path).decode().strip(),
        "status": git("status", "--porcelain", cwd=path).decode().splitlines(),
    }


def blocked(name: str) -> bool:
    return fnmatch.fnmatchcase(name.rsplit("/", 1)[-1].lower(), "bootstrap*.toml")


def registrations() -> list[Path]:
    return [
        Path(line[9:]).resolve()
        for line in git("worktree", "list", "--porcelain", cwd=CANON).decode().splitlines()
        if line.startswith("worktree ")
    ]


def require_owned_leaf(head: str) -> None:
    expected = CANON / ".claude/worktrees/p6-current-tls-bootstrap-build-01a20b61"
    require(WORK.resolve() == expected.resolve(), "Owned build path changed")
    require(WORK.resolve().is_relative_to((CANON / ".claude/worktrees").resolve()), "Build root")
    require(not WORK.is_symlink() and not WORK.is_junction(), "Build path redirected")
    registered = registrations()
    require(WORK.resolve() in registered, "Build registration absent")
    require(
        not any(p != WORK.resolve() and WORK.resolve() in p.parents for p in registered),
        "Nested work",
    )
    require(list(WORK.rglob(".git")) == [WORK / ".git"], "Nested Git metadata")
    gitdir = Path(git("rev-parse", "--absolute-git-dir").decode().strip())
    require(not (gitdir / "locked").exists(), "Build source lock retained")
    runs = gitdir / "receipt-runs"
    require(not runs.exists() or not any(runs.iterdir()), "Active source receipt retained")
    require(git("rev-parse", "--abbrev-ref", "HEAD").strip() == b"HEAD", "Detached source")
    require(ident(WORK)["head"] == head and not ident(WORK)["status"], "Clean exact source")


def verify_wheel(wheel: bytes, census: bytes, source: dict[str, bytes], package: set[str]) -> int:
    expected_census = {
        n.removeprefix("src/"): {"sha256": sha(source[n]), "size": len(source[n])}
        for n in sorted(package)
    }
    require(
        json.loads(census)
        == {
            "format": "trader.sbox-bootstrap-source.v1",
            "files": expected_census,
            "source_files": len(package),
            "source_bytes": sum(len(source[n]) for n in package),
        },
        "Original source census",
    )
    wheel_names = {n.removeprefix("src/") for n in package} | {
        DIST + n for n in ("METADATA", "WHEEL", "bootstrap-source.json", "RECORD")
    }
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        require(
            archive.testzip() is None
            and len(archive.namelist()) == len(wheel_names)
            and set(archive.namelist()) == wheel_names
            and archive.namelist() == sorted(wheel_names),
            "Wheel complete members/CRC",
        )
        for name in package:
            require(archive.read(name.removeprefix("src/")) == source[name], "Wheel package bytes")
        require(archive.read(DIST + "bootstrap-source.json") == census, "Wheel census bytes")
        record = list(csv.reader(io.StringIO(archive.read(DIST + "RECORD").decode("utf-8"))))
        require(
            len(record) == len(wheel_names) and {row[0] for row in record} == wheel_names,
            "Complete RECORD rows",
        )
        for name, digest, size in record:
            if name == DIST + "RECORD":
                require(not digest and not size, "RECORD self row")
                continue
            raw = archive.read(name)
            encoded = (
                base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode("ascii")
            )
            require(digest == "sha256=" + encoded and size == str(len(raw)), "RECORD source bytes")
        for info in archive.infolist():
            require(
                info.date_time == (1980, 1, 1, 0, 0, 0)
                and info.create_system == ZIP_UNIX_CREATOR
                and info.external_attr == 0o100444 << 16
                and info.compress_type == zipfile.ZIP_STORED,
                "Original deterministic member attributes",
            )
    dump(
        "wheel-member-proof.json",
        {
            "wheel_sha256": sha(wheel),
            "source_census_sha256": sha(census),
            "members": len(wheel_names),
            "RECORD_checked": len(record),
            "CRC": "GREEN",
            "package_members_byte_matched": len(package),
            "determinism": "Original fixed timestamps/mode/Unix/sorted bytes; no second build",
        },
    )
    return len(wheel_names)


def execute(binding: dict[str, Any]) -> int:  # noqa: PLR0915 -- One original build/census/archive lifetime.
    head, tree = binding["head"], binding["tree"]
    require(
        isinstance(head, str) and len(head) == GIT_OID_LENGTH,
        "UNBOUND source; no build or worktree",
    )
    require(isinstance(tree, str) and len(tree) == GIT_OID_LENGTH, "UNBOUND source tree")
    source_root = Path(binding["source"])
    before = ident(source_root)
    require(before == {"head": head, "tree": tree, "status": []}, "Actual clean joined head")
    require(
        WORK.resolve().is_relative_to((CANON / ".claude/worktrees").resolve())
        and not WORK.is_symlink()
        and not WORK.is_junction(),
        "Fresh owned build leaf redirected",
    )
    require(not OUT.exists() and not WORK.exists(), "Preserve prior build/output")
    require(WORK.resolve() not in registrations(), "Preserve registered build input")
    old_path, refs_path = Path(binding["old_build_inventory"]), Path(binding["approved_references"])
    old_raw, refs_raw = old_path.read_bytes(), refs_path.read_bytes()
    require(sha(old_raw) == binding["old_build_inventory_sha256"], "Historical inventory changed")
    require(sha(refs_raw) == binding["approved_references_sha256"], "Approved references changed")
    old, references = json.loads(old_raw), json.loads(refs_raw)
    producers = {name for name in old["build_selected"] if not name.startswith(PREFIX)}
    trusted = load("p6_tls_initial_original_gate", source_root / "scripts/linux_gate.py")
    git("worktree", "add", "--detach", "--no-checkout", str(WORK), head, cwd=CANON)
    git("read-tree", "HEAD")
    # Original public-name/OID filter acts BEFORE selected blob reads/materialization.
    rows = trusted._public_metadata_rows(git("ls-tree", "-r", "--full-tree", "-z", head))
    denied = frozenset(oid for name, _mode, oid in rows if blocked(name))
    safe = trusted._public_metadata_filter(
        rows, b"", denied_oids=trusted._PUBLIC_DENIED_OIDS | denied
    )
    initial = {name: (mode, oid) for name, mode, oid in safe}
    require(initial.keys() >= TOOLS, "Original public tools refused")
    git("sparse-checkout", "init", "--no-cone")
    git(
        "sparse-checkout",
        "set",
        "--no-cone",
        "--stdin",
        data="".join("/" + n + "\n" for n in sorted(TOOLS)).encode(),
    )
    git("restore", "--worktree", "--", ".gitignore")
    for name in TOOLS:
        raw = (WORK / name).read_bytes()
        blob = hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False
        ).hexdigest()
        require(blob == initial[name][1], "Original public tool blob mismatch")
    gate = load("p6_tls_current_original_gate", WORK / "scripts/linux_gate.py")
    vars(gate)["ROOT"] = WORK
    sealed = gate._public_source_metadata(omit_bootstrap=True)
    require(
        sealed.head == head and sealed.tree == tree and not ident(WORK)["status"],
        "Frozen public seal",
    )
    admitted = {name: (mode, oid) for name, mode, oid in sealed.public}
    source: dict[str, bytes] = {}

    def capture(name: str) -> bytes:
        require(name in admitted and not blocked(name), "Nonpublic selected name")
        gate._public_source_name(name)
        mode, oid = admitted[name]
        require(mode in {"100644", "100755"}, "Selected Git mode")
        raw: bytes = gate._role_git_bytes("cat-file", "blob", oid)
        blob = hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False
        ).hexdigest()
        require(len(raw) <= MAX_FILE and blob == oid, "Selected immutable blob")
        source[name] = raw
        return raw

    document = tomllib.loads(capture(MANIFEST).decode("utf-8"))
    package = {name for name in admitted if name.startswith(PREFIX)}
    names = {row["path"] for row in document["file"]} | {MANIFEST} | TOOLS | package | producers
    require(names <= admitted.keys(), "Complete current public manifest closure")
    for name in sorted(names - source.keys()):
        capture(name)
    require(
        gate._public_source_metadata(omit_bootstrap=True) == sealed, "Source drift after capture"
    )
    for name, expected in binding["expected_tls_source"].items():
        require(name in source and sha(source[name]) == expected, "TLS joined input mismatch")
    selected = {
        name: {
            "sha256": sha(raw),
            "size": len(raw),
            "git_blob": admitted[name][1],
            "mode": admitted[name][0],
        }
        for name, raw in sorted(source.items())
    }
    build_names = package | producers
    changes = {
        name: {"old": old["build_selected"].get(name), "current": selected.get(name)}
        for name in sorted(set(old["build_selected"]) | build_names)
        if old["build_selected"].get(name) != selected.get(name)
    }
    require(changes, "No changed build inputs; reuse original artifact instead")
    git(
        "sparse-checkout",
        "set",
        "--no-cone",
        "--stdin",
        data="".join("/" + n + "\n" for n in sorted(names)).encode(),
    )
    require_owned_leaf(head)
    for name, raw in source.items():
        require((WORK / name).read_bytes() == raw, "Materialized public input mismatch")
    builder = load(
        "p6_tls_original_bootstrap_builder", WORK / "scripts/deploy/build_sbox_bootstrap.py"
    )
    manifest, closure = builder._release_members(source)
    require(
        manifest == source[MANIFEST] and len(closure) == len(document["file"]) + 1,
        "Original full manifest validation",
    )
    lock = source["deps/locks/safebox.lock"]
    require(sha(lock) == references["lock_sha256"], "Locked dependency bytes changed")
    OUT.mkdir()
    dump(
        "source-before.json",
        {"carrier": before, "head": head, "tree": tree, "clean_detached": True},
    )
    dump(
        "source-input-inventory.json",
        {
            "head": head,
            "tree": tree,
            "selected": selected,
            "build_selected": {n: selected[n] for n in sorted(build_names)},
            "package_files": len(package),
            "package_bytes": sum(len(source[n]) for n in package),
            "manifest_file_rows": len(document["file"]),
            "lock_rows": len(document["lock"]),
            "complete_source_inputs": len(source),
            "public_filter_before_capture": True,
        },
    )
    dump(
        "changed-input-proof.json",
        {
            "historical_head": old["head"],
            "actual_head": head,
            "build_input_changes": changes,
            "distribution_calls_before": 0,
        },
    )
    approved = []
    for row in references["wheels"]:
        path = Path(row["source"])
        require(
            path.name == Path(row["artifact"]).name
            and not path.is_symlink()
            and not path.is_junction(),
            "Approved wheel path",
        )
        raw = path.read_bytes()
        require(
            sha(raw) == row["sha256"] and row["sha256"].encode() in lock,
            "Approved locked wheel bytes",
        )
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            require(archive.testzip() is None, "Approved dependency CRC")
        write(row["artifact"], raw)
        approved.append({**row, "bytes_verified_without_install_or_execution": True})
    dump(
        "approved-wheels.json", {"actual_head": head, "lock_sha256": sha(lock), "wheels": approved}
    )
    for name, raw in source.items():
        write("public-source/" + name, raw)
    require(
        gate._public_source_metadata(omit_bootstrap=True) == sealed
        and ident(source_root) == before,
        "Fresh pre-build source",
    )
    dump(
        "DISTRIBUTION-ATTEMPT.json",
        {
            "head": head,
            "distribution_calls_authorized": 1,
            "release_distribution_calls": 0,
            "builder_sha256": selected["scripts/deploy/build_sbox_bootstrap.py"]["sha256"],
        },
    )
    wheel, census = builder.distribution(source)
    write(builder.WHEEL_NAME, wheel)
    write("source.json", census)
    write("safebox.lock", lock)
    wheel_members = verify_wheel(wheel, census, source, package)
    require(
        gate._public_source_metadata(omit_bootstrap=True) == sealed
        and ident(source_root) == before,
        "Terminal source drift",
    )
    dump(
        "source-after.json",
        {
            "carrier": ident(source_root),
            "frozen": ident(WORK),
            "full_public_seal_before_after_equal": True,
        },
    )
    receipt = {
        "status": "PUBLIC_BOOTSTRAP_BUILD_ONLY",
        "source_head": head,
        "source_tree": tree,
        "distribution_calls": 1,
        "release_distribution_calls": 0,
        "product_execution": 0,
        "tests": 0,
        "native": 0,
        "SSH": 0,
        "network": 0,
        "wheel": builder.WHEEL_NAME,
        "wheel_sha256": sha(wheel),
        "source_census_sha256": sha(census),
        "safebox_lock_sha256": sha(lock),
        "public_package_files": len(package),
        "public_package_bytes": sum(len(source[n]) for n in package),
        "manifest_rows": len(document["file"]),
        "manifest_closure": len(closure),
        "build_inputs": len(build_names),
        "source_inputs": len(source),
        "wheel_members": wheel_members,
        "approved_wheels": len(approved),
        "image_release_deploy_approval": False,
    }
    dump("build-receipt.json", receipt)
    content = {p.relative_to(OUT).as_posix(): p.read_bytes() for p in OUT.rglob("*") if p.is_file()}
    archive_path = OUT / "PUBLIC-SOURCE-AND-BUILD.zip"
    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(content.items()):
            archive.writestr(name, raw)
    with zipfile.ZipFile(archive_path) as archive:
        require(
            archive.testzip() is None and len(archive.namelist()) == len(content),
            "Public build archive CRC",
        )
        require(
            all(archive.read(n) == raw for n, raw in content.items()), "Public build archive bytes"
        )
    require_owned_leaf(head)
    require(
        gate._public_source_metadata(omit_bootstrap=True) == sealed
        and ident(source_root) == before,
        "Final source boundary",
    )
    git("worktree", "remove", str(WORK), cwd=CANON)
    require(not WORK.exists(), "Owned detached build input retained")
    terminal = {
        **receipt,
        "status": "BUILD_ONLY_TERMINAL",
        "archive_sha256": sha(archive_path.read_bytes()),
        "archive_members_crc_and_bytes_verified": len(content),
        "owned_detached_build_worktree_removed": True,
    }
    dump("TERMINAL.json", terminal)
    print(json.dumps(terminal))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    binding = json.loads((AREA / "BINDINGS.json").read_text(encoding="utf-8"))
    if not args.execute:
        print(
            json.dumps(
                {"state": "HOLD_BUILD_NOT_EXECUTED", "head": binding["head"], "build_calls": 0}
            )
        )
        return 0
    return execute(binding)


if __name__ == "__main__":
    raise SystemExit(main())
