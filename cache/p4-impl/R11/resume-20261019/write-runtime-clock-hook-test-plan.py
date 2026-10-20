"""Cache-only finite migration plan: reads/AST/hashes, never product imports."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
CACHE = Path(__file__).resolve().parent
API = CACHE / "runtime-clock-hooks-api.json"
MD = CACHE / "runtime-clock-hooks-api.md"
INV = CACHE / "runtime-clock-constructor-inventory.json"
api = json.loads(API.read_bytes())
inventory = json.loads(INV.read_bytes())
def pin(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
paths = sorted({row["path"] for row in inventory["sites"]} | {
    row["path"] for row in api["actual_source_ownership"]
} | {
    "tests/unit/binance_read/test_clock_offset.py", "tests/unit/ctl/test_market_real_wiring.py",
    "tests/unit/marketdata/test_hub_api.py", "tests/unit/ctl/support.py",
    "tests/unit/ctl/test_preflight_checks.py", "tests/unit/ctl/test_clock_service.py",
    "src/trader/marketdata/loopmon.py", "src/trader/risk/memory_store.py",
    "src/trader/risk/clock_source.py", "src/trader_domain/clock.py",
})
pins = {path: pin(ROOT / path) for path in paths}
assert pin(INV)["sha256"] == "76ca57821b640e661ab43b31e4233bfc0c8976edda32e97a2fecbd7881db71b3"
scan_argv = ["rg", "-n", r"rig\.estimator|\._estimator|\.estimator|ClockOffsetEstimator|OffsetSample|estimator\.samples|estimator\.policy|report\.accepted|\.calibration",
    "tests/unit/binance_read", "tests/unit/binance_market", "tests/unit/marketdata", "tests/unit/ctl",
    "tests/contract/transport/test_session_clock.py", "tests/integration/marketdata"]
scan = subprocess.run(scan_argv, cwd=ROOT, capture_output=True, timeout=30)
assert scan.returncode == 0, scan.stderr
scan_path = CACHE / "runtime-clock-hooks-consumed-surface.rg.txt"
with scan_path.open("xb") as handle:
    handle.write(scan.stdout)

migrations = [
 {"id":"HM01", "files":["tests/unit/binance_read/rig.py"],
  "refs":["LoopbackRig.adapter:150-163", "ScriptedRig.adapter:219-238"],
  "change":"Each existing adapter factory creates one actual BinanceClockBundle with its original settings, borrowed exact transport/Clock, one explicit default_budgets mapping and explicit empty diagnostic states/ledgers; calls new_adapter(credentials=existing real test credentials or explicit None).",
  "preserve":"All original settings overrides, key material/test signing protocol, connect/no-sync policy, timeout limits and adapter cleanup list. No extra calibration or constructor HTTP/read. Returned adapter retains original standalone transport-closing responsibility."},
 {"id":"HM02", "files":["tests/unit/binance_read/test_warm_clock_probes.py", "tests/contract/transport/test_session_clock.py"],
  "refs":["warm_clock_probes.build:50-62", "warm_clock_probes.run_round:87-93", "session_clock.round_on:47-72"],
  "change":"Replace returned external mutable estimator with actual repository.clock_source() inspection (or an explicit immutable samples tuple captured after the real round). All sample assertions read controller.capture().snapshot.samples; keep actual native bundle calibration/adapter lifecycle, never record/import a raw sample.",
  "preserve":"Exact SAMPLES, asymmetric link and setup arithmetic, throw-away warmup, connection/drop ordering, weight, last_error/429/418/parse rejection and property-test truth-interval oracles. Loopback contract still closes only its actual adapter transport in finally."},
 {"id":"HM03", "files":["tests/unit/binance_market/rest_support.py"],
  "refs":["scripted_market:119-160", "loopback_market:177-210"],
  "change":"Build actual native bundle+new_adapter(None) using one original shared pool. Unit market parser/klines fixtures may retain their explicitly controlled ExchangeNowSource in a separate actual BinanceMarketClient around the bundle's actual unsigned read client and SAME native pools/transport; this is an honest unit port, not native owned-time authority.",
  "preserve":"No unsolicited time calibration which would alter every budget/HTTP-count fixture; fixed_exchange_now/explicit custom source still exercises the original isolated market-client cases. Native production closed time identity is proved separately in admin wiring, not inferred from this unit fixture."},
 {"id":"HM04", "files":["tests/unit/binance_market/test_shared_budgets.py"],
  "refs":["independent defaults:74-82", "constructor cases:220-272"],
  "change":"Keep all two-sided budget/429/418/header/PROTECT reserve oracles. Move missing-host and split-COIN-M negatives to actual bundle construction with every other required collaborator valid. Keep ValueError plus its intended pool-message and zero HTTP; missing read_client/service TypeError is never credited.",
  "preserve":"The removed adapter-optional-budgets behavior is deliberately migrated, not falsely asserted: test explicit default_budgets+new native bundle produces an independent pool, and inspect required keyword-only adapter read_client/clock_service and required nullable bundle credentials. Caller mapping mutation must still leave actual budget objects and all HostKinds intact. No economic number changes."},
 {"id":"HM05", "files":["tests/unit/binance_read/test_loopback_faults.py", "tests/unit/ctl/test_real_wiring.py"],
  "refs":["loopback_faults.adapter_over:224-236", "real_wiring configured signing:396-414"],
  "change":"Replace direct adapter construction with real native bundle/new_adapter, original explicit transport settings and credentials. Keep the hostile response cap/body/header error targets and configured recvWindow7000 / budget cap600 exactly.",
  "preserve":"A valid new collaborator graph reaches actual original parser/budget/clock refusal path. No new required-argument exception can make an old negative pass. Existing explicit loopback cleanup and borrowed native bundle lifetime remain unchanged."},
 {"id":"HM06", "files":["tests/unit/marketdata/hubrig.py", "tests/unit/marketdata/test_clock_sync.py", "tests/integration/marketdata/replay.py"],
  "refs":["FakeMarketRest._enter:278-293", "HubRig:454-475", "make_hub:584-645", "Keeper/make_keeper:38-79", "Replay._build:188-240"],
  "change":"One test-only assembly helper instantiates ACTUAL production _Provider, actual MemoryRiskRepository(OwnedClockConfig with that provider), actual owner/read facade and actual _BinanceClockService; bind provider ONCE to one MeteredRest(FakeMarketRest or ReplayRest, clock, window). Pass SAME service+meter into HubParts/ClockSync. No fake reports, copied round logic or product donor API.",
  "preserve":"FakeMarketRest captured typed data, failure queues, virtual RTT/Driver/Waiter, all REST scheduling and recording time remain actual test inputs. Replace HubRig.estimator with explicit actual service/owner inspection, not a mutable compatibility alias. Separate native admin tests prove bundle construction; this private controlled fixture is NOT that authority."},
 {"id":"HM07", "files":["tests/unit/marketdata/test_hub_candles.py"],
  "refs":["test_the_candle_source_of_the_owner_and_the_history_settings_exclude_each_other:115-146"],
  "change":"Copy actual rig.parts.clock_service and already-metered rest into the directly constructed HubParts before asserting candle/history mutual exclusion.",
  "preserve":"The intended ValueError 'exclude each other' must occur in real MarketHub validation; missing new field TypeError is a setup failure."},
 {"id":"HM08", "files":["tests/unit/binance_market/test_exchange_now.py"],
  "refs":["measured:29-35", "eight helper calls:38-128"],
  "change":"Rename actual helper and use real owned scripted HTTP measurements/reader for unavailable, normal offset, invalidation, stale age, cap and large-offset cases. Read retained policy through service.policy and invalidate through actual owner/service.",
  "preserve":"Sum-floor and ceil retain independent integer oracles; no normalization to old Hub split-floor. Reach desired measurable uncertainty u>=500000 with actual RTT=2*u-1000000, scripted half delays and unchanged quantization. Exact 1ns width is impossible for actual probes; see explicit remaining decision below. No raw sample record or candidate injection."},
 {"id":"HM09", "files":["tests/unit/marketdata/test_clock_sync.py"],
  "refs":["measure_now:356-365", "positive probe interval:367-382"],
  "change":"Old measure_now.accepted becomes genuine installed count; all report partitions verified against actual requests and retained owner samples. Invalid probe_interval cases get a valid actual service/lag/Clock/waiter first, preserving ValueError(probe_interval_s).",
  "preserve":"Old source fault taxonomy RestTimeSource tests remain on original port/helper, whose body is unchanged. Existing first-round/minute/300s/5..60s/recovery/lag/staleness oracles remain; no synthetic OwnedClockRound fixtures."},
 {"id":"HM10", "files":["tests/unit/ctl/test_market_real_wiring.py", "tests/unit/ctl/test_real_wiring.py", "tests/unit/ctl/test_clock_service.py"],
  "refs":["market native runtime:346-468", "public/read native contexts:196-290", "new bundle tests:existing93 actual cases"],
  "change":"Keep original standalone public/read/market context lifetimes and configuration/signing assertions. Add explicit native service/client/handler/window identity and required new_adapter credentials tests only after source adoption.",
  "preserve":"No constructor HTTP/start, one native meter/window shared by time+Hub, one stable bound-method callback object across raw/signed/adapter, no key read/sign during guards. Actual old per-context finally order and idempotent adapter.close remain; no fictitious combined financial runtime ownership."},
]
controls = [
 {"id":"HC01", "name":"actual installed scheduling remains", "oracle":"Real initial round, then one probe at60s and round300s; calls/install counts equal actual sample history. Return installed field is never merely physical success."},
 {"id":"HC02", "name":"single actual STALE completion anchor", "oracle":"First genuine success establishes single-probe schedule; hold actual source >5s, invalidate or publish genuine book unit while suspended, then complete. Real result STALE increments only probes/stale_candidates; no immediate retry, no call at completion+5s-1ns, exactly one due call at +5s. Preserve genuine winner root/books/receipts/contexts/H1/cash."},
 {"id":"HC03", "name":"historical install followed by actual STALE", "oracle":"First native round request installs; second request triggers actual unrelated root publication. Real report partitions attempted2/installed1/stale1 and stops OWNER_CHANGED; ClockSync preserves one historical install, rounds_without_sample0, does NOT update last successful-round timestamp and backs off from completion. No fake result/report."},
 {"id":"HC04", "name":"stale backoff cap and recovery", "oracle":"Repeated genuine invalidation/root-CAS losses give5/10/20/40/60s scheduling, no physical failure/rejection counts. Genuine next installed resets scheduling streak. Retain original physical-error/rejection start anchors separately, including source await >5s discriminator."},
 {"id":"HC05", "name":"owner-first ClockSync invalidation", "oracle":"Actual successful owner invalidation precedes fallible LagMonitor mirror; patched mirror failure propagates but root is invalidated. If actual owner.invalidate itself raises, no lag/counter/schedule success claim. Later errors cannot restore old root."},
 {"id":"HC06", "name":"Hub store-success invalidation cutset", "oracle":"After valid actual store.invalidate_all, actual clock control must publish BEFORE epoch/restart_books/native monotonic/proof reset. Force actual restart_books to raise, and separate changed-epoch maintenance mirror reset to raise: actual root remains invalidated with financial bytes intact. Normal path invokes one control, _after is mirror-only. Empty/whitespace reason raises in actual store with no owner publication or epoch change."},
 {"id":"HC07", "name":"stable native binding guards", "oracle":"From genuine native adapter baseline replace one actual client binding at a time: equal-but-different settings, different transport, fresh distinct handler bound-method object, different owner reader in actual signer, wrong exact client/signer class. Assert guard-specific error before request/sign/key access. Correct native source/handler remains accepted; no token/hash substitutes and no missing-argument credit."},
 {"id":"HC08", "name":"owned helper exact floors", "oracle":"Actual -1ns skew/later UTC measurement (or existing independent literal) keeps sum-floor vs Hub split-floor distinction; ceiling Q-1/Q/Q+1 widths and actual min500000. OFFSET_ALARM remains signing/read usable while uncertainty cap/staleness/invalidation refuse. L0 arithmetic-only1ns optional decision explicit."},
 {"id":"HC09", "name":"one actual meter and no duplicate RTT", "oracle":"Actual Hub rest IS given meter, Hub RTT IS meter.window, actual scheduled sync time success adds exactlyone RTT to SAME window; parsed physical success rejected/stale addsone, raw failure none; adapter warmup/calibration remains outside meter. Native production wiring identity and controlled fake-port assembly scopes separately explicit."},
 {"id":"HC10", "name":"complete native lifecycle/config/error preservation", "oracle":"Current adapter connect conditional calibration/idempotence, retry after failed connect, old unknown clock/parser errors, raw server time, signing receipt stamping, warm session reconnection/last_error and both transports preserve their literal targets. No optional estimator/legacy mode/transport re-creation to satisfy fixtures."},
]
result = {
 "status":"FINITE_READ_ONLY_TEST_MIGRATION_PLAN_PENDING_ROOT_CLAIM_AND_ADOPTION",
 "api":{"json":pin(API),"md":pin(MD),"history_364c":"historical first draft remains in runtime-clock-hooks-history; superseded only for explicit invalidation placement"},
 "constructor_inventory":{"path":str(INV.relative_to(ROOT)),**pin(INV),"sites":inventory["sites"],"counts":inventory["counts"],
    "scope":"30 direct AST callsites is a constructor footprint, NOT a complete consumed-test or dynamic alias closure claim."},
 "read_pins":pins,
 "consumed_surface":{"argv":scan_argv,"exit":scan.returncode,"raw_path":str(scan_path.relative_to(ROOT)),**pin(scan_path),
    "migrate_actual_clock_graphs":["warm_clock_probes returned estimator.samples", "transport/session_clock returned estimator.samples", "exchange_now raw record/sample/policy", "ClockSync Keeper.estimator/report.accepted", "HubRig/Replay estimator fields", "hub_candles rig.parts.estimator"],
    "explicit_unchanged":["ctl/support.FakeReadAdapter private estimator is an intentionally fake read adapter, not native owner runtime", "ctl/test_preflight_checks._check_after_a_round is pure existing estimator/check arithmetic, not a migrated source writer", "Generic other .samples/.snapshot/.record/.policy matches are quality/book/budget/proof data, not clock aliases; not blindly rewritten."],
    "new_current_component":"Current test_clock_service actual capture().snapshot.samples are read-only measured originals and remain legitimate; no imported raw sample."},
 "migrations":migrations, "new_finite_controls":controls,
 "remaining_root_choice":[{"id":"HC08-1ns","fact":"Actual server resolution1000000ns implies probe uncertainty>=500000ns. Old helper literal1ns was raw estimator.record arithmetic, not producible measurement.",
    "proposal":"Keep actual owned measurable boundaries/minimum. Preserve exact literal1ns as explicitly untrusted read-only OwnedExchangeTime arithmetic stub ONLY if root adopts this isolated mathematical test; never import it into repo/prober or claim source authority.","status":"root choice requested; no implementation done"}],
 "execution_plan":{"state":"UNRUN_NO_PRODUCT_IMPORTS_NO_TRACKED_EDITS", "before_runtime":"Next exact claim+normal sync+finite API adoption and frozen source/test peer/root read. Preserve original test/helper bytes before migration and actual static failures.",
    "direct_affected_modules":["tests/unit/ctl/test_clock_service.py","tests/unit/marketdata/test_clock_sync.py","tests/unit/marketdata/test_hub_api.py","tests/unit/marketdata/test_hub_candles.py","tests/unit/binance_market/test_shared_budgets.py","tests/unit/binance_market/test_exchange_now.py","tests/unit/binance_read/test_warm_clock_probes.py","tests/unit/binance_read/test_loopback_faults.py","tests/unit/binance_read/test_clock_offset.py","tests/unit/ctl/test_real_wiring.py","tests/unit/ctl/test_market_real_wiring.py","tests/contract/transport/test_session_clock.py"],
    "fixture_consumers":"Rigs/rest_support/HubRig/replay are shared helpers: author exact reverse-import test consumer list via AST/rg before final runtime inventory, not just30call sites; run affected packages/integration closure once as root chooses. No new user/default/skip or old independent catalog repeats.",
    "architecture":"Changed11 actual source cutset needs real-tree import contracts+existing clock/scope/side-effect tripwires; marketdata/adapter imports L0 only. Static/new architecture verdicts remain unrun here."},
 "limits":["No source authority/full writer closure/ENTRY/quality UTC/full69+P01-P18 compiler/durable/dispatch/shutdown approval follows.", "Controlled production-component fixture is not native bootstrap authority; closed identity needs actual native wiring tests.", "No product math/threshold/config default changed; all plan references are read-only proposals."]
}
out = CACHE / "runtime-clock-hooks-test-migration-plan.json"
with out.open("xb") as handle:
    handle.write((json.dumps(result,indent=2)+"\n").encode())
md = CACHE / "runtime-clock-hooks-test-migration-plan.md"
body = """# Finite runtime clock hook test migration — read only

