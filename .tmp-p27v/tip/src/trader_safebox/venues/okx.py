"""OKX V5 in the allow-list: the venue's encoding and its segment (task SI2).

Owner document: .cache/si-design/PLAN.md section 4.6 (OKX: instId *-USDT-SWAP, tdMode isolated, the
    trade, algo and account rows, the signed reads by prefix) and the multi-venue plan MV18 and
    MV22 (P5 AMENDMENT 5 section 3).
Filled in: task SI2 of the SAFE BOX plan (cache candidate).

The rows are data (``data/allowlist/okx.json``). An OKX write is a JSON body with sorted keys and
no white space (reduceOnly and the other flags as booleans, every other value a string);
cancel-algos is the DOC's array form with exactly one element (a batch is refused by name). The
request header ``expTime`` (MV18: the plan's not_after) is a header parameter of the rows that
carry it. The signer (SI4) adds the key, the passphrase, the timestamp and the signature headers.
"""

from typing import Final

from trader_safebox.venues.common import Encoder, json_encoder

ENCODER: Final[Encoder] = json_encoder
"""The canonical form of an OKX write: a JSON object (or one-object array) body."""
SEGMENTS: Final = ("OKX_SWAP",)
"""The futures segment the designed rows license (FV LICENSED_AT_SEAM)."""
