"""SI7: mail.send's closed templates, the sanitizer, the budgets and the mailer (si-design SI7).

The plan's tests: mail.send with the safe-box marker, a homoglyph or tatweel marker, a free-text
value in a non-AI field, free text in a subject, or a 844 link is refused; the 101st core mail is
batched while the next sbox receipt still sends; a repeated URGENT within 6 h is deduplicated; a
recipient change sends the receipt to both addresses; mail.send fields carrying an address or host
are refused; sanitizer goldens (URLs, code-like runs, secret words in English and Arabic, folded
homoglyphs). Mutations: the marker allowed through mail.send; the sanitizer letting a URL through;
a second recipient; the core bucket drawing from the sbox reserve.
"""

import json
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Self

import pytest

from tests.safebox.consent.support import HIM, HIM_NEW, SENDER, book, with_identity
from trader_safebox.ledger import LedgerKind
from trader_safebox.mail import budget, templates
from trader_safebox.mail.budget import Decision, Lane, Queued, Sent, decide
from trader_safebox.mail.identity import Identity
from trader_safebox.mail.sanitize import FALLBACK, carries_marker, fold, sanitize
from trader_safebox.mail.smtp import SmtpError, SmtpTransport
from trader_safebox.mail.templates import MailSchemaError, Rendered, Source, TemplateError

H = budget.HOUR_NS
NOW = 10**18

PROMOTION = {
    "area": "ENTRY", "summary": "تحسين بسيط في توقيت الدخول", "mutation_score": "0.91",
    "canary_hours": 48, "include_amounts": True,
}  # fmt: skip


def promotion(**changes: object) -> dict[str, object]:
    return {**PROMOTION, **changes}


# --- mail.send: the closed schemas --------------------------------------------------------------


def test_a_core_promotion_in_its_closed_schema_is_queued(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        queued = b.consent.outbox.submit("CORE_PROMOTION", promotion(), role="core")
        rows = b.ledger.read(
            "SELECT template_id, source, fields FROM outbox WHERE id = ?", (queued,)
        )
        assert rows[0][:2] == ("CORE_PROMOTION", "CORE")
        assert json.loads(str(rows[0][2]))["summary"] == PROMOTION["summary"]


@pytest.mark.parametrize(
    "summary",
    [
        "الصندوق الآمن يطلب موافقتك",  # the safe-box marker itself
        "الصن\u0640دوق الآم\u0640ن يطلب",  # a tatweel marker
        "صندوق",  # the marker token
        "\u0455\u0430fe b\u043ex needs you",  # Cyrillic homoglyphs of "safe box"
        "افتح https://172.31.2.2:844/approve",  # a link to the page on 844
        "see 172.31.2.2:844",
    ],
)
def test_mail_send_refuses_the_safe_box_marker_and_its_disguises(
    tmp_path: Path, summary: str
) -> None:
    """mutation: the marker allowed through mail.send (refused before any sanitizing)."""
    with book(tmp_path) as b:
        with pytest.raises(MailSchemaError):
            b.consent.outbox.submit("CORE_PROMOTION", promotion(summary=summary), role="core")
        assert b.outbox_ids() == []


@pytest.mark.parametrize(
    ("template_id", "fields"),
    [
        ("HUMAN_ONLY_STOP", {"venue": "please press approve", "reason": "LIQUIDATION",
                             "staged_fix": False}),
        ("TRADE_SUMMARY", {"venue": "BINANCE", "symbol": "BTC USDT now", "result_r": "1.2",
                           "include_amounts": True, "pnl_usd": "12.5"}),
        ("TRADE_SUMMARY", {"venue": "BINANCE", "symbol": "BTCUSDT", "result_r": "one",
                           "include_amounts": True, "pnl_usd": "12.5"}),
        ("AUTO_ROLLBACK", {"trigger": "S9", "pause_min": 5}),
        ("AUTO_ROLLBACK", {"trigger": "S1", "pause_min": "5"}),
        ("AUTO_ROLLBACK", {"trigger": "S1", "pause_min": 5, "subject": "free text"}),
        ("AUTO_ROLLBACK", {"trigger": "S1"}),
        ("AUTO_ROLLBACK", {"trigger": "S1", "pause_min": 5, "to": "x@example.com"}),
        ("AUTO_ROLLBACK", {"trigger": "S1", "pause_min": 5, "host": "smtp.example.com"}),
        ("RECEIPT_GO_LIVE", {"ceiling_sha256": "0" * 64, "venues_started": 1,
                             "halt_cleared": False}),
        ("NO_SUCH_TEMPLATE", {}),
    ],
)  # fmt: skip
def test_mail_send_refuses_free_text_extra_fields_addresses_and_sbox_templates(
    tmp_path: Path, template_id: str, fields: dict[str, object]
) -> None:
    with book(tmp_path) as b, pytest.raises(MailSchemaError):
        b.consent.outbox.submit(template_id, fields, role="core")


@pytest.mark.parametrize("role", ["portal", "deploy", "root", "sbweb"])
def test_mail_send_is_cores_and_sictls_only(tmp_path: Path, role: str) -> None:
    with book(tmp_path) as b:
        with pytest.raises(MailSchemaError):
            b.consent.outbox.submit("CORE_PROMOTION", promotion(), role=role)
        assert b.consent.outbox.submit("AUTO_FREEZE", {"red_count": 2, "rolled_back": True},
                                       role="sictl") > 0  # fmt: skip


def test_ai_text_only_on_its_two_templates_and_no_core_template_names_the_safe_box() -> None:
    table = templates.load().table
    for template in table.values():
        kinds = list(template.fields.values())
        if "AI_TEXT" in kinds:
            assert template.template_id in templates.AI_TEXT_TEMPLATES
        if template.source is Source.CORE:
            assert not template.link
            assert not carries_marker("\n".join((template.subject, *template.lines)))
    raw = templates.TEMPLATES_PATH.read_bytes().decode("utf-8")
    forged = raw.replace(
        'subject = "[البوت] رجوع تلقائي"', 'subject = "[الصندوق الآمن] رجوع تلقائي"'
    )
    with pytest.raises(TemplateError):
        templates.load(forged.encode("utf-8"))
    extra_ai = raw.replace(
        'fields = { trigger = "ENUM:S1,S2,S3,R1,R2,R3,P7"',
        'fields = { note = "AI_TEXT", trigger = "ENUM:S1,S2,S3,R1,R2,R3,P7"',
    )
    with pytest.raises(TemplateError):
        templates.load(extra_ai.encode("utf-8"))


# --- the sanitizer goldens ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "زر http موقعنا",
        "www دوت كوم",
        "الرمز ab12cd",
        "رقم 123456 للتحقق",
        "رقم ١٢٣٤٥٦ للتحقق",
        "your password please",
        "the secret value",
        "a token for you",
        "seed words",
        "اكتب كلمة السر",
        "كلمة المرور هنا",
        "اضغط هنا",
        "الرابط التالي",
        "approve this",
        "c\u043ede here",  # a Cyrillic o folded onto code
        "CLICK now",
        "please reply",
        "x" * 501,
        "صن\u0640دوق",  # the tatweel is not an allowed code point
        "مرحبا\u200b",  # a zero-width space
        "a@b",
    ],
)
def test_sanitizer_goldens_refuse(text: str) -> None:
    """mutation: the sanitizer letting a URL through."""
    assert sanitize(text) == FALLBACK


