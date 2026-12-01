"""Binance USD-M and COIN-M in the allow-list: the venue's encoding and its segments (task SI2).

Owner document: .cache/si-design/PLAN.md section 4.6 (Binance USD-M on its futures host, the COIN-M
    twins on the delivery host, the one signed read of the spot host) and the P5 plan 4.4 (the
    exact WRITE_TABLE), 4.5 (the signed reads with their DOC weights) and AMENDMENT 5 section 3.
Filled in: task SI2 of the SAFE BOX plan (cache candidate).

The rows are data (``data/allowlist/binance.json``). Binance takes the parameters of every method
in the query string (DOC general info: "the parameters may be sent as a query string or in the
request body"), so the canonical request has every parameter in the sorted query and an empty
body; the signer (SI4) appends the timestamp and the signature. COIN-M risk-increasing writes stay
refused until P5 C-11's COIN-M algo parameters are VERIFIED and Q24 is answered (Q22): the COIN-M
order row requires reduceOnly=true in the data.
"""

from typing import Final

from trader_safebox.venues.common import Encoder, query_encoder

ENCODER: Final[Encoder] = query_encoder
"""The canonical form of a Binance write: every parameter in the query, an empty body."""
SEGMENTS: Final = ("USD_M", "COIN_M")
"""The futures segments the designed rows license (FV LICENSED_AT_SEAM)."""
