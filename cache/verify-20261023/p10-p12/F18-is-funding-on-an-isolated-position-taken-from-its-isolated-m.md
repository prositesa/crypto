# F18 Is funding on an isolated position taken from its isolated margin?

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED (official sources disagree; the page that names isolated positions implies the isolated wallet moves) |
| Plan line(s) | P10 PLAN:2002, 2429 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |
| Review | corrected 2026-10-23 (lane D review, finding HIGH F18; was VERIFIED); original in pre-review/F18-is-funding-on-an-isolated-position-taken-from-its-isolated-m.md |

## Question

Does Binance deduct funding for an isolated position from that position's isolated margin?

## Answer

Not settled by the documents. The funding FAQ (updated 2026-03-06) says funding is deducted from the available balance of the Futures account, and only if that balance is insufficient from the position margin; it never mentions isolated or cross mode. The USD-M user-data-stream page, which does name the modes, says that a FUNDING FEE in an isolated position pushes ACCOUNT_UPDATE with the balance B plus the position message P of that isolated position only, while a FUNDING FEE in a crossed position pushes no P message. P carries iw, which the page's example labels the isolated wallet of an isolated position, so the page implies that funding moves the isolated wallet. P5 settles it by reading positionRisk isolatedWallet / isolatedMargin just before and just after one funding time.

## Sources (official only, unless labelled)

1. https://www.binance.com/en/support/faq/introduction-to-binance-futures-funding-rates-360033525031
   - Quote (words: 19): "will be deducted from the available balance in your Futures Account ... will be deducted from your position margin"
   - Note: the second clause applies when the balance is insufficient; the page (updated 2026-03-06) does not mention isolated or cross margin
   - Accessed: 2026-10-23
2. https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Balance-and-Position-Update
   - Quote (words: 16): "When "FUNDING FEE" occurs in an isolated position, ACCOUNT_UPDATE will be pushed with the balance B"
   - Quote (words: 5): "without any position P message"
   - Note: the first sentence continues with the position message P of that isolated position only; the second quote is from the crossed-position sentence; the response example comments iw as the isolated wallet (if isolated position); 21 quoted words in all
   - Accessed: 2026-10-23

## What it changes in the plan

OP15 (P10 PLAN:2002-2003): no 'drift 0 in the normal case' golden. The earlier lane D impact ('the isolated-funding drift golden is zero while the available balance covers funding') is withdrawn. OP15 keeps the conservative case (funding changes the isolated margin and therefore the liquidation price) until P5 reads positionRisk isolatedWallet / isolatedMargin just before and after one funding time and records the result; P10 PLAN:2429 stays open until then.
