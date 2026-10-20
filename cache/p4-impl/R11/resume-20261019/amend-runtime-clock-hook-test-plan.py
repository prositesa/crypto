"""Finite cache amendment and literal import-closure proof; no product execution."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
CACHE = Path(__file__).resolve().parent
PLAN = CACHE / "runtime-clock-hooks-test-migration-plan.json"
MD = CACHE / "runtime-clock-hooks-test-migration-plan.md"
def pin(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
assert pin(PLAN)["sha256"] == "b5daa4ff380de3ff93cf8afd425ef4a5dc22250ec1fb7eaf0e95dfe2daf1a7b8"
assert pin(MD)["sha256"] == "26cd43896ddb535bd867ab3516843a7a12a98366e448d7a3131ddf8e0498695f"
history = CACHE / "runtime-clock-hooks-test-plan-history"
history.mkdir(exist_ok=True)
for path in (PLAN, MD):
    with (history / f"{path.stem}-{pin(path)['sha256'][:8]}{path.suffix}").open("xb") as handle:
        handle.write(path.read_bytes())
plan = json.loads(PLAN.read_bytes())
api_path = CACHE / "runtime-clock-hooks-api.json"
api_md = CACHE / "runtime-clock-hooks-api.md"
assert pin(api_path)["sha256"] == "127d1c7d42b780023325e51b552af6035f95e4b3c4c3c9eecf1b8e1a4e48343e"
plan["api"]["json"], plan["api"]["md"] = pin(api_path), pin(api_md)
plan["api"]["history_7452"] = "Exact prior plan b5daa/26cd preserved under runtime-clock-hooks-test-plan-history; final127d/9cd4 adopts source policy precedence and literal reader separation."
owned = [
 "tests/unit/binance_read/rig.py", "tests/unit/binance_read/test_warm_clock_probes.py",
 "tests/unit/binance_read/test_loopback_faults.py", "tests/contract/transport/test_session_clock.py",
 "tests/unit/binance_market/rest_support.py", "tests/unit/binance_market/test_shared_budgets.py",
 "tests/unit/binance_market/test_exchange_now.py", "tests/unit/marketdata/hubrig.py",
 "tests/unit/marketdata/test_clock_sync.py", "tests/unit/marketdata/test_hub_candles.py",
 "tests/unit/marketdata/test_hub_api.py", "tests/integration/marketdata/replay.py",
 "tests/unit/ctl/test_real_wiring.py", "tests/unit/ctl/test_market_real_wiring.py",
 "tests/unit/marketdata/owned_clock_support.py", "tests/unit/ctl/test_clock_hooks.py",
]
plan["proposed_exact_tracked_test_ownership"] = owned
plan["new_files"] = owned[-2:]
assert all(not (ROOT / path).exists() for path in owned[-2:])
plan["existing_path_pins_before_claim"] = {path:pin(ROOT/path) for path in owned[:-2]}
plan["unchanged_accepted_current_test"] = {"path":"tests/unit/ctl/test_clock_service.py", **pin(ROOT/"tests/unit/ctl/test_clock_service.py"),
    "rule":"No edit required for this migration; may execute as affected changed-source regression, not a repeat without change."}
plan["remaining_root_choice"] = []
plan["adopted_root_choices"] = [
 {"id":"HC08-1ns", "rule":"Retain literal1ns ONLY as explicitly UNTRUSTED readonly L0 arithmetic reader stub. Never donate raw sample/import/candidate into an owner, never claim authority.",
    "actual_owner":"Separate genuine probe cases retain Q-1/Q/Q+1/147Q-1 and actualminimum500000→1ms using RTT=2u-Q; no producer/prober monkeypatch."},
 {"id":"HC11-policy", "rule":"Existing MarketConfig.clock_policy wins valid differences. Pure effective_binance_clock_settings validates ORIGINAL read settings INCLUDING original nested policy and ORIGINAL config policy BEFORE any effective reconstruction and BEFORE BOTH HTTP/stream transport factories.",
    "controls":["Valid-but-different original policies: actual configured sample count/alarm/resync win; every nonpolicy read field is unchanged; runtime construction makes no request.",
      "Paired __dict__+fields_set erasure of defaulted field on ORIGINAL read.clock_policy rejected, even though effective replacement could hide it.",
      "Same paired erasure on ORIGINAL config.clock_policy rejected; normal default-created complete policies accepted without requiring full fields_set.",
      "Original readsettings default-field erasure/extra and native int-bool or degraded_fraction Fraction corruption on either policy rejected.",
      "Patch BOTH actual transport factories to count/bomb: every malformed-original negative reaches the pure validation error first, zero transport creations. Do not catch only an unrelated downstream exception."]},
]
plan["new_finite_controls"].append({"id":"HC11", "name":"original policy precedence before transport", "oracle":plan["adopted_root_choices"][1]})
for row in plan["migrations"]:
    if row["id"] == "HM08":
        row["preserve"] = "Actual measurable widths and cap/large-offset/staleness use genuine owned HTTP probes. Root separately adopted literal1ns ONLY as explicitly untrusted readonly L0 arithmetic-port unit; neither raw sample donation nor runtime authority. Sum-floor and ceil independent integer oracles remain exact."
    if row["id"] == "HM10":
        row["change"] += " Market wiring tests additionally validate BOTH original policies before either transport factory, preserve configpolicy precedence on valid differences, and preserve all nonpolicy settings."

# Literal AST graph over actual Python source/test files, no module import or execution.
argv = ["rg", "--files", "src", "tests", "-g", "*.py"]
listed = subprocess.run(argv,cwd=ROOT,capture_output=True,timeout=30)
assert listed.returncode == 0, listed.stderr
files = sorted(line.replace("\\", "/") for line in listed.stdout.decode().splitlines())
module_paths = {}
for file in files:
    parts = Path(file).with_suffix("").parts
    if parts[0] == "src": parts = parts[1:]
    if parts[-1] == "__init__": parts = parts[:-1]
    module_paths[".".join(parts)] = file
edges = {}
for file in files:
    tree = ast.parse((ROOT/file).read_bytes(),filename=file)
    parts = Path(file).with_suffix("").parts
    if parts[0] == "src": parts = parts[1:]
    package = list(parts[:-1])
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node,ast.ImportFrom):
            module = node.module or ""
            if node.level:
                base = package[:len(package)-(node.level-1)]
                module = ".".join(base+([module] if module else []))
            imports.add(module)
            imports.update(f"{module}.{alias.name}" for alias in node.names if alias.name != "*")
    edges[file] = sorted(module_paths[name] for name in imports if name in module_paths)
helper_seeds = ["tests/unit/binance_read/rig.py","tests/unit/binance_market/rest_support.py",
                "tests/unit/marketdata/hubrig.py","tests/integration/marketdata/replay.py"]
source_seeds = [row["path"] for row in json.loads(api_path.read_bytes())["actual_source_ownership"]]
def closure(seeds):
    reached = set(seeds)
    while True:
        added = {file for file,imports in edges.items() if any(item in reached for item in imports)}
        previous = len(reached)
        reached.update(added)
        if len(reached) == previous: return reached
helper_reached, source_reached = closure(helper_seeds), closure(source_seeds)
def test_paths(items):
    return sorted(path for path in items if path.startswith("tests/") and Path(path).name.startswith("test_"))
consumers = {"status":"LITERAL_AST_REVERSE_IMPORT_CLOSURE_NOT_DYNAMIC_OR_RUNTIME_PROOF",
    "enumeration_argv":argv,"parsed_python_files":len(files),
    "helper_seeds":helper_seeds,"helper_test_modules":test_paths(helper_reached),
    "source_seeds":source_seeds,"source_test_modules":test_paths(source_reached),
    "all_test_modules":test_paths(helper_reached|source_reached),
    "pins":{path:pin(ROOT/path) for path in sorted(helper_reached|source_reached) if path.startswith("tests/")},
    "edges":{path:edges[path] for path in sorted(helper_reached|source_reached)},
    "limits":"Literal import and from-import paths only, including aliases/from-package submodule candidates. No arbitrary dynamic import/reflection/monkeypatch or runtime collection closure claimed. No tests executed."}
consumer_path = CACHE / "runtime-clock-hooks-test-consumers.json"
with consumer_path.open("xb") as handle:
    handle.write((json.dumps(consumers,indent=2)+"\n").encode())
plan["execution_plan"]["literal_consumers"] = {"path":str(consumer_path.relative_to(ROOT)),**pin(consumer_path),
    "helper_test_module_count":len(consumers["helper_test_modules"]),"source_test_module_count":len(consumers["source_test_modules"]),
    "all_test_module_count":len(consumers["all_test_modules"])}
plan["execution_plan"]["fixture_consumers"] = "Exact literal reverse-import closure is in companion JSON, with all test pins and graph edges. Root chooses one composed affected run after final freeze. This static module list is not a collected test count or full dynamic source authority."
plan["read_pins"]["tests/unit/ctl/test_market_real_wiring.py"] = pin(ROOT/"tests/unit/ctl/test_market_real_wiring.py")
PLAN.write_bytes((json.dumps(plan,indent=2)+"\n").encode())
md = """# Finite runtime clock hook test migration — final read-only plan

