"""Build a pinned design report only; no product import, source edit or runtime."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
paths = [
    '.cache/linux-design/result.json', '.cache/si-design/PLAN.md',
    '.cache/si-design/linux-vault-key-20261021/held-transaction-owner-next-contract-worker-01a16039-v1.json',
    'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/master-prompt.md', 'docs/ARCHITECTURE.md',
    'docs/GLOSSARY.md', 'src/trader_safebox/__init__.py', 'src/trader_domain/clock.py',
    'src/trader/store/writer_lock.py', 'src/trader/store/constants.py',
    'tests/architecture/rules/clock.py', 'tests/architecture/rules/sources.py',
    'tests/architecture/rules/hygiene.py', 'tests/architecture/test_tripwires.py',
    'tests/architecture/rules/scope_sb.py', 'tests/unit/boundary/test_clock_rule.py',
    'tests/unit/store/test_writer_lock.py', 'tests/safebox/frozen/test_boundary.py',
    'src/trader_safebox/data/MANIFEST.toml', 'pyproject.toml',
]
pins = {p:sha(ROOT/p) for p in paths}
assert pins[paths[2]] == 'f1027fe926b800c6a0800515d1a1cd2cdcffb832c136199a5c27e4c0602a4ed9'
report = {
 'status':'DESIGN_ONLY_EXPLICIT_CLOCK_POLICY_AMENDMENT_REQUIRED_NO_IMPLEMENTATION_GRANT',
 'reviewer':'/root/r11_feasibility',
 'source_pins':pins,
 'finding':{
   'already_approved_complete_safebox_duration_composition_found':False,
   'why':'Actual trader_safebox has no duration reader or production Clock binding. The sole native reader lives in trader_domain.clock, which AR-SB-01 forbids this separate process/package importing. A request-supplied clock/callback is not safebox-owned authority. Reader/composition explicit written_utc_ns and the accepted mechanics kernel deliberately supply neither acquisition timing nor a lock.',
   'partial_lawful_pattern':'Actual trader.store.writer_lock.EventLockWaiter (113-125) already uses a private threading.Event timed wait, with an existing oracle around lines735-746. It proves an adopted event-wait pattern exists, not a legal safebox import or production safebox timer. Reuse its pattern locally only under the proposed explicit source grant; do not import trader.store.',
   'scope_rule_not_a_port':'TW2 already permits both time and threading (test_boundary.py58-68); its import allow-list does not override CLK. No frozen boundary/import-contract relaxation is needed or justified.'
 },
 'authority_and_original_requirements':[
   {'basis':'original Linux research[1].report section6 line131', 'fact':'Nonblocking flock retries for5s, then VaultBusyError. Same section139 explicitly orders generations by generation rather than clock. This report preserves that original5s; it does not invent a transaction/crypto timeout or UTC freshness condition.'},
   {'basis':'actual tests/architecture/rules/clock.py1-19,77-101; pyproject167-181; tripwires104-115', 'fact':'Current implementation policy is exactly ONE host-clock module, trader_domain.clock, including monotonic/process clocks. Safebox is currently scanned without an exemption. Calling time.monotonic_ns directly there today is a policy failure even if time is an allowed stdlib import.'},
   {'basis':'src/trader_safebox/__init__.py13-18; docs/ARCHITECTURE.md AR-R-02(e); frozen boundary108-186', 'fact':'Safebox imports no other trader* package, and no core process supplies its trust. Keep AR-SB-01/02/03 and their no-ignore requirements exact.'},
   {'basis':'docs/spec/master-prompt.md186-187 M61; docs/ARCHITECTURE.md74 AR-E-01', 'fact':'M61 requires event-driven services and avoids a naive while-True sleep loop. The broader exact-one-reader/one-core-deadline-heap wording is an implementation/reference policy, not an independently quoted master-prompt ban on an isolated process having a native duration primitive. Still amend it openly; do not silently declare the existing test void or reinterpret it per-process.'},
   {'basis':'.cache/si-design/PLAN.md567 PLAT-20', 'fact':'Exchange-corrected clock remains required for guard timers and persisted timestamp comparisons. Vault flock contention is an operational duration, not a guard decision, signing nonce, timestamp comparison or quality/readiness fact. This narrow capability must never be reused as such.'}
 ],
 'recommended_native_source':{
   'new_module':'src/trader_safebox/_duration.py',
   'placement':'Private root safebox module; no new package/init, no trader_domain dependency, no public Clock protocol, proof token, DTO, registry or caller-supplied implementation.',
   'imports':['time','threading'],
   'native_read':'_monotonic_ns() -> int. Exactly one direct zero-argument time.monotonic_ns() expression inside this function, no alias/from-import/getattr/dynamic dispatch. Return a duration origin only; arbitrary monotonic origin/sign is not UTC, a timestamp or a u64 admission fact. The future owner checks exact native integer and nondecreasing deltas; no wall-clock conversion.',
   'native_wait':'_wait_ns(duration_ns: int) -> None. Exact native int before arithmetic (bool/subclass/foreign protocols refused); allow0 through the original5_000_000_000ns maximum only. A local original threading.Event is created at call time, then waited on with duration_ns/1_000_000_000 seconds. No module-level Event/thread/mutable state. No polling loop or filesystem/crypto/callback side effects in this module. A zero duration returns directly. Ordinary native wait failures propagate to the future owner fixed refusal; BaseException identity remains intact.',
   'one_original_budget':'VAULT_LOCK_WAIT_NS =5_000_000_000, cited to original Linux section6. This is the original5s represented in ns, not a configurable new ceiling. Future owner imports this same package-private constant, computes start+budget once, and never restarts it. The conversion constant is a named ns/second unit constant.',
   'composition':'The future synchronous held-transaction owner binds these original own-package operations internally before I/O or user transform/nonce callbacks. Request, core, transform, persisted metadata or arbitrary Callable cannot select/replace them. Test-only private syscall aliases may simulate outcomes later; that is not a production injected clock.',
   'waiting_is_explicit':'The Event timeout is selected explicitly as the existing adopted event/deadline-wait pattern, not a renamed time.sleep, select-on-empty-fds, perf-counter/ctypes trick or a new core scheduler. It is a bounded synchronous acquisition helper, not a service heartbeat/scan/sleep loop. No claim that the event signals a flock release.',
   'remaining_owner_choice':'This timer primitive does not select a retry cadence. Original research fixes the total5s but not cadence. The later full-owner grant must choose/document the finite bounded cadence or event source and its tests explicitly; it may not copy Store10-attempt policy or claim a guaranteed acquisition whenever a lock becomes free just before expiry. No retry count substitutes for elapsed duration.',
   'return_bound':'No wall-response or realtime scheduling guarantee: a native Event can return late when descheduled/suspended. Every return/EINTR/contention rechecks the original elapsed deadline, and no new flock attempt starts after expiry. Waiting requested never exceeds remaining original budget. No UTC or physical no-suspend claim.'
 },
 'precise_rule_amendment_proposal':{
   'not_a_generic_exemption':'Do NOT add safebox to scan_files(exempt), relax HOST_CLOCK_READS, disable CLK/RSK/HYG or grant a directory/pattern. Keep scan_host_clock raw scanner and every existing unit case AST exact.',
   'raw_plus_policy':'In tests/architecture/rules/clock.py add one policy wrapper around the unchanged raw scanner. Only exact label src/trader_safebox/_duration.py AND one declared native direct call in exact _monotonic_ns return-body may discharge the sole CLK-1 time.monotonic_ns read. Check native function/import/module shape: direct import time without alias; no time from-import, named callback/default/decorator/nested function, extra read/reference/default_factory or monkeypatched namespace logic. Every other finding including UTC, sleeps, aliases, process/perf/clock_gettime/uuid clocks remains a failure. A missing/extra reader or changed native function shape produces a new explicit CLK finding rather than silently becoming unused allowance.',
   'real_tree_tests':'tests/architecture/test_tripwires.py applies that policy wrapper to ALL_CODE with the original core CLOCK_MODULE exemption unchanged. Add a nonvacuity test that the raw scanner reports exactly the one declared native safebox read and the policy discharges exactly it; the same tree under any other label remains flagged. Do not skip the module in any other scan.',
   'ruff':'pyproject.toml: retain banned-api table; append exact src/trader_safebox/_duration.py per-file TID251 allowance and documented link to mandatory narrow CLK policy test. Ruff cannot allow only one banned API at one source path, so this code-specific per-file allowance MUST be paired with the AST constraint. No inline noqa (HYG-4) or general safebox/path glob. Any time.time/ns, monotonic float, sleep, datetime, perf counter, os.times or extra read in this path must still fail the independent policy; source outside it retains TID251.',
   'architecture_prose':'Root adds an explicit AR clock policy note in docs/ARCHITECTURE.md: central core Clock remains the sole core reader; the named isolated safebox duration module has only its pinned monotonic operation and event-duration wait. State the exception, original5s use, no UTC/guard/persisted clock authority and no new service timer loop. Root records the decision/claim in existing answers/HANDOFF before any actual change.',
   'unchanged_frozen_boundary':'Do not change tests/safebox/frozen/test_boundary.py, STDLIB, AR-SB contracts, deps/locks or PIN bindings: time/threading are already permitted. Later actual adoption requires exact MANIFEST rows/hashes for new module/test and any affected manifest-covered files, under the existing safebox approval path. A cache proposal is no deployment/manifest authority.',
   'risk_static':'Do not change RSK-4 or allow the Risk Engine any new host-clock route.'
 },
 'proposed_future_exact_paths':{
   'new2':['src/trader_safebox/_duration.py','tests/safebox/test_duration.py'],
   'architecture_and_tooling4':['tests/architecture/rules/clock.py','tests/architecture/test_tripwires.py','tests/unit/boundary/test_clock_rule.py','pyproject.toml'],
   'root_documentation_and_inventory_only':['docs/ARCHITECTURE.md','docs/spec/readme-answers.md','docs/HANDOFF.md','src/trader_safebox/data/MANIFEST.toml'],
   'not_in_this_prerequisite':['transaction owner/filevault extraction or full writer','errors/public facade','safebox frozen boundary or lock dependencies','core Clock or quality/risk sources','router/services/deploy'],
   'actual_or_cache_candidate_created':False
 },
 'meaningful_future_validation_not_executed':[
   'Raw original CLK unit cases remain exact. New policy cases: valid native reader only in exact path; same body any other path fails; empty/missing reader fails (stale allowance), duplicate read fails, stored function-reference/default-factory fails, direct UTC/sleep/perf/process/uuid clocks and aliases fail even in the allowed path; star/from-import and altered native helper body fail. No rule bypass via comments/noqa.',
   'Original HYG scanning still sees the new module: no import-time read/Event creation, no mutable global state or protected suppression. Existing SB import closure and exact AR-SB contracts remain unchanged. Fresh isolated safebox import confirms no trader* dependency or side effect.',
   'Private timer unit oracle uses recording native stdlib operations: exact0 does not wait, a genuine small and original5s requested amount convert correctly without sleeping in the test; bool/subclass/negative/over5s input rejected before any donated numeric protocol/Event construction. BaseException from real controlled wait path preserves identity. No new tests mirror the bare time.monotonic_ns return alone.',
   'Later full-owner tests, not timer-only acceptance: actual distinct cooperative processes/independent OFDs; real release during budget; busy without transform/nonce; spurious wait/EINTR/backward or foreign duration readings; same deadline never renewed; deadline expiry refuses before next flock; no UTC call; all owner FDs and lock lifetime retained through publication/cleanup. Observed native duration has scheduling tolerance and does not prove physical hard5s response.',
   'Run only newly affected architecture/tooling and bounded timer tests after an actual candidate exists and is reviewed. No original reader70/composition133/kernel53 rerun for this design; any later reader extraction supplies its own concrete justification. Full project gate remains required for eventual actual integration.'
 ],
 'decision_needed_from_root':'Approve or reject this explicit duration-only architecture/source scope before granting a candidate. Existing policy remains binding meanwhile. This report itself grants no new source/rule/manifest authority.',
 'review_operations':'Only stdlib JSON/hash/text/AST source reads and this cache report; no product import, test collection/run, Docker/network, actual source/rule/docs/HF/SAME2/Git/sync write.',
 'whole_or_full_R11_acceptance':False,
 'builder_sha256':sha(Path(__file__)),
}
out = BASE/'native-duration-composition-prerequisite-design-r11-v1.json'
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out),'pins':len(pins),'status':report['status']}))
