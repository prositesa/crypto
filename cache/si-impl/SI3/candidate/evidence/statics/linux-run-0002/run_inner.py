import ast, dataclasses, hashlib, json, os, platform, shutil, subprocess, sys, types
from pathlib import Path
root = Path("/tmp/source"); shutil.copytree("/source", root)
# A Windows bind mount shows every file as 0755; the gate's snapshot writes 0644/0755 (FILE_MODE,
# DIRECTORY_MODE). Normalise the same way, or ruff reports EXE002 for every file (run-0001).
for p in [root, *root.rglob("*")]:
    p.chmod(0o755 if p.is_dir() else 0o644)
pins = json.loads(Path("/control/tree-pins.json").read_bytes())
assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in pins.items())
os.chdir(root)
config = str(root / "pyproject.toml")
targets = ["src/trader_safebox", "tests/safebox"]
commands = [
    ["/opt/venv/bin/ruff", "check", "--no-cache", "--config", config, *targets],
    ["/opt/venv/bin/ruff", "format", "--check", "--no-cache", "--config", config, *targets],
    ["/opt/venv/bin/mypy", "--strict", "--config-file", config, "--no-incremental",
     "--cache-dir=/tmp/mypy", *targets],
]
rows = []
for command in commands:
    done = subprocess.run(command, capture_output=True, check=False)
    rows.append({"command": command, "exit": done.returncode,
                 "stdout": done.stdout.decode("utf-8", "backslashreplace"),
                 "stderr": done.stderr.decode("utf-8", "backslashreplace")})
versions = {n: subprocess.run(["/opt/venv/bin/" + n, "--version"], capture_output=True).stdout.decode().strip()
            for n in ("ruff", "mypy")}
# Informational only: the tracked HEAD hygiene/scope/clock scanners over the candidate's src files.
scan = {"error": None, "findings": []}
try:
    scanners = Path("/tmp/scanners"); shutil.copytree("/scanners", scanners)
    sys.path[:0] = [str(scanners)]
    meta = types.ModuleType("tests.conftest"); meta.PROJECT_ROOT = root
    meta.TESTS_ROOT = root / "tests"
    sys.modules["tests.conftest"] = meta
    from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
    from tests.architecture.rules.scope import scan_scope_law
    from tests.architecture.rules import clock as clockrules
    for path in sorted(p.relative_to(root).as_posix() for p in (root / "src").rglob("*.py")):
        text = (root / path).read_text(encoding="utf-8"); tree = ast.parse(text, filename=path)
        for name, items in (("HYG-import-time", scan_import_time_state(tree, path)),
                            ("SCOPE", scan_scope_law(tree, path)),
                            ("HYG-suppressions", scan_suppressions(text, path))):
            for item in items:
                scan["findings"].append({"scanner": name, "path": path,
                                         "finding": dataclasses.asdict(item) if dataclasses.is_dataclass(item) else repr(item)})
        host = getattr(clockrules, "scan_host_clock", None)
        if host is not None:
            for item in host(tree, path):
                scan["findings"].append({"scanner": "CLK", "path": path,
                                         "finding": dataclasses.asdict(item) if dataclasses.is_dataclass(item) else repr(item)})
except Exception as exc:  # informational pass: record, never hide
    scan["error"] = f"{type(exc).__name__}: {exc}"
print("SI3_CONS_STATICS " + json.dumps({"tools": rows, "versions": versions,
      "python": sys.version, "machine": platform.machine(), "uid": os.getuid(),
      "hygiene_scope_informational": scan}, sort_keys=True))