Final API127d1c7d/MD9cd4ca0b is the prerequisite, not code authorization. Previous b5daa/26cd plan bytes are retained under runtime-clock-hooks-test-plan-history. No product file, test file or runtime was touched.

Proposed tracked test ownership is exactly16paths, including NEW tests/unit/marketdata/owned_clock_support.py and NEW tests/unit/ctl/test_clock_hooks.py. The14existing paths are listed individually in JSON with their exact preclaim hashes. Accepted test_clock_service.py stays unchanged; its93/98 prior result is preserved and any later execution must be justified by the nowchanged source cutset. JSON has ten concrete migrations HM01–HM10 and eleven finite groups HC01–HC11.

Thirty constructor sites are not the consumed-test surface. The literal rg scan retains all actual estimator sample/policy/report consumers. A separate complete literal AST reverse-import graph over actual src/tests Python files produces pinned helper/source test-consumer lists and edges; it explicitly excludes any claim about dynamic imports, runtime collection or source authority. These lists determine the composed affected run after freeze, rather than silently running only30direct sites.

Native scripted/loopback read fixtures build actual bundle/default pools and new_adapter(credentials=explicitNoneoractualtestcredentials), preserving original settings/key/error/lifetime targets. Warm and transport interval tests inspect actual controller.capture().snapshot.samples after real measurements, not an external estimator or imported raw sample. Shared-budget negatives get all valid new dependencies and reach their original missing-host/split-pool ValueError with zero HTTP. The deleted adapter optional-budget API is replaced honestly by explicit native/default composition and required collaborator signature tests, not an accidental missing-argument pass.

