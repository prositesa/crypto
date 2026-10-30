"""The SMTP transport of the safe box: submission on 587 with STARTTLS only (task SI7; P17 FN12).

Owner document: .cache/si-design/PLAN.md task SI7 ("SMTP with FN12's STARTTLS rules"; "Must NOT:
    put a secret or a code in any mail; send to anyone but the address in mail_identity") and
    4.17 (the sender mailbox of mail_identity; the app password entered locally, row :180).

FN12's rules: connect to the identity's host on 587; EHLO; the server MUST offer STARTTLS, and
the session is upgraded with a verifying TLS context (TLS 1.2 or later, the host name checked)
before AUTH; there is no plaintext or unverified fallback; EHLO again; AUTH with the identity's
sender and the app password read from the vault at send time (never stored, never logged); one
message to exactly the recipients the mailer passes, each of which the mailer took from
mail_identity. Any refusal raises ``SmtpError`` and the row stays queued.
"""

import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Final

from trader_safebox.mail.identity import SMTP_PORT, Identity
from trader_safebox.mail.templates import Rendered

TIMEOUT_S: Final = 20.0


class SmtpError(RuntimeError):
    """The mail was not sent (no STARTTLS, a TLS or AUTH failure, a refused recipient)."""


def tls_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return context


def message(identity: Identity, recipients: tuple[str, ...], rendered: Rendered) -> EmailMessage:
    mail = EmailMessage()
    mail["From"] = identity.sender
    mail["To"] = ", ".join(recipients)
    mail["Subject"] = rendered.subject
    mail["Date"] = formatdate(usegmt=True)
    mail["Message-ID"] = make_msgid(domain=identity.sender.rsplit("@", 1)[1])
    mail.set_content(rendered.body, charset="utf-8")
    return mail


class SmtpTransport:
    """``Transport`` over smtplib (the connection factory is a seam for the loopback tests)."""

    def __init__(
        self,
        password: Callable[[], str],
        *,
        connect: Callable[[str, int], smtplib.SMTP] | None = None,
        context: ssl.SSLContext | None = None,
    ) -> None:
        self._password = password
        self._connect = connect or (lambda host, port: smtplib.SMTP(host, port, timeout=TIMEOUT_S))
        self._context = context or tls_context()

    def __call__(self, identity: Identity, recipients: tuple[str, ...], rendered: Rendered) -> None:
        if identity.smtp_port != SMTP_PORT or not recipients:
            raise SmtpError("submission on 587 to the identity's recipient only")
        try:
            with self._connect(identity.smtp_host, identity.smtp_port) as session:
                session.ehlo()
                if not session.has_extn("starttls"):
                    raise SmtpError("the server offers no STARTTLS")
                session.starttls(context=self._context)
                session.ehlo()
                session.login(identity.sender, self._password())
                refused = session.send_message(
                    message(identity, recipients, rendered),
                    from_addr=identity.sender,
                    to_addrs=list(recipients),
                )
        except (smtplib.SMTPException, OSError, ssl.SSLError):
            raise SmtpError("the mail was not sent") from None
        if refused:
            raise SmtpError("a recipient was refused")
