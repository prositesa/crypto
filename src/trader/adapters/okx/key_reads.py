"""MV10: the OKX signed key and account read, judged by the MV2 verdicts.

Owner document: .cache/mv-design/PLAN.md task MV10 ("Key reads: GET /api/v5/account/config gives
    KeyPermissions and AccountModes") and task MV2 (``trader_domain.venue_keys``: judge_okx,
    okx_account_modes).
Filled in: multi-venue task MV10 (the read and parse half; the signing with the passphrase lives in
    the SafeBox, SI4 ``trader_safebox/sign/okx.py``; core is keyless under P5 AMENDMENT 5).

One read (account/config under the /api/v5/account/ prefix of gate.read) gives both the key's
permissions and the account's modes. A failed or malformed read carries no verdict.
"""

from collections.abc import Mapping
from typing import Final

from trader.adapters.base.gate_read import GateReader, SignedReads
from trader.adapters.base.read_parse import ReadShapeError, rows
from trader.adapters.okx.recon_reads import SEGMENT, classify_okx_answer
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.venue_keys import (
    AccountModeCheck,
    KeyPermissions,
    OkxConfigFacts,
    judge_okx,
    okx_account_modes,
)
from trader_domain.venues import VenueId

ACCOUNT_CONFIG: Final = "/api/v5/account/config"
RULE_SHAPE: Final = "read:shape"
_FIELDS: Final = (
    ("perm", "perm"),
    ("acct_lv", "acctLv"),
    ("pos_mode", "posMode"),
    ("ct_iso_mode", "ctIsoMode"),
    ("account_type", "type"),
    ("role_type", "roleType"),
    ("ip", "ip"),
)


def _one(found: list[Mapping[str, object]]) -> Mapping[str, object]:
    if len(found) != 1:
        raise ReadShapeError("data")
    return found[0]


def config_facts(row: Mapping[str, object]) -> OkxConfigFacts:
    """``account/config``'s one row as the MV2 facts (OKX's own text kept; absent is None)."""
    values: dict[str, str | None] = {}
    for field, name in _FIELDS:
        value = row.get(name)
        if value is not None and type(value) is not str:
            raise ReadShapeError(name)
        values[field] = value
    return OkxConfigFacts(**values)


class OkxKeyReads:
    """The connect-time key and account read of one OKX account."""

    def __init__(self, reader: GateReader | None) -> None:
        self._reads = SignedReads(
            reader, venue=VenueId.OKX, segment=SEGMENT.value, classify=classify_okx_answer
        )

    async def config(
        self, *, confirmed_read_trade_only: bool, trading_locked: bool | None, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, KeyPermissions | None, AccountModeCheck | None]:
        """The key verdict and the account modes of one account/config read."""
        answer = await self._reads.get(ACCOUNT_CONFIG, {}, deadline_ns=deadline_ns)
        if answer.payload is None:
            return answer.outcome, None, None
        try:
            facts = config_facts(_one(rows(answer.payload.get("data"))))
        except (ReadShapeError, ValueError):
            return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_SHAPE), None, None
        return (
            answer.outcome,
            judge_okx(facts, confirmed_read_trade_only=confirmed_read_trade_only),
            okx_account_modes(facts, trading_locked=trading_locked),
        )