The controlled marketdata helper assembles actual production _Provider/_BinanceClockService with an actual MemoryRiskRepository/controller and ONE MeteredRest(FakeMarketRestorReplayRest)/window. It reuses actual round/probe/CAS code, not fabricated reports or copied logic. Existing captured fake-port facts, error queues and virtual waiter remain intact. This private test assembly is not native bootstrap authority; separate actual native wiring proves that closed graph. Isolated market-client tests retain their explicitly controlled ExchangeNowSource while sharing actual native raw client/pools, so no unsolicited calibration alters budget/count oracles.

ClockSync genuine stale races test completion-anchored5..60s scheduling, exact counters and mixed installed+STALE with no false successful-round timestamp. Old physical-error/rejection anchors remain distinct. Hub public invalidation must publish clock immediately after valid store invalidation, before epoch/restart/nativeclock/mirrors. Restart-books and changed-epoch mirror failures retain the real invalidated root; empty reason publishes nothing; normal flow calls one actual control.

Root's two exact choices are adopted in this plan. Literal1ns ceiling remains ONLY an UNTRUSTED readonly L0 arithmetic unit; actual owner tests separately cover measurable Q−1/Q/Q+1/147Q−1 plus minimum500000→1ms through real probes. ORIGINAL market read settings including its nested policy and ORIGINAL configpolicy are both strictly checked BEFORE effective replacement and BOTH transport factories. Configpolicy wins valid differences; every nonpolicy field remains. Paired default erasure and native corruption on either original must fail before factory callbacks, while normal complete defaults pass.

No thresholds/defaults are loosened, no fake account/approval/report/source authority is created, and no current ENTRY/full69+prelude/durable/dispatch/aggregate lifetime claim follows. New synchronized claim, exact path ownership, source/test freeze and root/peer review must precede the first focused runtime.
"""
MD.write_text(md,encoding="utf8",newline="\n")
print(json.dumps({"json":pin(PLAN),"md":pin(MD),"consumers":pin(consumer_path),
    "owned_paths":len(owned),"helper_test_modules":len(consumers["helper_test_modules"]),
    "source_test_modules":len(consumers["source_test_modules"]),"all_test_modules":len(consumers["all_test_modules"])}))
