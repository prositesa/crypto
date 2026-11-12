export const meta = {
  name: 'p5-mv16-fake-venues',
  description: 'Build FakeBybit and FakeOKX write side (mv-design MV16) in parallel, tests only',
  phases: [{ title: 'Build', detail: 'one agent per venue, disjoint files' }],
}

const COMMON = `
You are building ONE half of task MV16 of the multi-venue plan in the repository worktree
C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-mv11 (branch claude/p5-mv16-fakes, based on main 0539be680). Work ONLY there.
Your final answer is read by the lead, not the user; plain English.

THE TASK: C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md, section "### MV16 FakeBybit and FakeOKX, write side" (about
line 1440): "Behaviour, appended to the MV11 models", about 90 more rows per venue, the named meta-mutations killed, tests only.
Read MV11 too (about line 1246). MV11 is ALREADY MERGED: the read-side models live in tests/contract/venue/{bybit,okx}_venue.py,
{bybit,okx}_server.py, {bybit,okx}_wire_facts.py with tests test_fake_fidelity_{bybit,okx}.py and test_fake_loopback_{bybit,okx}.py.
EXTEND those models; do not rewrite or weaken existing read rows. The FakeBinance write side (tests/contract/venue/binance_venue.py,
its fill/trigger/algo handling, test_fake_fidelity.py) is the pattern to follow.

WHAT THE FAKE MUST SERVE: the real write path. In production core is keyless and every write is signed and sent by the SafeBox:
read src/trader_safebox/sign/<venue>.py (signing), src/trader_safebox/gate/senders.py and venueio.py (what is sent),
src/trader/adapters/<venue>/trade_endpoints.py (WRITE_TABLE), trade_face.py, outcomes.py (how replies are classified), parsing.py,
user_stream.py and stream_codec.py (private topics/channels). The fake answers exactly those paths, parameters and reply shapes and
pushes the private stream messages the product parses. The fake models must NOT import trader.* (independence: only trader_domain.*
and the transport seam types, as the MV11 files already do); tests may drive the real product code against the fake, as MV11's
rows do (product imports that need Linux, e.g. trader_safebox, go inside the test functions).

RULES LEARNED FROM MV11 (do not repeat these mistakes):
- A forbidden path is recorded as FORBIDDEN_CALLED FIRST, before any fault, body refusal or auth check.
- Every row cites the official doc (Bybit: https://bybit-exchange.github.io/docs/v5/... page and section; OKX: "DOC Lnnnn" = the exact
  line of C:/Users/NSDAA/CRYPTO/.cache/mv-design/okx-v5/okx-docs-v5-en.txt, verified by reading that line) or a NAMED UNVERIFIED switch
  with its default. Never present unverified behaviour as verified. The plan names UNVERIFIED switches for OKX: CLOSEFRACTION_RULE,
  CAA_CANCELS_ALGOS, MARKET_REST_AT_BAND, TRIGGER_IN_NET_MODE (51298).
- Each meta-mutation test monkeypatches the model and proves its named row then FAILS (see test_meta_* in the fidelity files).
- No host clock, no randomness, exact Fraction money, json bytes sorted, explicit encoding="utf-8".
- NEVER run pytest natively on Windows (it leaves a pytest-of-NSDAA folder with test certificates in the worktree that breaks the
  layout gate). Only use the Linux container command below. If such a folder appears, report it; do not delete files yourself.
- Validate every pytest selector you pass against the real file before running.

FILES YOU OWN (edit only these; no other file in the repository, not faults.py, wire_facts.py, determinism_child.py,
test_fake_determinism.py, nothing under src/):
VENUE_FILES
Keep determinism_trace() in your <venue>_venue.py deterministic and extend its scenario with one write (an order and its fill),
so the three-seed determinism test covers the write side.

CHECKS YOU RUN, all must pass before you finish:
1. C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff format <your files>; then ruff check <your files>
2. From the worktree root: MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <your files>
3. C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <your test files> tests/contract/venue/test_fake_determinism.py tests/unit/adapters/<venue>
   (the laptop Docker may be busy with other gates; the command waits for a slot by itself).
Use the Bash tool with absolute paths. Never git commit, push, checkout, switch, stash or reset; the lead commits. Never touch secrets
or the router.

FINAL ANSWER: files changed with line counts, the number of NEW write rows and meta-mutation tests, the exact pytest result line of
your last run, every UNVERIFIED switch you added (with its default), and any product defect you found while driving the real write code.`

const VENUES = [
  {
    key: 'bybit',
    files: `tests/contract/venue/bybit_venue.py, bybit_server.py, bybit_wire_facts.py, test_fake_fidelity_bybit.py,
test_fake_loopback_bybit.py (all in tests/contract/venue/).`,
    detail: `YOUR VENUE: Bybit V5 linear, write side. Plan items: order/create is ASYNCHRONOUS (ACK_LAG; the state appears later);
orderLinkId at most 36 characters, a duplicate gives 110072; Market becomes IOC within the slippage limit; a PostOnly that would cross is
Cancelled later (EC_PostOnlyWillTakeLiquidity); reduceOnly never grows a position; conditional orders (triggerPrice, triggerDirection,
triggerBy; NO margin reserved, so a conditional order is cancelled at trigger if margin is short; closeOnTrigger; at most 10 per symbol);
tpslMode Full or Partial; 110043 leverage unchanged; position-level trading-stop and trailing; the private topics order, execution,
position and wallet, with duplicate Filled messages possible. Meta-mutations to kill: FB-01 duplicate orderLinkId accepted; FB-02
reduceOnly grows the position; FB-03 ack equals FILLED; FB-04 trigger direction ignored.`,
  },
  {
    key: 'okx',
    files: `tests/contract/venue/okx_venue.py, okx_server.py, okx_wire_facts.py, test_fake_fidelity_okx.py,
test_fake_loopback_okx.py (all in tests/contract/venue/).`,
    detail: `YOUR VENUE: OKX V5 swap, write side. Plan items: clOrdId at most 32 alphanumerics, else 51000; duplicate 51016; reduceOnly
only in net mode, and rejected (not trimmed) when larger than the position; sz in contracts (51121, 51020); price band 51006; 51149 and
50004 are INDETERMINATE; the order-algo conditional, oco and move_order_stop types; "a net conditional with TP and SL runs only the SL"
(DOC L16713); attachAlgoOrds live only after the parent fills; 2-hour retention of unfilled cancelled orders; the orders channel without
a snapshot; the positions channel with snapshots; orders-algo on the business URL; expTime rejection; UNVERIFIED switches
CLOSEFRACTION_RULE, CAA_CANCELS_ALGOS, MARKET_REST_AT_BAND, TRIGGER_IN_NET_MODE (51298). Meta-mutations to kill: FO-01 a 33-character
clOrdId accepted; FO-02 reduceOnly in long_short_mode accepted; FO-05 sz read as coins.`,
  },
]

phase('Build')
const results = await parallel(VENUES.map(v => () =>
  agent(COMMON.replace('VENUE_FILES', v.files) + '\n' + v.detail, { label: `mv16:${v.key}`, phase: 'Build' })
))
return { bybit: results[0], okx: results[1] }
