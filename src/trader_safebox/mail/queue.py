"""The outbox of sbox.db and its mailer: every receipt is queued with its act (task SI7).

Owner document: .cache/si-design/PLAN.md task SI7 ("mail identity, the closed templates, the
    budgets; SMTP with FN12's STARTTLS rules, a queue, and URGENT repeats every 6 h,
    deduplicated per condition"; tests "a receipt is queued for every act", "the 101st core mail
    is batched while the next sbox receipt still sends", "a repeated URGENT within 6 h is
    deduplicated", "a recipient change sends the receipt to both addresses") and 4.17.

An act of his writes its receipt row in the act's own sbox.db transaction (``Outbox.queue`` takes
the act's ``LedgerTx``), so no act commits without its receipt and no receipt exists without its
act. core and sictl reach the outbox only through mail.send (``Outbox.submit``: CORE templates
only). ``Mailer.drain`` sends queued rows within the budgets to exactly the recipient of
mail_identity (and, for a recipient change, the address it replaced); nothing is ever sent to an
address the identity's history does not hold.
"""

import json
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

from trader_safebox.ledger import Ledger, LedgerKind, LedgerTransaction, LedgerTx
from trader_safebox.mail.budget import (
    DAY_NS,
    Decision,
    Lane,
    Queued,
    Sent,
    batch_open,
    decide,
)
from trader_safebox.mail.identity import Identity, MailIdentity
from trader_safebox.mail.templates import (
    MailSchemaError,
    Rendered,
    Source,
    Templates,
    checked_fields,
    condition_key,
    render,
)
from trader_safebox.vault.clock import Clock

QUEUED: Final = "QUEUED"
SENT: Final = "SENT"
DEDUPED: Final = "DEDUPED"
BATCHED: Final = "BATCHED"
BATCH_SENT: Final = "BATCH_SENT"
MAIL_SENDERS: Final = frozenset({"core", "sictl"})
"""4.4: mail.send is a verb of core (1001) and sictl (1007) only."""
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS outbox ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, template_id TEXT NOT NULL, fields TEXT NOT NULL, "
    "source TEXT NOT NULL, urgent INTEGER NOT NULL, condition TEXT NOT NULL, "
    "also_to TEXT NOT NULL, state TEXT NOT NULL, lane TEXT NOT NULL, "
    "queued_ns INTEGER NOT NULL, done_ns INTEGER NOT NULL)"
)
Transport = Callable[[Identity, tuple[str, ...], Rendered], None]
"""Sends one rendered mail to the given recipients with the identity's mailbox (mail/smtp.py)."""


@dataclass(frozen=True, slots=True)
class Row:
    id: int
    template_id: str
    fields: Mapping[str, str]
    source: Source
    urgent: bool
    condition: str
    also_to: str
    state: str


def _rows(
    transaction: LedgerTx | LedgerTransaction,
    statement: str,
    parameters: tuple[object, ...] = (),
) -> tuple[tuple[object, ...], ...]:
    if isinstance(transaction, LedgerTransaction):
        return transaction.rows(statement, parameters)
    return tuple(transaction.execute(statement, parameters))


def _change(
    transaction: LedgerTx | LedgerTransaction,
    statement: str,
    parameters: tuple[object, ...] = (),
) -> None:
    if isinstance(transaction, LedgerTransaction):
        transaction.change(statement, parameters)
    else:
        transaction.execute(statement, parameters)


