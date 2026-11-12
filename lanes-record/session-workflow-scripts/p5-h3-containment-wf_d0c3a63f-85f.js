export const meta = {
  name: 'p5-h3-containment',
  description: 'Build P5 H3 write-path containment adversary tests in parallel (tests only)',
  phases: [{ title: 'Build', detail: 'two agents, disjoint test files' }],
}

const COMMON = `
You are building half of task H3 "Write-path containment adversary" of the Phase 5 plan, as an adversary who did not write
the code under test. Repository worktree: C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-h3 (branch claude/p5-h3-containment, on
current main). Work ONLY there and create ONLY your own files listed below (tests/hardening/h3/ exists with __init__.py).
Do not edit src/ or any existing file: if you find a real defect (a non-GET that can reach a production origin, a secret that
leaks, a tripwire that does not bite), do NOT fix it; write a test that demonstrates it marked
@pytest.mark.xfail(strict=True, reason="H3 defect: <one line>") and list it in your final answer for its owner.
Never commit, push, checkout, switch, stash or reset; the lead commits. Never touch secrets or the router.

Read first: C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md section "H3 Write-path containment adversary" (about line 1795) and
AMENDMENT 5 near its end (core is keyless: it sends NO signed request and NO non-GET to an exchange host; transports keep
write_targets = {}; only the SafeBox signs and sends). Then find the real code: the transports (src/trader/transport,
src/trader/adapters/base/transport*), the write-target and licence machinery (grep write_targets, VenueLicence, license.py,
phase_gate, live_lock_open), the existing architecture rules (tests/architecture/rules/scope.py, test_tripwires.py,
test_exec_static if present) and existing fake transports in tests (tests/contract/venue/venue_transport.py, spies).
Prefer driving REAL product objects through a recording/spy transport at the lowest seam that every HTTP request passes, and
assert: zero requests with a method other than GET, zero signed requests, zero requests to a production exchange origin
that are not GET. Use no network, no host clock outside the clock module, exact types, encoding="utf-8" for any text file.

Each mutation test must monkeypatch or rewrite the product in memory (never on disk) to inject the forbidden behaviour and
prove that a named guard or tripwire then FAILS (the pattern of the test_meta_* tests in tests/contract/venue/test_fake_fidelity.py
and of the scope-law tests that run scan_scope_law on ast.parse of a modified source string).

CHECKS you must pass before you finish:
1. C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff format <your files>; ruff check <your files>
2. From the worktree root: MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <your files>
3. NEVER run pytest natively on Windows. Run: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <your files> tests/architecture/test_tripwires.py
   (the laptop Docker may be busy with other gates; the command waits for a slot). Validate selectors before running.
FINAL ANSWER: your files with line counts, the number of tests and of mutations, the exact pytest result line, every xfail
defect with file:line of the product code, and anything you could not cover and why (for example a producer not built yet).`

const PARTS = [
  { key: 'paths', files: 'tests/hardening/h3/test_write_paths.py (and, if needed, tests/hardening/h3/spies.py for shared spy transports; you own it).',
    detail: `YOUR PART: the containment attempts. Try to send any non-GET to a production origin from each producer that exists:
ctl (trader.admin.ctl routes: exchange, market, risk, core), Recon (trader.recon), the Guard (trader.execution.guard) directly,
preflight (trader.sys.preflight), marketcheck (trader.sys.marketcheck), the PAPER path (trader.adapters.paper and the paper
engine), and the emergency mode (trader.sys.control.emergency_mode / sys.service.emergency_entry) WITHOUT LiveLockOpen. For each,
drive it the way the product does (its public entry or composition) with a spy at the transport seam and assert zero
non-GET / signed / write-target requests. Note in your answer which producers are not built yet (the portal, tool.sock E18)
and leave them out. At least 4 mutations: e.g. a default write target set on a transport, the live lock forced open, a
licence minted without phase_gate, a non-GET method allowed by the transport guard.` },
  { key: 'tripwires', files: 'tests/hardening/h3/test_tripwire_mutations.py and tests/hardening/h3/test_secret_canary.py.',
    detail: `YOUR PART: (a) the tripwire mutations of the plan, each as a test that applies the mutation to an in-memory copy of the
real source or registry and proves the existing architecture rule then reports it: a SCOPE-TRADE row outside the named files;
batchOrders or listenKey DELETE added to a write table (Binance trade_endpoints WRITE_TABLE and the SafeBox allow-lists);
a default write target; a licence minted outside license.py or without phase_gate; live_authorized persisted (AuthorityState must
stay memory-only: check how it is written and that no durable store holds live_authorized); GO LIVE from uid 1000 or 1003
(admin_wire / AdminApi peer matrix: no live.go verb exists, and no verb lets 1000 or 1003 authorize); a 9th GO LIVE package line
(golive_package GOLIVE_ITEMS is exactly 8). (b) the secret canary: plant a unique canary string as an exchange secret/API
key/passphrase in the inputs of every write and failure path you can reach (vault-free: use the SafeBox signer test helpers
or the keyless request builders, the journal and audit row writers, ReconReport, request_hash, exception text with locals,
logging at DEBUG via caplog, stdout/stderr via capsys) and assert the canary never appears in any of them. At least 4 mutations.` },
]

phase('Build')
const results = await parallel(PARTS.map(p => () =>
  agent(COMMON + `\nFILES YOU OWN: ${p.files}\n` + p.detail, { label: `h3:${p.key}`, phase: 'Build' })
))
return { paths: results[0], tripwires: results[1] }
