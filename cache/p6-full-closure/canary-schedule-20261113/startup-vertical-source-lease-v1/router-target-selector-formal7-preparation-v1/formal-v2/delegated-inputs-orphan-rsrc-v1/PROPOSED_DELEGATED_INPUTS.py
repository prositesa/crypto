"""PREPARED ONLY: finite provenance for the original Windows Ruff/Mypy delegates.

No package is imported or installed. Only the fixed venv, base-Python startup
candidates, frozen worktree configuration and canonical editable src are read.
This capture is not a standalone reader-C0 verdict or permission to run a gate.
"""
from pathlib import Path
import argparse
import base64
import csv
import hashlib
import importlib.util
import importlib.machinery
import io
import json
import marshal
import os
import re
import stat
import struct
import subprocess
import sys
import tomllib
import types

R = Path("C:/Users/NSDAA/CRYPTO")
P = Path(__file__).parent
V = R / ".venv"
SITE = V / "Lib/site-packages"
BASE = Path("C:/Python314")
DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
PACKAGES = ("mypy", "mypy_extensions", "typing_extensions", "librt", "ast_serialize", "pathspec",
            "pydantic", "pydantic_core", "typing_inspection", "annotated_types", "ruff",
            "setuptools", "pywin32")
CHANGED3 = ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate.py",
            "tests/unit/scaffold/test_linux_gate_router.py")
ENV_PATHS = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "PYTHONSAFEPATH",
             "MYPYPATH", "MYPY_CACHE_DIR", "MYPY_TEST_PREFIX", "MYPY_NUM_WORKERS", "MYPY_CONFIG_FILE_DIR",
             "MYPY_FORCE_UPPERCASE_BUILTINS", "RUFF_CACHE_DIR", "RUFF_OUTPUT_FORMAT", "XDG_CONFIG_HOME",
             "COVERAGE_PROCESS_START", "COVERAGE_PROCESS_CONFIG", "SETUPTOOLS_USE_DISTUTILS",
             "PYTHONPYCACHEPREFIX", "PYTHONNOUSERSITE")
EXPECTED_PTH = {"__editable__.trader_desktop-0.0.0.dev0.pth", "a1_coverage.pth", "distutils-precedence.pth", "pywin32.pth"}
MAX_PYC_BYTES = 16 * 1024 * 1024
IMPORT_SUFFIXES = (".py", ".pyi", ".pyc", ".pyd", ".dll", ".so", ".pyw")


def require(value, message):
    if not value:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def component(part):
    require(isinstance(part, str) and part and part.casefold() != "bootstrap.toml", "protected name before stat")
    require(part not in (".", "..") and not part.endswith((".", " ")) and "~" not in part
            and not any(char in part for char in '<>:"\\|?*') and all(ord(char) >= 32 for char in part), "ambiguous path component")
    reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
    reserved |= {prefix + str(i) for prefix in ("COM", "LPT") for i in range(1, 10)}
    require(part.split(".", 1)[0].upper() not in reserved, "Windows reserved path")
    return part


def record_path(named, *, site=None, root=None):
    """Normalize RECORD's legitimate ../../Scripts lexically, before any stat/resolve."""
    site = SITE if site is None else site
    root = V if root is None else root
    require(isinstance(named, str) and named and not named.startswith("/") and "\\" not in named, "invalid RECORD path")
    pieces = list(site.relative_to(root).parts)
    for part in named.split("/"):
        require(part and part.casefold() != "bootstrap.toml", "protected RECORD component before normalization")
        if part == ".":
            continue
        if part == "..":
            require(pieces, "RECORD escapes venv")
            pieces.pop()
        else:
            pieces.append(component(part))
    require(pieces, "RECORD is venv root")
    return root.joinpath(*pieces)


def metadata(path, root):
    relative = path.relative_to(root)
    require(all(part not in ("", ".", "..") for part in relative.parts), "path traversal")
    current = root
    info = current.lstat()
    require(stat.S_ISDIR(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400)
            and not stat.S_ISLNK(info.st_mode), "reparse or non-directory root")
    for index, part in enumerate(relative.parts):
        component(part)
        current /= part
        info = current.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse input")
        if index < len(relative.parts) - 1:
            require(stat.S_ISDIR(info.st_mode), "non-directory input ancestor")
    return info


def safe_file(path, root):
    info = metadata(path, root)
    require(stat.S_ISREG(info.st_mode), "nonregular input")
    data = path.read_bytes()
    after = metadata(path, root)
    require((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "input changed while read")
    return data


def absent(path, root):
    try:
        metadata(path, root)
    except FileNotFoundError:
        return True
    return False


def entries(folder, root):
    require(stat.S_ISDIR(metadata(folder, root).st_mode), "not a directory")
    result = []
    for entry in os.scandir(folder):
        component(entry.name)  # This branch precedes even nofollow stat.
        info = entry.stat(follow_symlinks=False)
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse directory entry")
        require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode), "unsupported directory entry")
        result.append((Path(entry.path), info))
    return result


