"""Bounded, pinned intake for an already selected batch of original knowledge cards.

The batch is a strict JSON array of the existing ``KnowledgeCard`` records, at
most ``MAX_CARDS``. It is not the historical rich-card/document format or a full
candidate catalog. Exact batch bytes are hashed before parsing; each record's
``card_sha256`` then names its nonempty original artifact bytes in the supplied
``card_id`` mapping. Replaying the same artifact under two ids is refused.

No source artifact is parsed or projected here. Its bytes have a bounded intake
budget, but its format and actual HUMAN supplier remain the original owner's
responsibility. Hashes establish content identity, not authorship, authenticity,
readiness or authority. An explicitly pinned empty array is an empty selection;
missing provenance for a nonempty selection is a hold.

The original summary is secret-checked and linted before ``KnowledgeCard`` can
strip/fence it. AI-addressed text is held for review. Only the original selector
orders the result; no card becomes a rule, statistic, prior or trading authority.
This candidate has no supplier, Store, prompt, file or network integration.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from trader.config.secret_scan import looks_like_secret
from trader.obs.sink_scanner import scan_text
from trader.obs.untrusted_text import CardLintCode, card_is_refused, lint_card_text
from trader_domain.canonical_json import loads_strict
from trader_domain.learn_pack import (
    MAX_CARDS,
    MAX_CARDS_BYTES,
    MAX_RAW_TEXT_CHARS,
    KnowledgeCard,
    select_cards,
)
from trader_domain.risk_records import Sha256Hex

if TYPE_CHECKING:
    from trader_domain.lab_vocab import Ref

# A JSON Unicode scalar can occupy two six-byte UTF-16 surrogate escapes. The
# existing packed-byte budget covers the remaining valid record metadata. These
# are intake resource limits, preserving the original raw-summary character cap.
_MAX_JSON_BYTES_PER_CHAR: Final = 12
MAX_CARD_SOURCE_BYTES: Final = MAX_CARDS_BYTES + MAX_RAW_TEXT_CHARS * _MAX_JSON_BYTES_PER_CHAR
MAX_CARD_BATCH_BYTES: Final = (
    MAX_CARDS_BYTES + MAX_CARDS * MAX_RAW_TEXT_CHARS * _MAX_JSON_BYTES_PER_CHAR
)
_SHA256: Final[TypeAdapter[str]] = TypeAdapter(Sha256Hex)


class CardBatchHoldCode(StrEnum):
    """Closed, non-payload error codes for this intake boundary."""

    INPUT_REFUSED = "CARD_BATCH_INPUT_REFUSED"
    TOO_LARGE = "CARD_BATCH_TOO_LARGE"
    HASH_REFUSED = "CARD_BATCH_HASH_REFUSED"
    JSON_REFUSED = "CARD_BATCH_JSON_REFUSED"
    ROWS_REFUSED = "CARD_BATCH_ROWS_REFUSED"
    CARD_REFUSED = "KNOWLEDGE_CARD_REFUSED"
    DUPLICATE = "KNOWLEDGE_CARD_DUPLICATE"
    SOURCE_UNAVAILABLE = "KNOWLEDGE_CARD_SOURCE_UNAVAILABLE"
    SOURCE_TOO_LARGE = "KNOWLEDGE_CARD_SOURCE_TOO_LARGE"
    SOURCE_HASH_REFUSED = "KNOWLEDGE_CARD_SOURCE_HASH_REFUSED"
    SECRET_REFUSED = "KNOWLEDGE_CARD_SECRET_REFUSED"  # noqa: S105 -- Refusal category, no credential.
    TEXT_REFUSED = "KNOWLEDGE_CARD_TEXT_REFUSED"
    REVIEW_REQUIRED = "KNOWLEDGE_CARD_REVIEW_REQUIRED"


class CardBatchHoldError(ValueError):
    """The batch is unavailable/refused; no card text or source is retained."""

    def __init__(self, code: CardBatchHoldCode) -> None:
        self.code = code
        super().__init__(code.value)


def _expected_hash(value: Sha256Hex) -> str | None:
    try:
        return _SHA256.validate_python(value, strict=True)
    except (TypeError, ValueError):
        return None


def _decoded(raw: bytes) -> object:
    try:
        return loads_strict(raw)
    except (TypeError, ValueError):
        return None


def _identity(raw: object) -> tuple[str, str, str] | None:
    if not isinstance(raw, dict):
        return None
    card_id, digest, summary = raw.get("card_id"), raw.get("card_sha256"), raw.get("summary")
    if type(card_id) is not str or type(digest) is not str or type(summary) is not str:
        return None
    if not card_id or not summary or len(summary) > MAX_RAW_TEXT_CHARS:
        return None
    return card_id, digest, summary


def _original(sources: Mapping[Ref, bytes], card_id: str) -> bytes | None:
    try:
        raw = sources[card_id]
    except Exception:  # noqa: BLE001 -- A supplier error must not expose payload or credentials.
        return None
    return raw if type(raw) is bytes and raw else None


def _checked_card(raw: object) -> KnowledgeCard | None:
    try:
        return KnowledgeCard.model_validate(raw, strict=True)
    except (TypeError, ValueError):
        return None


def _text(summary: str, card_id: str) -> None:
    try:
        secret = (
            looks_like_secret(summary)
            or looks_like_secret(card_id)
            or bool(scan_text(summary))
            or bool(scan_text(card_id))
        )
    except Exception:  # noqa: BLE001 -- A scanner failure must not expose its payload or error text.
        secret = True
    if secret:
        raise CardBatchHoldError(CardBatchHoldCode.SECRET_REFUSED)
    codes = lint_card_text(summary)
    if card_is_refused(codes):
        raise CardBatchHoldError(CardBatchHoldCode.TEXT_REFUSED)
    if CardLintCode.FLAG_AI_ADDRESSED in codes:
        raise CardBatchHoldError(CardBatchHoldCode.REVIEW_REQUIRED)


def _batch_rows(raw_batch: bytes, expected_batch_sha256: Sha256Hex) -> list[object]:
    if type(raw_batch) is not bytes:
        raise CardBatchHoldError(CardBatchHoldCode.INPUT_REFUSED)
    if len(raw_batch) > MAX_CARD_BATCH_BYTES:
        raise CardBatchHoldError(CardBatchHoldCode.TOO_LARGE)
    expected = _expected_hash(expected_batch_sha256)
    if expected is None or hashlib.sha256(raw_batch).hexdigest() != expected:
        raise CardBatchHoldError(CardBatchHoldCode.HASH_REFUSED)
    decoded = _decoded(raw_batch)
    if not isinstance(decoded, list):
        raise CardBatchHoldError(CardBatchHoldCode.JSON_REFUSED)
    if len(decoded) > MAX_CARDS:
        raise CardBatchHoldError(CardBatchHoldCode.ROWS_REFUSED)
    return decoded


def load_card_batch(
    raw_batch: bytes,
    *,
    expected_batch_sha256: Sha256Hex,
    original_card_bytes: Mapping[Ref, bytes],
) -> tuple[KnowledgeCard, ...]:
    """Load pinned selected rows, or raise one fixed hold code without partial results.

    The raw batch budget is checked before hashing/parsing. Original artifact
    budgets are checked before hashing them. The original model owns the exact
    record schema, word/packed-byte limits and fencing; the original selector
    owns ordering. Empty ``[]`` with a matching pin is valid with an empty map.
    """
    decoded = _batch_rows(raw_batch, expected_batch_sha256)
    if not isinstance(original_card_bytes, Mapping):
        raise CardBatchHoldError(CardBatchHoldCode.SOURCE_UNAVAILABLE)
    cards: list[KnowledgeCard] = []
    ids: set[str] = set()
    sources: set[str] = set()
    for raw in decoded:
        identity = _identity(raw)
        if identity is None:
            raise CardBatchHoldError(CardBatchHoldCode.CARD_REFUSED)
        card_id, digest, summary = identity
        if card_id in ids:
            raise CardBatchHoldError(CardBatchHoldCode.DUPLICATE)
        original = _original(original_card_bytes, card_id)
        if original is None:
            raise CardBatchHoldError(CardBatchHoldCode.SOURCE_UNAVAILABLE)
        if len(original) > MAX_CARD_SOURCE_BYTES:
            raise CardBatchHoldError(CardBatchHoldCode.SOURCE_TOO_LARGE)
        if hashlib.sha256(original).hexdigest() != digest:
            raise CardBatchHoldError(CardBatchHoldCode.SOURCE_HASH_REFUSED)
        if digest in sources:
            raise CardBatchHoldError(CardBatchHoldCode.DUPLICATE)
        _text(summary, card_id)
        card = _checked_card(raw)
        if card is None:
            raise CardBatchHoldError(CardBatchHoldCode.CARD_REFUSED)
        cards.append(card)
        ids.add(card_id)
        sources.add(digest)
    selected, _omitted = select_cards(cards)
    by_id = {card.card_id: card for card in cards}
    return tuple(by_id[row.card_id] for row in selected)
