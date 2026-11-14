"""Bybit V5 in the allow-list: the venue's encoding and its segment (task SI2).

Owner document: .cache/si-design/PLAN.md section 4.6 (Bybit: category linear only, the order,
    position and account rows, the signed reads by prefix) and the multi-venue plan MV17 and MV22
    (P5 AMENDMENT 5 section 3).
Filled in: task SI2 of the SAFE BOX plan (cache candidate).

The rows are data (``data/allowlist/bybit.json``). A Bybit write is a JSON body with sorted keys
and no white space; each value has its JSON type from the row's schema (reduceOnly and
closeOnTrigger as booleans, positionIdx, triggerDirection and mode as numbers, every price and
quantity as a string). The signer (SI4) adds the key, the timestamp, the receive window and the
signature headers.
"""

from typing import Final

from trader_safebox.venues.common import Encoder, json_encoder

ENCODER: Final[Encoder] = json_encoder
"""The canonical form of a Bybit write: a JSON object body."""
SEGMENTS: Final = ("BYBIT_LINEAR",)
"""The futures segment the designed rows license (FV LICENSED_AT_SEAM)."""