def source_of_pyc(path):
    if path.parent.name == "__pycache__":
        match = re.fullmatch(r"(.+)\." + re.escape(sys.implementation.cache_tag) + r"(?:\.opt-([12]))?\.pyc", path.name)
        require(match is not None, "foreign or ambiguous pyc tag")
        return path.parent.parent / (match.group(1) + ".py"), int(match.group(2) or 0)
    require(path.suffix == ".pyc", "not a pyc")
    return path.with_suffix(".py"), 0


def require_source_filename(value, source, root):
    """Qualify spelling lexically; never resolve or open a code object's filename."""
    require(isinstance(value, str), "nontext code filename")
    named = Path(value.removeprefix("\\\\?\\"))
    boundary = Path(str(root).removeprefix("\\\\?\\"))
    require(named.is_absolute(), "relative code filename")
    try:
        relative = named.relative_to(boundary)
    except ValueError as error:
        raise RuntimeError("code filename outside authenticated root") from error
    parts = []
    for part in relative.parts:
        require(part.casefold() != "bootstrap.toml", "protected code filename")
        if part == "..":
            require(parts, "code filename escapes authenticated root")
            parts.pop()
        elif part != ".":
            parts.append(component(part))
    normalized = boundary.joinpath(*parts)
    expected = str(source).removeprefix("\\\\?\\")
    require(os.path.normcase(str(normalized)) == os.path.normcase(expected),
            "pyc source filename escapes authenticated source")


def authenticate_pyc(path, root, verified_sources):
    source, optimize = source_of_pyc(path)
    require(source in verified_sources, "pyc has no authenticated source")
    data = safe_file(path, root)
    require(16 <= len(data) <= MAX_PYC_BYTES and data[:4] == importlib.util.MAGIC_NUMBER, "unsupported pyc header")
    flags = struct.unpack("<I", data[4:8])[0]
    require(flags in (0, 1, 3), "unsupported pyc flags")
    source_data = safe_file(source, root)
    require(digest(source_data) == verified_sources[source], "pyc source changed")
    if flags & 1:
        require(data[8:16] == importlib.util.source_hash(source_data), "pyc source hash mismatch")
    else:
        modified, size = struct.unpack("<II", data[8:16])
        info = metadata(source, root)
        require(modified == int(info.st_mtime) & 0xFFFFFFFF and size == len(source_data), "pyc source metadata mismatch")
    try:
        code = marshal.loads(data[16:])
    except (EOFError, ValueError, TypeError) as error:
        raise RuntimeError("invalid pyc code payload") from error
    require(type(code) is types.CodeType, "pyc is not code")
    pending = [code]
    while pending:
        item = pending.pop()
        require_source_filename(item.co_filename, source, root)
        pending.extend(value for value in item.co_consts if type(value) is types.CodeType)
    expected = compile(source_data, code.co_filename, "exec", dont_inherit=True, optimize=optimize)
    require(code == expected, "pyc compiled body differs from authenticated source")
    return {"sha256": digest(data), "source_sha256": digest(source_data), "mode": "hash" if flags & 1 else "timestamp", "optimize": optimize}


CPYTHON_SOURCE_LOADER_SHA256 = "3562b2fe92d20c72c29d21614c354703989974cb9cd867b57c56d2f0484c0dd9"