The 30 saved constructor/helper callsites are only a footprint. A second literal consumed-surface scan also identifies returned mutable-estimator sample inspection in warm calibration and real-session transport tests; raw record/sample/policy helpers; Keeper report.accepted; HubRig/Replay estimator fields; and the direct HubParts copy in the candle/history exclusion negative. These must migrate truthfully. Existing standalone FakeReadAdapter and preflight arithmetic estimators do not become native runtime writers by association and stay out of this source cutset.

Ten concrete migrations HM01–HM10 and ten finite control groups HC01–HC10 are specified in JSON with exact current file/line references and source pins. Basic read/loopback rigs create one actual native bundle with explicit existing pools/settings/credentials, then new_adapter(credentials=...); no constructor I/O or extra calibration is inserted. Warm/sample assertions read actual controller.capture().snapshot.samples after actual measurement. Existing real socket and scripted interval truth oracles retain the exact physical delay/drop/setup equations.

FakeMarketRest/ReplayRest retain their captured typed facts and virtual scheduling through one controlled test-only assembly of actual production provider/service, actual MemoryRiskRepository/controller and ONE metered REST/window. No copied round implementation or fabricated OwnedClockRound is allowed. This assembly is explicitly distinct from the native bundle identity proof, which real admin wiring must exercise. The isolated market-client fixture may retain its explicit ExchangeNowSource, sharing the native unsigned raw client/pools without claiming native owned-time authority; otherwise adding calibration would corrupt old budget/count test targets.

