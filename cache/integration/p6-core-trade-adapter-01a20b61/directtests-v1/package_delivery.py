"""Freeze only the two new test files; copied fixture is a pinned prerequisite."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/directtests-v1"
OUT = ROOT / "delivery"
OUT.mkdir(exist_ok=False)
names = (
    "tests/unit/service/trade_core_native_controls.py",
    "tests/unit/service/test_trade_core_dispatch.py",
)
static = json.loads((ROOT / "static-delivery/results.json").read_text(encoding="utf-8"))
if any(row["exit"] != 0 for row in static["reports"]):
    raise RuntimeError("Preserve failed static report; no ready delivery")
files = []
parts = []
payload = {}
for name in names:
    raw = (ROOT / name).read_bytes()
    ast.parse(raw)
    if b"\r" in raw:
        raise RuntimeError("Expected physical LF test source")
    if name.endswith("trade_core_native_controls.py") and hashlib.sha256(raw).hexdigest() != static["source_sha256"]:
        raise RuntimeError("Static/source identity changed")
    payload[name] = raw
    files.append({"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "before": "NEW_PATH"})
    parts.append(f"diff --git a/{name} b/{name}\nnew file mode 100644\n")
    parts.extend(difflib.unified_diff([], raw.decode("utf-8").splitlines(keepends=True), fromfile="/dev/null", tofile="b/" + name))
patch = "".join(parts).encode("utf-8")
(OUT / "direct-tests.patch").write_bytes(patch)
archive = OUT / "direct-tests.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in payload.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None or sorted(saved.namelist()) != sorted(names):
        raise RuntimeError("Archive census/CRC mismatch")
    if any(saved.read(name) != raw for name, raw in payload.items()):
        raise RuntimeError("Archive readback mismatch")
manifest = {
    "status": "CACHE_ONLY_STATIC_GREEN_RUNTIME_UNRUN_P5_LEASE_PENDING",
    "owner": "Codex /root/p6_trade_server_controls; parent session01a20b61 win-naji",
    "source_base": "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b",
    "server_r3_sha256": "f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a",
    "server_r2_causal_baseline_sha256": "7462879a7f0cec060aa9bef6e6ad12b2108f16fa9bda25a9b7e12ca75bf32ba0",
    "consumer": "16732e66448214042d1fd4c8aad155b402985760",
    "producer_manifest_sha256": "943ff761685c3752c7eae725c997c5e19c528095a9624d3fe20fa5232df9cabb",
    "prerequisites": [
        {"path": "src/trader_domain/trade_page_budget.py", "head": "7199ce179dd07f99a7b2a889dd6ae715e57195c7", "sha256": "aa834852e913ed3331323ba461329074aa2a405526580a07c4ac11aac9324a71"},
        {"path": "tests/unit/service/test_trade_wire_page_capacity.py", "head": "7199ce179dd07f99a7b2a889dd6ae715e57195c7", "sha256": "e2dedb134f622ad14151e0adefae9f45753207786ed3432857412705c5cc7655", "copied_for_static_only": True, "included_in_patch": False},
    ],
    "files": files,
    "static": {"proof": "../static-delivery/results.json", "sha256": hashlib.sha256((ROOT / "static-delivery/results.json").read_bytes()).hexdigest(), "ruff_check_format_files": 2, "strict_mypy_files": 3, "includes_pinned_existing_page_fixture": True},
    "tests_collected_after_adoption": "10 parametrized semantic scenarios +1 actual UID1000 peer refusal",
    "boundaries": {
        "unit": "Actual CoreServer._public_request/_trade_stream/_send, actual local streams, EventBroker/EventSubscription; explicit seam below peer admission. Domain read/Interest input port is test DATA.",
        "refusal": "Actual CoreServer.start/_serve and actual Linux UID1000 peer; require no public read, borrow or subscription. No role/peer patch.",
        "closed_native_scenario": "Same ten exported SCENARIOS accept native=True, then require actual UID0/1002/1003 and CoreServer.start. No runner/shared gate was changed; not ordinary pytest acceptance.",
        "blocked_output": "Actual Unix socket buffers and actual writer.drain; client transport pauses reading. No substituted Core send/drain.",
    },
    "coverage": ["largest-prefix actual scalar page continuation", "exact correlated listing-revision refusal only", "detail and unavailable detail", "legacy bytes and no display borrow", "nonselected UNIVERSE reaches stream while TOP stays selected", "selected UNIVERSE is not duplicated", "selected book/prints/candle/OI and clear", "sum actual two-feed drops18 and sequence", "partial borrow acquisition and actual broker second-subscription refusal cleanup", "actual service/unit cancellation cleanup", "OS blocked output bounds pulling and awaited retirement"],
    "runtime": {"linux_runs": 0, "windows_product_tests": False, "qualifying": False, "r2_red_to_r3_green": "UNRUN", "whole_hub_portal_default_native_accepted": False},
    "remaining": ["P5 source lease and clean ordinary source join", "actual x86 causal r2 RED to r3 GREEN and full affected gates", "actual production Hub borrowing/refcount/transport integration", "paired HTTP/TLS/SSE default path", "official actual allowed-UID role runner for exported scenarios", "whole phase/default/image/release/native acceptance"],
    "patch_sha256": hashlib.sha256(patch).hexdigest(),
    "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    "archive_crc_readback_verified": True,
    "static_first_failures": "../static-first and ../static-r2 preserved; workflow repaired type/style and native-close ordering before publication, no product run/replay",
    "context": "PREP-P6-CORETRADE-16732 was read-only; only new test/cache files were written. No Git or tracked source changes.",
}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": hashlib.sha256((OUT / "MANIFEST.json").read_bytes()).hexdigest(), "patch_sha256": manifest["patch_sha256"], "archive_sha256": manifest["archive_sha256"], "files": len(files)}))