class Outbox:
    """sbox.db outbox (thread safe through the ledger's lock)."""

    def __init__(self, ledger: Ledger, clock: Clock, templates: Templates) -> None:
        self._ledger = ledger
        self._clock = clock
        self.templates = templates
        with ledger.atomic() as tx:
            tx.execute(_TABLE)

    def _insert(
        self,
        tx: LedgerTx | LedgerTransaction,
        template_id: str,
        fields: Mapping[str, str],
        *,
        source: Source,
        urgent: bool,
        condition: str,
        also_to: str,
    ) -> int:
        _change(
            tx,
            "INSERT INTO outbox (template_id, fields, source, urgent, condition, also_to, state, "
            "lane, queued_ns, done_ns) VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, 0)",
            (template_id, json.dumps(dict(fields), sort_keys=True, ensure_ascii=False),
             source.value, int(urgent), condition, also_to, QUEUED, self._clock.now_utc_ns()),
        )  # fmt: skip
        found = _rows(tx, "SELECT last_insert_rowid()")
        return int(str(found[0][0]))

    def queue(
        self,
        tx: LedgerTx | LedgerTransaction,
        template_id: str,
        fields: Mapping[str, object],
        *,
        also_to: str = "",
    ) -> int:
        """sbox's own mail (a receipt, a notice) inside the act's transaction ``tx``."""
        template = self.templates.get(template_id)
        if template.source is not Source.SBOX:
            raise MailSchemaError("a CORE template is not sbox's own mail")
        checked = checked_fields(template, dict(fields))
        return self._insert(
            tx, template_id, checked, source=Source.SBOX, urgent=template.urgent,
            condition=condition_key(template, checked), also_to=also_to,
        )  # fmt: skip

    def submit(self, template_id: object, fields: object, *, role: str) -> int:
        """mail.send from core or sictl: a CORE template in its closed schema (else refused)."""
        if role not in MAIL_SENDERS:
            raise MailSchemaError("mail.send is core's and sictl's")
        template = self.templates.get(template_id)
        if template.source is not Source.CORE:
            raise MailSchemaError("mail.send sends CORE templates only")
        checked = checked_fields(template, fields)
        with self._ledger.atomic() as tx:
            return self._insert(
                tx, template.template_id, checked, source=Source.CORE, urgent=template.urgent,
                condition=condition_key(template, checked), also_to="",
            )  # fmt: skip

    def rows(self, state: str = QUEUED) -> list[Row]:
        found = self._ledger.read(
            "SELECT id, template_id, fields, source, urgent, condition, also_to, state "
            "FROM outbox WHERE state = ? ORDER BY id",
            (state,),
        )
        return [
            Row(int(str(i)), str(t), json.loads(str(f)), Source(str(s)), bool(u), str(c),
                str(a), str(st))
            for i, t, f, s, u, c, a, st in found
        ]  # fmt: skip

    def sent_log(self, now_ns: int) -> list[Sent]:
        found = self._ledger.read(
            "SELECT lane, urgent, condition, done_ns FROM outbox "
            "WHERE state IN (?, ?) AND lane != '' AND done_ns > ? ORDER BY done_ns",
            (SENT, BATCH_SENT, now_ns - DAY_NS),
        )
        log = [Sent(Lane(str(lane)), bool(u), str(c), int(str(t))) for lane, u, c, t in found]
        # One BATCH_SENT row per batch mail (the rows merged into it share its done_ns).
        seen: set[int] = set()
        unique: list[Sent] = []
        for item in log:
            if item.lane is Lane.BATCH:
                if item.at_ns in seen:
                    continue
                seen.add(item.at_ns)
            unique.append(item)
        return unique

    def mark(self, ids: list[int], state: str, lane: Lane | None, now_ns: int) -> None:
        with self._ledger.atomic() as tx:
            for item in ids:
                tx.execute(
                    "UPDATE outbox SET state = ?, lane = ?, done_ns = ? WHERE id = ?",
                    (state, "" if lane is None else lane.value, now_ns, item),
                )


class Mailer:
    """Drains the outbox within the budgets, to the identity's recipient only."""

    def __init__(
        self,
        outbox: Outbox,
        identity: MailIdentity,
        *,
        phrase: Callable[[], str | None],
        transport: Transport,
        ledger: Ledger,
        clock: Clock,
    ) -> None:
        self._outbox = outbox
        self._identity = identity
        self._phrase = phrase
        self._transport = transport
        self._ledger = ledger
        self._clock = clock
        self._lock = threading.Lock()
        empties = ledger.rows(LedgerKind.MAIL_BUCKET_EMPTY)
        self._empty_ns = empties[-1][0] if empties else None

    def _recipients(self, identity: Identity, also_to: str) -> tuple[str, ...]:
        if not also_to or also_to == identity.recipient:
            return (identity.recipient,)
        known = {str(row[0]) for row in self._ledger.read("SELECT recipient FROM mail_identity")}
        if also_to not in known:
            raise MailSchemaError("an address outside mail_identity")
        return (identity.recipient, also_to)

    def _bucket_empty(self, now_ns: int) -> None:
        """A T0 SAFETY event and one notice from sbox's reserve, once a day."""
        if self._empty_ns is not None and now_ns - self._empty_ns < DAY_NS:
            return
        self._empty_ns = now_ns
        with self._ledger.atomic() as tx:
            tx.record(LedgerKind.MAIL_BUCKET_EMPTY, {"bucket": "CORE", "event": "T0_SAFETY"})
            self._outbox.queue(tx, "BUCKET_EMPTY", {"bucket": "CORE"})

    def drain(self) -> int:
        """One pass over the queue; returns the number of mails handed to the transport."""
        with self._lock:
            identity = self._identity.current()
            if identity is None:
                return 0  # before setup every mail waits
            now = self._clock.now_utc_ns()
            sent = self._outbox.sent_log(now)
            count = 0
            for row in self._outbox.rows():
                verdict, lane = decide(Queued(row.source, row.urgent, row.condition), sent, now)
                if verdict is Decision.DEDUP:
                    self._outbox.mark([row.id], DEDUPED, None, now)
                elif verdict is Decision.BATCH:
                    self._outbox.mark([row.id], BATCHED, None, now)
                    self._bucket_empty(now)
                elif verdict is Decision.SEND and lane is not None:
                    self._send(identity, row.template_id, row.fields, row.also_to)
                    self._outbox.mark([row.id], SENT, lane, now)
                    sent.append(Sent(lane, row.urgent, row.condition, now))
                    count += 1
            return count + self._batch(identity, sent, now)

    def _send(
        self, identity: Identity, template_id: str, fields: Mapping[str, str], also_to: str
    ) -> None:
        templates = self._outbox.templates
        rendered = render(templates, templates.get(template_id), fields, self._phrase())
        self._transport(identity, self._recipients(identity, also_to), rendered)

    def _batch(self, identity: Identity, sent: list[Sent], now: int) -> int:
        """The hourly batch mail of the merged core mails (never the daily digest)."""
        merged = self._outbox.rows(BATCHED)
        if not merged or not batch_open(sent, now):
            return 0
        self._send(identity, "CORE_BATCH", {"count": str(len(merged))}, "")
        self._outbox.mark([row.id for row in merged], BATCH_SENT, Lane.BATCH, now)
        return 1
