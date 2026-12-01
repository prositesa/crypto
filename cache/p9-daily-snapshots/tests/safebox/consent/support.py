"""The SI7 test book: his consent over a scratch sbox.db, with a recording mail transport.

Nothing here holds a secret: the addresses are reserved example domains and no SMTP server is
reached (the transport records what it would send). G2's permission reads are stood in by
``Permits`` (every read fresh OFF unless a test says otherwise); the guard's real PermissionBook
is bound in tests/safebox/consent/test_sbx_si7.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from tests.safebox.gate.fakes import FakeClock
from trader_safebox.approve.fingerprints import Approvals
from trader_safebox.approve.phrase import PhraseStore
from trader_safebox.consent.ceilings import CeilingSet, CeilingStore, image_defaults
from trader_safebox.consent.live import Consent
from trader_safebox.ledger import Ledger
from trader_safebox.mail import templates
from trader_safebox.mail.identity import Identity, MailIdentity
from trader_safebox.mail.queue import Mailer, Outbox
from trader_safebox.mail.templates import Rendered
from trader_safebox.wire import Venue

SENDER = "bot@example.com"
HIM = "him@example.org"
HIM_NEW = "him.main@example.net"
SMTP_HOST = "smtp.example.com"
RELEASE = "a" * 64


@dataclass
class Transport:
    """Records every mail the mailer hands over: (recipients, subject, body)."""

    sent: list[tuple[tuple[str, ...], Rendered]] = field(default_factory=list)

    def __call__(self, identity: Identity, recipients: tuple[str, ...], rendered: Rendered) -> None:
        assert identity.recipient in recipients
        self.sent.append((recipients, rendered))


@dataclass
class Permits:
    """G2's answers for his GO LIVE and START: fresh OFF everywhere unless a test says not."""

    live_ready: bool = True
    not_ready: set[Venue] = field(default_factory=set)
    started_venues: list[Venue] = field(default_factory=list)

    def go_live_ready(self) -> bool:
        return self.live_ready

    def start_ready(self, venue: Venue) -> bool:
        return venue not in self.not_ready

    def started(self, venue: Venue) -> None:
        self.started_venues.append(venue)


@dataclass
class Book:
    path: Path
    clock: FakeClock
    ledger: Ledger
    consent: Consent
    transport: Transport
    mailer: Mailer
    phrase: PhraseStore
    permits: Permits

    def outbox_ids(self) -> list[str]:
        rows = self.ledger.read("SELECT template_id FROM outbox ORDER BY id")
        return [str(row[0]) for row in rows]


def build(path: Path, clock: FakeClock, seed: CeilingSet | None = None) -> Book:
    ledger = Ledger(path, clock=clock)
    numbers, defaults = image_defaults()
    try:
        ceilings = CeilingStore(ledger, clock, seed=seed or numbers, defaults=defaults)
        outbox = Outbox(ledger, clock, templates.load())
        identity = MailIdentity(ledger, clock)
        consent = Consent(
            ledger, clock, ceilings=ceilings, outbox=outbox, identity=identity,
            approvals=Approvals(ledger),
        )  # fmt: skip
    except BaseException:
        ledger.close()  # a refused start leaves no connection open
        raise
    permits = Permits()
    consent.bind_permits(permits)
    transport = Transport()
    mailer = Mailer(
        outbox, identity, phrase=consent.phrase.current, transport=transport, ledger=ledger,
        clock=clock,
    )  # fmt: skip
    return Book(path, clock, ledger, consent, transport, mailer, consent.phrase, permits)


@contextmanager
def book(tmp_path: Path, seed: CeilingSet | None = None) -> Iterator[Book]:
    built = build(tmp_path / "sbox.db", FakeClock(), seed)
    try:
        yield built
    finally:
        built.ledger.close()


def with_identity(found: Book) -> Identity:
    return found.consent.set_identity(
        sender=SENDER, recipient=HIM, smtp_host=SMTP_HOST, smtp_port=587, actor="ROOT_WRAPPER"
    )
