"""One isolated Windows run of affected native clock-hook modules."""
from __future__ import annotations
import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PRODUCTION = {'trader_domain.clock_service': 'src/trader_domain/clock_service.py', 'trader.admin.ctl.clock_service': 'src/trader/admin/ctl/clock_service.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader_domain.clock': 'src/trader_domain/clock.py', 'trader.adapters.binance.adapter': 'src/trader/adapters/binance/adapter.py', 'trader.adapters.binance.client': 'src/trader/adapters/binance/client.py', 'trader.adapters.binance.market_client': 'src/trader/adapters/binance/market_client.py', 'trader.adapters.binance.endpoints': 'src/trader/adapters/binance/endpoints.py', 'trader.adapters.base.transport.signing': 'src/trader/adapters/base/transport/signing.py', 'trader.marketdata.clock_sync': 'src/trader/marketdata/clock_sync.py', 'trader.marketdata.restmeter': 'src/trader/marketdata/restmeter.py', 'trader.marketdata.session': 'src/trader/marketdata/session.py', 'trader_domain.market_ports': 'src/trader_domain/market_ports.py', 'trader.adapters.binance.settings': 'src/trader/adapters/binance/settings.py', 'trader.admin.ctl.market_real_wiring': 'src/trader/admin/ctl/market_real_wiring.py', 'trader.admin.ctl.real_wiring': 'src/trader/admin/ctl/real_wiring.py'}
AUXILIARY = {'tests.unit.binance_read.rig': 'tests/unit/binance_read/rig.py', 'tests.unit.binance_market.rest_support': 'tests/unit/binance_market/rest_support.py', 'tests.unit.marketdata.hubrig': 'tests/unit/marketdata/hubrig.py', 'tests.integration.marketdata.replay': 'tests/integration/marketdata/replay.py', 'tests.unit.marketdata.owned_clock_support': 'tests/unit/marketdata/owned_clock_support.py'}
TESTS = ('tests/contract/transport/test_session_clock.py', 'tests/integration/marketdata/test_recordings.py', 'tests/integration/marketdata/test_replay_faults.py', 'tests/integration/marketdata/test_replay_no_flap.py', 'tests/integration/marketdata/test_replay_resume.py', 'tests/integration/marketdata/test_replay_spot_rule.py', 'tests/integration/marketdata/test_replay_throttled.py', 'tests/integration/risk/test_replay_gates.py', 'tests/unit/adapters/binance/test_parse_instrument_risk.py', 'tests/unit/binance_market/test_book_ticker_last_update_id.py', 'tests/unit/binance_market/test_exchange_now.py', 'tests/unit/binance_market/test_market_client.py', 'tests/unit/binance_market/test_market_client_failures.py', 'tests/unit/binance_market/test_market_client_loopback.py', 'tests/unit/binance_market/test_parse_market_rest.py', 'tests/unit/binance_market/test_parse_market_rest_rejections.py', 'tests/unit/binance_market/test_shared_budgets.py', 'tests/unit/binance_read/test_adapter_behaviour.py', 'tests/unit/binance_read/test_book_tickers.py', 'tests/unit/binance_read/test_clock_offset.py', 'tests/unit/binance_read/test_coin_m_read.py', 'tests/unit/binance_read/test_loopback_faults.py', 'tests/unit/binance_read/test_loopback_reads.py', 'tests/unit/binance_read/test_outcome_classes.py', 'tests/unit/binance_read/test_scope_law.py', 'tests/unit/binance_read/test_secret_hygiene.py', 'tests/unit/binance_read/test_trading_status.py', 'tests/unit/binance_read/test_warm_clock_probes.py', 'tests/unit/ctl/test_clock_hooks.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/ctl/test_market_book.py', 'tests/unit/ctl/test_market_bootstrap.py', 'tests/unit/ctl/test_market_candles.py', 'tests/unit/ctl/test_market_commands.py', 'tests/unit/ctl/test_market_diagnostics_common.py', 'tests/unit/ctl/test_market_entry.py', 'tests/unit/ctl/test_market_listing_unread.py', 'tests/unit/ctl/test_market_loopback_hub.py', 'tests/unit/ctl/test_market_plan.py', 'tests/unit/ctl/test_market_plan_diagnostics.py', 'tests/unit/ctl/test_market_real_wiring.py', 'tests/unit/ctl/test_market_watch.py', 'tests/unit/ctl/test_read_notes.py', 'tests/unit/ctl/test_real_wiring.py', 'tests/unit/ctl/test_verdict_and_wait.py', 'tests/unit/marketcheck/test_checks_hub.py', 'tests/unit/marketcheck/test_checks_listing.py', 'tests/unit/marketcheck/test_runner.py', 'tests/unit/marketcheck/test_runner_observation.py', 'tests/unit/marketdata/test_clock_sync.py', 'tests/unit/marketdata/test_hub_api.py', 'tests/unit/marketdata/test_hub_candles.py', 'tests/unit/marketdata/test_hub_day.py', 'tests/unit/marketdata/test_hub_pool_reserve.py', 'tests/unit/marketdata/test_hub_scale.py', 'tests/unit/marketdata/test_hub_startup.py', 'tests/unit/marketdata/test_hub_throttled_grace.py', 'tests/unit/marketdata/test_hub_verdicts.py', 'tests/unit/marketdata/test_publisher.py', 'tests/unit/marketdata/test_quality_publication.py', 'tests/unit/marketdata/test_reconcile.py', 'tests/unit/marketdata/test_refresh.py', 'tests/unit/marketdata/test_restmeter.py', 'tests/unit/risk/test_engine_family_gates.py', 'tests/unit/risk/test_inputs.py', 'tests/unit/transport/test_signing.py', 'tests/unit/transport/test_signing_rsa.py', 'tests/unit/venues/test_segment_guards.py')
FILES = tuple(PRODUCTION.values()) + tuple(AUXILIARY.values()) + TESTS


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def pins() -> dict[str, str]:
    return {name: sha((ROOT / name).read_bytes()) for name in FILES}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins", required=True)
    args = parser.parse_args()
    pin_path = Path(args.pins).resolve(strict=True)
    assert pin_path.is_relative_to(ROOT) and not pin_path.is_symlink()
    pin_bytes = pin_path.read_bytes()
    reviewed = json.loads(pin_bytes)
    assert isinstance(reviewed, dict) and set(FILES) <= set(reviewed)
    expected = {name: reviewed[name] for name in FILES}
    assert all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in expected.values())
    before = pins()
    assert before == expected, "reviewed pins differ; nothing run"
    folder = HERE / ("runtime-clock-hooks-windows-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    child = "\nimport hashlib, importlib, json, platform, sys\nfrom pathlib import Path\nroot=Path.cwd();folder=Path(sys.argv[1]);expected=json.loads(sys.argv[2]);production=json.loads(sys.argv[3]);tests=json.loads(sys.argv[4]);auxiliary=json.loads(sys.argv[5])\nassert platform.python_version()=='3.14.6' and sys.platform=='win32'\nassert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()\nassert Path(sys.pycache_prefix)==folder/'fresh-cache'\nsys.path[:0]=[str(root/'src'),str(root)]\nproof={'python':sys.version,'platform':sys.platform,'executable':sys.executable,\n       'dont_write_bytecode':sys.dont_write_bytecode,'pycache_prefix':sys.pycache_prefix,\n       'production':{},'auxiliary':{},\n       'collected':[],'deselected':[],'test_modules':{}}\nfor name,relative in production.items():\n    module=importlib.import_module(name);origin=Path(module.__file__).resolve()\n    assert origin==root/relative\n    digest=hashlib.sha256(origin.read_bytes()).hexdigest();assert digest==expected[relative]\n    proof['production'][name]={'path':str(origin),'sha256':digest}\ndef write_new(name,value):\n    with (folder/name).open('x',encoding='utf-8',newline='\\n') as stream:\n        json.dump(value,stream,indent=2);stream.write('\\n')\nimport pytest\nclass Proof:\n    def pytest_deselected(self,items):\n        proof['deselected'].extend(item.nodeid for item in items)\n    def pytest_collection_finish(self,session):\n        from hypothesis import settings\n        active=settings()\n        assert active.max_examples==500 and active.derandomize and active.database is None and active.deadline is None\n        proof['hypothesis']={'max_examples':active.max_examples,'derandomize':active.derandomize,\n                            'database_none':active.database is None,'deadline_none':active.deadline is None}\n        for item in session.items:\n            path=Path(item.module.__file__).resolve();name=path.relative_to(root).as_posix()\n            assert name in tests\n            digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest==expected[name]\n            proof['test_modules'][name]={'path':str(path),'sha256':digest}\n            proof['collected'].append(item.nodeid)\n        for module_name,relative in auxiliary.items():\n            module=sys.modules.get(module_name)\n            assert module is not None, module_name\n            origin=Path(module.__file__).resolve()\n            assert origin==root/relative\n            digest=hashlib.sha256(origin.read_bytes()).hexdigest();assert digest==expected[relative]\n            proof['auxiliary'][module_name]={'path':str(origin),'sha256':digest}\n        assert set(proof['test_modules'])==set(tests)\n        assert proof['collected']\n        assert proof['deselected']==[]\n        write_new('collection.json',proof)\ncode=None\ntry:\n    code=pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),\n                     '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',\n                     *tests],plugins=[Proof()])\nfinally:\n    proof['pytest_exit']=None if code is None else int(code)\n    proof['source_hashes_after']={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in expected}\n    write_new('identity.json',proof)\nassert proof['source_hashes_after']==expected\nraise SystemExit(code)\n"
    with (folder / "child.py").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(child)
    command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-X",
               "pycache_prefix=" + str(folder / "fresh-cache"), str(folder / "child.py"),
               str(folder), json.dumps(expected), json.dumps(PRODUCTION), json.dumps(TESTS), json.dumps(AUXILIARY)]
    receipt = {"schema": "runtime-clock-hooks-windows-focused-v1", "utc": datetime.now(UTC).isoformat(),
               "helper_sha256": sha(Path(__file__).read_bytes()), "before": before,
               "pins_sha256": sha(pin_bytes), "command": command,
               "scope": "Actual clock-hook affected modules; native production origins and pinned test modules, no full source-owner/ENTRY acceptance"}
    env = dict(os.environ, HYPOTHESIS_PROFILE="gate", PYTHONHASHSEED="1", PYTHONUTF8="1")
    done = None
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="backslashreplace", env=env, timeout=1200, check=False)
        stdout, stderr = done.stdout, done.stderr
        receipt["exit"] = done.returncode
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        stdout = getattr(exc, "stdout", None) or ""
        stderr = getattr(exc, "stderr", None) or ""
    for name, raw in (("stdout.txt", stdout), ("stderr.txt", stderr)):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="backslashreplace")
        with (folder / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(raw)
    receipt["after"] = pins()
    receipt["unchanged"] = receipt["after"] == before and pin_path.read_bytes() == pin_bytes
    counts = None
    identities = False
    try:
        tree = ET.parse(folder / "tests.xml")
        cases = list(tree.iter("testcase"))
        counts = {"tests": len(cases), **{key: len(tree.findall(".//" + tag)) for key, tag in
                  (("failures", "failure"), ("errors", "error"), ("skipped", "skipped"))}}
        identity = json.loads((folder / "identity.json").read_bytes())
        collection = json.loads((folder / "collection.json").read_bytes())
        xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
                   for case in cases]
        identities = (len(set(identity["collected"])) == counts["tests"] > 0
                      and len(set(xml_ids)) == counts["tests"]
                      and sorted(xml_ids) == sorted(identity["collected"])
                      and identity["collected"] == collection["collected"]
                      and identity["source_hashes_after"] == expected
                      and identity["pytest_exit"] == 0
                      and identity["deselected"] == collection["deselected"] == [])
    except Exception as exc:
        receipt["proof_error"] = {"type": type(exc).__name__, "message": str(exc)}
    receipt["expected_deselection"] = None
    receipt["counts"] = counts
    receipt["identities_complete"] = identities
    passed = bool(done is not None and done.returncode == 0 and receipt["unchanged"] and identities
                  and counts and counts["failures"] == counts["errors"] == counts["skipped"] == 0)
    receipt["passed"] = passed
    write_new(folder / "receipt.json", receipt)
    print(json.dumps({"receipt": str(folder / "receipt.json"), "passed": passed, "counts": counts}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