def qualify_editable_pyc(path, root, verified_sources, loader_sha256):
    """Only stale timestamp-tagged caches can avoid reading their inactive body.

    The pinned SourceLoader validates timestamp/size before _compile_bytecode.
    Legacy, valid-header, hash-mode and unknown caches retain strict auth.
    """
    require(loader_sha256 == CPYTHON_SOURCE_LOADER_SHA256, "unqualified CPython source loader")
    if path.parent.name != "__pycache__":
        return authenticate_pyc(path, root, verified_sources)
    source, optimize = source_of_pyc(path)
    if source not in verified_sources:
        # Normal FileFinder tries .py/.pyw and legacy .pyc, never the tagged
        # __pycache__ entry itself. Check every actual Windows source suffix:
        # .py absence alone is insufficient because .pyw shares the cache name.
        require(tuple(importlib.machinery.SOURCE_SUFFIXES) == (".py", ".pyw"),
                "unqualified SourceFileLoader suffixes")
        candidates = [source.with_suffix(suffix) for suffix in importlib.machinery.SOURCE_SUFFIXES]
        require(all(absent(candidate, root) for candidate in candidates),
                "present source candidate lacks authentication")
        info = metadata(path, root)
        require(stat.S_ISREG(info.st_mode), "nonregular orphan bytecode")
        return {"status": "ORPHAN_TAGGED_INACTIVE", "source_candidates_absent": [
                    candidate.relative_to(root).as_posix() for candidate in candidates],
                "source_suffixes": list(importlib.machinery.SOURCE_SUFFIXES),
                "cache_size": info.st_size, "cache_mtime_ns": info.st_mtime_ns,
                "bytecode_payload_read": False, "source_loader_sha256": loader_sha256}
    info = metadata(path, root)
    require(stat.S_ISREG(info.st_mode), "nonregular editable bytecode")
    with path.open("rb") as stream:
        header = stream.read(16)
    after = metadata(path, root)
    require((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "editable cache changed during header read")
    if len(header) == 16 and header[:4] == importlib.util.MAGIC_NUMBER and struct.unpack("<I", header[4:8])[0] == 0:
        source_data = safe_file(source, root)
        require(digest(source_data) == verified_sources[source], "editable source changed")
        source_info = metadata(source, root)
        old_mtime, old_size = struct.unpack("<II", header[8:16])
        current_mtime = int(source_info.st_mtime) & 0xFFFFFFFF
        current_size = len(source_data) & 0xFFFFFFFF
        if old_mtime != current_mtime or old_size != current_size:
            return {"status": "STALE_INACTIVE", "mode": "timestamp", "optimize": optimize,
                    "header_sha256": digest(header), "header_mtime": old_mtime, "header_size": old_size,
                    "current_source_mtime": current_mtime, "current_source_size": current_size,
                    "source_sha256": verified_sources[source], "bytecode_payload_read": False,
                    "source_loader_sha256": loader_sha256}
    return authenticate_pyc(path, root, verified_sources)


def qualify_editable_caches(pycs, root, verified_sources, loader_sha256, checkpoint):
    component(checkpoint.name)
    require(checkpoint.is_absolute() and checkpoint.is_relative_to(P), "unowned editable-cache checkpoint")
    require(stat.S_ISDIR(metadata(checkpoint.parent, P).st_mode), "editable-cache checkpoint parent")
    stream = checkpoint.open("xb")
    sequence, active, failure = 0, None, None
    result = {}
    def emit(kind, data):
        nonlocal sequence
        sequence += 1
        raw = (json.dumps({"sequence": sequence, "kind": kind, "data": data}, sort_keys=True) + "\n").encode("utf-8")
        require(stream.write(raw) == len(raw), "short editable-cache checkpoint write")
        stream.flush()
        os.fsync(stream.fileno())
    try:
        source_facts = {path.relative_to(root).as_posix(): sha for path, sha in verified_sources.items()}
        emit("BEGIN", {"helper_sha256": digest(Path(__file__).read_bytes()), "loader_sha256": loader_sha256,
                       "source_facts_sha256": digest(json.dumps(source_facts, sort_keys=True).encode("utf-8")),
                       "cache_count": len(pycs), "scope": "EDITABLE_CACHE_CLASSIFICATION_NOT_FULL_CAPTURE"})
        for path in sorted(pycs):
            active = path.relative_to(root).as_posix()
            result[active] = qualify_editable_pyc(path, root, verified_sources, loader_sha256)
            emit("EDITABLE_CACHE_COMPLETE", {"path": active, "proof": result[active]})
        emit("EDITABLE_CACHE_COMPLETE_ALL", {"count": len(result)})
        return result
    except BaseException as error:
        failure = error
        try:
            emit("ERROR", {"path": active, "type": type(error).__name__, "message": str(error)})
        except BaseException as checkpoint_error:
            error.add_note("Editable-cache checkpoint error: " + type(checkpoint_error).__name__)
        raise
    finally:
        try:
            stream.close()
        except BaseException as close_error:
            if failure is not None:
                failure.add_note("Editable-cache checkpoint close error: " + type(close_error).__name__)
            else:
                raise


def git(tree, *args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(tree), *args],
                                   env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})


def src_rows(tree):
    raw = git(tree, "ls-tree", "-r", "-z", "HEAD", "--", "src/")
    require(raw and raw.endswith(b"\0"), "incomplete src metadata")
    result, folded = {}, set()
    for entry in raw[:-1].split(b"\0"):
        header, named = entry.split(b"\t", 1)
        mode, kind, oid = header.decode("ascii").split()
        name = named.decode("utf-8")
        require(mode in ("100644", "100755") and kind == "blob" and re.fullmatch(r"[0-9a-f]{40}", oid) and oid != DENIED, "protected src metadata")
        require(name.startswith("src/"), "src prefix mismatch")
        for part in name.split("/"):
            component(part)
        require(name not in result and name.casefold() not in folded, "ambiguous src name")
        result[name] = oid
        folded.add(name.casefold())
    return result


def qualify_config(work):
    for name in ("mypy.ini", ".mypy.ini", "ruff.toml", ".ruff.toml", "pybuilddir.txt"):
        require(absent(work / name, work), "unexpected root configuration")
    raw = safe_file(work / "pyproject.toml", work)
    parsed = tomllib.loads(raw.decode("utf-8"))
    tool = parsed.get("tool", {})
    mypy, ruff = tool.get("mypy", {}), tool.get("ruff", {})
    require(mypy.get("plugins") == ["pydantic.mypy"] and mypy.get("mypy_path") == "src"
            and mypy.get("cache_dir") == ".cache/mypy" and mypy.get("platform") == "linux"
            and mypy.get("exclude_gitignore", False) is False
            and mypy.get("python_executable") is None and mypy.get("custom_typeshed_dir") is None,
            "Mypy config changes delegated readers")
    require(ruff.get("cache-dir") == ".cache/ruff" and ruff.get("src") == ["src", "tests", "scripts", "tools"]
            and ruff.get("extend") is None, "Ruff config changes delegated readers")
    ancestors = set()
    for named in CHANGED3:
        parent = Path(named).parent
        while parent != Path("."):
            ancestors.add(parent)
            parent = parent.parent
    for parent in sorted(ancestors):
        for name in ("pyproject.toml", "ruff.toml", ".ruff.toml"):
            require(absent(work / parent / name, work), "closer Ruff config")
    return {"sha256": digest(raw), "mypy": mypy, "ruff": ruff,
            "pydantic_mypy": tool.get("pydantic-mypy", {}), "closer_config_ancestors": [str(path) for path in sorted(ancestors)]}


