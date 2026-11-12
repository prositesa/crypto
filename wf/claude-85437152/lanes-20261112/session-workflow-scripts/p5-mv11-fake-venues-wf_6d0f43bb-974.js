export const meta = {
  name: 'p5-mv11-fake-venues',
  description: 'Build FakeBybit and FakeOKX read side (mv-design MV11) in parallel, tests only',
  phases: [{ title: 'Build', detail: 'one agent per venue, disjoint files' }],
}

const COMMON = `
You are building ONE half of task MV11 of the multi-venue plan in the repository at
C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-mv11 (branch claude/p5-mv11-fakes). Work ONLY in that folder.
Talk in your final answer in plain English; it is read by the lead, not the user.

THE TASK (read it first): .cache/mv-design/PLAN.md lives in the canonical checkout at
C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md, section "### MV11 FakeBybit and FakeOKX, read side" (around line 1246).
Also skim its "MV16" section (around line 1440) only so your models leave room for the write side later; do NOT build MV16.
MV11 = independent wire truth models (loopback HTTP/TLS and WS) that share NO code with src except the
transport seam types and L0 models (trader_domain.*). Tests only: nothing under src/ changes.

THE PATTERN TO FOLLOW (FakeBinance, task P5 E6), all in tests/contract/venue/:
binance_venue.py (the truth model), venue_server.py (loopback HTTP/TLS server), venue_stream.py (WS),
venue_transport.py, wire_facts.py (shared request/reply/log types: READ ONLY for you), fidelity_matrix.py,
test_fake_fidelity.py (fidelity rows + the meta-mutation tests test_meta_f0N_actual_fidelity_witness_bites that
prove a row bites when the model is mutated via monkeypatch), test_fake_loopback.py, test_fake_determinism.py and
determinism_child.py, faults.py (the closed fault schedule; the lead ALREADY added KEY_EXPIRE,
KEY_INACTIVITY_EXPIRE, REGION_RESTRICT, ACCOUNT_MODE_FLIP, PASSPHRASE_WRONG, MAINTENANCE: use them, do not edit faults.py).
Match their style exactly: frozen dataclasses, exact Fraction money, no host clock (use trader_domain.clock.Clock /
ManualClock), no random, no network beyond loopback, explicit encoding="utf-8" for any text file.

WHAT THE FAKE MUST SERVE: the real read side the product already has. Read the adapter files under
src/trader/adapters/<venue>/ (client.py signing and headers, endpoints.py, key_reads.py, recon_reads.py,
market_client.py, parsing.py, stream_codec.py, stream_catalog.py, user_stream.py) so the fake answers the exact
paths, parameters, headers and reply shapes those clients send and parse. The fake must NOT import them
(independence), but its tests may drive the real clients against the fake over loopback where FakeBinance's
tests do the same (see test_fake_loopback.py).

FIDELITY ROWS: about 90 READ rows for your venue in your test_fake_fidelity_<venue>.py. Each row cites either an
official DOC (URL plus section, or for OKX a line of the saved copy as "DOC Lnnnn") or a NAMED switch
(UNVERIFIED behaviour behind a switch with a stated default). Never present an unverified behaviour as verified.
Meta-mutations named in the plan for your venue must each have a test that monkeypatches the model and proves the
fidelity row then FAILS (like test_meta_f0N in test_fake_fidelity.py).

FILES YOU OWN (create only these; edit no other file in the repository):
VENUE_FILES
Also add, inside your <venue>_venue.py, a function determinism_trace() -> bytes that runs a short bounded
deterministic scenario of your fake and returns json bytes (like determinism_child.trace_bytes); the lead will
wire it into determinism_child.py and test_fake_determinism.py afterwards. Do not edit those two files.

CHECKS YOU RUN (all must pass before you finish):
1. Lint and format: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff format <your files> then
   C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check <your files>
2. Types: from the worktree root, MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <your files>
3. Tests in the pinned Linux container (never run pytest natively on Windows for these):
   C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <your test files> tests/contract/venue/test_fake_fidelity.py tests/contract/venue/test_fake_determinism.py
   (another agent may run its own focused run at the same time; that is fine).
Use the Bash tool with absolute paths. Never run git commit, git push, git checkout, git switch, git stash or any
command that changes branches or other files; the lead commits. Never touch secrets or credential files.
Never run anything on the router.

FINAL ANSWER: list your files with line counts, the number of fidelity rows and of meta-mutation tests, the exact
pytest result line of your last focused run, and any behaviour you put behind an UNVERIFIED switch.`

const VENUES = [
  {
    key: 'bybit',
    files: `tests/contract/venue/bybit_venue.py, tests/contract/venue/bybit_server.py, tests/contract/venue/bybit_wire_facts.py,
tests/contract/venue/test_fake_fidelity_bybit.py (and, if you need a loopback test file of your own, tests/contract/venue/test_fake_loopback_bybit.py).`,
    detail: `YOUR VENUE: Bybit V5 (UTA, linear). Plan items: signing and the recv-window rules; error codes 10002, 10003,
10004, 10005, 10006 (with the rate-limit headers), 10009, 10010, 33004; the 600 requests per 5 s IP limit, then 403 and a
10-minute ban; the /v5/user/query-api shape (key permissions, expiredAt); the UTA wallet; public topics, ping, and the
10-minute idle cut on WS. Every /v5/asset and /v5/user WRITE path is recorded as FORBIDDEN_CALLED. Meta-mutations to kill:
FB-05 no IP ban; FB-06 expiredAt ignored; FB-07 ts = server + 1000 accepted.
Sources: official URLs under https://bybit-exchange.github.io/docs/v5/ as cited in src/trader/adapters/bybit docstrings
and in the plan's K rows; probe recordings in C:/Users/NSDAA/CRYPTO/.cache/mv-design/bybit-v5/ (probe_log.json,
instruments_linear.json, tickers_linear.json, risk_limit_btcusdt.json) and C:/Users/NSDAA/CRYPTO/.cache/mv-design/fixtures/bybit.`,
  },
  {
    key: 'okx',
    files: `tests/contract/venue/okx_venue.py, tests/contract/venue/okx_server.py, tests/contract/venue/okx_wire_facts.py,
tests/contract/venue/test_fake_fidelity_okx.py (and, if you need a loopback test file of your own, tests/contract/venue/test_fake_loopback_okx.py).`,
    detail: `YOUR VENUE: OKX V5 (swap). Plan items: signing (key, secret and passphrase); error codes 50102, 50105, 50111,
50113, 50101, 50110, 50119; the 14-day inactivity expiry (switch INACTIVITY_EXPIRY); the account config shape; the 30 s WS
idle cut; 480 subscribe operations per hour. Every /api/v5/asset path is recorded as FORBIDDEN_CALLED. Meta-mutations to
kill: FO-03 a 31 s skew accepted; FO-04 the passphrase unchecked; FO-06 no inactivity expiry.
Sources: the saved official docs C:/Users/NSDAA/CRYPTO/.cache/mv-design/okx-v5/okx-docs-v5-en.txt (cite as "DOC Lnnnn"
with its line number), err-selected.txt, headings.txt, docs-headers.txt and the live/ folder there; fixtures in
tests/fixtures/okx/ and C:/Users/NSDAA/CRYPTO/.cache/mv-design/fixtures/okx.`,
  },
]

phase('Build')
const results = await parallel(VENUES.map(v => () =>
  agent(COMMON.replace('VENUE_FILES', v.files) + '\n' + v.detail, { label: `mv11:${v.key}`, phase: 'Build' })
))
return { bybit: results[0], okx: results[1] }