Every old negative receives valid new required dependencies. Missing host and split COIN-M pool cases move to actual bundle validation and retain their pool-specific ValueError/zero-I/O oracles; missing new constructor arguments do not count. The removed adapter optional-budget behavior is explicitly replaced by default_budgets plus native composition and required collaborator signature checks, with original limits intact. Candle/history exclusion similarly copies the actual service and meter before testing its original error.

ClockSync new STALE tests create a real root loss while the configured source awaits. Single STALE delay starts at actual completion; the preexisting physical-error/rejection anchor stays at start. Mixed installed+STALE retains historical install credit but must back off and never mark a successful round. Repeated real losses prove5/10/20/40/60s, no fake reports/network-failure credit. Actual owner-first invalidation must survive a throwing lag mirror, Hub restart_books, or changed-epoch proof reset. Invalid empty reason publishes nothing; normal invalidation invokes one control and mirror-only aftermath.

One narrow mathematical choice remains for root: actual probes have minimum500000ns uncertainty, while the old helper tested1ns by importing raw samples. All measurable Q−1/Q/Q+1/cap cases can use real RTT=2u−Q and actual native probes. Preserve literal1ns only as an explicitly untrusted readonly arithmetic-port unit if root accepts that separation; never donate/import it into an owned source. Source author was notified before code.

No source/test edit, import, runtime, Git, sync or router action occurred for this plan. A new claim/adoption must settle exact files and reverse-import consumer closure before implementation and the first focused tests. Existing93Windows/98Linux component evidence is reused, not rerun here. Current ENTRY, full source-owner/69+prelude, dispatch and durability remain incomplete.
"""
with md.open("x",encoding="utf8",newline="\n") as handle:
    handle.write(body)
print(json.dumps({"json":pin(out),"md":pin(md),"api":pin(API),"read_files":len(pins),"consumed_scan":pin(scan_path)}))
