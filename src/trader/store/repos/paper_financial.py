"""P5 E15 actual one-writer PAPER financial journal, paired with native venue effects.

No second connection or second commit is opened. A PaperRepository calls the
pending methods in its original FULL transaction. Every restored financial cut
is re-derived from the audited original Paper transitions and captured inputs;
the PaperRepository feeds each audited publication, in outbox order, to
``verify`` exactly once per verified replay.
"""

from collections.abc import Mapping
from hashlib import sha256

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryError, outbox_pending
from trader.store.writer_thread import WriterThread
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
        _diag_expected = self._payload(saved, cut)  # DIAG (temporary, to be reverted)
        if payload != _diag_expected:
            import sys as _diag_sys  # noqa: PLC0415

            _diag_keys = sorted(k for k in _FIELDS if payload.get(k) != _diag_expected.get(k))
            _diag_info = {"keys": _diag_keys}
            for _k in _diag_keys:
                _a, _b = str(payload.get(_k)), str(_diag_expected.get(_k))
                _i = next((i for i, (x, y) in enumerate(zip(_a, _b, strict=False)) if x != y), min(len(_a), len(_b)))
                _diag_info[_k] = (len(_a), len(_b), _i, _a[max(0, _i - 120) : _i + 120], _b[max(0, _i - 120) : _i + 120])
            print("DIAG-FIN-DECODE", repr(_diag_info)[:3000], file=_diag_sys.stderr, flush=True)
            import json as _diag_json  # noqa: PLC0415

            def _diag_walk(a: object, b: object, path: str, out: list[str]) -> None:
                if len(out) >= 12:
                    return
                if isinstance(a, dict) and isinstance(b, dict):
                    for key in sorted(set(a) | set(b)):
                        _diag_walk(a.get(key), b.get(key), path + "." + str(key), out)
                elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
                    for index, (x, y) in enumerate(zip(a, b, strict=True)):
                        _diag_walk(x, y, path + "[" + str(index) + "]", out)
                elif a != b:
                    out.append(path + ": " + repr(a)[:80] + " -> " + repr(b)[:80])

            if "policy_json" in _diag_keys:
                _diag_paths: list[str] = []
                _diag_walk(
                    _diag_json.loads(str(payload.get("policy_json"))),
                    _diag_json.loads(str(_diag_expected.get("policy_json"))),
                    "policy",
                    _diag_paths,
                )
                print("DIAG-FIN-POLICY", _diag_paths, file=_diag_sys.stderr, flush=True)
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
