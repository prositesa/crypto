"""The SI7 test book: his consent over a scratch sbox.db, with a recording mail transport.

Nothing here holds a secret: the addresses are reserved example domains and no SMTP server is
reached (the transport records what it would send).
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
class Book:
    path: Path
    clock: FakeClock
    ledger: Ledger
    consent: Consent
    transport: Transport
    mailer: Mailer
    phrase: PhraseStore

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
    transport = Transport()
    phrase = PhraseStore(ledger)
    mailer = Mailer(
        outbox, identity, phrase=phrase.current, transport=transport, ledger=ledger, clock=clock
    )
    return Book(path, clock, ledger, consent, transport, mailer, phrase)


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
