"""Builders of the venue facts for the venue state and card tests (multi-venue task MV3).

One global consent (``LVA``) and a venue authorization builder: ``BOUND`` is bound to it,
``UNBOUND`` was minted under another limit-set hash (``VenueAuthorization.bound_to`` is false).
``ANOTHER_LVA`` is a later consent with the SAME limit set (after STOP LIVE and a new GO LIVE,
plan C12): a ``vau_`` minted under ``LVA`` is not bound to it. ``facts`` builds the facts of a Bybit
venue on which entries may open; every field can be overridden.
"""

from typing import Final

from trader_domain.risk_inputs import LiveAuthorization, VenueAuthorization
from trader_domain.risk_intent import LiveStage
from trader_domain.venue_state import VenueFacts, VenueState
from trader_domain.venues import VENUE_DESCRIPTORS, VenueId

HASH_A: Final = "a" * 64
HASH_B: Final = "b" * 64
CONFIRMED_UTC_NS: Final = 1_760_000_000_000_000_000
LVA: Final = LiveAuthorization(
    confirmation_id="lva_01JE0000000000000000000000",
    limit_set_hash=HASH_A,
    stage=LiveStage.FULL,
    confirmed_utc_ns=CONFIRMED_UTC_NS,
)
ANOTHER_LVA: Final = LiveAuthorization(
    confirmation_id="lva_01JG0000000000000000000000",
    limit_set_hash=HASH_A,
    stage=LiveStage.FULL,
    confirmed_utc_ns=CONFIRMED_UTC_NS,
)


def vau(venue: VenueId = VenueId.BYBIT, *, limit_set_hash: str = HASH_A) -> VenueAuthorization:
    """A ``vau_`` of ``venue`` built on ``LVA``, minted under ``limit_set_hash``."""
    return VenueAuthorization(
        vau_id="vau_01JD0000000000000000000000",
        venue_id=venue,
        lva_id=LVA.confirmation_id,
        account_fingerprint=HASH_B,
        key_fingerprint=HASH_B,
        signing_algorithm=VENUE_DESCRIPTORS[venue].credential_kinds[0],
        permissions_hash=HASH_B,
        limit_set_hash=limit_set_hash,
        recon_clean_utc_ns=CONFIRMED_UTC_NS,
        drill_evidence_hash=HASH_B,
        issued_utc_ns=CONFIRMED_UTC_NS + 1,
    )


BOUND: Final = vau()
UNBOUND: Final = vau(limit_set_hash=HASH_B)


def facts(**overrides: object) -> VenueFacts:
    """The facts of an ACTIVE Bybit venue on which entries may open, with ``overrides``."""
    fields: dict[str, object] = {
        "venue": VenueId.BYBIT,
        "state": VenueState.ACTIVE,
        "switch_on": True,
        "live_authorization": LVA,
        "venue_authorization": BOUND,
        "venue_latched": False,
        "aggregate_stop": False,
        "global_stop": False,
    }
    fields.update(overrides)
    return VenueFacts.model_validate(fields)
