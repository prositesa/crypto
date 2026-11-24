"""Preserve r2 and repair all-universe notification routing in a new cache-only packet."""

import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
PARENT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61"
ROOT = PARENT / "r3"
CONTEXT = CANON / ".cache/integration/frozen/PREP-P6-CORETRADE-16732"
relative = "src/trader/sys/service/server.py"
before = (PARENT / "r2" / relative).read_bytes()
if hashlib.sha256(before).hexdigest() != "7462879a7f0cec060aa9bef6e6ad12b2108f16fa9bda25a9b7e12ca75bf32ba0":
    raise RuntimeError("Preserve the reviewed r2 input")
if ROOT.exists():
    raise RuntimeError("Preserve existing r3 preparation")
source = before.decode("utf-8")
anchor = "                    _SUBSCRIBED_KINDS,\n                    request.symbols,"
if source.count(anchor) != 1:
    raise RuntimeError("Expected exactly the detailed stream's selected-feed anchor")
source = source.replace(anchor, "                    _SUBSCRIBED_KINDS - {MarketEventKind.UNIVERSE},\n                    request.symbols,", 1)
anchor = "                    (MarketEventKind.DISPLAY,),\n                    None,"
if source.count(anchor) != 1:
    raise RuntimeError("Expected exactly the all-symbol feed")
source = source.replace(anchor, "                    (MarketEventKind.DISPLAY, MarketEventKind.UNIVERSE),\n                    None,", 1)
ast.parse(source)
if source.split("BRAIN_PARENT_MODE: Final", 1)[1] != before.decode().split("BRAIN_PARENT_MODE: Final", 1)[1]:
    raise RuntimeError("Private/Brain source moved")
target = ROOT / relative
target.parent.mkdir(parents=True)
target.write_bytes(source.encode("utf-8"))
OUT = ROOT / "static-first"
OUT.mkdir()
helper = CONTEXT / "src/trader_domain/trade_page_budget.py"
if hashlib.sha256(helper.read_bytes()).hexdigest() != "aa834852e913ed3331323ba461329074aa2a405526580a07c4ac11aac9324a71":
    raise RuntimeError("The immutable actual page helper changed")
events = CANON / ".cache/integration/p6-trade-market-01a20b61/delivery-v2/source/src/trader/marketdata/events.py"
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", relative, "-"]
    if operation == "format":
        argv.insert(2, "--check")
    run = subprocess.run(argv, cwd=CONTEXT, input=target.read_bytes(), capture_output=True, timeout=60)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(run.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(run.stderr)
    reports.append({"name": operation, "exit": run.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--shadow-file", relative, str(target), "--shadow-file", "src/trader/marketdata/events.py", str(events), relative, "src/trader_domain/trade_page_budget.py"], cwd=CONTEXT, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"grade": "STATIC_ONLY_RUNTIME_UNRUN_P5_LEASE_PENDING", "reports": reports, "server_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "helper_sha256": hashlib.sha256(helper.read_bytes()).hexdigest(), "consumer_head": "16732e66448214042d1fd4c8aad155b402985760", "windows_product_tests_run": False}
(OUT / "results.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
if any(report["exit"] != 0 for report in reports):
    for path in OUT.glob("*.txt"):
        content = path.read_text(encoding="utf-8", errors="replace")
        if content:
            print(path.name + "\n" + content[-6000:])
    raise RuntimeError("Static failure preserved; no ready packet")
base = "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"
original = subprocess.run(["git", "-C", str(CANON), "show", f"{base}:{relative}"], check=True, capture_output=True).stdout
patch = "".join(difflib.unified_diff(original.decode().splitlines(True), source.splitlines(True), fromfile="a/" + relative, tofile="b/" + relative)).encode()
(ROOT / "server.patch").write_bytes(patch)
inputs = json.loads((PARENT / "r2/inputs.json").read_text(encoding="utf-8"))
inputs.update(status=proof["grade"], server_sha256=proof["server_sha256"], server_patch_sha256=hashlib.sha256(patch).hexdigest(), prior_r2_sha256=hashlib.sha256(before).hexdigest(), repair="P2: all-symbol UNIVERSE routes through the same second feed; selected feed excludes UNIVERSE to avoid duplicates; ordinary stream and private/Brain bytes held", independent_review="R3_PENDING", causal_runtime="UNRUN_PENDING_OWNER_RELEASE")
(ROOT / "inputs.json").write_bytes((json.dumps(inputs, indent=2) + "\n").encode())
print(json.dumps({"packet": str(ROOT / "inputs.json"), "server_patch_sha256": inputs["server_patch_sha256"]}))
