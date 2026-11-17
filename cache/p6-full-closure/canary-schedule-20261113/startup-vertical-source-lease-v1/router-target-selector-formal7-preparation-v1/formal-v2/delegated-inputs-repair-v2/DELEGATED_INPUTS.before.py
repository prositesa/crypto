"""Finite read-only provenance for the original Windows Ruff/Mypy delegates.

No package is imported or installed. No home/config/credential search is made.
Canonical src is included because the existing editable .pth exposes it to Mypy.
"""
from pathlib import Path
import argparse
import base64
import csv
import hashlib
import io
import json
import os
import stat
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
P = Path(__file__).parent
V = R / ".venv"
SITE = V / "Lib/site-packages"
DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
PACKAGES = ("mypy", "mypy_extensions", "typing_extensions", "librt", "ast_serialize",
            "pydantic", "pydantic_core", "typing_inspection", "annotated_types", "ruff",
            "setuptools", "pywin32")
ENV_PATHS = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "PYTHONSAFEPATH",
             "MYPYPATH", "MYPY_CACHE_DIR", "MYPY_TEST_PREFIX", "MYPY_NUM_WORKERS",
             "MYPY_FORCE_UPPERCASE_BUILTINS", "RUFF_CACHE_DIR", "RUFF_OUTPUT_FORMAT", "XDG_CONFIG_HOME",
             "COVERAGE_PROCESS_START", "COVERAGE_PROCESS_CONFIG", "SETUPTOOLS_USE_DISTUTILS",
             "PYTHONPYCACHEPREFIX", "PYTHONNOUSERSITE")


def require(value, message):
    if not value:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_file(path, root):
    relative = path.relative_to(root)
    require(relative.parts and all(part not in ("", ".", "..") for part in relative.parts), "path traversal")
    current = root
    for part in relative.parts:
        require(part.casefold() != "bootstrap.toml", "protected name before stat")
        current /= part
        info = current.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse input")
    require(stat.S_ISREG(info.st_mode), "nonregular input")
    return path.read_bytes()


def git(tree, *args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(tree), *args],
                                   env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})


def src_rows(tree):
    raw = git(tree, "ls-tree", "-r", "-z", "HEAD", "--", "src/")
    require(raw.endswith(b"\0"), "incomplete src metadata")
    result = {}
    for entry in raw[:-1].split(b"\0"):
        header, named = entry.split(b"\t", 1)
        mode, kind, oid = header.decode("ascii").split()
        name = named.decode("utf-8")
        require(mode in ("100644", "100755") and kind == "blob" and oid != DENIED, "protected src metadata")
        require(name.startswith("src/") and name.rsplit("/", 1)[-1].casefold() != "bootstrap.toml", "protected src name")
        result[name] = oid
    return result


def capture(work, output):
    require(work.is_absolute() and work.is_relative_to(R / ".claude/worktrees"), "unowned frozen worktree")
    require(output.is_absolute() and output.is_relative_to(P), "unowned evidence output")
    environment = {name: bool(os.environ.get(name)) for name in ENV_PATHS}
    require(not any(environment.values()), "external path/startup environment present")
    cfg = safe_file(V / "pyvenv.cfg", V).decode("utf-8")
    require("include-system-site-packages = false" in cfg and "home = C:\\Python314" in cfg, "unexpected venv base")
    result = {"status": "FINITE_DELEGATION_INPUTS_CAPTURED_NOT_STANDALONE_READER_C0",
              "python": sys.version, "environment_nonempty": environment,
              "venv_cfg_sha256": digest(cfg.encode("utf-8")), "packages": {}, "startup": {}, "src": {}}
    for file in ("Scripts/python.exe", "Scripts/ruff.exe"):
        result["startup"][file] = digest(safe_file(V / file, V))
    candidates = list(SITE.iterdir())
    expected_pth = {"__editable__.trader_desktop-0.0.0.dev0.pth", "a1_coverage.pth", "distutils-precedence.pth", "pywin32.pth"}
    require({path.name for path in candidates if path.suffix == ".pth"} == expected_pth, "unexpected startup pth")
    for name in sorted(expected_pth):
        result["startup"][name] = digest(safe_file(SITE / name, V))
    require(safe_file(SITE / "__editable__.trader_desktop-0.0.0.dev0.pth", V).decode("utf-8").strip().replace("\\", "/")
            == R.as_posix() + "/src", "editable source moved")
    for prefix in PACKAGES:
        matches = [path for path in candidates if path.name.startswith(prefix + "-") and path.name.endswith(".dist-info")]
        require(len(matches) == 1, "ambiguous installed distribution: " + prefix)
        info = matches[0]
        record_raw = safe_file(info / "RECORD", V)
        rows = {}
        for named, encoded, size in csv.reader(io.StringIO(record_raw.decode("utf-8"))):
            path = (SITE / named).resolve()
            require(path.is_relative_to(V.resolve()), "distribution file outside venv")
            relative = path.relative_to(V.resolve()).as_posix()
            if not encoded:
                require(path.name == "RECORD" or path.suffix == ".pyc", "unhashed installed input")
                continue
            algorithm, expected = encoded.split("=", 1)
            require(algorithm == "sha256", "unsupported installed digest")
            data = safe_file(path, V.resolve())
            actual = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
            require(actual == expected and len(data) == int(size), "installed RECORD mismatch: " + relative)
            rows[relative] = digest(data)
        result["packages"][info.name] = {"record_sha256": digest(record_raw), "files": rows}
    # A valid local project pyproject prevents Mypy/user-config fallback. Ruff
    # likewise finds this root config; no nested/alternate config is admitted.
    for name in ("mypy.ini", ".mypy.ini", "ruff.toml", ".ruff.toml", "pybuilddir.txt", "sitecustomize.py", "usercustomize.py"):
        require(not (work / name).exists(), "unexpected local configuration/startup")
    for root in (SITE, V / "Scripts", Path("C:/Python314/Lib"), R / "src"):
        for name in ("sitecustomize.py", "sitecustomize.pyc", "sitecustomize.pyd", "usercustomize.py", "usercustomize.pyc"):
            require(not (root / name).exists(), "unexpected named startup module")
    result["pyproject_sha256"] = digest(safe_file(work / "pyproject.toml", work))
    actual, frozen = src_rows(R), src_rows(work)
    require(actual == frozen, "canonical editable source differs from frozen source")
    known = set(actual)
    # Enumerate src only, never project root or the user home. No protected leaf
    # is constructed/stat'ed; unexpected files cannot become a Mypy fallback.
    stack = [R / "src"]
    extras = []
    while stack:
        folder = stack.pop()
        for item in os.scandir(folder):
            require(item.name.casefold() != "bootstrap.toml", "protected source leaf before stat")
            require(not item.is_symlink(), "reparse editable source")
            if item.is_dir(follow_symlinks=False):
                if item.name != "__pycache__":
                    stack.append(Path(item.path))
            elif item.name.endswith((".py", ".pyi")) or item.name == "py.typed":
                relative = Path(item.path).relative_to(R).as_posix()
                if relative not in known:
                    extras.append(relative)
    require(not extras, "untracked editable source input")
    for name, oid in actual.items():
        data = safe_file(R / name, R)
        require(hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == oid, "canonical source physical drift")
        result["src"][name] = digest(data)
    require(src_rows(R) == actual and src_rows(work) == frozen, "src metadata changed during capture")
    output.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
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