@pytest.mark.parametrize(
    "text",
    ["تحسين بسيط في توقيت الدخول", "Entry timing improved by 3%", "الانزلاق أقل (2.5 نقطة)", ""],
)
def test_sanitizer_goldens_pass(text: str) -> None:
    assert sanitize(text) == text


def test_fold_maps_alef_forms_teh_marbuta_tatweel_and_homoglyphs() -> None:
    assert fold("\u0623\u0625\u0622\u0671") == "\u0627\u0627\u0627\u0627"
    assert fold("كلمة") == "كلمه"
    assert fold("صن\u0640\u0640\u0640دوق") == "صندوق"
    assert fold("\uff33\uff21\uff26\uff25 \uff22\uff2f\uff38") == "safe box"
    assert fold("\u0455\u0430fe") == "safe"


# --- the budgets --------------------------------------------------------------------------------


def _core_day(now: int, *, urgent: int) -> list[Sent]:
    """100 core sends over the last 10 h (10 in each hour): ``urgent`` of them URGENT."""
    found = []
    for i in range(budget.CORE_PER_DAY):
        hour, slot = divmod(i, budget.CORE_PER_HOUR)
        found.append(
            Sent(
                Lane.CORE, urgent=i < urgent, condition=f"T|{i}", at_ns=now - (hour + 1) * H + slot
            )
        )
    return found


def test_the_four_allowances_stay_under_the_mailbox_limit() -> None:
    """Gmail blocks sending above about 500 a day (si-design E27): 100 + 24 + 150 + 48 = 322."""
    allowances = (
        budget.CORE_PER_DAY + budget.BATCH_PER_DAY + budget.SBOX_PER_DAY + budget.ALERT_RSC_PER_DAY
    )
    assert allowances == 322
    assert allowances < budget.MAILBOX_PER_DAY


