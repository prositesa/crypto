# E10 public synthetic matching controls

All construction data is synthetic. No source chooses a production VenueProfile;
MV20 per-venue data acceptance remains open. SimExchange uses the same VenueCore
that the later Paper adapter will consume; these tests exercise the actual ports.

Section8 is the oracle: capped MARKET expires remainder er9; IOC never rests;
FOK is atomic; crossing GTX is rejected; resting LIMIT fills only through the
limit and at the limit, sharing the update quantity; GTD expires exactly; stops
use MARK_PRICE then actual later book after latency. Integer inverse contracts
use harmonic VWAP and coin PnL/fees. Funding is signed and exactly once. Isolated
liquidation uses labelled SYNTHETIC_PAPER brackets and explicit liquidation fee.
Every core fill/order/income record is model1 / UNCALIBRATED.

Concrete mutation obligations: M5-70 no touch, M5-74 IOC remainder, M5-75 GTX,
M5-78 reduce-only flip. OP3 remains in the existing P-file1, with Fraction/literal
oracles and unchanged global Hypothesis settings. No fourth property file.

PR20 E10 review (2026-10-29): every Sim answer is classified by E1 (not-found reads
are STATE_CONFLICT -2013; a reused client id is -4116 behind FakeBinance's
closed_client_id_reusable switch; gate faults go through classify_write_outcome and
write_status answers NEVER_SENT/SENT/UNKNOWN). Orders ready before a frame meet the
book current at their ready time. The shared VenueContractSuite runs the same
contract tests on FakeBinance and SimExchange, with each allowed difference stated.
Killing tests also cover the review survivors V10, V12, V13, V15, V19, V21, V22,
V23 and X05 (plus X08 and X12).