def startup_absence(roots):
    observed = {}
    for root, boundary in roots:
        if absent(root, boundary):
            observed[str(root)] = "ROOT_ABSENT"
            continue
        names = {path.name for path, _ in entries(root, boundary)}
        matches = sorted(name for name in names if any(name == base or name.startswith(base + ".")
                         for base in ("sitecustomize", "usercustomize")))
        require(not matches, "unexpected named startup module/package")
        cache = root / "__pycache__"
        if not absent(cache, boundary):
            cached = [path.name for path, _ in entries(cache, boundary)
                      if path.name.startswith(("sitecustomize.", "usercustomize."))]
            require(not cached, "unexpected cached startup module")
        observed[str(root)] = "ALL_SOURCE_BYTECODE_EXTENSION_PACKAGE_FORMS_ABSENT"
    return observed


class PackageProgress:
    """Append-only bounded facts. A partial journal is never capture acceptance."""
    def __init__(self, path, record_manifest):
        self.path = path
        self.sequence = 0
        component(path.name)
        require(path.is_absolute() and path.is_relative_to(P) and ".." not in path.relative_to(P).parts,
                "unowned package checkpoint")
        require(stat.S_ISDIR(metadata(path.parent, P).st_mode), "checkpoint parent")
        self.stream = path.open("xb")
        try:
            self.emit("BEGIN", {"helper_sha256": digest(Path(__file__).read_bytes()),
                                "record_manifest": record_manifest,
                                "scope": "STATIC_PACKAGE_FACTS_NOT_CAPTURE_ACCEPTANCE"})
        except BaseException as error:
            try:
                self.stream.close()
            except BaseException as close_error:
                error.add_note("Checkpoint close error: " + type(close_error).__name__)
            raise

    def emit(self, kind, data):
        self.sequence += 1
        raw = (json.dumps({"sequence": self.sequence, "kind": kind, "data": data},
                         sort_keys=True) + "\n").encode("utf-8")
        require(self.stream.write(raw) == len(raw), "short checkpoint write")
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def close(self):
        self.stream.close()


def checkpoint_package_candidates(path):
    """Return already captured bounded facts, not permission to skip current input proof.

    The owner must qualify the same frozen toolchain generation before reusing
    these facts. This function never treats metadata equality as content proof.
    """
    raw = safe_file(path, P)
    lines = raw.splitlines(keepends=True)
    truncated_tail = bool(lines and not lines[-1].endswith(b"\n"))
    if truncated_tail:
        lines = lines[:-1]
    frames = [json.loads(line) for line in lines]
    require(frames and frames[0]["kind"] == "BEGIN", "checkpoint missing BEGIN")
    require([frame["sequence"] for frame in frames] == list(range(1, len(frames) + 1)), "checkpoint sequence")
    packages = {}
    for frame in frames:
        if frame["kind"] == "STATIC_PACKAGE_COMPLETE":
            item = frame["data"]
            require(item["distribution"] not in packages, "duplicate package checkpoint")
            packages[item["distribution"]] = item
    return {"status": "CANDIDATE_FACTS_REQUIRE_SAME_FROZEN_INPUT_QUALIFICATION",
            "begin": frames[0]["data"], "packages": packages,
            "terminal": frames[-1]["kind"], "truncated_tail": truncated_tail, "source_sha256": digest(raw)}


def bytecode_source_metadata(path):
    if path.parent.name != "__pycache__":
        require(path.suffix == ".pyc", "not bytecode")
        return path.with_suffix(".py"), True, False
    match = re.fullmatch(r"(.+)\.(cpython-[0-9]+)(?:\.opt-[0-9]+|-pytest-[A-Za-z0-9_.-]+)?\.pyc", path.name)
    require(match is not None, "unknown tagged bytecode name")
    source = path.parent.parent / (match.group(1) + ".py")
    normal = re.fullmatch(r"(.+)\." + re.escape(sys.implementation.cache_tag) + r"(?:\.opt-[12])?\.pyc", path.name) is not None
    return source, normal, True


def classify_bytecode(path, owners, selected_infos, namespace_dirs, module_names):
    source, normal, tagged = bytecode_source_metadata(path)
    source_owners = set(owners.get(source, ()))
    # Only SITE is a Python search root here. The recorded Scripts utilities are
    # outside actual -m mypy's F/base/SITE/pth roots; ownership is not execution.
    selected = (source.is_relative_to(SITE) and bool(source_owners & selected_infos)) or any(path.is_relative_to(root) for root in namespace_dirs)
    if not source.is_relative_to(SITE):
        require(source.is_relative_to(V / "Scripts"), "unqualified non-SITE bytecode")
        require(not any(source.is_relative_to(root) for root in namespace_dirs), "Scripts unexpectedly enters import roots")
    if source.parent == SITE and source.stem in module_names:
        selected = True
    if selected:
        require(normal and bool(source_owners & selected_infos), "selected bytecode has no authenticated normal source")
        return "EXECUTED_NAMESPACE", source, source_owners
    require(tagged and source_owners, "unowned or legacy bytecode outside selected namespace")
    return "OUTSIDE_EXECUTED_NAMESPACE", source, source_owners


