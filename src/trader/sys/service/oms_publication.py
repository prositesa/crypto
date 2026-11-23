"""Actual E11 composition of original OMS effects and native financial publication.

No effect consumer, exchange input replay, sender or LIVE admission is created.
"""

from trader.execution.oms import OMS, FillTransition, OmsConflictError, OrderOutcomeTransition
from trader.risk.durable_repository import (
    _issue_native_order_outcome_store,
    _issue_native_outcome_store,
    native_method_matches,
)
from trader.risk.memory_store import Stale
from trader.store.writer_thread import WriterThread
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord
from trader_domain.exec_publication import FillDisposition, OutcomeDisposition


class NativeOmsPublication:
    """The actual SAME-writer OMS financial outcome path, not a callback policy."""

    def __init__(self, oms: OMS, financial: DurableRiskPublication) -> None:
        if (
            type(oms) is not OMS
            or type(financial) is not DurableRiskPublication
            or type(oms._owner) is not WriterThread  # noqa: SLF001 - same native writer/publication boundary
            or oms._owner is not financial.repository._store._writer  # noqa: SLF001 - same native writer/publication boundary
        ):
            raise OmsConflictError("OMS_NATIVE_SAME_FINANCIAL_WRITER_REQUIRED")
        methods = (oms.publish_financial_fill, oms.verify_native_owner)
        originals = (OMS.publish_financial_fill, OMS.verify_native_owner)
        for operation, original in zip(methods, originals, strict=True):
            if not native_method_matches(operation, oms, original):
                raise OmsConflictError("OMS_NATIVE_ORIGINAL_OUTCOME_OPERATIONS_REQUIRED")
        self._oms = oms
        self._repository = financial.repository
        self._writer = oms._owner  # noqa: SLF001 - same native writer/publication boundary
        self._outcome = _issue_native_outcome_store(*methods, self._writer, source=oms)
        order_methods = (oms.publish_financial_order_outcome, oms.verify_native_owner)
        order_originals = (OMS.publish_financial_order_outcome, OMS.verify_native_owner)
        for operation, original in zip(order_methods, order_originals, strict=True):
            if not native_method_matches(operation, oms, original):
                raise OmsConflictError("OMS_NATIVE_ORIGINAL_ORDER_OUTCOME_OPERATIONS_REQUIRED")
        self._order_outcome = _issue_native_order_outcome_store(*order_methods, self._writer, source=oms)

    def fill(self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence) -> FillTransition:
        if self._repository._store._writer is not self._writer:  # noqa: SLF001 - same native writer/publication boundary
            raise OmsConflictError("OMS_NATIVE_FINANCIAL_WRITER_CHANGED")
        # The bounded preparation checks the native read owner. The sealed
        # outcome/preparation checks remain at commit before every mutation.
        prepared = self._oms.prepare_fill(key, order, evidence)
        data = prepared.data
        # Construct the detached original result before any linearization. It is
        # returned only after actual SQL commit and the native financial root swap.
        returned = FillTransition(
            data.after,
            data.effects,
            data.ledger_after,
            data.reservation_id,
            duplicate=data.disposition is FillDisposition.RETAINED,
        )
        result = self._repository.commit_fill(prepared, self._outcome)
        if isinstance(result, Stale):
            raise OmsConflictError("OMS_NATIVE_FINANCIAL_ROOT_MOVED")
        return returned

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        """Return only after native financial/order/outbox commit; run no effects.

        A never-sent LocalEvidence on a CREATED order is O2 (REJECTED, dispatch NOT_SENT,
        whole reservation released) through the same one-FULL publisher.
        """
        if self._repository._store._writer is not self._writer:  # noqa: SLF001 - same native writer/publication boundary
            raise OmsConflictError("OMS_NATIVE_FINANCIAL_WRITER_CHANGED")
        # Do not run an unbounded write fence before the bounded read. Native
        # commit still verifies the sealed outcome and preparation before effects.
        prepared = self._oms.prepare_order_outcome(key, order, evidence)
        data = prepared.data
        returned = OrderOutcomeTransition(
            data.after,
            data.effects,
            data.ledger_after,
            data.reservation_id,
            duplicate=data.disposition is OutcomeDisposition.RETAINED,
        )
        result = self._repository.commit_order_outcome(prepared, self._order_outcome)
        if isinstance(result, Stale):
            raise OmsConflictError("OMS_NATIVE_FINANCIAL_ROOT_MOVED")
        return returned
