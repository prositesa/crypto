"""The signing seam of every venue: a READ request in, the same request signed out (MV5).

Owner document: multi-venue plan .cache/mv-design/PLAN.md task MV5 (Public names:
    ``HttpRequestSigner``) and P5 AMENDMENT 4 E7 ("signing goes through the HttpRequestSigner
    Protocol"); research/binance.md BX-SEC-01/02 and BX-TIME-01 for the Binance signer that
    already exists.
Filled in: multi-venue plan MV5, READ SIDE ONLY. This module holds the Protocol and nothing else:
    no key, no clock, no venue rule. The Binance ``RequestSigner`` (``signing.py``) satisfies it
    structurally, unchanged; the Bybit and OKX signers of tasks MV9 and MV10 implement it with
    ``HmacSha256Key`` (``hmac_key.py``) or an RSA key. P5 AMENDMENT 5 E7 and the MV SAFE BOX
    addendum move every implementation into the safe box later; the Protocol is what core keeps.

The time of a signature is NOT a parameter. Each signer reads its own venue's exchange clock (an
``ExchangeTimeSource``: the local UTC clock corrected by the offset measured against that venue's
time endpoint) and refuses to sign while that clock cannot answer, as ``RequestSigner`` does. A
caller-supplied time would let the local clock sign (mutation M9-1 of task MV9) and would change
the Binance signer, which this task must leave byte-identical. This is a deliberate deviation
from the plan text of MV5, which writes ``sign(HttpRequest, now_ms) -> HttpRequest``: that text
contradicts its own "the Binance RequestSigner satisfies it structurally" (a one-argument
``sign`` does not satisfy a two-argument Protocol), so the seam is ``sign(HttpRequest) ->
HttpRequest`` and MV9, MV10 and P5 E7 add no caller-supplied time.
"""

from typing import Protocol

from trader.adapters.base.transport.model import HttpRequest


class HttpRequestSigner(Protocol):
    """Anything that signs a READ request of one venue (the Binance ``RequestSigner`` is one)."""

    def sign(self, request: HttpRequest) -> HttpRequest:
        """A copy of ``request`` with the venue's authentication added (key, time, signature).

        The request that comes back is the request that goes on the wire: the signature covers
        exactly the bytes the transport writes, and every secret value in it is a ``Secret``.

        Raises:
            SigningRefusedError: the request already carries a parameter or header the signer
                sets, or the venue's exchange clock cannot give a time. Nothing was signed.
        """
        ...
