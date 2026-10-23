# KIMI second-reader evidence: F32 settled - the official COIN-M liquidation formula IMAGE matches P4's derived formula (2026-10-23)

Lane D (F32) left this STILL UNVERIFIED because "Binance's COIN-M FAQ shows the formula only as
an image... The closed form cannot be read as text." On 2026-10-24 ~00:00 local Kimi fetched the
FAQ page, downloaded the formula image and read it directly (the evidence type lane D did not
use). Source page (official): https://www.binance.com/en/support/faq/how-to-calculate-liquidation-price-of-coin-m-futures-contracts-ceccfcfb4e3a45e3b48b0b1bb1a8ae46

## The official formula (transcribed from the image)

LP = ( B*MMR_B + L*MMR_L + S*MMR_S + sideBOTH*B + L - S )
     / ( (WB - TMM1 + UPNL1 + cumB + cumL + cumS)/CM + sideBOTH*B/EP_B + L/EP_L - S/EP_S )

with the FAQ's variable list (WB, TMM1, UPNL1, cumB/cumL/cumS, sideBOTH, B/L/S, EP_B/EP_L/EP_S,
MMR_B/MMR_L/MMR_S, CM = contract size) and the FAQ's rule: in Isolated mode TMM = 0, UPNL = 0 and
WB is the isolated wallet balance.

## Comparison with the plan (P4 PLAN:694)

P4's derived formula:  LP = |N| x (MMR + side) / ((WB - TMM1 + UPNL1 + cum)/CS + side x |N| / EP)

One-way mode reduction of the official formula (L = S = 0, B = |N|, sideBOTH = side, EP_B = EP,
MMR_B = MMR, cumB = cum, CM = CS):

  LP = (|N|*MMR + side*|N|) / ((WB - TMM1 + UPNL1 + cum)/CS + side*|N|/EP)
     = |N| x (MMR + side) / ((WB - TMM1 + UPNL1 + cum)/CS + side*|N|/EP)

IDENTICAL to P4's derived form. The hedge-mode terms follow the same per-side pattern
(L with +1, S with -1). The FAQ's maintenance-amount text ("Maintenance Margin = Position
Notional x MMR at level - Maintenance Amount at level") matches the plan's bracket/cum usage,
and its recalculation note (if the liquidation notional falls in another margin level, substitute
that level's MMR/cum and recalculate) matches the plan's bracket-selection logic (mutation M13).

## Verdict

VERIFIED: P4's derived COIN-M liquidation formula equals Binance's official formula. The plan's
settling step is unchanged in kind but changes in meaning: the Phase 5 positionRisk comparison
(P12 PLAN:1505) now validates the IMPLEMENTATION against the live endpoint, not the formula -
the formula itself is documented. Keep that comparison.
