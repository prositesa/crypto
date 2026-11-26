# Exact remaining global clause — no guessed repair

Latest original native24c failure26dba4 is different: all six symbol inputs,
own state and final state are FRESH/PASS with no symbol reasons; real canaries are
LIVE/advanced. The existing clock fix reached this state. The symbol gate is still
false with NTC.STALE_MARKET_DATA, and global is explicitly unobserved because the
original short circuit never read it.

Source `_finish_symbol` (market_quality2330-2340) applies global codes and gate.
An UNKNOWN global would give an UNKNOWN symbol floor (2247-2256); final FRESH
instead implies global NO_TRADE with a FRESH floor. This does NOT uniquely prove
the breadth input: both a held/failing BREADTH and RECONNECTS can close entries
with STALE_MARKET_DATA and leave the symbol floor FRESH. No current observation
reports which global input is failing, nor its raw/shown recovery state.

Serialized breadth holds are source-proven POSSIBLE: publisher430 gets already
held symbol inputs, provisional432 feeds global435, `_breadth`638 is then itself
passed through `_show_all`640. Hysteresis `_clear`2552-2559 gives each improving
input its own configured30s. If breadth was bad until the held symbols cleared,
its30s can begin after theirs. `_nothing_proven`667-683 only special-cases an
all-UNKNOWN universe, not STALE symbols. That path can exceed the current60s
functional budget/TTL60 after preparation. It is not proven to be THIS failure.

There is no lawful fixture recovery shortcut in the inspected API: real
ClockSync.measure_now is already in place; publisher.reset is reserved for a new
hub run (publisher343-348/session769), and resetting/forging shown flags, using raw
gate facts, or changing30s hold would bypass the actual entry policy. No such
change or blanket budget/TTL/intent renewal is proposed.

Exact missing fact: the already-produced GlobalVerdict and its failing/held input.
`run_pass` already returns PassResult.global_verdict (publisher473-478) before the
fixture discards it. Retaining that ORIGINAL return for failure classification
would require no additional Clock/query/evaluation and would leave actual gate
predicates/short circuit unchanged. It would need coordinator authorization for
one existing-case observation, since this task currently forbids another metadata
step. Alternatively Root can explicitly decide the genuine two-hold functional
contract and an appropriate preseeded non-subject intent window, with production
holds/caps unchanged. No numeric change is authorized by the current instruction.

No candidate/runtime/source edit is performed. The actual evidence and inspected
source hashes are bound in source-proof.json; no native cure or timing cause is
claimed. This is an unresolved concrete data/contract boundary, not a ready patch.
