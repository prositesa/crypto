"""The view sections sbox answers on web.sock for the safe-box page (task SI8; PC2-04).

Owner document: .cache/si-design/PLAN.md 4.4 web.sock "reads, with a device: view {section}, one
    verb with a closed enum of sections ... Each section returns a closed schema under SI5's
    response caps; sbox checks the device cookie itself before answering any section, and never
    returns header without a valid device", 4.8 (every section renders from view alone; the
    approval page shows the approval_id and the first 8 hex characters of sha256(canonical
    content)) and 4.13 step 2 (the card's facts come from sbgk and sbox, never from AI prose).

Each class is one section's answer, composed into gate/web.py ``WebActs(sections=...)``; every
one runs only after serve_web's device check. ``header`` is his phrase (approve/phrase.py), which
is never in any sbox.sock answer. ``approvals`` lists the open items and ``approval`` returns one
item's stored content, kind, fingerprint, expiry and state; the facts, origin and reviewer
verdicts of a safe-box release card are sbgk's (SI13) and are added to this answer there.
``numbers`` is his numbers in force (consent/acts.py ``numbers_answer``).
"""

import json
from collections.abc import Mapping
from typing import Final

from trader_safebox.approve.fingerprints import FINGERPRINT_HEX, OPEN_MAX, OPEN_STATE
from trader_safebox.approve.phrase import PhraseStore
from trader_safebox.consent.acts import numbers_answer
from trader_safebox.consent.live import Consent
from trader_safebox.ledger import Ledger
from trader_safebox.vault.clock import Clock

APPROVAL_ID_MAX: Final = 64


class HeaderView:
    """view {section: header}: his anti-phishing phrase (only after the device check)."""

    def __init__(self, phrase: PhraseStore) -> None:
        self._phrase = phrase

    def __call__(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if set(args) != {"section"}:
            return None
        text = self._phrase.current()
        if text is None:
            return {"available": False, "section": "header"}
        return {"available": True, "phrase": text, "section": "header"}


class NumbersView:
    """view {section: numbers}: his numbers in force, their version and sha256."""

    def __init__(self, consent: Consent) -> None:
        self._consent = consent

    def __call__(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if set(args) != {"section"}:
            return None
        return {"available": True, "section": "numbers", **numbers_answer(self._consent)}


class ApprovalViews:
    """view {section: approvals} and view {section: approval, approval_id}."""

    def __init__(self, ledger: Ledger, clock: Clock) -> None:
        self._ledger = ledger
        self._clock = clock

    def listing(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if set(args) != {"section"}:
            return None
        rows = self._ledger.read(
            "SELECT approval_id, kind, content_sha256, expires_ns FROM approval "
            "WHERE state = ? AND expires_ns > ? ORDER BY opened_ns LIMIT ?",
            (OPEN_STATE, self._clock.now_utc_ns(), OPEN_MAX),
        )
        items = [
            {"approval_id": str(approval_id), "kind": str(kind),
             "fingerprint": str(sha)[:FINGERPRINT_HEX], "expires_ns": int(str(expires))}
            for approval_id, kind, sha, expires in rows
        ]  # fmt: skip
        return {"available": True, "items": items, "section": "approvals"}

    def item(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        approval_id = args.get("approval_id")
        if set(args) != {"section", "approval_id"} or type(approval_id) is not str:
            return None
        if not 0 < len(approval_id) <= APPROVAL_ID_MAX or not approval_id.isascii():
            return None
        rows = self._ledger.read(
            "SELECT kind, content, content_sha256, expires_ns, state FROM approval "
            "WHERE approval_id = ?",
            (approval_id,),
        )
        if not rows:
            return {"available": False, "section": "approval"}
        kind, content, sha, expires, state = rows[0]
        expired = int(str(expires)) <= self._clock.now_utc_ns()
        return {
            "approval_id": approval_id,
            "available": True,
            "content": json.loads(str(content)),
            "expires_ns": int(str(expires)),
            "fingerprint": str(sha)[:FINGERPRINT_HEX],
            "kind": str(kind),
            "section": "approval",
            "state": "EXPIRED" if expired and state == OPEN_STATE else str(state),
        }

    def __call__(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """One entry for both sections (WebActs dispatches by section name)."""
        return self.item(args) if args.get("section") == "approval" else self.listing(args)
