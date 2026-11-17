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
    expected_filename = os.path.normcase(str(source).removeprefix("\\\\?\\"))
    pending = [code]
    while pending:
        item = pending.pop()
        require(Path(item.co_filename).is_absolute()
                and os.path.normcase(item.co_filename.removeprefix("\\\\?\\")) == expected_filename,
                "pyc source filename escapes authenticated source")
        pending.extend(value for value in item.co_consts if type(value) is types.CodeType)
    expected = compile(source_data, code.co_filename, "exec", dont_inherit=True, optimize=optimize)
    require(code == expected, "pyc compiled body differs from authenticated source")
    return {"sha256": digest(data), "source_sha256": digest(source_data), "mode": "hash" if flags & 1 else "timestamp", "optimize": optimize}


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


def distribution_capture(candidates):
    result, verified, deferred, roots = {}, {}, set(), set()
    for prefix in PACKAGES:
        matches = [path for path, info in candidates if stat.S_ISDIR(info.st_mode)
                   and path.name.startswith(prefix + "-") and path.name.endswith(".dist-info")]
        require(len(matches) == 1, "ambiguous installed distribution: " + prefix)
        info = matches[0]
        record_raw = safe_file(info / "RECORD", V)
        rows, seen = {}, set()
        for values in csv.reader(io.StringIO(record_raw.decode("utf-8"))):
            require(len(values) == 3, "malformed RECORD row")
            named, encoded, size = values
            path = record_path(named)
            require(path not in seen, "duplicate RECORD path")
            seen.add(path)
            metadata(path, V)  # Check every component before resolve or body access.
            relative = path.relative_to(V).as_posix()
            if path.is_relative_to(SITE):
                first = path.relative_to(SITE).parts[0]
                top = SITE / first
                roots.add(top)
            if not encoded:
                require(path == info / "RECORD" or path.suffix == ".pyc", "unhashed installed input")
                if path.suffix == ".pyc":
                    deferred.add(path)
                else:
                    rows[relative] = {"sha256": digest(record_raw), "kind": "OWN_RECORD_SELF"}
                continue
            algorithm, expected = encoded.split("=", 1)
            require(algorithm == "sha256" and re.fullmatch(r"\d+", size) is not None, "unsupported installed digest/size")
            data = safe_file(path, V)
            actual = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
            require(actual == expected and len(data) == int(size), "installed RECORD mismatch: " + relative)
            verified[path] = digest(data)
            rows[relative] = {"sha256": digest(data), "kind": "RECORD_HASHED"}
            if path.suffix == ".pyc":
                deferred.add(path)
        result[info.name] = {"record_sha256": digest(record_raw), "files": rows}
    # Complete finite distribution-root census finds import candidates omitted
    # from RECORD, including compiled caches. No directory is followed first.
    unrecorded, compiled = [], {}
    stack = list(roots)
    while stack:
        path = stack.pop()
        mode = metadata(path, V).st_mode
        if stat.S_ISDIR(mode):
            stack.extend(child for child, _ in entries(path, V))
        elif path in verified or path.name == "RECORD" and path.parent.name in result:
            continue
        elif path.suffix == ".pyc":
            deferred.add(path)
        else:
            unrecorded.append(path.relative_to(V).as_posix())
    require(not unrecorded, "unrecorded distribution-root input")
    for path in sorted(deferred):
        compiled[path.relative_to(V).as_posix()] = authenticate_pyc(path, V, verified)
    # A competing top-level module or extension may shadow a recorded root.
    known = set(verified) | deferred | {root for root in roots}
    module_names = {path.name.split(".", 1)[0] for path in roots}
    for path, _ in candidates:
        if path.name.split(".", 1)[0] in module_names and path not in known:
            require(path.name.endswith(".dist-info") or path.suffix == ".pth", "unrecorded competing import candidate")
    return result, compiled


def optional_orjson(candidates):
    present = [path.name for path, _ in candidates if path.name == "orjson" or path.name.startswith(("orjson.", "orjson-"))]
    require(not present, "optional orjson is present but unqualified")
    return "ABSENT"


def capture(work, output):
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
    result["packages"], result["compiled_caches"] = distribution_capture(candidates)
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
    result["editable_compiled_caches"] = {path.relative_to(R).as_posix(): authenticate_pyc(path, R, verified_src) for path in sorted(pycs)}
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
    args = parser.parse_args()
    if not args.execute or args.worktree is None or args.output is None:
        raise SystemExit("PREPARATION ONLY: explicit frozen worktree and evidence output required")
    capture(args.worktree, args.output)
