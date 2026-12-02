"""P5 E15 actual one-writer PAPER financial journal, paired with native venue effects.

No second connection or second commit is opened. A PaperRepository calls the
pending methods in its original FULL transaction. Every restored financial cut
is re-derived from the audited original Paper transitions and captured inputs;
the PaperRepository feeds each audited publication, in outbox order, to
``verify`` exactly once per verified replay.
"""

from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.migrate import paper_database_settings, require_full
from trader.store.repos.base import RepositoryError, outbox_pending
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperFinancialSource,
    copy_financial_inputs,
    decode_financial,
    derive_financial,
    encode_financial,
    policy_hash,
)
from trader_domain.paper_money import PaperMoneyCodec
from trader_domain.paper_ports import PaperSaved, PaperTransition, encode_transition
from trader_domain.risk_intent import RiskBook

FINANCIAL_EVENT_KIND = "PAPER_FINANCIAL_V1"
_KIND = FINANCIAL_EVENT_KIND
_FIELDS = {
    "format_version",
    "policy_json",
    "policy_sha256",
    "cut_json",
    "cut_sha256",
    "transition_audit_sequence",
    "transition_sha256",
    "paper_money_codec",
    "effects",
}


def stored_first_policy(data_dir: Path, *, busy_timeout_ms: int) -> PaperFinancialPolicy | None:
    """paper.db's first audited financial policy (POLICY-IDENTITY-EXCLUDES-OBSERVATION-TIMES-
    20261122), or None while paper.db holds no financial history.

    Read on a read-only handle (mode=ro, query_only, checkpoints refused) that is closed here,
    before the runtime replays paper.db; that replay verifies every audited row again.
    """
    settings = paper_database_settings(data_dir, busy_timeout_ms=busy_timeout_ms)
    if not settings.path.is_file():
        return None
    reader = ReaderConnection.open(settings)
    try:
        rows = reader.query(
            "SELECT payload_json FROM event_outbox WHERE kind=? ORDER BY seq LIMIT 1", (_KIND,)
        )
    finally:
        reader.close()
    if not rows:
        return None
    body = rows[0][0]
    payload = loads_strict(body.encode("ascii")) if type(body) is str else None
    text = payload.get("policy_json") if isinstance(payload, dict) else None
    if type(text) is not str:
        raise AuditIntegrityError("PAPER_FINANCIAL_STORED_POLICY_REQUIRED")
    return PaperFinancialPolicy.model_validate_json(text, strict=True)


class PaperFinancialRepository:
    """Actual audited paper.db publisher; this is not a native Risk issuer."""

    def __init__(
        self,
        owner: WriterThread,
        policy: PaperFinancialPolicy,
        source: PaperFinancialSource,
    ) -> None:
        if type(owner) is not WriterThread or owner.settings.path.name != "paper.db":
            raise RepositoryError("PAPER_FINANCIAL_ORIGINAL_WRITER_REQUIRED")
        self.owner = owner
        self.policy = PaperFinancialPolicy.model_validate_json(
            encode_financial(policy), strict=True
        )
        self.source = source
        self.context = AuditContext("SYSTEM", "paper.financial", RiskBook.PAPER)
        owner.call(self.home)

    @staticmethod
    def home(writer: WriterConnection) -> None:
        require_full(writer)
        if writer.settings.path.name != "paper.db":
            raise RepositoryError("PAPER_FINANCIAL_DATABASE_HOME_REFUSED")

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        """Read before acquiring the writer transaction; never publish here."""
        value = self.source.capture(transition)
        return copy_financial_inputs(value)

    def _payload(self, saved: PaperSaved, cut: PaperFinancialCut) -> dict[str, object]:
        encoded = encode_financial(cut)
        policy = encode_financial(self.policy)
        return {
            "format_version": 1,
            "policy_json": policy.decode("ascii"),
            "policy_sha256": sha256(policy).hexdigest(),
            "cut_json": encoded.decode("ascii"),
            "cut_sha256": sha256(encoded).hexdigest(),
            "transition_audit_sequence": saved.audit_sequence,
            "transition_sha256": sha256(encode_transition(saved.transition)).hexdigest(),
            "paper_money_codec": PaperMoneyCodec.DERIVED_V1.value,
            "effects": {},
        }

    def _decode(self, payload: Mapping[str, object], saved: PaperSaved) -> PaperFinancialCut:
        if (
            set(payload) != _FIELDS
            or type(payload["format_version"]) is not int
            or payload["format_version"] != 1
        ):
            raise AuditIntegrityError("PAPER_FINANCIAL_PAYLOAD_FIELDS_CHANGED")
        if payload["paper_money_codec"] != PaperMoneyCodec.DERIVED_V1.value:
            raise AuditIntegrityError("PAPER_FINANCIAL_MONEY_VERSION_CHANGED")
        text = payload["cut_json"]
        if type(text) is not str:
            raise AuditIntegrityError("PAPER_FINANCIAL_CUT_TEXT_REQUIRED")
        cut = decode_financial(text.encode("ascii"))
        if payload != self._payload(saved, cut):
            raise AuditIntegrityError("PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED")
        return cut

    def verify(
        self,
        writer: WriterConnection,
        payload: Mapping[str, object],
        saved: PaperSaved,
        previous: PaperFinancialCut | None,
        audit_sequence: int,
    ) -> PaperFinancialCut:
        """Re-derive one audited publication from its original native transition."""
        self.home(writer)
        cut = self._decode(payload, saved)
        rebuilt = derive_financial(self.policy, previous, saved.transition, cut.inputs)
        if encode_financial(rebuilt) != encode_financial(cut):
            raise AuditIntegrityError("PAPER_FINANCIAL_REPLAY_CHANGED")
        if AuditLog(writer, self.owner.clock).payload(audit_sequence) != payload:
            raise AuditIntegrityError("PAPER_FINANCIAL_OUTBOX_AUDIT_CHANGED")
        return cut

    def propose(
        self,
        previous: PaperFinancialCut | None,
        transition: PaperTransition,
        inputs: PaperFinancialInputs,
    ) -> PaperFinancialCut:
        return derive_financial(self.policy, previous, transition, inputs)

    def publish_pending(
        self, writer: WriterConnection, saved: PaperSaved, cut: PaperFinancialCut
    ) -> tuple[str, dict[str, object]]:
        self.home(writer)
        if (
            cut.policy_sha256 != policy_hash(self.policy)
            or cut.transition_sha256 != sha256(encode_transition(saved.transition)).hexdigest()
        ):
            raise RepositoryError("PAPER_FINANCIAL_NATIVE_PUBLICATION_CHANGED")
        payload = self._payload(saved, cut)
        audit = AuditLog(writer, self.owner.clock).append_pending(
            "PAPER_FINANCIAL", payload, self.context
        )
        event_id = outbox_pending(
            writer, self.owner.clock, self.context, _KIND, payload, audit.sequence
        )
        # The enclosing original writer.transaction is the sole commit boundary.
        # No in-memory financial root is installed before it returns.
        return event_id, payload