def load_resume(contract_path, expected_sha, work):
    """The reviewed immutable-input lease, not metadata equality, admits reuse."""
    raw = safe_file(contract_path, P)
    require(digest(raw) == expected_sha, "resume contract identity")
    contract = json.loads(raw)
    expected = {
        "schema": "DELEGATED_INPUTS_RESUME_V1",
        "status": "REVIEWED_IMMUTABLE_INPUT_REUSE",
        "source_head": "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3",
        "source_tree": "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823",
        "source_count": 2487,
        "prior_helper_sha256": "db9c85b3ef8fb0729a5ba19119afabe0e89552caec200a12709b3eb7cae766f6",
        "journal_sha256": "5ed155fd89c0c23bbb037d9fc2808bfd9fe9fa7333b9fb9f0bda85adb415a149",
        "journal_frames": 4075,
        "static_packages": 61,
        "executed_bytecode": 1160,
        "outside_bytecode": 2852,
        "rsrc_and_venv_nonbytecode_unchanged_since_prior_capture": True,
        "no_intervening_package_install_or_record_mutation": True,
        "actual_mypy_argv": [str(V / "Scripts/python.exe"), "-m", "mypy", "--strict", *CHANGED3],
        "actual_mypy_cwd": str(work),
        "scripts_not_on_python_import_path": True,
    }
    require(all(contract.get(key) == value for key, value in expected.items()), "resume contract scope/lease")
    require(isinstance(contract.get("lease_evidence_sha256"), str)
            and re.fullmatch(r"[0-9a-f]{64}", contract["lease_evidence_sha256"]), "missing reviewed lease evidence")
    require(contract.get("helper_sha256") == digest(Path(__file__).read_bytes()), "resume helper identity")
    require(git(work, "rev-parse", "HEAD").decode().strip() == contract["source_head"]
            and git(work, "rev-parse", "HEAD^{tree}").decode().strip() == contract["source_tree"], "resume frozen source identity")
    journal = P / "source-cut-v1/INPUT_BEFORE2.package-progress.jsonl"
    raw = safe_file(journal, P)
    require(digest(raw) == contract["journal_sha256"] and raw.endswith(b"\n"), "resume journal identity/completeness")
    frames = [json.loads(line) for line in raw.splitlines()]
    require(len(frames) == contract["journal_frames"]
            and [frame["sequence"] for frame in frames] == list(range(1, len(frames) + 1)), "resume journal sequence")
    require(frames[0]["kind"] == "BEGIN" and frames[0]["data"]["helper_sha256"] == contract["prior_helper_sha256"], "resume journal origin")
    require(frames[-1] == {"sequence": 4075, "kind": "ERROR", "data": {
        "stage": "BYTECODE_EXECUTION_CLASSIFICATION", "path": "Scripts/__pycache__/pywin32_postinstall.cpython-314.pyc",
        "type": "RuntimeError", "message": "pyc source filename escapes authenticated source"}}, "unexpected prior failure")
    packages, compiled, outside = {}, {}, {}
    for frame in frames[1:-1]:
        kind, item = frame["kind"], frame["data"]
        require(kind in ("STATIC_PACKAGE_COMPLETE", "EXECUTED_BYTECODE_COMPLETE", "OUTSIDE_EXECUTED_NAMESPACE"), "unknown resume frame")
        target, key = ((packages, "distribution") if kind == "STATIC_PACKAGE_COMPLETE" else
                       (compiled, "path") if kind == "EXECUTED_BYTECODE_COMPLETE" else (outside, "path"))
        require(item[key] not in target, "duplicate resume fact")
        target[item[key]] = {name: value for name, value in item.items() if name != key}
    require((len(packages), len(compiled), len(outside)) == (61, 1160, 2852)
            and not (set(compiled) & set(outside)), "resume fact counts")
    return {"contract_sha256": expected_sha, "contract": contract, "manifest": frames[0]["data"]["record_manifest"],
            "packages": packages, "compiled": compiled, "outside": outside}


def reuse_static(name, record, resume, verified):
    saved = resume["packages"].get(name)
    require(saved is not None and saved["record_sha256"] == record["record_sha256"], "resume static RECORD identity")
    expected_names = {path.relative_to(V).as_posix() for path, _, _ in record["rows"]}
    require(set(saved["files"]) == expected_names, "resume static path set")
    for path, encoded, size in record["rows"]:
        fact = saved["files"][path.relative_to(V).as_posix()]
        if path.suffix == ".pyc":
            require(fact == {"kind": "BYTECODE_CLASSIFICATION_PENDING", "record_digest": encoded, "record_size": size}, "resume pending bytecode declaration")
        elif not encoded:
            require(path == SITE / name / "RECORD" and fact == {"sha256": record["record_sha256"], "kind": "OWN_RECORD_SELF"}, "resume RECORD self")
        else:
            algorithm, expected = encoded.split("=", 1)
            require(algorithm == "sha256" and re.fullmatch(r"[0-9a-f]{64}", fact.get("sha256", ""))
                    and fact.get("kind") == "RECORD_HASHED" and size.isdigit(), "resume static digest form")
            actual = base64.urlsafe_b64encode(bytes.fromhex(fact["sha256"])).rstrip(b"=").decode("ascii")
            require(actual == expected and metadata(path, V).st_size == int(size), "resume static declaration/current size")
            require(path not in verified or verified[path] == fact["sha256"], "resume conflicting static digest")
            verified[path] = fact["sha256"]
    return saved