def test_the_101st_core_mail_is_batched_while_the_next_sbox_receipt_still_sends() -> None:
    sent = _core_day(NOW, urgent=30)
    assert len([s for s in sent if NOW - budget.DAY_NS < s.at_ns <= NOW]) == 100
    core = Queued(Source.CORE, urgent=False, condition="TRADE_SUMMARY")
    assert decide(core, sent, NOW) == (Decision.BATCH, None)
    urgent = Queued(Source.CORE, urgent=True, condition="AUTO_ROLLBACK|S2")
    assert decide(urgent, sent, NOW) == (Decision.BATCH, None)
    receipt = Queued(Source.SBOX, urgent=False, condition="RECEIPT_KEY")
    assert decide(receipt, sent, NOW) == (Decision.SEND, Lane.SBOX)


def test_thirty_of_the_hundred_are_reserved_for_urgent() -> None:
    sent = [
        Sent(Lane.CORE, urgent=False, condition=f"N|{i}", at_ns=NOW - (i // 10 + 2) * H)
        for i in range(70)
    ]
    assert decide(Queued(Source.CORE, urgent=False, condition="N"), sent, NOW) == (
        Decision.BATCH,
        None,
    )
    assert decide(Queued(Source.CORE, urgent=True, condition="U|1"), sent, NOW) == (
        Decision.SEND,
        Lane.CORE,
    )


def test_ten_an_hour() -> None:
    sent = [
        Sent(Lane.CORE, urgent=False, condition=f"N|{i}", at_ns=NOW - 60 * budget.NS * i)
        for i in range(10)
    ]
    assert decide(Queued(Source.CORE, urgent=False, condition="N"), sent, NOW) == (
        Decision.BATCH,
        None,
    )
    assert decide(Queued(Source.CORE, urgent=False, condition="N"), sent, NOW + H) == (
        Decision.SEND,
        Lane.CORE,
    )


def test_mutation_the_core_bucket_drawing_from_the_sbox_reserve() -> None:
    sbox_spent = [
        Sent(Lane.SBOX, urgent=False, condition=f"S|{i}", at_ns=NOW - 1 - i) for i in range(150)
    ]
    assert decide(Queued(Source.SBOX, urgent=False, condition="R"), sbox_spent, NOW) == (
        Decision.WAIT,
        None,
    )
    assert decide(Queued(Source.CORE, urgent=False, condition="N"), sbox_spent, NOW) == (
        Decision.SEND,
        Lane.CORE,
    )
    core_spent = _core_day(NOW, urgent=30)
    assert decide(Queued(Source.SBOX, urgent=False, condition="R"), core_spent, NOW) == (
        Decision.SEND,
        Lane.SBOX,
    )


def test_a_repeated_urgent_within_6_h_is_deduplicated() -> None:
    sent = [Sent(Lane.CORE, urgent=True, condition="AUTO_ROLLBACK|S1", at_ns=NOW - 6 * H + 1)]
    again = Queued(Source.CORE, urgent=True, condition="AUTO_ROLLBACK|S1")
    assert decide(again, sent, NOW) == (Decision.DEDUP, None)
    other = Queued(Source.CORE, urgent=True, condition="AUTO_ROLLBACK|S2")
    assert decide(other, sent, NOW) == (Decision.SEND, Lane.CORE)
    assert decide(again, sent, NOW + 1) == (Decision.SEND, Lane.CORE)


# --- the mailer ---------------------------------------------------------------------------------


def test_nothing_is_sent_before_the_identity_is_set(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.venue_stop("ALL", actor="HUMAN", peer="portal", verb="venue.stop")
        assert b.mailer.drain() == 0
        assert b.transport.sent == []
        assert b.outbox_ids() == ["RECEIPT_VENUE_STOP"]


def test_every_mail_goes_to_the_one_recipient_with_the_phrase_first(tmp_path: Path) -> None:
    """mutation: a second recipient."""
    with book(tmp_path) as b:
        with_identity(b)
        b.consent.set_phrase("قمر فوق الجبل", actor="ROOT_WRAPPER")
        b.consent.go_live(peer="sbweb", active=set(), release_sha256="a" * 64)
        b.consent.outbox.submit("CORE_PROMOTION", promotion(), role="core")
        assert b.mailer.drain() == 4  # the test mail, the phrase receipt, GO LIVE, core
        assert [recipients for recipients, _ in b.transport.sent] == [(HIM,)] * 4
        for _, rendered in b.transport.sent:
            lines = rendered.body.split("\n")
            assert lines[0] == "قمر فوق الجبل"
            assert lines[-1] == templates.load().footer
        assert b.mailer.drain() == 0  # each row once


def test_a_recipient_change_sends_the_receipt_to_both_addresses(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        with_identity(b)
        b.mailer.drain()
        b.transport.sent.clear()
        b.consent.set_recipient(HIM_NEW, peer="sbweb")
        b.mailer.drain()
        sent = [(recipients, rendered.template_id) for recipients, rendered in b.transport.sent]
        assert sent == [((HIM_NEW,), "TEST_MAIL"), ((HIM_NEW, HIM), "RECEIPT_RECIPIENT")]


def test_an_address_outside_mail_identity_is_never_mailed(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        with_identity(b)
        b.mailer.drain()
        with b.ledger.atomic() as tx:
            b.consent.outbox.queue(tx, "RECEIPT_RECIPIENT", {"version": 1},
                                   also_to="attacker@example.com")  # fmt: skip
        with pytest.raises(MailSchemaError):
            b.mailer.drain()
        assert all("attacker@example.com" not in r for r, _ in b.transport.sent)


def test_the_core_bucket_running_empty_batches_and_sends_one_notice(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        with_identity(b)
        b.mailer.drain()
        for _ in range(12):
            b.consent.outbox.submit("AUTO_FREEZE", {"red_count": 1, "rolled_back": False},
                                    role="sictl")  # fmt: skip
        b.transport.sent.clear()
        b.mailer.drain()
        ids = [rendered.template_id for _, rendered in b.transport.sent]
        assert ids.count("AUTO_FREEZE") == 10
        assert ids.count("CORE_BATCH") == 1  # the 2 left over, merged into one batch mail
        assert len(b.ledger.rows(LedgerKind.MAIL_BUCKET_EMPTY)) == 1
        rows = b.ledger.read("SELECT COUNT(*) FROM outbox WHERE template_id = 'BUCKET_EMPTY'")
        assert rows == [(1,)]
        b.mailer.drain()
        assert [r.template_id for _, r in b.transport.sent].count("BUCKET_EMPTY") == 1


def test_a_repeated_halt_mail_within_6_h_is_deduplicated(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        with_identity(b)
        b.consent.halt(actor="HUMAN", peer="portal", verb="halt")
        b.consent.go_live(peer="sbweb", active=set(), release_sha256="a" * 64)
        b.consent.halt(actor="HUMAN", peer="portal", verb="halt")
        b.mailer.drain()
        ids = [r.template_id for _, r in b.transport.sent]
        assert ids.count("HALT") == 1
        states = b.ledger.read("SELECT state FROM outbox WHERE template_id = 'HALT' ORDER BY id")
        assert states == [("SENT",), ("DEDUPED",)]


# --- SMTP: submission with STARTTLS only ------------------------------------------------------


class FakeSmtp:
    def __init__(self, *, starttls: bool = True) -> None:
        self.offers = starttls
        self.calls: list[str] = []
        self.to: list[str] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.calls.append("quit")

    def ehlo(self) -> None:
        self.calls.append("ehlo")

    def has_extn(self, name: str) -> bool:
        return name == "starttls" and self.offers

    def starttls(self, *, context: ssl.SSLContext) -> None:
        assert context.verify_mode is ssl.CERT_REQUIRED
        assert context.check_hostname
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        assert password == "app-password-from-the-vault"
        self.calls.append("login:" + user)

    def send_message(
        self, mail: EmailMessage, *, from_addr: str, to_addrs: list[str]
    ) -> dict[str, object]:
        assert from_addr == SENDER
        self.calls.append("send")
        self.to = to_addrs
        assert mail["To"] == ", ".join(to_addrs)
        return {}


IDENTITY = Identity(1, SENDER, HIM, "smtp.example.com", 587, "0" * 64)
MAIL = Rendered("TEST_MAIL", "subject", "body")


def test_smtp_upgrades_with_starttls_before_auth_and_sends_to_the_given_recipients() -> None:
    fake = FakeSmtp()
    transport = SmtpTransport(lambda: "app-password-from-the-vault", connect=lambda _h, _p: fake)  # type: ignore[arg-type,return-value]
    transport(IDENTITY, (HIM,), MAIL)
    assert fake.calls == ["ehlo", "starttls", "ehlo", "login:" + SENDER, "send", "quit"]
    assert fake.to == [HIM]


def test_smtp_without_starttls_never_authenticates() -> None:
    fake = FakeSmtp(starttls=False)
    transport = SmtpTransport(lambda: "app-password-from-the-vault", connect=lambda _h, _p: fake)  # type: ignore[arg-type,return-value]
    with pytest.raises(SmtpError):
        transport(IDENTITY, (HIM,), MAIL)
    assert not any(call.startswith("login") for call in fake.calls)


def test_smtp_errors_leave_the_mail_unsent() -> None:
    def refuse(_host: str, _port: int) -> smtplib.SMTP:
        raise smtplib.SMTPConnectError(421, b"busy")

    with pytest.raises(SmtpError):
        SmtpTransport(lambda: "x", connect=refuse)(IDENTITY, (HIM,), MAIL)
