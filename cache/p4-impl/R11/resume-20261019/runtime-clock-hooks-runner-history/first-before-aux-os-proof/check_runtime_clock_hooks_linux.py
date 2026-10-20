"""Focused R11 actual clock-hook migration only; no phase acceptance.
Run only after root review and final actual-source/affected-test external hash freeze.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
LABEL = "crypto.p4.runtime-clock-hooks.owner"
PRODUCTION = {'trader_domain.clock_service': 'src/trader_domain/clock_service.py', 'trader.admin.ctl.clock_service': 'src/trader/admin/ctl/clock_service.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader_domain.clock': 'src/trader_domain/clock.py', 'trader.adapters.binance.adapter': 'src/trader/adapters/binance/adapter.py', 'trader.adapters.binance.client': 'src/trader/adapters/binance/client.py', 'trader.adapters.binance.market_client': 'src/trader/adapters/binance/market_client.py', 'trader.adapters.binance.endpoints': 'src/trader/adapters/binance/endpoints.py', 'trader.adapters.base.transport.signing': 'src/trader/adapters/base/transport/signing.py', 'trader.marketdata.clock_sync': 'src/trader/marketdata/clock_sync.py', 'trader.marketdata.restmeter': 'src/trader/marketdata/restmeter.py', 'trader.marketdata.session': 'src/trader/marketdata/session.py', 'trader_domain.market_ports': 'src/trader_domain/market_ports.py', 'trader.adapters.binance.settings': 'src/trader/adapters/binance/settings.py', 'trader.admin.ctl.market_real_wiring': 'src/trader/admin/ctl/market_real_wiring.py', 'trader.admin.ctl.real_wiring': 'src/trader/admin/ctl/real_wiring.py'}
TEST_MODULES = ('tests/contract/transport/test_session_clock.py', 'tests/integration/marketdata/test_recordings.py', 'tests/integration/marketdata/test_replay_faults.py', 'tests/integration/marketdata/test_replay_no_flap.py', 'tests/integration/marketdata/test_replay_resume.py', 'tests/integration/marketdata/test_replay_spot_rule.py', 'tests/integration/marketdata/test_replay_throttled.py', 'tests/integration/risk/test_replay_gates.py', 'tests/unit/adapters/binance/test_parse_instrument_risk.py', 'tests/unit/binance_market/test_book_ticker_last_update_id.py', 'tests/unit/binance_market/test_exchange_now.py', 'tests/unit/binance_market/test_market_client.py', 'tests/unit/binance_market/test_market_client_failures.py', 'tests/unit/binance_market/test_market_client_loopback.py', 'tests/unit/binance_market/test_parse_market_rest.py', 'tests/unit/binance_market/test_parse_market_rest_rejections.py', 'tests/unit/binance_market/test_shared_budgets.py', 'tests/unit/binance_read/test_adapter_behaviour.py', 'tests/unit/binance_read/test_book_tickers.py', 'tests/unit/binance_read/test_clock_offset.py', 'tests/unit/binance_read/test_coin_m_read.py', 'tests/unit/binance_read/test_loopback_faults.py', 'tests/unit/binance_read/test_loopback_reads.py', 'tests/unit/binance_read/test_outcome_classes.py', 'tests/unit/binance_read/test_scope_law.py', 'tests/unit/binance_read/test_secret_hygiene.py', 'tests/unit/binance_read/test_trading_status.py', 'tests/unit/binance_read/test_warm_clock_probes.py', 'tests/unit/ctl/test_clock_hooks.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/ctl/test_market_book.py', 'tests/unit/ctl/test_market_bootstrap.py', 'tests/unit/ctl/test_market_candles.py', 'tests/unit/ctl/test_market_commands.py', 'tests/unit/ctl/test_market_diagnostics_common.py', 'tests/unit/ctl/test_market_entry.py', 'tests/unit/ctl/test_market_listing_unread.py', 'tests/unit/ctl/test_market_loopback_hub.py', 'tests/unit/ctl/test_market_plan.py', 'tests/unit/ctl/test_market_plan_diagnostics.py', 'tests/unit/ctl/test_market_real_wiring.py', 'tests/unit/ctl/test_market_watch.py', 'tests/unit/ctl/test_read_notes.py', 'tests/unit/ctl/test_real_wiring.py', 'tests/unit/ctl/test_verdict_and_wait.py', 'tests/unit/marketcheck/test_checks_hub.py', 'tests/unit/marketcheck/test_checks_listing.py', 'tests/unit/marketcheck/test_runner.py', 'tests/unit/marketcheck/test_runner_observation.py', 'tests/unit/marketdata/test_clock_sync.py', 'tests/unit/marketdata/test_hub_api.py', 'tests/unit/marketdata/test_hub_candles.py', 'tests/unit/marketdata/test_hub_day.py', 'tests/unit/marketdata/test_hub_pool_reserve.py', 'tests/unit/marketdata/test_hub_scale.py', 'tests/unit/marketdata/test_hub_startup.py', 'tests/unit/marketdata/test_hub_throttled_grace.py', 'tests/unit/marketdata/test_hub_verdicts.py', 'tests/unit/marketdata/test_publisher.py', 'tests/unit/marketdata/test_quality_publication.py', 'tests/unit/marketdata/test_reconcile.py', 'tests/unit/marketdata/test_refresh.py', 'tests/unit/marketdata/test_restmeter.py', 'tests/unit/risk/test_engine_family_gates.py', 'tests/unit/risk/test_inputs.py', 'tests/unit/transport/test_signing.py', 'tests/unit/transport/test_signing_rsa.py', 'tests/unit/venues/test_segment_guards.py', 'tests/architecture/test_import_contracts.py', 'tests/architecture/test_tripwires.py')
TESTS = ('tests/contract/transport/test_session_clock.py', 'tests/integration/marketdata/test_recordings.py', 'tests/integration/marketdata/test_replay_faults.py', 'tests/integration/marketdata/test_replay_no_flap.py', 'tests/integration/marketdata/test_replay_resume.py', 'tests/integration/marketdata/test_replay_spot_rule.py', 'tests/integration/marketdata/test_replay_throttled.py', 'tests/integration/risk/test_replay_gates.py', 'tests/unit/adapters/binance/test_parse_instrument_risk.py', 'tests/unit/binance_market/test_book_ticker_last_update_id.py', 'tests/unit/binance_market/test_exchange_now.py', 'tests/unit/binance_market/test_market_client.py', 'tests/unit/binance_market/test_market_client_failures.py', 'tests/unit/binance_market/test_market_client_loopback.py', 'tests/unit/binance_market/test_parse_market_rest.py', 'tests/unit/binance_market/test_parse_market_rest_rejections.py', 'tests/unit/binance_market/test_shared_budgets.py', 'tests/unit/binance_read/test_adapter_behaviour.py', 'tests/unit/binance_read/test_book_tickers.py', 'tests/unit/binance_read/test_clock_offset.py', 'tests/unit/binance_read/test_coin_m_read.py', 'tests/unit/binance_read/test_loopback_faults.py', 'tests/unit/binance_read/test_loopback_reads.py', 'tests/unit/binance_read/test_outcome_classes.py', 'tests/unit/binance_read/test_scope_law.py', 'tests/unit/binance_read/test_secret_hygiene.py', 'tests/unit/binance_read/test_trading_status.py', 'tests/unit/binance_read/test_warm_clock_probes.py', 'tests/unit/ctl/test_clock_hooks.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/ctl/test_market_book.py', 'tests/unit/ctl/test_market_bootstrap.py', 'tests/unit/ctl/test_market_candles.py', 'tests/unit/ctl/test_market_commands.py', 'tests/unit/ctl/test_market_diagnostics_common.py', 'tests/unit/ctl/test_market_entry.py', 'tests/unit/ctl/test_market_listing_unread.py', 'tests/unit/ctl/test_market_loopback_hub.py', 'tests/unit/ctl/test_market_plan.py', 'tests/unit/ctl/test_market_plan_diagnostics.py', 'tests/unit/ctl/test_market_real_wiring.py', 'tests/unit/ctl/test_market_watch.py', 'tests/unit/ctl/test_read_notes.py', 'tests/unit/ctl/test_real_wiring.py', 'tests/unit/ctl/test_verdict_and_wait.py', 'tests/unit/marketcheck/test_checks_hub.py', 'tests/unit/marketcheck/test_checks_listing.py', 'tests/unit/marketcheck/test_runner.py', 'tests/unit/marketcheck/test_runner_observation.py', 'tests/unit/marketdata/test_clock_sync.py', 'tests/unit/marketdata/test_hub_api.py', 'tests/unit/marketdata/test_hub_candles.py', 'tests/unit/marketdata/test_hub_day.py', 'tests/unit/marketdata/test_hub_pool_reserve.py', 'tests/unit/marketdata/test_hub_scale.py', 'tests/unit/marketdata/test_hub_startup.py', 'tests/unit/marketdata/test_hub_throttled_grace.py', 'tests/unit/marketdata/test_hub_verdicts.py', 'tests/unit/marketdata/test_publisher.py', 'tests/unit/marketdata/test_quality_publication.py', 'tests/unit/marketdata/test_reconcile.py', 'tests/unit/marketdata/test_refresh.py', 'tests/unit/marketdata/test_restmeter.py', 'tests/unit/risk/test_engine_family_gates.py', 'tests/unit/risk/test_inputs.py', 'tests/unit/transport/test_signing.py', 'tests/unit/transport/test_signing_rsa.py', 'tests/unit/venues/test_segment_guards.py', 'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src', 'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract', 'tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree')
NEW_FILES = frozenset({'tests/unit/ctl/test_clock_hooks.py', 'tests/unit/marketdata/owned_clock_support.py'})
PINNED_FILES = tuple(PRODUCTION.values()) + TEST_MODULES



def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def inventory() -> dict[str, str]:
    raw = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "ls-files", "-z"], cwd=ROOT)
    tracked = {name for name in raw.decode("utf-8").split("\0") if name}
    if len(tracked - NEW_FILES) != 924:
        raise RuntimeError("expected924 canonical tracked base paths; no partial inventory")
    result = {}
    for name in sorted(tracked | NEW_FILES):
        path = ROOT / name
        if path.is_symlink() or path.is_junction() or not path.is_file():
            raise RuntimeError(f"missing or nonregular canonical input: {name}")
        result[name] = sha(path.read_bytes())
    if len(result) != 926:
        raise RuntimeError("expected926canonical inputs, new source and test files explicitly included")
    return result


def captured(command: list[str], timeout: int = 30) -> dict[str, object]:
    done = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="backslashreplace", timeout=timeout, check=False,
    )
    return {"command": command, "exit": done.returncode,
            "stdout": done.stdout, "stderr": done.stderr}


def owned_remove(container: str, owner_run_id: str, folder: Path) -> dict[str, object]:
    inspected = captured(["docker", "inspect", container])
    write_new(folder / ("cleanup-inspect-"+container[:12]+".json"), inspected)
    if inspected["exit"] != 0:
        raise RuntimeError("cannot verify owned container before removal")
    rows = json.loads(str(inspected["stdout"]))
    if len(rows) != 1 or rows[0]["Id"] != container:
        raise RuntimeError("container identity changed; no removal")
    if rows[0]["Config"]["Labels"].get(LABEL) != owner_run_id:
        raise RuntimeError("container owner mismatch; no removal")
    if rows[0]["Image"] != IMAGE:
        raise RuntimeError("container image mismatch; no removal")
    result = captured(["docker", "rm", "-f", container])
    if result["exit"] != 0:
        raise RuntimeError("owned container cleanup failed")
    return result


def linux(expected: dict[str, str], folder: Path, owner_run_id: str, log: object) -> dict[str, object]:
    image_command = ["docker", "image", "inspect", IMAGE]
    try:
        image = captured(image_command)
    except subprocess.TimeoutExpired as exc:
        write_new(folder / "image-inspect.json", {
            "command": image_command, "exit": None, "timeout_seconds": exc.timeout,
            "stdout": exc.stdout.decode("utf-8", errors="backslashreplace") if isinstance(exc.stdout, bytes) else exc.stdout,
            "stderr": exc.stderr.decode("utf-8", errors="backslashreplace") if isinstance(exc.stderr, bytes) else exc.stderr,
            "error": "TimeoutExpired",
        })
        raise
    write_new(folder / "image-inspect.json", image)
    if image["exit"] != 0:
        raise RuntimeError("Docker image inspect failed; raw result preserved; no pull permitted")
    image_rows = json.loads(str(image["stdout"]))
    if len(image_rows) != 1 or image_rows[0]["Id"] != IMAGE:
        raise RuntimeError("actual image identity differs")
    write_new(folder / "image.json", image_rows)
    child = r'''
import hashlib,importlib,json,os,platform,sys
from pathlib import Path
sys.path[:0]=['/repo/src','/repo']
expected=json.loads(sys.argv[1]);tests=json.loads(sys.argv[2]);test_modules={node.split('::')[0] for node in tests}
assert platform.python_version()=='3.14.8' and sys.platform=='linux'
assert (os.getuid(),os.getgid())==(1000,1000)
assert Path(sys.executable).resolve()==Path('/opt/venv/bin/python').resolve()
assert sys.dont_write_bytecode and sys.pycache_prefix=='/tmp/runtime-clock-hooks-pycache'
assert not Path(sys.pycache_prefix).exists()
proof={'python':sys.version,'platform':sys.platform,'machine':platform.machine(),'uid':os.getuid(),'gid':os.getgid(),'executable':sys.executable,'pycache_prefix':sys.pycache_prefix,'production':{},'collected':[],'deselected':[],'test_modules':{}}
for name,path in [('trader_domain.clock_service', 'src/trader_domain/clock_service.py'), ('trader.admin.ctl.clock_service', 'src/trader/admin/ctl/clock_service.py'), ('trader.risk.memory_store', 'src/trader/risk/memory_store.py'), ('trader.risk.clock_source', 'src/trader/risk/clock_source.py'), ('trader_domain.clock', 'src/trader_domain/clock.py'), ('trader.adapters.binance.adapter', 'src/trader/adapters/binance/adapter.py'), ('trader.adapters.binance.client', 'src/trader/adapters/binance/client.py'), ('trader.adapters.binance.market_client', 'src/trader/adapters/binance/market_client.py'), ('trader.adapters.binance.endpoints', 'src/trader/adapters/binance/endpoints.py'), ('trader.adapters.base.transport.signing', 'src/trader/adapters/base/transport/signing.py'), ('trader.marketdata.clock_sync', 'src/trader/marketdata/clock_sync.py'), ('trader.marketdata.restmeter', 'src/trader/marketdata/restmeter.py'), ('trader.marketdata.session', 'src/trader/marketdata/session.py'), ('trader_domain.market_ports', 'src/trader_domain/market_ports.py'), ('trader.adapters.binance.settings', 'src/trader/adapters/binance/settings.py'), ('trader.admin.ctl.market_real_wiring', 'src/trader/admin/ctl/market_real_wiring.py'), ('trader.admin.ctl.real_wiring', 'src/trader/admin/ctl/real_wiring.py')]:
    module=importlib.import_module(name);actual=Path(module.__file__).resolve()
    assert actual==Path('/repo')/path
    digest=hashlib.sha256(actual.read_bytes()).hexdigest();assert digest==expected[path]
    proof['production'][name]={'path':str(actual),'sha256':digest}
import pytest
class Proof:
    def pytest_deselected(self,items):
        proof['deselected'].extend(item.nodeid for item in items)
    def pytest_collection_finish(self,session):
        from hypothesis import settings
        active=settings()
        assert active.max_examples==500 and active.derandomize and active.database is None and active.deadline is None
        proof['hypothesis']={'max_examples':active.max_examples,'derandomize':active.derandomize,'database_none':active.database is None,'deadline_none':active.deadline is None}
        for item in session.items:
            path=Path(item.module.__file__).resolve();relative=path.relative_to('/repo').as_posix()
            assert relative in test_modules
            digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest==expected[relative]
            proof['test_modules'][relative]={'path':str(path),'sha256':digest}
            proof['collected'].append(item.nodeid)
        assert set(proof['test_modules'])==test_modules and proof['collected']
        assert proof['deselected']==[]
code=pytest.main(['-q','-p','no:cacheprovider','--basetemp=/tmp/runtime-clock-pytest','--junitxml=/evidence/tests.xml',*tests],plugins=[Proof()])
proof['pytest_exit']=int(code)
proof['source_hashes_after']={p:hashlib.sha256((Path('/repo')/p).read_bytes()).hexdigest() for p in expected}
assert proof['source_hashes_after']==expected
with Path('/evidence/imports.json').open('x',encoding='utf-8') as stream:json.dump(proof,stream,indent=2)
raise SystemExit(code)
'''
    name = "crypto-p4-runtime-clock-" + owner_run_id
    command = ["docker", "create", "--name", name, "--label", LABEL + "=" + owner_run_id,
               "--network", "none", "--pull=never", "--tmpfs", "/tmp:rw,mode=1777",
               "--tmpfs", "/repo/.cache:rw,mode=1777", "-e", "HYPOTHESIS_PROFILE=gate",
               "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONHASHSEED=1",
               "-e", "PYTHONUTF8=1", "-e", "TZ=UTC", "-e", "LANG=C.UTF-8",
               "--mount", f"type=bind,source={ROOT},target=/repo,readonly",
               "--mount", f"type=bind,source={folder},target=/evidence", "-w", "/repo",
               IMAGE, "/opt/venv/bin/python", "-I", "-B", "-X",
               "pycache_prefix=/tmp/runtime-clock-hooks-pycache", "-c", child, json.dumps(expected), json.dumps(TESTS)]
    write_new(folder / "request.json", {"command": command, "owner_run_id": owner_run_id,
              "image": IMAGE, "scope": "Focused R11 actual clock-hook migration, affected fixture/runtime modules plus five architecture controls;926inputs; no source freshness or full gate or phase acceptance"})
    try:
        created = captured(command)
    except subprocess.TimeoutExpired:
        recovered = captured(["docker", "inspect", name])
        write_new(folder / "create-timeout-inspect.json", recovered)
        if recovered["exit"] == 0:
            rows = json.loads(str(recovered["stdout"]))
            if len(rows) != 1 or rows[0]["Config"]["Labels"].get(LABEL) != owner_run_id:
                raise RuntimeError("ambiguous create ownership; no removal")
            write_new(folder / "create-timeout-cleanup.json", owned_remove(rows[0]["Id"], owner_run_id, folder))
        raise
    write_new(folder / "create.json", created)
    if created["exit"] != 0:
        raise RuntimeError("create failed; no name-based cleanup is authorized")
    container = str(created["stdout"]).strip()
    if not re.fullmatch(r"[0-9a-f]{64}", container):
        raise RuntimeError("create did not return an exact owned container ID")
    result: dict[str, object] = {"container_id": container}
    try:
        done = subprocess.run(["docker", "start", "-a", container], cwd=ROOT,
                              stdout=log, stderr=subprocess.STDOUT, timeout=1500, check=False)
        result["exit"] = done.returncode
    finally:
        try:
            result["cleanup"] = owned_remove(container, owner_run_id, folder)
        finally:
            write_new(folder / "container.json", result)
    proof = json.loads((folder / "imports.json").read_bytes())
    tree = ET.parse(folder / "tests.xml")
    cases = list(tree.iter("testcase"))
    counts = {key: len(tree.findall(".//" + tag)) for key, tag in
              [("failures", "failure"), ("errors", "error"), ("skipped", "skipped")]}
    counts["tests"] = len(cases)
    result["junit_counts"] = counts
    result["collected_nodeids"] = proof["collected"]
    result["complete"] = (result["exit"] == 0 and proof["pytest_exit"] == 0
                          and counts["tests"] == len(proof["collected"]) > 0
                          and counts["failures"] == counts["errors"] == counts["skipped"] == 0)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins", required=True, help="reviewed JSON object of exact actual-source/affected-test SHA256s")
    args = parser.parse_args()
    pin_path = Path(args.pins).resolve(strict=True)
    if not pin_path.is_relative_to(ROOT) or pin_path.is_symlink() or not pin_path.is_file():
        raise RuntimeError("pins must be a regular explicit project file")
    pin_bytes = pin_path.read_bytes()
    expected = json.loads(pin_bytes)
    if not isinstance(expected, dict) or set(expected) != set(PINNED_FILES):
        raise RuntimeError("exact actual-source/affected-test freeze pins required")
    if not all(isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) for value in expected.values()):
        raise RuntimeError("invalid frozen SHA256")
    before = inventory()
    if any(before[path] != value for path,value in expected.items()):
        raise RuntimeError("reviewed source/test pins differ; nothing run")
    owner_run_id = uuid.uuid4().hex
    folder = HERE / ("runtime-clock-hooks-linux-" + owner_run_id)
    folder.mkdir(exist_ok=False)
    started = datetime.now(timezone.utc).isoformat()
    result = {};error = None
    try:
        with (folder / "run.log").open("x",encoding="utf-8",newline="\n") as log:
            result = linux(expected,folder,owner_run_id,log)
    except Exception as exc:
        error = {"type":type(exc).__name__,"message":str(exc)}
    try:
        after = inventory()
        pins_unchanged = pin_path.read_bytes()==pin_bytes
    except Exception as exc:
        after = None;pins_unchanged = False
        error = {"type":type(exc).__name__,"message":str(exc)}
    complete = bool(result.get("complete")) and error is None and before==after and pins_unchanged
    receipt = {"schema":"phase4-runtime-clock-focused-v1","scope":"Focused R11 actual clock-hook migration only; no source authority or phase acceptance",
               "started_utc":started,"finished_utc":datetime.now(timezone.utc).isoformat(),
               "helper_sha256":sha(Path(__file__).read_bytes()),"expected":expected,"tests":TESTS,
               "pins_file_sha256":sha(pin_bytes),"pins_file_unchanged":pins_unchanged,
               "hashes_before":before,"hashes_after":after,"watched_count":len(before),
               "files_unchanged":before==after,"error":error,"result":result,
               "focused_acceptance":complete,"phase_acceptance":False}
    write_new(folder/"receipt.json",receipt)
    print(json.dumps({"receipt":str(folder/"receipt.json"),"complete":complete,"error":error}))
    return 0 if complete else 1

if __name__ == "__main__":
    raise SystemExit(main())

