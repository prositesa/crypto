# R10 D2 genuine two-account approved context

Same root claim, one owned test file only:
tests/unit/risk/test_r10_gate_contracts.py. D7 files stay frozen and unchanged.
The fixture addition currently has13 permutation cases and one explicit keyed
coverage/source control, alongside the original39 contracts.

## Economic and provenance contract

The actual new decision is a BINANCE venue-scoped PAPER BTC entry. Its inputs
contain complete BINANCE+BYBIT accounts, two stable pools per account, all four
instrument keys (BINANCE BTC/ETH/XRP and BYBIT BTC), and matching market, fee,
bracket, mapping, funding and stored DerivedInputs rows. A held BYBIT BTCUSDT
shares the candidate's bare symbol but has a distinct InstrumentKey; it must not
become a candidate-position conflict.

Existing holdings are BINANCE ETH/XRP10USD each and BYBIT BTC20USD. A fresh OWN
PaperAccount holds both venues at10000USD each. PaperPosition cash outcomes at
the99 stop are computed explicitly with the unchanged .002 slippage allowance
and .0006 fee ceiling: exit98.802, cash per base unit -1.2572812. An independent
Fraction equality pins this arithmetic. No arbitrary positive GuardFacts or
borrowed LIVE source is stamped in. paper_guard_snapshot atomically produces
the two-venue guard and complete virtual-account hash; all canaries remain
explicitly unavailable and LIVE stays off. Snapshot counts/headrooms include
both accounts. The input state is genuinely venue-scoped at its own10000USD
equity; a separate pure aggregate book oracle reports both venues together.

Two distinct, actually approved and independently verified earlier BINANCE
ETH/XRP ADD intents produce the outstanding reservations. Each ADD requests a
60USD total position (existing10 plus a new50USD leg), meeting the captured
50USD minimum without altering it. The second approval sees the first own
reservation. The matching sealed approval supplies intent/key/quantity/price,
margin/expiry/reservation identity to each view. Neither is dispatched, so they
remain R9 own reservations, not PaperAccount's dispatched-pending collection.
The BTC decision occurs one nanosecond later with both unexpired reservations.
Their identities differ from each other and from the current candidate.

The complete predecision book oracle is gross140USD and margin140USD (held40,
reserved100). BTC/ETH correlation .8 produces a genuine two-member cluster via
the existing clustering kernel and unchanged method threshold; XRP is separate.

## Exact permutation proof

Individual cases reverse accounts, venue operating rows, instruments, markets,
fees, brackets, mappings, reservations, nested pools, nested held positions,
cluster members and outer clusters. The combined case reverses every listed
outer/nested collection plus policy funding/stress-map insertion and stored
derived-instrument order. Every case holds the authentic guard/origin object
and its wire receipt fixed, and requires identical inputs/policy/derived hashes,
full verdict/approval/audit bytes, independent verification and prior object
identity. The control explicitly checks all four literal instrument keys and
both account/pool/source identities.

## Preserved diagnostic findings

Earlier baseline receipts are retained, not overwritten:

1. multiaccount-first-baseline.xml: an attempted new BYBIT entry refused
   SYMBOL_NOT_ACTIVE because the fixture preserves captured raw status Trading
   while the current risk vocabulary accepts TRADING. This was not relabeled
   open. BYBIT's original row now describes its existing held position only;
   historical new approvals use the supported BINANCE vocabulary. Actual BYBIT
   entry/status adapter work remains MV debt.
2. multiaccount-second-baseline.xml: a model_copy supplied string ADD instead of
   the enum and correctly triggered strict serialization warnings. The fixture
   now uses IntentAction.ADD.
3. multiaccount-third-baseline.xml: initial ADD sizing requested50USD TOTAL,
   leaving a40USD new leg below the captured minimum. The request was corrected
   to60USD total/new50, with the50USD minimum unchanged.
4. multiaccount-fourth-baseline.xml and multiaccount-add-diagnostic.txt: an
   aggregate scope with only two accounts refuses in the independent verifier
   because RiskScope.aggregate().venues currently enumerates all three domain
   venues and requires an account for each. No fake empty OKX account was added.
   Root confirmed the explicit venue-scoped whole-context proof satisfies D2;
   aggregate execution with two of three accounts remains separate API/MV debt.
5. multiaccount-fifth-baseline.xml: genuine venue-scoped two-account baseline
   PASS, including the two earlier real ADD approvals and independent verifier.

The first whole changed-file receipt, preserved as
multiaccount-before-cluster-fix.json/.xml, reports51PASS/2RED with stable watched
hashes (test c6650c2f...). Both failures are a real product determinism defect,
not an invalid fixture: inner BTC/ETH membership reversal preserves policy_hash
but fresh evaluation returns STATS_UNAVAILABLE. The combined case fails for the
same reason. risk_evaluate.py:1517 compares sets of ordered tuples, whereas
policy_hash already normalizes inner membership and BookTerms.cluster_of uses
the minimum label. The independent verifier already reconstructs unordered
frozenset components. Root owns the necessary product alignment; no expectation,
threshold, source status or gate was weakened here.

The frozen test after assertion-style-only cleanup is
918a358e4834947718aa7dc6b832462c0e63ad8aa0fe30fb5d67b75696283979.
Current Ruff/format/strict mypy PASS. A full53 rerun on Windows and pinned Linux
is pending the root-owned cluster fix; the two RED expectations remain intact.
This note is not whole R10 acceptance and makes no unsupported aggregate or
BYBIT-entry claim.

## Root cluster fix and current verification

Root fixed only cluster membership alignment plus its gate_codes docstring in
evaluator8c373e7a754c016f168740a928e0fec017adfa61ea5aa3f61507332bd4b81739.
The independent narrow review is cluster-alignment-independent-review.md.
Ceilingsccbf797a is independently proven import-order-only by complete non-import
AST equality. The frozen918 test then reports53PASS8.68s and all static tools
PASS in multiaccount-final-windows.json/.xml with unchanged watched hashes.

multiaccount-final-linux.json/.xml reports52PASS plus one D3 import-bootstrap
INFRA failure, not a product assertion: unlike the real linux_gate editable
installation, this pinned dependency-image invocation bootstrapped sys.path only
in the parent; its no-I child could not import trader_safebox. All14 new D2 tests
passed on Linux. The prepared corrected child invocation exports the repository
PYTHONPATH, preserving all seed/module/full-byte expectations. No test edit was
made. Its next attempt stopped at the explicit8c hash guard before Docker because
root had begun D4 changes (evaluatorbac6b2f1). Await root's D4 freeze before any
repin/rerun; no mixed-source or full53 Linux PASS is claimed.