def input_metadata_stamp(owners):
    # A current before/after mutation fence supplements the explicit prior lease.
    return {path.relative_to(V).as_posix(): (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
            for path in sorted(owners) for info in (metadata(path, V),)}


def distribution_capture(candidates, checkpoint_path=None, resume=None):
    """All installed static inputs; bytecode execution proof only for the fixed13."""
    result, verified, records, owners, roots, deferred = {}, {}, {}, {}, set(), set()
    progress = None
    stage, active = "RECORD_METADATA", None
    failure = None
    try:
        infos = [path for path, info in candidates if stat.S_ISDIR(info.st_mode) and path.name.endswith(".dist-info")]
        selected_infos = set()
        for prefix in PACKAGES:
            matches = [info.name for info in infos if info.name.startswith(prefix + "-")]
            require(len(matches) == 1, "ambiguous selected distribution: " + prefix)
            selected_infos.add(matches[0])
        declarations = {}
        for info in sorted(infos):
            active = info.name
            record_raw = safe_file(info / "RECORD", V)
            rows, seen = [], set()
            for values in csv.reader(io.StringIO(record_raw.decode("utf-8"))):
                require(len(values) == 3, "malformed RECORD row")
                named, encoded, size = values
                path = record_path(named)
                require(path not in seen, "duplicate RECORD path")
                seen.add(path)
                metadata(path, V)
                declaration = (encoded, size)
                require(path not in declarations or declarations[path] == declaration, "conflicting installed RECORD owners")
                declarations[path] = declaration
                owners.setdefault(path, set()).add(info.name)
                rows.append((path, encoded, size))
                if path.suffix == ".pyc":
                    deferred.add(path)
                if path.is_relative_to(SITE):
                    roots.add(SITE / path.relative_to(SITE).parts[0])
            records[info.name] = {"record_sha256": digest(record_raw), "rows": rows}
        manifest = {name: {"record_sha256": record["record_sha256"], "rows": len(record["rows"])}
                    for name, record in records.items()}
        if resume is not None:
            require(manifest == resume["manifest"] and set(records) == set(resume["packages"]), "resume current RECORD context changed")
        before_metadata = input_metadata_stamp(owners)
        if checkpoint_path is not None:
            progress = PackageProgress(checkpoint_path, manifest)
            if resume is not None:
                progress.emit("RESUME_SOURCE", {"contract_sha256": resume["contract_sha256"],
                              "prior_journal_sha256": resume["contract"]["journal_sha256"],
                              "prior_frames": resume["contract"]["journal_frames"]})
        selected_paths = {path for path, who in owners.items() if who & selected_infos}
        namespace_dirs, module_names = set(), set()
        for path in selected_paths:
            if not path.is_relative_to(SITE):
                continue
            top = SITE / path.relative_to(SITE).parts[0]
            if top.name == "__pycache__" or top.name.endswith(".dist-info"):
                continue
            if stat.S_ISDIR(metadata(top, V).st_mode):
                namespace_dirs.add(top)
                module_names.add(top.name)
            else:
                module_names.add(top.name.split(".", 1)[0])
        stage = "STATIC_PACKAGE_INTEGRITY"
        for name, record in records.items():
            active = name
            if resume is not None:
                result[name] = reuse_static(name, record, resume, verified)
                if progress is not None:
                    progress.emit("STATIC_PACKAGE_REUSED", {"distribution": name, **result[name]})
                continue
            rows = {}
            for path, encoded, size in record["rows"]:
                relative = path.relative_to(V).as_posix()
                if path.suffix == ".pyc":
                    rows[relative] = {"kind": "BYTECODE_CLASSIFICATION_PENDING", "record_digest": encoded, "record_size": size}
                    continue
                if not encoded:
                    require(path == SITE / name / "RECORD", "unhashed static installed input")
                    rows[relative] = {"sha256": record["record_sha256"], "kind": "OWN_RECORD_SELF"}
                    continue
                algorithm, expected = encoded.split("=", 1)
                require(algorithm == "sha256" and re.fullmatch(r"\d+", size) is not None, "unsupported installed digest/size")
                if path not in verified:
                    data = safe_file(path, V)
                    actual = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
                    require(actual == expected and len(data) == int(size), "installed RECORD mismatch: " + relative)
                    verified[path] = digest(data)
                rows[relative] = {"sha256": verified[path], "kind": "RECORD_HASHED"}
            result[name] = {"record_sha256": record["record_sha256"], "files": rows}
            if progress is not None:
                progress.emit("STATIC_PACKAGE_COMPLETE", {"distribution": name, **result[name]})
        stage, active = "NAMESPACE_CENSUS", None
        known = set(owners)
        shared = SITE / "__pycache__"
        if not absent(shared, V):
            roots.add(shared)
        stack = list(roots)
        while stack:
            path = stack.pop()
            mode = metadata(path, V).st_mode
            if stat.S_ISDIR(mode):
                stack.extend(child for child, _ in entries(path, V))
            elif path.suffix == ".pyc":
                deferred.add(path)
            else:
                require(path in known, "unrecorded installed static input")
        known_top = roots | {shared}
        require(all(path in known_top for path, _ in candidates), "unrecorded top-level installed input")
        compiled, outside = {}, {}
        stage = "BYTECODE_EXECUTION_CLASSIFICATION"
        selected_cache_paths = {path for path in deferred
                                if classify_bytecode(path, owners, selected_infos, namespace_dirs, module_names)[0] == "EXECUTED_NAMESPACE"}
        selected_cache_metadata_before = input_metadata_stamp(selected_cache_paths)
        if resume is not None:
            require(set(resume["compiled"]) | set(resume["outside"]) <= {path.relative_to(V).as_posix() for path in deferred}, "resume bytecode missing from current census")
        for path in sorted(deferred):
            active = path.relative_to(V).as_posix()
            category, source, source_owners = classify_bytecode(path, owners, selected_infos, namespace_dirs, module_names)
            if category == "OUTSIDE_EXECUTED_NAMESPACE":
                require(source in verified, "outside bytecode source integrity absent")
                outside[active] = {"status": category, "source": source.relative_to(V).as_posix(),
                                   "source_owners": sorted(source_owners), "source_sha256": verified[source],
                                   "bytecode_body_read": False}
                if progress is not None:
                    progress.emit("OUTSIDE_EXECUTED_NAMESPACE", {"path": active, **outside[active]})
                continue
            if resume is not None and active in resume["compiled"]:
                proof = resume["compiled"][active]
                require(proof.get("source_sha256") == verified.get(source)
                        and re.fullmatch(r"[0-9a-f]{64}", proof.get("sha256", ""))
                        and proof.get("mode") in ("hash", "timestamp") and proof.get("optimize") in (0, 1, 2), "resume bytecode proof/source identity")
                # Python may have created/refreshed caches since the first capture.
                # Reuse only the exact old bytes; authenticate each changed cache anew.
                if digest(safe_file(path, V)) == proof["sha256"]:
                    reused = True
                else:
                    proof = authenticate_pyc(path, V, verified)
                    reused = False
            else:
                require(resume is None or active not in resume["outside"], "previously outside bytecode now enters execution namespace")
                proof = authenticate_pyc(path, V, verified)
                reused = False
            for info_name in owners.get(path, ()):
                encoded, size = declarations[path]
                if encoded:
                    algorithm, expected = encoded.split("=", 1)
                    actual = base64.urlsafe_b64encode(bytes.fromhex(proof["sha256"])).rstrip(b"=").decode("ascii")
                    require(algorithm == "sha256" and actual == expected and metadata(path, V).st_size == int(size), "selected bytecode RECORD mismatch")
            compiled[active] = proof
            if progress is not None:
                progress.emit("EXECUTED_BYTECODE_REUSED" if reused else "EXECUTED_BYTECODE_COMPLETE", {"path": active, **proof})
        require(input_metadata_stamp(owners) == before_metadata, "installed metadata drift during resume/capture")
        require(input_metadata_stamp(selected_cache_paths) == selected_cache_metadata_before,
                "selected cached bytecode metadata drift during resume/capture")
        namespace = {"selected_distributions": sorted(selected_infos), "outside_executed_namespace": outside,
                     "all_static_distributions": sorted(records)}
        if progress is not None:
            progress.emit("DISTRIBUTION_COMPLETE_CAPTURE_REMAINING", {"static_packages": len(result),
                          "selected_bytecode": len(compiled), "outside_bytecode": len(outside)})
        return result, compiled, namespace
    except BaseException as error:
        failure = error
        if progress is not None:
            try:
                progress.emit("ERROR", {"stage": stage, "path": active, "type": type(error).__name__, "message": str(error)})
            except BaseException as checkpoint_error:
                error.add_note("Checkpoint error: " + type(checkpoint_error).__name__)
        raise
    finally:
        if progress is not None:
            try:
                progress.close()
            except BaseException as close_error:
                if failure is not None:
                    failure.add_note("Checkpoint close error: " + type(close_error).__name__)
                else:
                    raise


def optional_orjson(candidates):
    present = [path.name for path, _ in candidates if path.name == "orjson" or path.name.startswith(("orjson.", "orjson-"))]
    require(not present, "optional orjson is present but unqualified")
    return "ABSENT"


def capture(work, output, resume=None, completed_distribution=None):
    require(work.is_absolute() and work.parent == R / ".claude/worktrees", "unowned frozen worktree")
    component(work.name)
    require(output.is_absolute() and output.is_relative_to(P) and ".." not in output.relative_to(P).parts, "unowned evidence output")
    environment = {name: bool(os.environ.get(name)) for name in ENV_PATHS}
    require(not any(environment.values()), "external path/startup environment present")
    cfg = safe_file(V / "pyvenv.cfg", V).decode("utf-8")
    fields = dict(line.split(" = ", 1) for line in cfg.splitlines() if " = " in line)
    require(fields.get("include-system-site-packages") == "false" and fields.get("home", "").replace("\\", "/") == BASE.as_posix(), "unexpected venv base")
    result = {"status": "FINITE_DELEGATION_INPUTS_CAPTURED_NOT_STANDALONE_READER_C0",
              "python": sys.version, "environment_nonempty": environment,
              "venv_cfg_sha256": digest(cfg.encode("utf-8")), "packages": {}, "startup": {}, "src": {}}
    for file in ("Scripts/python.exe", "Scripts/ruff.exe"):
        result["startup"][file] = digest(safe_file(V / file, V))
    candidates = entries(SITE, V)
    require({path.name for path, _ in candidates if path.suffix == ".pth"} == EXPECTED_PTH, "unexpected startup pth")
    for name in sorted(EXPECTED_PTH):
        result["startup"][name] = digest(safe_file(SITE / name, V))
    require(safe_file(SITE / "__editable__.trader_desktop-0.0.0.dev0.pth", V).decode("utf-8").strip().replace("\\", "/") == R.as_posix() + "/src", "editable source moved")
    result["optional_orjson"] = optional_orjson(candidates)
    if completed_distribution is None:
        result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"), resume=resume)
    else:
        require(resume is None, "two distribution admission paths")
        result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = completed_distribution
        result["distribution_reuse"] = "REVIEWED_COMPLETED_JOURNAL_TAIL_ONLY"
    if resume is not None:
        result["reuse"] = {"contract_sha256": resume["contract_sha256"],
                           "prior_journal_sha256": resume["contract"]["journal_sha256"],
                           "static_packages": len(resume["packages"]),
                           "prior_compiled_facts": len(resume["compiled"]),
                           "current_compiled_facts": len(result["compiled_caches"])}
    result["configuration"] = qualify_config(work)
    roots = [(work, work), (V, V), (BASE, BASE), (SITE, V), (SITE / "win32", V), (SITE / "win32/lib", V),
             (SITE / "pythonwin", V), (V / "Scripts", V), (BASE / "Lib", BASE),
             (BASE / "DLLs", BASE), (R / "src", R)]
    result["startup_absence"] = startup_absence(roots)
    for boundary, named in ((BASE, "python314.zip"), (BASE, "python314._pth"), (BASE, "python._pth"),
                            (V, "Scripts/python314._pth"), (V, "Scripts/python._pth")):
        require(absent(boundary / named, boundary), "unqualified startup archive/path override")
    actual, frozen = src_rows(R), src_rows(work)
    require(actual == frozen, "canonical editable source differs from frozen source")
    verified_src = {}
    for name, oid in actual.items():
        data = safe_file(R / name, R)
        require(hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == oid, "canonical source physical drift")
        verified_src[R / name] = digest(data)
        result["src"][name] = digest(data)
    stack, pycs = [R / "src"], set()
    while stack:
        folder = stack.pop()
        for path, info in entries(folder, R):
            if stat.S_ISDIR(info.st_mode):
                stack.append(path)
            elif path.suffix == ".pyc":
                pycs.add(path)
            elif path.suffix in IMPORT_SUFFIXES or path.name == "py.typed":
                require(path in verified_src, "untracked editable import input")
    loader_sha256 = digest(safe_file(BASE / "Lib/importlib/_bootstrap_external.py", BASE))
    require(loader_sha256 == CPYTHON_SOURCE_LOADER_SHA256, "CPython source loader drift")
    result["editable_source_loader_sha256"] = loader_sha256
    # Durable completed-tail checkpoint before any editable-cache classification.
    with output.with_suffix(".tail-inputs.json").open("xb") as stream:
        stream.write((json.dumps({**result, "status": "TAIL_INPUTS_COMPLETE_EDITABLE_CACHE_CLASSIFICATION_PENDING"}, indent=2) + "\n").encode("utf-8"))
    result["editable_compiled_caches"] = qualify_editable_caches(pycs, R, verified_src, loader_sha256, output.with_suffix(".editable-cache-progress.jsonl"))
    require(src_rows(R) == actual and src_rows(work) == frozen, "src metadata changed during capture")
    component(output.name)
    require(stat.S_ISDIR(metadata(output.parent, P).st_mode), "evidence parent is not a directory")
    with output.open("xb") as stream:
        stream.write((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"status": result["status"], "src_count": len(result["src"]),
                      "packages": len(result["packages"]), "sha256": digest(output.read_bytes())}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--worktree", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--resume-contract", type=Path)
    parser.add_argument("--resume-contract-sha256")
    args = parser.parse_args()
    if not args.execute or args.worktree is None or args.output is None:
        raise SystemExit("PREPARATION ONLY: explicit frozen worktree and evidence output required")
    if (args.resume_contract is None) != (args.resume_contract_sha256 is None):
        raise SystemExit("resume contract and SHA256 must be supplied together")
    resume = None
    if args.resume_contract is not None:
        resume = load_resume(args.resume_contract, args.resume_contract_sha256, args.worktree)
    capture(args.worktree, args.output, resume=resume)
