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
