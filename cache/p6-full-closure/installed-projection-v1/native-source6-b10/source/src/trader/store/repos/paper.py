"""One original FULL paper.db transaction owns mirrors and complete replay state.

The audited outbox is the append-only versioned engine journal. It is not a
PAPER risk-root issuer, virtual-account importer or a LIVE repository.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import (
    RepositoryConflictError,
    RepositoryError,
    codec_payload,
    effect_hash,
    effect_key,
    insert_pending,
    load_row,
    native,
    outbox_pending,
    sql_values,
)
from trader.store.repos.events import Outbox, read_events
from trader.store.repos.models import PaperFillRow, PaperOrderRow
from trader.store.repos.paper_financial import PaperFinancialRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_machine import EvidenceSource
from trader_domain.paper_money import PAPER_MONEY_CODEC_FIELD, PaperMoneyCodec
from trader_domain.paper_ports import (
    PaperFillFacts,
    PaperOrderFacts,
    PaperSaved,
    PaperTransition,
    decode_transition,
    encode_transition,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.venue_models import VenueOrder, VenueScope

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.paper_financial import (
        PaperFinancialCut,
        PaperFinancialInputs,
        PaperFinancialPolicy,
        PaperFinancialSource,
    )

_KIND = "PAPER_TRANSITION_V1"
_BATCH = 256
_MONEY_CODEC = PaperMoneyCodec.DERIVED_V1


def _scope(scope: VenueScope) -> str:
    if type(scope) is not VenueScope or scope.book is not RiskBook.PAPER:
        raise RepositoryError("PAPER_SCOPE_REQUIRED")
    return canonical_json(plain_object(loads_strict(scope.model_dump_json().encode("utf-8"))))


def _order(facts: PaperOrderFacts, revision: int) -> PaperOrderRow:
    normal, algo, context = facts.normal, facts.conditional, facts.context
    row = algo if algo is not None else normal
    if row is None or row.client_id is None:
        raise RepositoryError("PAPER_CLIENT_ID_REQUIRED")
    return native(
        PaperOrderRow(
            client_id=row.client_id,
            intent_id=context.dispatch_key.intent_id,
            order_id=None if normal is None else normal.order_id,
            algo_id=None if algo is None else algo.algo_id,
            kind="ORDER" if algo is None else "ALGO",
            side=row.side.value,
            order_type=row.order_type.value if isinstance(row, VenueOrder) else row.algo_type.value,
            tif=None if row.tif is None else row.tif.value,
            qty=row.quantity,
            price=row.price if isinstance(row, VenueOrder) else row.limit_price,
            trigger=None if algo is None else algo.trigger_price,
            reduce_only=row.reduce_only is True,
            close_position=None if algo is None else algo.close_position,
            state="ACKED" if row.status.value == "NEW" else row.status.value,
            pending_op="NONE",
            cum_qty=normal.executed_quantity if normal is not None else Decimal(0),
            avg_price=None if normal is None else normal.average_price,
            terminal_unfilled_qty=None,
            er=None,
            last_source=EvidenceSource.LOCAL.value,
            last_exchange_T=row.update_time_ms,
            origin=context.origin,
            purpose=context.dispatch_key.purpose.value,
            attempt=context.dispatch_key.attempt,
            book=RiskBook.PAPER,
            venue_id=row.scope.venue_id,
            venue=row.key.segment,
            symbol=row.key.symbol,
            family=row.family,
            margin_asset=None,
            limit_set_hash=context.limit_set_hash,
            verdict_id=context.verdict_id,
            reservation_id=context.reservation_id,
            strategy_version_id=context.strategy_version_id,
            decision_id=context.decision_id,
            live_stage=None,
            journal_source="DB",
            revision=revision,
            ts_utc_ns=facts.utc_ns,
        )
    )


def _fill(facts: PaperFillFacts) -> PaperFillRow:
    row = facts.fill
    return native(
        PaperFillRow(
            book=RiskBook.PAPER,
            venue_id=row.scope.venue_id,
            venue=row.key.segment,
            symbol=row.key.symbol,
            trade_id=row.trade_id,
            order_id=row.order_id,
            client_id=row.client_id,
            trade_ref=None,
            side=row.side.value,
            qty=row.quantity,
            price=row.price,
            commission=row.commission,
            commission_asset=row.commission_asset,
            realized_pnl=row.realized_pnl,
            event_time_ms=row.event_time_ms,
            ownership=row.ownership.value,
            ts_utc_ns=facts.utc_ns,
        )
    )


class PaperRepository:
    """Actual schema2 paper file and original WriterThread, never a memory fallback."""

    def __init__(
        self,
        owner: WriterThread,
        *,
        financial_policy: PaperFinancialPolicy | None = None,
        financial_source: PaperFinancialSource | None = None,
    ) -> None:
        if type(owner) is not WriterThread or owner.settings.path.name != "paper.db":
            raise RepositoryError("ORIGINAL_PAPER_WRITER_REQUIRED")
        self.owner = owner
        self.context = AuditContext("SYSTEM", "paper.venue", RiskBook.PAPER)
        self.outbox = Outbox(owner)
        owner.call(self._home)
        if (financial_policy is None) != (financial_source is None):
            raise RepositoryError("PAPER_FINANCIAL_POLICY_AND_SOURCE_REQUIRED_TOGETHER")
        self.financial = (
            None
            if financial_policy is None or financial_source is None
            else PaperFinancialRepository(owner, financial_policy, financial_source)
        )

    @staticmethod
    def _home(writer: WriterConnection) -> None:
        require_full(writer)
        if writer.settings.path.name != "paper.db":
            raise RepositoryError("PAPER_DATABASE_HOME_REFUSED")

    def _read(self, writer: WriterConnection, scope: VenueScope) -> tuple[PaperSaved, ...]:
        self._home(writer)
        AuditLog(writer, self.owner.clock).verify()
        own_scope = _scope(scope)
        result: list[PaperSaved] = []
        after = 0
        while events := read_events(writer, after=after, limit=_BATCH):
            for event in events:
                after = event.sequence
                if event.kind != _KIND:
                    continue
                payload = event.payload
                marker = payload.get(PAPER_MONEY_CODEC_FIELD)
                if PAPER_MONEY_CODEC_FIELD in payload and (
                    type(marker) is not str or marker != _MONEY_CODEC.value
                ):
                    raise AuditIntegrityError("PAPER_MONEY_CODEC_VERSION_REFUSED")
                if payload.get("scope") != own_scope:
                    continue
                raw = canonical_json(payload.get("transition")).encode("ascii")
                transition = decode_transition(raw)
                revision = payload.get("revision")
                if (
                    type(revision) is not int
                    or revision != len(result) + 1
                    or transition.expected_revision != revision - 1
                    or transition.scope != scope
                ):
                    raise AuditIntegrityError("PAPER_JOURNAL_LINEAGE_CHANGED")
                if any(old.transition.operation_id == transition.operation_id for old in result):
                    raise AuditIntegrityError("PAPER_OPERATION_ID_REPEATED")
                result.append(
                    PaperSaved(
                        transition=transition,
                        revision=revision,
                        sequence=event.sequence,
                        audit_sequence=event.audit_sequence,
                        event_id=event.event_id,
                    )
                )
        if result:
            self._verify_mirrors(writer, scope, tuple(result))
        return tuple(result)

    def _verify_mirrors(
        self, writer: WriterConnection, scope: VenueScope, history: tuple[PaperSaved, ...]
    ) -> None:
        """Replay native row revisions and verify the actual generic audited materialization."""
        orders: dict[str, PaperOrderRow] = {}
        for saved in history:
            for facts in saved.transition.orders:
                candidate = _order(facts, 1)
                prior = orders.get(candidate.client_id)
                if prior is not None:
                    self._lineage(prior, candidate)
                    candidate = _order(facts, prior.revision)
                    if candidate != prior:
                        candidate = _order(facts, prior.revision + 1)
                orders[candidate.client_id] = candidate
        actual_order_ids = {
            row[0]
            for row in writer.query(
                "SELECT client_id FROM paper_order WHERE book=? AND venue_id=? AND venue=?",
                (RiskBook.PAPER.value, scope.venue_id.value, scope.segment.value),
            )
        }
        if actual_order_ids != set(orders):
            raise AuditIntegrityError("PAPER_ORDER_MIRROR_SET_CHANGED")
        for client_id, expected in orders.items():
            actual = load_row(
                writer, PaperOrderRow, (client_id,), self.owner.clock, money_codec=_MONEY_CODEC
            )
            if actual != expected:
                raise AuditIntegrityError("PAPER_ORDER_MIRROR_CHANGED")
        fills = {_fill(facts).trade_id: _fill(facts) for facts in history[-1].transition.fills}
        actual_fill_ids = {
            row[0]
            for row in writer.query(
                "SELECT trade_id FROM paper_fill WHERE book=? AND venue_id=? AND venue=?",
                (RiskBook.PAPER.value, scope.venue_id.value, scope.segment.value),
            )
        }
        if actual_fill_ids != set(fills):
            raise AuditIntegrityError("PAPER_FILL_MIRROR_SET_CHANGED")
        for expected_fill in fills.values():
            key = (
                expected_fill.venue_id.value,
                expected_fill.venue.value,
                expected_fill.symbol,
                expected_fill.trade_id,
            )
            actual_fill = load_row(
                writer, PaperFillRow, key, self.owner.clock, money_codec=_MONEY_CODEC
            )
            if actual_fill != expected_fill:
                raise AuditIntegrityError("PAPER_FILL_MIRROR_CHANGED")

    def _financial_native(self, writer: WriterConnection) -> tuple[PaperSaved, ...]:
        if self.financial is None:
            raise RepositoryError("PAPER_FINANCIAL_NOT_BOUND")
        scopes = {r.profile.capabilities.scope for r in self.financial.policy.instruments}
        rows = [r for scope in scopes for r in self._read(writer, scope)]
        return tuple(sorted(rows, key=lambda r: r.audit_sequence))

    def financial_cut(self) -> PaperFinancialCut | None:
        if self.financial is None:
            raise RepositoryError("PAPER_FINANCIAL_NOT_BOUND")

        def read(writer: WriterConnection) -> PaperFinancialCut | None:
            if self.financial is None:
                raise RepositoryError("PAPER_FINANCIAL_NOT_BOUND")
            return self.financial.read_pending(writer, self._financial_native(writer))

        return self.owner.call(read)

    def _validated_read(
        self, writer: WriterConnection, scope: VenueScope
    ) -> tuple[PaperSaved, ...]:
        rows = self._read(writer, scope)
        if self.financial is not None:
            self.financial.read_pending(writer, self._financial_native(writer))
        return rows

    def latest(self, scope: VenueScope) -> PaperSaved | None:
        rows = self.owner.call(lambda writer: self._validated_read(writer, scope))
        return rows[-1] if rows else None

    def operation(self, scope: VenueScope, operation_id: str) -> PaperSaved | None:
        rows = self.owner.call(lambda writer: self._validated_read(writer, scope))
        return next((row for row in rows if row.transition.operation_id == operation_id), None)

    def batches(self, scope: VenueScope, *, after: int, limit: int) -> tuple[PaperSaved, ...]:
        if (
            type(after) is not int
            or after < 0
            or type(limit) is not int
            or not 1 <= limit <= _BATCH
        ):
            raise RepositoryError("PAPER_BATCH_BOUNDS_REFUSED")
        return self.owner.call(
            lambda writer: tuple(
                row for row in self._validated_read(writer, scope) if row.sequence > after
            )[:limit]
        )

    @staticmethod
    def _lineage(prior: PaperOrderRow, proposed: PaperOrderRow) -> None:
        names = ("intent_id", "book", "venue_id", "venue", "symbol", "family", "origin")
        if any(getattr(prior, name) != getattr(proposed, name) for name in names):
            raise RepositoryConflictError("PAPER_CLIENT_LINEAGE_CHANGED")
        if (prior.order_id is not None and prior.order_id != proposed.order_id) or (
            prior.algo_id is not None and prior.algo_id != proposed.algo_id
        ):
            raise RepositoryConflictError("PAPER_NATIVE_IDENTITY_CHANGED")

    def _changes(
        self, writer: WriterConnection, proposed: PaperTransition
    ) -> tuple[list[tuple[PaperOrderRow, PaperOrderRow | None]], list[PaperFillRow]]:
        orders: list[tuple[PaperOrderRow, PaperOrderRow | None]] = []
        for facts in proposed.orders:
            candidate = _order(facts, 1)
            prior = load_row(
                writer,
                PaperOrderRow,
                (candidate.client_id,),
                self.owner.clock,
                money_codec=_MONEY_CODEC,
            )
            if prior is not None:
                self._lineage(prior, candidate)
                candidate = _order(facts, prior.revision)
                if candidate == prior:
                    continue
                candidate = _order(facts, prior.revision + 1)
            orders.append((candidate, prior))
        fills: list[PaperFillRow] = []
        for facts_fill in proposed.fills:
            candidate_fill = _fill(facts_fill)
            key = (
                candidate_fill.venue_id.value,
                candidate_fill.venue.value,
                candidate_fill.symbol,
                candidate_fill.trade_id,
            )
            prior_fill = load_row(
                writer, PaperFillRow, key, self.owner.clock, money_codec=_MONEY_CODEC
            )
            if prior_fill is not None:
                if prior_fill != candidate_fill:
                    raise RepositoryConflictError("PAPER_FILL_CONTENT_CHANGED")
            else:
                fills.append(candidate_fill)
        return orders, fills

    @staticmethod
    def _apply_order(
        writer: WriterConnection,
        record: PaperOrderRow,
        prior: PaperOrderRow | None,
        audit_sequence: int,
    ) -> None:
        if prior is None:
            insert_pending(writer, record, audit_sequence, money_codec=_MONEY_CODEC)
            return
        values = sql_values(record, money_codec=_MONEY_CODEC)
        changed = {name: value for name, value in values.items() if name != "client_id"}
        changed["audit_seq"] = audit_sequence
        updated = writer.execute(
            'UPDATE paper_order SET "intent_id"=?,"order_id"=?,"algo_id"=?,"kind"=?,"side"=?,"t'
            'ype"=?,"tif"=?,"qty"=?,"price"=?,"trigger"=?,"reduce_only"=?,"close_position"=?,"s'
            'tate"=?,"pending_op"=?,"cum_qty"=?,"avg_price"=?,"terminal_unfilled_qty"=?,"er"=?,'
            '"last_source"=?,"last_exchange_T"=?,"origin"=?,"purpose"=?,"attempt"=?,"book"=?,"v'
            'enue_id"=?,"venue"=?,"symbol"=?,"family"=?,"margin_asset"=?,"limit_set_hash"=?,"ve'
            'rdict_id"=?,"reservation_id"=?,"strategy_version_id"=?,"decision_id"=?,"live_stage'
            '"=?,"journal_source"=?,"revision"=?,"ts_utc_ns"=?,"audit_seq"=? WHERE client_id=? '
            "AND revision=?",
            (*changed.values(), record.client_id, prior.revision),
        )
        if updated.rowcount != 1:
            raise RepositoryConflictError("PAPER_ORDER_CAS_LOST")

    def _commit_pending(
        self,
        writer: WriterConnection,
        proposed: PaperTransition,
        financial_inputs: PaperFinancialInputs | None = None,
    ) -> PaperSaved:
        rows = self._read(writer, proposed.scope)
        duplicate = next(
            (row for row in rows if row.transition.operation_id == proposed.operation_id), None
        )
        if duplicate is not None:
            if encode_transition(duplicate.transition) != encode_transition(proposed):
                raise RepositoryConflictError("PAPER_OPERATION_CONTENT_CHANGED")
            return duplicate
        previous = rows[-1] if rows else None
        revision = 1 if previous is None else previous.revision + 1
        if proposed.expected_revision != revision - 1 or (previous is None) != (
            proposed.operation == "GENESIS"
        ):
            raise RepositoryConflictError("PAPER_REVISION_OR_GENESIS_REFUSED")
        if previous is not None and proposed.utc_ns < previous.transition.utc_ns:
            raise RepositoryConflictError("PAPER_TIME_REGRESSION")
        financial_cut = None
        if self.financial is not None:
            if financial_inputs is None:
                raise RepositoryError("PAPER_FINANCIAL_CAPTURE_MISSING")
            financial_cut = self.financial.propose_pending(
                writer, self._financial_native(writer), proposed, financial_inputs
            )
        elif financial_inputs is not None:
            raise RepositoryError("PAPER_FINANCIAL_CAPTURE_WITHOUT_OWNER")
        orders, fills = self._changes(writer, proposed)
        effects = {
            effect_key(row, money_codec=_MONEY_CODEC): effect_hash(row, money_codec=_MONEY_CODEC)
            for row, _ in orders
        }
        effects.update(
            {
                effect_key(row, money_codec=_MONEY_CODEC): effect_hash(
                    row, money_codec=_MONEY_CODEC
                )
                for row in fills
            }
        )
        payload = {
            "scope": _scope(proposed.scope),
            "revision": revision,
            "transition": plain_object(loads_strict(encode_transition(proposed))),
            "effects": effects,
        }
        payload = codec_payload(payload, _MONEY_CODEC)
        audit = AuditLog(writer, self.owner.clock).append_pending(
            "PAPER_TRANSITION", payload, self.context
        )
        for record, prior in orders:
            self._apply_order(writer, record, prior, audit.sequence)
        for fill in fills:
            insert_pending(writer, fill, audit.sequence, money_codec=_MONEY_CODEC)
        event_id = outbox_pending(
            writer, self.owner.clock, self.context, _KIND, payload, audit.sequence
        )
        sequence = writer.query("SELECT seq FROM event_outbox WHERE event_id=?", (event_id,))[0][0]
        if type(sequence) is not int:
            raise AuditIntegrityError("PAPER_EVENT_SEQUENCE_CHANGED")
        saved = PaperSaved(
            transition=proposed,
            revision=revision,
            sequence=sequence,
            audit_sequence=audit.sequence,
            event_id=event_id,
        )
        if self.financial is not None and financial_cut is not None:
            self.financial.publish_pending(writer, saved, financial_cut)
        return saved

    async def commit(self, transition: PaperTransition) -> PaperSaved:
        proposed = decode_transition(encode_transition(transition))
        financial_inputs = None
        if self.financial is not None:
            known = self.operation(proposed.scope, proposed.operation_id)
            if known is not None:
                if encode_transition(known.transition) != encode_transition(proposed):
                    raise RepositoryConflictError("PAPER_OPERATION_CONTENT_CHANGED")
                return known
            financial_inputs = self.financial.capture(proposed)

        def apply(writer: WriterConnection) -> PaperSaved:
            self._home(writer)
            with writer.transaction():
                return self._commit_pending(writer, proposed, financial_inputs)

        # WriterThread delivers only after the original FULL transaction exits.
        return await self.owner.run(apply)

    def cursor(self, scope: VenueScope) -> tuple[int, int] | None:
        return self.outbox.cursor("paper-events:" + _scope(scope))

    async def acknowledge(
        self, scope: VenueScope, *, sequence: int, expected_revision: int | None
    ) -> None:
        # Execute on the same single writer; Outbox.call re-enters only its owner.
        await self.owner.run(
            lambda _writer: self.outbox.acknowledge(
                "paper-events:" + _scope(scope),
                through=sequence,
                expected_revision=expected_revision,
            )
        )
