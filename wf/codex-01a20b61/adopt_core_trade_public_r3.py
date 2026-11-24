"""Apply the released public blocks to a clean handed-back current P6 cohort."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument("--head", required=True)
args = parser.parse_args()
CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
PACK = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/r3-delivery"
DIRECT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/directtests-v1/delivery"
OUT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/actual-cohort-adoption-v2-current"
SERVER = "src/trader/sys/service/server.py"
BOOT = "src/trader/sys/service/execution_bootstrap.py"
BASE = "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"


def digest(value):
    return hashlib.sha256(value).hexdigest()


def git(*values):
    return subprocess.run(["git", "-C", str(REPO), *values], check=True, capture_output=True).stdout


def named(raw, name):
    source = raw.decode()
    nodes = [n for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.AnnAssign)) and (getattr(n, "name", None) or (n.target.id if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) else None)) == name]
    if len(nodes) != 1:
        raise RuntimeError("Missing exact top-level consumed declaration: " + name)
    return ast.get_source_segment(source, nodes[0])


if OUT.exists() or git("rev-parse", "HEAD").decode().strip() != args.head or git("status", "--porcelain"):
    raise RuntimeError("Require one new exact clean handed-back cohort; preserve current work")
manifest_raw = (PACK / "MANIFEST.json").read_bytes()
if digest(manifest_raw) != "647730ece04b6e512ee0e075ce5957a248be84511a2d03a101fcfb750c16369c":
    raise RuntimeError("Original reviewed R3 packet changed")
manifest = json.loads(manifest_raw)
archive = PACK / "core-public-trade-r3.zip"
if digest(archive.read_bytes()) != "501e173a504c28a3b2042084b730fd2d2b32f9f44884e5282117055200eecae8":
    raise RuntimeError("Original R3 archive changed")
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None or set(saved.namelist()) != set(manifest["files"]) | {"MANIFEST.json"} or saved.read("MANIFEST.json") != manifest_raw:
        raise RuntimeError("R3 archive inventory/CRC changed")
    for name, row in manifest["files"].items():
        raw = saved.read(name)
        if len(raw) != row["bytes"] or digest(raw) != row["sha256"]:
            raise RuntimeError("R3 archive member changed: " + name)
    server_patch = saved.read("server.patch")
original_semantics = [line for line in server_patch.splitlines() if line[:1] in (b"+", b"-") and not line.startswith((b"+++", b"---"))]
old_context = b"@@ -26,12 +26,14 @@\n"
if server_patch.count(old_context) != 1:
    raise RuntimeError("Original import-context hunk changed")
server_patch = server_patch.replace(old_context, b"@@ -26,13 +26,15 @@\n", 1)
context_line = b" from trader_domain.brain_records import SecurityEventKind\n"
if server_patch.count(context_line) != 1:
    raise RuntimeError("Original fixed import context changed")
server_patch = server_patch.replace(context_line, b" from trader_domain.brain_catalog import ProviderId\n" + context_line, 1)
if [line for line in server_patch.splitlines() if line[:1] in (b"+", b"-") and not line.startswith((b"+++", b"---"))] != original_semantics:
    raise RuntimeError("Context-only adaptation changed reviewed edit semantics")
before = (REPO / SERVER).read_bytes()
base = git("show", BASE + ":" + SERVER)
for name in ("CoreServer", "PublicMarketHub", "peer_identity", "peer_allowed", "CORE_PEER_UIDS"):
    if named(before, name) != named(base, name):
        raise RuntimeError("Current public input moved; adapt the actual delta: " + name)
separator = b"\nBRAIN_PARENT_MODE:"
if before.count(separator) != 1:
    raise RuntimeError("Actual private boundary changed")
private_before = before.split(separator, 1)[1]
bootstrap_before = (REPO / BOOT).read_bytes()
bootstrap_patch = PACK / "bootstrap-display-rest.patch"
if digest(bootstrap_patch.read_bytes()) != "df4a1206dcd647c2d29309e0e0d52247e8f5014baed68e37a014fdfacf7f4ecb":
    raise RuntimeError("Released one-keyword patch changed")
direct_raw = (DIRECT / "MANIFEST.json").read_bytes()
if digest(direct_raw) != "d3f769c93a6633ce4a575c23a6b03df6870a66a2a2ae2f7297c815a36d243dc0":
    raise RuntimeError("Direct control packet changed")
direct = json.loads(direct_raw)
direct_patch = DIRECT / "direct-tests.patch"
if digest(direct_patch.read_bytes()) != "7df193e678aadd7373003f77b7bf4b18c831f1702b454cce56cfc333a7039172":
    raise RuntimeError("Direct controls patch changed")
for row in direct["files"]:
    if (REPO / row["path"]).exists():
        raise RuntimeError("Preserve an existing direct-control path")
if digest((REPO / "src/trader_domain/trade_page_budget.py").read_bytes()) != "aa834852e913ed3331323ba461329074aa2a405526580a07c4ac11aac9324a71":
    raise RuntimeError("Require the actual reviewed page-budget dependency")
OUT.mkdir()
patch = OUT / "server.patch"
patch.write_bytes(server_patch)
for item in (patch, bootstrap_patch, direct_patch):
    git("apply", "--check", "--whitespace=error-all", str(item))
for item in (patch, bootstrap_patch, direct_patch):
    git("apply", "--whitespace=error-all", str(item))
after = (REPO / SERVER).read_bytes()
if after.split(separator, 1)[1] != private_before:
    raise RuntimeError("Current private Brain suffix changed")
for name in ("peer_identity", "peer_allowed", "CORE_PEER_UIDS"):
    if named(before, name) != named(after, name):
        raise RuntimeError("Actual peer protection changed")
reviewed_public = (CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/r3/src/trader/sys/service/server.py").read_bytes()
for name in ("CoreServer", "PublicMarketHub", "PublicTradeBorrow"):
    if named(after, name) != named(reviewed_public, name):
        raise RuntimeError("Current public body differs from reviewed R3 source: " + name)
bootstrap_after = (REPO / BOOT).read_bytes()
word = b"                    display_rest=bundle.market,\n"
if bootstrap_after.count(word) != 1 or bootstrap_after.replace(word, b"", 1) != bootstrap_before:
    raise RuntimeError("Bootstrap differs by more than its released one keyword")
rows = {SERVER: {"before": digest(before), "after": digest(after)}, BOOT: {"before": digest(bootstrap_before), "after": digest(bootstrap_after)}}
for row in direct["files"]:
    raw = (REPO / row["path"]).read_bytes()
    if len(raw) != row["bytes"] or digest(raw) != row["sha256"]:
        raise RuntimeError("Applied controls differ from delivered bytes")
    rows[row["path"]] = {"before": "NEW_PATH", "after": digest(raw)}
if set(git("diff", "--name-only").decode().splitlines()) | set(git("ls-files", "--others", "--exclude-standard").decode().splitlines()) != set(rows):
    raise RuntimeError("Unexpected tracked/untracked source changes")
proof = {"status": "ACTUAL_CURRENT_COHORT_PATCHED_STATIC_PENDING_RUNTIME_UNRUN", "before_head": args.head,
         "owner_release": "P5-RELEASE-P6-PUBLIC-R3-20261124 / main943f25611d", "rows": rows,
         "private_brain_suffix_before_after_sha256": digest(private_before), "bootstrap_inverse_byte_exact": True,
         "actual_peer_helpers_and_closed_uids_held": True, "windows_product_tests_run": False}
(OUT / "patch-applied.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
reports = []
for op in ("check", "format"):
    command = [str(CANON / ".venv/Scripts/ruff.exe"), op, "--no-cache"]
    if op == "format":
        command.append("--check")
    result = subprocess.run([*command, *rows], cwd=REPO, capture_output=True, timeout=120)
    (OUT / f"ruff-{op}.stdout.txt").write_bytes(result.stdout)
    (OUT / f"ruff-{op}.stderr.txt").write_bytes(result.stderr)
    reports.append({"tool": op, "exit": result.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
result = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *rows], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(result.stdout)
(OUT / "mypy.stderr.txt").write_bytes(result.stderr)
reports.append({"tool": "mypy", "exit": result.returncode})
proof["reports"] = reports
(OUT / "static-result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
for report in OUT.glob("*.txt"):
    raw = report.read_text(encoding="utf-8", errors="replace")
    if raw:
        print(report.name + "\n" + raw[-4500:])
raise SystemExit(int(any(row["exit"] for row in reports)))
