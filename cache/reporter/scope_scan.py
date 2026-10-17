"""Independent Step 1b scope scan (throwaway, .cache, stdlib only, reads files, no network)."""

import ast
import pathlib
import re

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
AREAS = ["src", "scripts", "tools", "tests"]
NETWORK = {
    "socket", "socketserver", "ssl", "urllib", "http", "httpx", "httpx2", "httpcore", "httpcore2",
    "requests", "aiohttp", "websockets", "ftplib", "smtplib", "imaplib", "poplib", "telnetlib",
    "webbrowser", "xmlrpc", "asyncio", "selectors", "uvicorn", "fastapi", "starlette", "mcp",
}
CRED = {"keyring", "win32cred", "win32crypt", "cryptography", "ctypes", "winreg"}
PROC = {"subprocess", "multiprocessing", "pty"}
CLOCK_CALLS = {
    "time.time", "time.time_ns", "time.monotonic", "time.monotonic_ns", "time.sleep",
    "time.perf_counter", "datetime.datetime.now", "datetime.now", "datetime.utcnow",
    "datetime.today", "date.today",
}


def imports_of(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    if isinstance(node, ast.Name):
        return node.id
    return ""


report: dict[str, dict[str, list[str]]] = {a: {} for a in AREAS}
bad_open: list[str] = []
dyn: list[str] = []
clock: list[str] = []
float_money: list[str] = []
for area in AREAS:
    for path in sorted((ROOT / area).rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        mods = imports_of(tree)
        for label, group in (("network", NETWORK), ("credential/ffi", CRED), ("process", PROC)):
            hit = sorted(mods & group)
            if hit:
                report[area].setdefault(label, []).append(f"{rel}: {', '.join(hit)}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = dotted(node.func)
                if name in CLOCK_CALLS and rel != "src/trader_domain/clock.py":
                    clock.append(f"{rel}:{node.lineno} {name}")
                if name in {"eval", "exec", "compile", "__import__", "os.system", "os.popen"}:
                    dyn.append(f"{rel}:{node.lineno} {name}")
                if name in {"open", "io.open", "Path.open"} or name.endswith((".read_text", ".write_text")):
                    kws = {k.arg for k in node.keywords}
                    mode = ""
                    if node.args and len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                        mode = str(node.args[1].value)
                    for k in node.keywords:
                        if k.arg == "mode" and isinstance(k.value, ast.Constant):
                            mode = str(k.value.value)
                    if "b" not in mode and "encoding" not in kws:
                        bad_open.append(f"{rel}:{node.lineno} {name}")

for area, groups in report.items():
    print(f"== {area}")
    for label, rows in groups.items():
        print(f"  [{label}]")
        for r in rows:
            print("    ", r)
print("host-clock calls outside the clock module:", clock or "none")
print("dynamic code calls:", dyn or "none")
print("text open/read_text/write_text without encoding= (ast):", bad_open or "none")

# secrets: patterns over every file outside .git, .venv, .cache
PATTERNS = {
    "pem": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws": re.compile(r"AKIA[0-9A-Z]{16}"),
    "openai/anthropic": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "github": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "slack": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    "google": re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "assign": re.compile(
        r"(?i)\b(api[_-]?key|secret[_-]?key|password|private[_-]?key|access[_-]?token|bearer)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"
    ),
}
skip_dirs = {".git", ".venv", ".cache", "__pycache__", "_wf"}
hits: list[str] = []
scanned = 0
for path in ROOT.rglob("*"):
    if not path.is_file() or any(p in skip_dirs for p in path.relative_to(ROOT).parts):
        continue
    scanned += 1
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    for name, pat in PATTERNS.items():
        for m in pat.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path.relative_to(ROOT).as_posix()}:{line} [{name}] {m.group(0)[:60]}")
print(f"secret patterns: scanned {scanned} files, {len(hits)} matches")
for h in hits:
    print("   ", h)
