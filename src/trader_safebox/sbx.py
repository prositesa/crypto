"""The sbox process: ``python -I -m trader_safebox.sbx {selftest|serve}`` (task SI5, sbx.py).

Owner document: .cache/si-design/PLAN.md 4.1 (trader-sbox: status.json every 5 s with one word
    READY, KEY_MISSING, UNRESTORED, HALT or LIVE_OFF; mode 0644; the socket folders), 4.3 (sbx.py:
    an entry point), 4.4 (rules 3, 5 and 6: RLIMIT_NOFILE 1024, listen after protect,
    SBOX_UNSTABLE; sys.setswitchinterval(0.001), PC2-12; threads with a 1 MiB stack, MX-2) and
    4.18 (fdatasync of the journal every 1 s).

``serve`` composes: the ledger, the journal, HALT and the venue switches (stops.py, restored from
the ledger), the SBOX_UNSTABLE latch in front of the guard, the exchange clocks, G13/G18, the
SI5 guard stub and the protect phase; then sbox.sock (gate.write, the generic verbs and
stream.attach), root.sock, web.sock and attest.sock. With a ``KeySource`` (the SI4 KeyManager of
the vault, composed by the vault's own unlock task) it also composes the venue IO half: the TLS
connector, the GENERAL/PROTECT spares, the write and read pools, the gate.write dispatcher, the
signed reader of gate.read, sbox's listenKeys and the private sessions of all four venues relayed
to stream.attach, and the keyless time probe of the exchange clocks. Without one every gate.write
answers NOT_READY(KEY_MISSING). Without SI6's composition (`guard_seams`: his ceilings and the
guard's instrument rows) every venue is marked unreachable and the SI5 stub refuses every risk
increase; with it, the guard runtime judges every write, books each entry before it is signed,
shares B1's protection lock with gate.replace_stop and runs the protect phase on its own reads.
The commands take no other argument: paths are the image's, from the pinned matrix.

SI7: every run composes his consent book (consent/live.py) over sbox.db: the ceiling store (the
guard's ONE production source of his hard limits; ``serve`` binds the guard's CeilingView, LIVE
and HALT to it after every committed act), the LIVE consent, HALT, the durable venue switches, the
mail identity, the approvals and the outbox of receipts (drained by the mailer when a transport is
composed). An unattested ceiling version or mail identity refuses the start. ``main`` serves
``production_seams``: SI6's guard over a GuardConfig built from the store's CeilingView, and the
image's release sha256 (the sha256 of data/MANIFEST.toml) as the baseline his GO LIVE records.
``bind_guard`` also puts each venue's durable switch record (state and reason) into the guard (G3
and GuardFacts) and binds G2's PermissionBook to his GO LIVE and START (a fresh OFF read).
root.sock serves the root wrappers mail.set and phrase.set. Every 5 s the loop trips a venue whose
withdrawal permission G2 read ON (a human-only stop: only his START after a fresh OFF read clears
it) and queues the daily digest of sbox.db's chain head.

SI8 (when web.sock is served): sbox.db's device and pairing stores are opened once per run and
closed after the listeners stop. web.sock serves pair.start, pair.status and pair.finish without a
device, and after the device check his SI5 and SI7 acts, device.add and device.remove and the view
sections header (his phrase), numbers, approvals, approval and devices; root.sock adds pair.list,
pair.approve and pair.reject (a malformed request answers refused ARGS, as mail.set does). Each
socket's table refuses a verb composed twice.
"""

import hashlib
import os
import resource
import signal
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import FrameType
from typing import Final

from trader_safebox import selftest
from trader_safebox.approve.fingerprints import Approvals
from trader_safebox.approve.pairing import Pairing
from trader_safebox.approve.views import ApprovalViews, HeaderView, NumbersView
from trader_safebox.consent.acts import CeilingsGet, ConsentActs, MailSend, RootActs
from trader_safebox.consent.ceilings import CeilingError, CeilingStore, image_defaults
from trader_safebox.consent.charter import CharterGet, CharterStore
from trader_safebox.consent.confirmed_charter import ConfirmedCharter
from trader_safebox.consent.key_entry import KeyEntry, KeyEntryInputs
from trader_safebox.consent.live import Consent, GuardPermits, KeyActivation
from trader_safebox.consent.venues import ACTOR_START, SwitchReason
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.attest import AttestError, AttestStore, Receiver
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.decoder import settle_heap
from trader_safebox.gate.http import Origins
from trader_safebox.gate.journal import BOOT_ID, Journal
from trader_safebox.gate.peerauth import PEER_AUTH, PinTable, load_pins
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.portal import Leaf, PortalCa, PortalLeaf
from trader_safebox.gate.relay import Relay, VerbHandler, serve_sbox
from trader_safebox.gate.rootsock import (
    ATTEST_SOCKET,
    ROOT_MODE,
    ROOT_SOCKET,
    RootHandler,
    TableHandler,
    serve_root,
    serve_table,
)
from trader_safebox.gate.senders import (
    KeySource,
    VaultKeys,
)
from trader_safebox.gate.server import (
    ConnectionHandler,
    Dispatcher,
    GateWrite,
    Guard,
    Listener,
    ListenerRetirementError,
    NoDispatcher,
    NoView,
    OrderView,
    ProtectSteps,
    RiskIncreasingRefused,
    UnreachableVenues,
    protect,
)
from trader_safebox.gate.stops import LatchGuard, Stops, UnstableLatch
from trader_safebox.gate.venueio import TlsContext, VenueIo
from trader_safebox.gate.verbs import (
    GateRead,
    Halt,
    LatchMoveGuard,
    MoveDecider,
    MoveGuard,
    ReplaceStop,
    Status,
    VenueStop,
    WriteStatus,
)
from trader_safebox.gate.web import (
    WEB_MODE,
    WEB_SOCKET,
    Devices,
    LeaseWebHandler,
    WebActs,
    WebHandler,
    serve_web,
)
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.guard.shell import (
    GuardConfig,
    GuardProtectSteps,
    GuardShell,
    ShellParts,
    compose_guard,
)
from trader_safebox.guard.steps import LadderState, parse_ladders
from trader_safebox.guard.verbs import GuardFactsGet
from trader_safebox.guard.view import Switches
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind, observe_existing_ledger
from trader_safebox.mail import templates as mail_templates
from trader_safebox.mail.identity import IdentityError, MailIdentity
from trader_safebox.mail.queue import Mailer, Outbox, Transport
from trader_safebox.mail.smtp import SmtpError, SmtpTransport
from trader_safebox.mail.templates import MailSchemaError, TemplateError
from trader_safebox.vault.clock import Clock, SystemClock
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import BoundState, InitOwner
from trader_safebox.vault.keys import KeyManager
from trader_safebox.vault.tls_ca import TlsCa
from trader_safebox.vault.tls_owner import TlsInitOwner
from trader_safebox.wire import CeilingView, PermissionState, Venue

COMMANDS: Final = ("selftest", "serve")
STATE_DIR: Final = Path("/data/sb/state")
TRUST_DIR: Final = Path("/data/sb/trust")
LOCAL_RUN: Final = Path("/run/sbox-local")
BOOT_ID_PATH: Final = Path("/proc/sys/kernel/random/boot_id")
GATE_SOCKET: Final = "sbox.sock"
GATE_MODE: Final = 0o666
"""4.1: "Sockets 0666; the peer is checked at accept (4.4)"."""
ATTEST_MODE: Final = 0o666
STATUS_MODE: Final = 0o644
SWITCH_INTERVAL_S: Final = 0.001
THREAD_STACK_BYTES: Final = 1 << 20
FLUSH_EVERY_S: Final = 1.0
STATUS_EVERY_TICKS: Final = 5
EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2
TRIP_PERMISSION_ON: Final = "SBOX_G2_PERMISSION_ON"
TRIP_TOTAL_LOSS: Final = "SBOX_VENUE_TOTAL_LOSS"
"""The actor of the human-only trip of a venue whose withdrawal permission G2 read ON."""


@dataclass(frozen=True, slots=True)
class Layout:
    """Where one sbox run keeps its state and its sockets (None: that socket is not served)."""

    state: Path
    local_run: Path
    gate_address: str
    root_address: str
    web_address: str | None = None
    attest_address: str | None = None
    trust: Path = TRUST_DIR


def production_layout() -> Layout:
    """The image's paths: the state mount and the matrix socket paths."""
    return Layout(
        state=STATE_DIR,
        local_run=LOCAL_RUN,
        gate_address=socket_policy(GATE_SOCKET).path,
        root_address=socket_policy(ROOT_SOCKET).path,
        web_address=socket_policy(WEB_SOCKET).path,
        attest_address=socket_policy(ATTEST_SOCKET).path,
    )


def read_boot_id() -> str:
    """The current kernel boot id (/proc/sys/kernel/random/boot_id)."""
    value = BOOT_ID_PATH.read_text(encoding="utf-8").strip()
    if BOOT_ID.fullmatch(value) is None:
        raise ValueError("unreadable boot id")
    return value


def _no_probe(_venue: Venue) -> None:
    """No venue IO is composed (no key): offsets stay unknown."""


def _write_status(layout: Layout, word: str, clock: Clock) -> None:
    text = '{"at_ns":%d,"word":"%s"}\n' % (clock.now_utc_ns(), word)  # noqa: UP031 - fixed form
    target = layout.local_run / "status.json"
    staging = layout.local_run / "status.json.new"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptor = os.open(staging, flags, STATUS_MODE)
    try:
        os.fchmod(descriptor, STATUS_MODE)
        os.write(descriptor, text.encode("ascii"))
    finally:
        os.close(descriptor)
    staging.replace(target)


@dataclass(frozen=True, slots=True)
class Seams:
    """What later tasks compose into sbox; each default fails closed."""

    dispatcher: Dispatcher
    guard: Guard
    view: OrderView
    steps: ProtectSteps
    probe: Callable[[Venue], None]
    root_handlers: Mapping[str, RootHandler]
    keys: KeySource | None = None
    """The SI4 venue keys (VaultKeys over the vault's KeyManager): composes the venue IO half."""
    origins: Origins = field(default_factory=Origins)
    """Where each allow-listed host connects (production: the host on 443; rehearsal: loopback)."""
    context: TlsContext | None = None
    move_guard: MoveGuard = field(default_factory=MoveGuard)
    portal_ca: PortalCa | None = None
    portal_issuer: Callable[[str, int], Leaf] | None = None
    portal_public_ca: Callable[[], Mapping[str, str]] | None = None
    attest_handlers: Mapping[str, TableHandler] = field(default_factory=dict)
    pass_freeze: Callable[[], None] = lambda: None
    """si.freeze's hand-off to sbgk over gk.sock (the gatekeeper's task)."""
    guard_factory: Callable[[ShellParts], GuardShell] | None = None
    """SI6's guard composition (guard/shell.compose_guard): with it the runtime is the gate's
    Guard, OrderView, MoveGuard and SignedEntries, gate.replace_stop shares B1's protection
    lock and bridge, and the protect phase runs on the guard's own reads (4.4 rule 5)."""
    guard_config: Callable[[CeilingView], GuardConfig] | None = None
    """SI7's production composition: the GuardConfig built from the ceiling store's CeilingView
    (wins over ``guard_factory``)."""
    mail_transport: Transport | None = None
    """A ready transport (the loopback tests); wins over ``mail_password``."""
    mail_password: Callable[[], str] | None = None
    """The vault's app password, read at send time (composed by the vault's unlock with the
    keys): sbox then sends through mail/smtp.SmtpTransport. None: receipts wait in the outbox."""
    key_manager: KeyManager | None = None
    """The SAME native manager as VaultKeys; no parallel signer or Vault owner."""
    key_entry_inputs: KeyEntryInputs | None = None
    """Original retained Masker and actual production policy/budgets; absent is unavailable."""
    key_activation: KeyActivation | None = None
    """MV22's two-phase activation of a staged, checked key (SI4/SI8); None: refused."""
    release_sha256: Callable[[], str] = lambda: ""
    """The active safe-box release (recorded with GO LIVE as his approved baseline, ADV-12); an
    empty or malformed one refuses GO LIVE."""
    bound_state: BoundState | None = None
    tls_owner: TlsInitOwner | None = None
    """The actual native bound bootstrap context; never a release confirmation."""


def guard_seams(base: Seams, config: GuardConfig) -> Seams:
    """The production composition of SI6 over ``base`` (its own reads, streams, backstops)."""
    return replace(base, guard_factory=lambda parts: compose_guard(config, parts))


def production_guard_config(ceilings: CeilingView) -> GuardConfig:
    """The guard's production config: his ceilings from the store, every ladder at its start,
    sbox's stars file. No instrument row is authorized yet, so every entry stays refused until
    the instrument rows are composed (fail closed); LIVE and HALT are bound by ``serve``."""
    data = Path(__file__).resolve().parent / "data"
    return GuardConfig(
        ceilings=ceilings,
        steps=LadderState.start(parse_ladders((data / "ladders.json").read_bytes()), tuple(Venue)),
        meta={},
        stars_path=STATE_DIR / "stars.db",
        clean_start=False,
        switches=Switches(),
    )


def image_release_sha256() -> str:
    """The active safe-box release: the sha256 of the image's data/MANIFEST.toml, which pins the
    sha256 of every safe-box file (4.3, 4.9 TW1)."""
    manifest = Path(__file__).resolve().parent / "data" / "MANIFEST.toml"
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def production_seams() -> Seams:
    """``main``'s seams: the fail-closed defaults with SI6's guard over his ceiling store and the
    image's release sha256."""
    release = image_release_sha256()
    return replace(
        default_seams(), guard_config=production_guard_config, release_sha256=lambda: release
    )


def default_seams() -> Seams:
    return Seams(
        dispatcher=NoDispatcher(),
        guard=RiskIncreasingRefused(),
        view=NoView(),
        steps=UnreachableVenues(),
        probe=_no_probe,
        root_handlers={},
    )


@dataclass(frozen=True, slots=True)
class _RunRetention:
    """Actual owners and stores retained when their retirement was not proved."""

    journal: Journal
    ledger: Ledger
    owners: tuple[object, ...]
    stores: tuple[object, ...]


def bootstrap_retirement_unconfirmed(error: BaseException) -> bool:
    """Whether a live listener may still be using a bootstrap owner or key intake."""
    if isinstance(error, ListenerRetirementError):
        return True
    if isinstance(error, BaseExceptionGroup) and any(
        bootstrap_retirement_unconfirmed(child) for child in error.exceptions
    ):
        return True
    retention = getattr(error, "_sbox_run_retention", None)
    return isinstance(retention, _RunRetention) and any(
        isinstance(owner, Listener)
        or (isinstance(owner, KeyEntry) and owner.retirement_unconfirmed())
        for owner in retention.owners
    )


def _require_bound_ledger(ledger: Ledger, bound: BoundState) -> None:
    first = ledger.first_row()
    if first is None or first.sha256 != bound.binding.sbox_db_genesis_sha256:
        raise LedgerError("SBOX_START_GENESIS_REFUSED")


def serve(  # noqa: C901, PLR0912, PLR0915 -- Keep the actual run, retention and retirement in one owner.
    layout: Layout, *, clock: Clock, boot_id: str, stop: threading.Event, seams: Seams
) -> int:
    """One sbox run until ``stop``; returns the exit code."""
    report = selftest.run(
        journal_dir=layout.state / "journal", ledger_path=layout.state / "sbox.db", clock=clock
    )
    if not report.ok:
        sys.stderr.write("SELFTEST_FAILED " + " ".join(report.failures) + "\n")
        return EXIT_FAILED
    journal_dir = layout.state / "journal"
    bound = seams.bound_state
    if bound is None:
        journal_dir.mkdir(mode=0o700, exist_ok=True)
    ledger = Ledger(layout.state / "sbox.db", clock=clock, create=bound is None)
    start_attempted = False
    clean = False
    journal: Journal | None = None
    primary: BaseException | None = None
    previous_cause: BaseException | None = None
    retention: _RunRetention | None = None
    failures: list[BaseException] = []
    code = EXIT_FAILED
    try:
        if bound is not None:
            _require_bound_ledger(ledger, bound)
            journal_dir.mkdir(mode=0o700, exist_ok=True)
        start_attempted = True
        ledger.start_run(boot_id=boot_id)
        journal = Journal(journal_dir, boot_id=boot_id, clock=clock)
        if journal.tail_cut is not None:
            cut = journal.tail_cut
            ledger.record(
                LedgerKind.JOURNAL_TAIL_CUT,
                {"file": cut.file, "offset": cut.offset, "bytes": cut.cut_bytes},
            )
        try:
            book = compose_consent(ledger, clock, seams)
        except (CeilingError, IdentityError, TemplateError):
            sys.stderr.write("CONSENT_UNATTESTED\n")
            book = None
        code = (
            EXIT_FAILED
            if book is None
            else _run(
                layout, clock=clock, stop=stop, seams=seams, ledger=ledger, journal=journal,
                book=book, startup_report=report,
            )
        )  # fmt: skip
        clean = True
    except BaseException as error:  # noqa: BLE001 -- Preserve the run outcome while retiring independent owners.
        primary = error
        previous_cause = error.__cause__
        found = getattr(error, "_sbox_run_retention", None)
        if isinstance(found, _RunRetention) and found.journal is journal and found.ledger is ledger:
            retention = found
    if retention is None:
        if journal is not None:
            try:
                journal.close()
            except BaseException as error:  # noqa: BLE001 -- Continue ledger retirement with this debt visible.
                failures.append(error)
        if start_attempted:
            try:
                # An exception is unclean and counts towards SBOX_UNSTABLE.
                ledger.stop_run(clean=clean)
            except BaseException as error:  # noqa: BLE001 -- Closing the independent descriptor is still required.
                failures.append(error)
        try:
            ledger.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve every retirement failure.
            failures.append(error)
    if primary is not None:
        debt = [failure for failure in failures if failure is not primary]
        if debt:
            if previous_cause is not None and all(previous_cause is not error for error in debt):
                debt.insert(0, previous_cause)
            raise primary from BaseExceptionGroup("sbox serve retirement", debt)
        raise primary
    if len(failures) == 1:
        raise failures[0]
    if failures:
        raise BaseExceptionGroup("sbox serve retirement", failures)
    return code


def _verbs(  # noqa: PLR0913 - every part explicit
    *,
    journal: Journal,
    pipeline: GateWrite,
    reads: GateRead,
    stops: Stops,
    unstable: UnstableLatch,
    word: Callable[[], str],
    seams: Seams,
    ledger: Ledger,
    clock: Clock,
    consent: Consent,
    shell: GuardShell | None = None,
    charter: ConfirmedCharter | None = None,
    attest_state: Callable[[], Mapping[str, str]] | None = None,
) -> dict[str, VerbHandler]:
    inner: MoveDecider = seams.move_guard if shell is None else shell.runtime
    move_guard = LatchMoveGuard(inner, stops, unstable)  # a move skips LatchGuard
    replace_stop = (
        ReplaceStop(pipeline, move_guard)
        if shell is None
        else ReplaceStop(
            pipeline,
            move_guard,
            locks=shell.b1.locks,
            observer=shell,
            now_ns=shell.now_ns,
            bridge=shell,
        )
    )
    table: dict[str, VerbHandler] = {
        "write.status": WriteStatus(journal),
        "gate.read": reads,
        "gate.replace_stop": replace_stop,
        "halt": Halt(stops),
        "venue.stop": VenueStop(stops),
        "status": Status(
            stops,
            word,
            charter=None if charter is None else charter.status,
            attest_store=attest_state,
        ),
        "ceilings.get": CeilingsGet(consent),
        "charter.get": CharterGet(charter),
        "mail.send": MailSend(consent, ledger),
    }
    if shell is not None:
        table["guard.facts"] = GuardFactsGet(shell)
    if seams.portal_ca is not None or seams.portal_issuer is not None:
        table["tls.portal_leaf"] = PortalLeaf(
            seams.portal_ca,
            ledger,
            clock,
            issuer=seams.portal_issuer,
            outbox=consent.outbox,
            public_ca=seams.portal_public_ca,
        )
    return table


def _guard_shell(  # noqa: PLR0913 - every part explicit
    seams: Seams,
    *,
    journal: Journal,
    io: VenueIo,
    clocks: ExchangeClocks,
    weights: WeightBook,
    relay: Relay,
    ledger: Ledger,
    clock: Clock,
    consent: Consent,
) -> GuardShell | None:
    """SI6's composition over this run's own IO (None: the SI5 stubs stay)."""
    factory = seams.guard_factory
    if seams.guard_config is not None:
        config = seams.guard_config(consent.ceilings.current())

        def factory(parts: ShellParts) -> GuardShell:
            return compose_guard(config, parts)

    if factory is None:
        return None
    # sbox's own Binance user stream and Kraken balances feed, from the relay (never core's).
    streams = {venue: relay.attach(venue) for venue in (Venue.BINANCE, Venue.KRAKEN)}
    shell = factory(
        ShellParts(
            journal=journal,
            dispatcher=io.dispatcher,
            reader=io.reader,
            clocks=clocks,
            weights=weights,
            events=ledger,
            clock=clock,
            streams=streams,
            economic_ledger=ledger,
            catalog_reader=io.catalog_reader,
        )
    )
    shell.bind_facts_relay(relay)
    return shell


def guard_permits(shell: GuardShell) -> GuardPermits:
    """G2's PermissionBook of the guard runtime, under its lock, on the guard's time base."""
    runtime = shell.runtime
    return GuardPermits(
        runtime.permissions, lock=runtime.locked(), now_ns=lambda: runtime.view_clock().now_ns
    )


def bind_guard(consent: Consent, shell: GuardShell) -> None:
    """The guard's CeilingView, LIVE, HALT, each venue's switch record and consent_id follow his
    consent book: set now, and again after every committed act (his Save applies at once in both
    directions; his STOP refuses G3 at once with VENUE_STOPPED). His GO LIVE and START consult
    the guard's PermissionBook."""
    runtime, publisher = shell.runtime, shell.publisher

    def push() -> None:
        ceilings = consent.ceilings.current()
        state = consent.state()
        live_on, halted = consent.live_on(), consent.halted
        records = {venue: consent.switch_record(venue) for venue in runtime.venues}
        with runtime.locked():
            runtime.ceilings = ceilings
            runtime.switches.live_on = live_on
            runtime.switches.halt = halted
            for venue, item in runtime.venues.items():
                record = records[venue]
                item.switch = record.state
                item.switch_reason = None if record.reason is None else record.reason.value
                if record.actor == ACTOR_START:
                    runtime.note_user_start(venue, record.seq)
                else:
                    runtime.cancel_user_start(venue, record.seq)
        publisher.consent_id = state.consent_id

    permits = guard_permits(shell)
    consent.bind_permits(permits)
    consent.bind_accounts(permits)
    push()
    consent.subscribe(push)


def trip_on_permission(consent: Consent, shell: GuardShell) -> tuple[Venue, ...]:
    """A human-only trip of every venue whose withdrawal permission G2 reads ON (4.5: only his
    START after a fresh OFF read since the ON clears it). Returns the venues tripped now."""
    runtime = shell.runtime

    def read_on(venue: Venue) -> bool:
        with runtime.locked():
            now = runtime.view_clock().now_ns
            return runtime.permissions.state(venue, now) is PermissionState.ON

    return consent.trip_where(read_on, actor=TRIP_PERMISSION_ON)


def trip_on_total_loss(consent: Consent, shell: GuardShell) -> tuple[Venue, ...]:
    """Publish each independent total-loss hold into the existing durable human START path."""
    runtime = shell.runtime

    def held(venue: Venue) -> bool:
        with runtime.locked():
            item = runtime.venues.get(venue)
            if item is not None and runtime.pending_user_start(venue) > item.economic_start_seq:
                return False  # the existing explicit START is awaiting fresh durable application
            latch = runtime.latches.venues.get(venue)
            return runtime.latches.total or (latch is not None and latch.total)

    return consent.trip_where(held, actor=TRIP_TOTAL_LOSS)


def queue_digest(consent: Consent, shell: GuardShell | None) -> bool:
    """The daily digest (C29) once GuardFacts gave a gap exposure (never a made-up figure)."""
    gap = None if shell is None else shell.publisher.gap_exposure_usd
    return gap is not None and consent.queue_digest(gap)


def queue_total_loss_notices(consent: Consent, shell: GuardShell) -> None:
    """Queue the existing selected-venue urgent notice while its durable loss hold remains."""
    runtime = shell.runtime
    with runtime.locked():
        held = tuple(
            venue
            for venue, latch in runtime.latches.venues.items()
            if runtime.latches.total or latch.total
        )
    for venue in held:
        record = consent.switch_record(venue)
        if record.reason is SwitchReason.HUMAN_ONLY_TRIP:
            consent.queue_total_loss_notice(venue, record.seq)


def compose_consent(ledger: Ledger, clock: Clock, seams: Seams) -> tuple[Consent, Mailer | None]:
    """His consent book over sbox.db, and the mailer when a transport is composed."""
    numbers, defaults = image_defaults()
    ceilings = CeilingStore(ledger, clock, seed=numbers, defaults=defaults)
    outbox = Outbox(ledger, clock, mail_templates.load())
    identity = MailIdentity(ledger, clock)
    consent = Consent(
        ledger, clock, ceilings=ceilings, outbox=outbox, identity=identity,
        approvals=Approvals(ledger),
    )  # fmt: skip
    transport = seams.mail_transport
    if transport is None and seams.mail_password is not None:
        transport = SmtpTransport(seams.mail_password)
    if transport is None:
        return consent, None
    mailer = Mailer(
        outbox, identity, phrase=consent.phrase.current, transport=transport, ledger=ledger,
        clock=clock,
    )  # fmt: skip
    return consent, mailer


def _drain(mailer: Mailer | None) -> None:
    if mailer is None:
        return
    try:
        mailer.drain()
    except (SmtpError, MailSchemaError):
        return  # the row stays queued; the next tick retries


def _consent_tick(consent: Consent, shell: GuardShell | None, mailer: Mailer | None) -> None:
    """Every 5 s: the G2 trips, the daily digest, then the outbox."""
    if shell is not None:
        trip_on_permission(consent, shell)
        trip_on_total_loss(consent, shell)
        queue_total_loss_notices(consent, shell)
    queue_digest(consent, shell)
    _drain(mailer)


def _guard_seams(seams: Seams, shell: GuardShell | None) -> tuple[Guard, OrderView, ProtectSteps]:
    if shell is None:
        return seams.guard, seams.view, seams.steps
    return shell.runtime, shell.runtime, GuardProtectSteps(shell)


@dataclass(frozen=True)
class _WebStores:
    """SI8: sbox.db's device and pairing stores, opened once per run when web.sock is served."""

    devices: Devices
    pairing: Pairing

    def close(self) -> None:
        try:
            self.pairing.close()
        finally:
            self.devices.close()


def _web_stores(database: Path, *, ledger: Ledger, clock: Clock) -> _WebStores:
    devices = Devices(database)
    try:
        return _WebStores(devices, Pairing(database, devices, ledger, clock))
    except BaseException:
        devices.close()
        raise


def _unique[H](*tables: Mapping[str, H]) -> dict[str, H]:
    """One socket's handler table; a verb composed twice is a composition error."""
    composed: dict[str, H] = {}
    for table in tables:
        if set(composed) & set(table):
            raise ValueError("a verb composed twice")
        composed.update(table)
    return composed


def _refused_args(handler: WebHandler) -> RootHandler:
    def answer(args: Mapping[str, object]) -> Mapping[str, object]:
        found = handler(args)
        return {"refused": "ARGS"} if found is None else found

    return answer


def _root_table(seams: Seams, consent: Consent, web: _WebStores | None) -> dict[str, RootHandler]:
    """root.sock: the seams' verbs, mail.set and phrase.set, and with web.sock pair.*."""
    pairing: dict[str, RootHandler] = (
        {}
        if web is None
        else {verb: _refused_args(found) for verb, found in web.pairing.root_handlers().items()}
    )
    return _unique(seams.root_handlers, RootActs(consent).handlers(), pairing)


def _web_handler(  # noqa: PLR0913 - every part explicit
    web: _WebStores,
    *,
    seams: Seams,
    stops: Stops,
    unstable: UnstableLatch,
    consent: Consent,
    ready: Callable[[Venue], bool],
    ledger: Ledger,
    clock: Clock,
    charter: ConfirmedCharter | None = None,
    key_entry: KeyEntry | None = None,
) -> ConnectionHandler:
    """web.sock: pairing without a device; his acts, the devices and the views after the check."""
    approvals = ApprovalViews(ledger, clock)
    acts = WebActs(
        stops,
        unstable,
        pass_freeze=seams.pass_freeze,
        account_change=consent.account_change,
        key_view=(
            key_entry.view
            if key_entry is not None
            else (lambda _venue: {"job": "KEY_ENTRY_UNAVAILABLE"})
            if seams.key_manager is not None
            else None
        ),
        sections={
            "header": HeaderView(consent.phrase),
            "numbers": NumbersView(consent),
            "approvals": approvals,
            "approval": approvals,
            "devices": web.pairing.view_devices,
        },
    )
    his = ConsentActs(
        consent,
        active=lambda: {v for v in Venue if ready(v)},
        release_sha256=seams.release_sha256,
        activate=seams.key_activation,
        devices=web.devices,
    )
    native_keys = seams.key_manager is not None
    key_handlers: Mapping[str, LeaseWebHandler] = {}
    if key_entry is not None:
        key_handlers = key_entry.handlers()
    elif native_keys:

        def unavailable(
            _lease: AcceptedConnection, cookie: str, _args: Mapping[str, object]
        ) -> Mapping[str, object]:
            # The original lease was checked for its exact incoming verb.
            with ledger.transaction() as tx:
                web.devices.require_in(tx, cookie, clock.now_utc_ns())
            return {"refused": "KEY_ENTRY_UNAVAILABLE"}

        key_handlers = dict.fromkeys(
            ("key.generate", "key.begin", "key.submit", "key.check", "key.activate", "key.cancel"),
            unavailable,
        )
    return serve_web(
        _unique(
            acts.handlers(), his.handlers(native_keys=native_keys), web.pairing.device_handlers()
        ),
        web.devices,
        ledger,
        clock,
        lease_handlers=_unique(
            his.lease_handlers(), key_handlers, {} if charter is None else charter.handlers()
        ),
        no_device=web.pairing.web_handlers(),
    )


def _side_listeners(  # noqa: PLR0913 - every part explicit
    layout: Layout,
    *,
    seams: Seams,
    stops: Stops,
    unstable: UnstableLatch,
    consent: Consent,
    ready: Callable[[Venue], bool],
    ledger: Ledger,
    clock: Clock,
    pins: PinTable | None,
    web: _WebStores | None,
    charter: ConfirmedCharter | None = None,
    key_entry: KeyEntry | None = None,
) -> list[Listener]:
    """web.sock (pairing, then his SI5/SI7 acts after the device check) and attest.sock."""
    found: list[Listener] = []
    if layout.web_address is not None:
        if web is None:
            raise ValueError("web.sock without its stores")
        handler = _web_handler(
            web, seams=seams, stops=stops, unstable=unstable, consent=consent, ready=ready,
            ledger=ledger, clock=clock, charter=charter, key_entry=key_entry,
        )  # fmt: skip
        found.append(
            Listener(
                WEB_SOCKET,
                layout.web_address,
                handler=handler,
                events=ledger,
                clock=clock,
                mode=WEB_MODE,
            )
        )
    if layout.attest_address is not None:
        found.append(
            Listener(
                ATTEST_SOCKET,
                layout.attest_address,
                handler=serve_table(ATTEST_SOCKET, seams.attest_handlers, clock),
                events=ledger,
                clock=clock,
                mode=ATTEST_MODE,
                peer_auth=PEER_AUTH,
                pins=pins,
            )
        )
    return found


def _served_web_stores(layout: Layout, *, ledger: Ledger, clock: Clock) -> _WebStores | None:
    """The run's device and pairing stores, only when web.sock is served."""
    if layout.web_address is None:
        return None
    return _web_stores(layout.state / "sbox.db", ledger=ledger, clock=clock)


def _stop_run(shell: GuardShell | None, io: VenueIo, web: _WebStores | None) -> None:
    """After the listeners stopped: the guard shell, the venue IO, then the web stores."""
    failures: list[BaseException] = []
    try:
        if shell is not None:
            shell.stop()
    except BaseException as error:  # noqa: BLE001 -- A shell error must not skip independent retirement.
        failures.append(error)
    try:
        io.stop()
    except BaseException as error:  # noqa: BLE001 -- Preserve each actual owned cleanup failure.
        failures.append(error)
    if web is not None:
        try:
            web.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve resource debt with the original operation.
            failures.append(error)
    if len(failures) == 1:
        raise failures[0]
    if failures:
        raise BaseExceptionGroup("run retirement", failures)


def _listeners(  # noqa: PLR0913 - every part explicit
    layout: Layout,
    *,
    sbox: ConnectionHandler,
    seams: Seams,
    stops: Stops,
    unstable: UnstableLatch,
    consent: Consent,
    ready: Callable[[Venue], bool],
    ledger: Ledger,
    clock: Clock,
    web: _WebStores | None,
    startup_report: selftest.SelftestReport | None = None,
    charter: ConfirmedCharter | None = None,
    key_entry: KeyEntry | None = None,
) -> list[Listener]:
    """sbox.sock, root.sock and the side listeners, in their start order (after protect)."""
    pins = (
        load_pins(layout.trust, security_event=lambda _code: None) if PEER_AUTH == "key" else None
    )
    listeners: list[Listener] = []
    root_handler = serve_root(_root_table(seams, consent, web), clock)
    if seams.bound_state is not None:
        from trader_safebox.attestd.confirmed_slot import RootConfirmedSlotReader  # noqa: PLC0415 -- Compose only the actual normal bound runtime.
        from trader_safebox.attestd.export_owner import ExportOwner  # noqa: PLC0415 -- Compose only the actual normal bound runtime.
        from trader_safebox.attestd.start_health import LocalStartHealth  # noqa: PLC0415 -- Compose only the actual normal bound runtime.
        from trader_safebox.gate.rootsock import serve_root_owned  # noqa: PLC0415 -- Compose only the actual normal bound runtime.

        if startup_report is None:
            raise ValueError("actual start selftest result unavailable")
        local = LocalStartHealth(seams.bound_state, ledger, clock, startup_report, listeners)
        export = ExportOwner.from_bound_state(
            seams.bound_state, ledger, clock, confirmation=RootConfirmedSlotReader()
        )
        root_handler = serve_root_owned(
            _root_table(seams, consent, web),
            clock,
            native_handlers={
                "release.health": local.health,
                "approval.initialize": local.initialize_approval,
            },
            descriptor_handlers={
                "release.export": export.handle,
                **({"charter.confirm": charter.confirm} if charter is not None else {}),
                **(
                    {"tls.initialize": seams.tls_owner.handle}
                    if seams.tls_owner is not None
                    else {}
                ),
            },
            charter_complete=None if charter is None else charter.complete,
        )
    listeners.extend(
        [
            Listener(
                GATE_SOCKET,
                layout.gate_address,
                handler=sbox,
                events=ledger,
                clock=clock,
                mode=GATE_MODE,
                peer_auth=PEER_AUTH,
                pins=pins,
            ),
            Listener(
                ROOT_SOCKET,
                layout.root_address,
                handler=root_handler,
                events=ledger,
                clock=clock,
                mode=ROOT_MODE,
            ),
        ]
    )
    listeners.extend(_side_listeners(
        layout, seams=seams, stops=stops, unstable=unstable, consent=consent, ready=ready,
        ledger=ledger, clock=clock, pins=pins, web=web, charter=charter, key_entry=key_entry,
    ))  # fmt: skip
    return listeners


def _run(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One actual owned SafeBox runtime lifetime.
    layout: Layout,
    *,
    clock: Clock,
    stop: threading.Event,
    seams: Seams,
    ledger: Ledger,
    journal: Journal,
    book: tuple[Consent, Mailer | None],
    startup_report: selftest.SelftestReport | None = None,
) -> int:
    consent, mailer = book
    stops = Stops(ledger, clock, book=consent)
    unstable = UnstableLatch(ledger.unstable_until_ns(), clock)
    weights = WeightBook()
    relay = Relay()
    io = VenueIo(
        keys=seams.keys,
        dispatcher=seams.dispatcher,
        probe=seams.probe,
        origins=seams.origins,
        context=seams.context,
        weights=weights,
        relay=relay,
        events=ledger,
        clock=clock,
    )
    clocks = ExchangeClocks(clock, io.probe)
    io.attach(clocks)
    shell = _guard_shell(
        seams, journal=journal, io=io, clocks=clocks, weights=weights, relay=relay,
        ledger=ledger, clock=clock, consent=consent,
    )  # fmt: skip
    if shell is not None:
        bind_guard(consent, shell)
    guard, view, steps = _guard_seams(seams, shell)
    pipeline = GateWrite(
        journal=journal,
        clocks=clocks,
        weights=weights,
        rates=RateBook(),
        guard=LatchGuard(guard, stops, unstable),
        dispatcher=io.dispatcher,
        view=view,
        events=ledger,
        clock=clock,
        entries=None if shell is None else shell.runtime,
        two_stops=shell,  # SI6's pinned two-stops refusal, the one re-placement (G14 (6))
    )
    reads = GateRead(
        clocks=clocks,
        weights=weights,
        reader=io.reader,
        events=ledger,
        clock=clock,
        custody=seams.keys if isinstance(seams.keys, VaultKeys) else None,
    )

    def word() -> str:
        if stops.halted:
            return "HALT"
        return "LIVE_OFF" if any(io.dispatcher.ready(v) for v in Venue) else "KEY_MISSING"

    settle_heap()  # the long-lived heap is never scanned again (PC2-12)
    web: _WebStores | None = None
    key_entry: KeyEntry | None = None
    extra_devices: Devices | None = None
    attest_store: AttestStore | None = None
    started: list[Listener] = []
    primary: BaseException | None = None
    previous_cause: BaseException | None = None
    failures: list[BaseException] = []
    listeners_retired = True
    unretired_listeners: list[Listener] = []
    run_retirement_failed = False
    try:
        web = _served_web_stores(layout, ledger=ledger, clock=clock)
        if (
            seams.key_manager is not None
            and isinstance(seams.keys, VaultKeys)
            and shell is not None
            and web is not None
            and seams.key_entry_inputs is not None
        ):
            key_entry = KeyEntry(
                manager=seams.key_manager,
                keys=seams.keys,
                io=io,
                consent=consent,
                ledger=ledger,
                devices=web.devices,
                shell=shell,
                clocks=clocks,
                weights=weights,
                clock=clock,
                inputs=seams.key_entry_inputs,
            )
            key_entry.recover()
        io.start()
        protected = protect(journal, steps)
        if shell is not None:
            shell.start()  # reads, streams, backstops and GuardFacts every 1 s
        charter: ConfirmedCharter | None = None
        if seams.bound_state is not None:
            if web is None:
                extra_devices = Devices(layout.state / "sbox.db")
            devices = web.devices if web is not None else extra_devices
            assert devices is not None  # noqa: S101 -- One owned device store was just created.
            charter = ConfirmedCharter(
                CharterStore(ledger, devices, clock, ceilings=consent.ceilings)
            )
        attest_state: Callable[[], Mapping[str, str]] | None = None
        if seams.bound_state is not None and layout.attest_address is not None:
            try:
                attest_store = AttestStore.from_bound(
                    seams.bound_state, layout.state / "sbox.db", clock=clock
                )
            except AttestError:

                def unavailable_status() -> Mapping[str, str]:
                    return {"state": "HELD", "reason": "STORE_UNAVAILABLE"}

                attest_state = unavailable_status

                def unavailable(
                    _lease: AcceptedConnection, _payload: Mapping[str, object]
                ) -> Mapping[str, object]:
                    return {"type": "attest.refused", "format": 1, "code": "STORE_FAILED"}

                seams = replace(
                    seams, attest_handlers={"attest": unavailable, "charter.get": unavailable}
                )
            else:
                attest_state = attest_store.retirement_status
                seams = replace(
                    seams, attest_handlers=Receiver(attest_store, charter=charter).handlers()
                )
        verbs = _verbs(
            journal=journal, pipeline=pipeline, reads=reads, stops=stops, unstable=unstable,
            word=word, seams=seams, ledger=ledger, clock=clock, consent=consent, shell=shell,
            charter=charter, attest_state=attest_state,
        )  # fmt: skip
        listeners = _listeners(
            layout, sbox=serve_sbox(pipeline, relay, clock, verbs), seams=seams, stops=stops,
            unstable=unstable, consent=consent, ready=io.dispatcher.ready, ledger=ledger,
            clock=clock, web=web, startup_report=startup_report,
            charter=charter, key_entry=key_entry,
        )  # fmt: skip
        for listener in listeners:
            started.append(listener)
            listener.start(protected)
        ticks = 0
        _write_status(layout, word(), clock)
        while not stop.wait(FLUSH_EVERY_S):
            journal.sync()
            for listener in started:
                listener.refusals.flush()
            ticks += 1
            if ticks % STATUS_EVERY_TICKS == 0:
                _write_status(layout, word(), clock)
                portal = verbs.get("tls.portal_leaf")
                if isinstance(portal, PortalLeaf):
                    portal.due()
                _consent_tick(consent, shell, mailer)
    except BaseException as error:  # noqa: BLE001 -- Retain the actual run outcome while retiring independent owners.
        primary = error
        previous_cause = error.__cause__
    for listener in reversed(started):
        try:
            listener.stop()
        except BaseException as error:  # noqa: BLE001 -- Each listener has a separate actual owner.
            failures.append(error)
            listeners_retired = False
            unretired_listeners.append(listener)
    entry_retired = True
    if key_entry is not None:
        try:
            key_entry.drain()
        except BaseException as error:  # noqa: BLE001 -- A native key job still borrows the runtime owners.
            failures.append(error)
            run_retirement_failed = True
            entry_retired = False
    try:
        if entry_retired:
            _stop_run(shell, io, web if listeners_retired and key_entry is None else None)
            if key_entry is not None:
                key_entry.close()
                if listeners_retired and web is not None:
                    web.close()
    except BaseException as error:  # noqa: BLE001 -- Keep independent guard/IO debt with the run result.
        failures.append(error)
        run_retirement_failed = True
    if listeners_retired and entry_retired:
        if attest_store is not None:
            try:
                attest_store.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve the attestation retirement debt.
                failures.append(error)
        if extra_devices is not None:
            try:
                extra_devices.close()
            except BaseException as error:  # noqa: BLE001 -- Attempt both independent stores.
                failures.append(error)
    result_error = primary
    if result_error is None and len(failures) == 1:
        result_error = failures[0]
    elif result_error is None and failures:
        result_error = BaseExceptionGroup("sbox runtime retirement", failures)
    if result_error is not None and (unretired_listeners or run_retirement_failed):
        owners: list[object] = list(unretired_listeners)
        if run_retirement_failed:
            if key_entry is not None:
                owners.append(key_entry)
            owners.append(io)
            if shell is not None:
                owners.append(shell)
        retained = _RunRetention(
            journal,
            ledger,
            tuple(owners),
            tuple(item for item in (web, attest_store, extra_devices) if item is not None),
        )
        for owner in owners:
            setattr(owner, "_sbox_run_retention", retained)  # noqa: B010 -- The actual owner retains the shared resources.
        setattr(result_error, "_sbox_run_retention", retained)  # noqa: B010 -- Serve receives this actual debt.
    if primary is not None:
        debt = [failure for failure in failures if failure is not primary]
        if debt:
            if previous_cause is not None and all(previous_cause is not error for error in debt):
                debt.insert(0, previous_cause)
            raise primary from BaseExceptionGroup("sbox runtime retirement", debt)
        raise primary
    if result_error is not None:
        raise result_error
    return EXIT_OK


class _MaintenanceEvents:
    """Bounded non-durable diagnostics, never ledger/audit/mail or readiness."""

    def __init__(self) -> None:
        self.observed = 0

    def record(self, kind: str, fields: Mapping[str, str | int]) -> None:  # noqa: ARG002 -- Protocol names retained; untrusted fields are deliberately not retained.
        # Neither peer fields nor arbitrary handler data are retained.
        self.observed = min(self.observed + 1, 32)


def serve_unrestored(
    layout: Layout,
    *,
    clock: Clock,
    stop: threading.Event,
    import_owner: ImportOwner | None = None,
    init_owner: InitOwner | None = None,
    tls_owner: TlsInitOwner | None = None,
) -> int:
    """Run only the native root listener; leave every private state byte alone.

    The explicit Root acts composed here (import, SI9 init) are the only writers, each through
    its own owner; the import is composed only with the init owner. The status word stays
    UNRESTORED, never READY.
    """
    root = Path(layout.root_address)
    if (
        not layout.local_run.is_absolute()
        or not layout.local_run.is_dir()
        or layout.local_run.is_symlink()
        or root.parent != layout.local_run
        or root.name != "root.sock"
    ):
        return 78
    if import_owner is not None and (type(import_owner) is not ImportOwner or init_owner is None):
        return 78
    if init_owner is not None and type(init_owner) is not InitOwner:
        return 78
    listener = Listener(
        ROOT_SOCKET,
        layout.root_address,
        handler=serve_root({}, clock),
        events=_MaintenanceEvents(),
        clock=clock,
        mode=ROOT_MODE,
    )
    if init_owner is not None:
        listener.start_root_maintenance(
            clock, import_owner=import_owner, init_owner=init_owner, tls_owner=tls_owner
        )
    else:
        listener.start_root_maintenance(clock)
    try:
        _write_status(layout, "UNRESTORED", clock)
        while not stop.wait(FLUSH_EVERY_S):
            listener.refusals.flush()
            _write_status(layout, "UNRESTORED", clock)
    except BaseException as primary:
        try:
            listener.stop()
        except ListenerRetirementError as cleanup:
            raise ListenerRetirementError(
                "maintenance run and retirement", [primary, cleanup]
            ) from None
        except BaseException as cleanup:  # noqa: BLE001 -- Retain the run error and cleanup error.
            raise BaseExceptionGroup("maintenance run and retirement", [primary, cleanup]) from None
        raise
    listener.stop()
    return 78


def _unrestored_main(
    layout: Layout,
    clock: Clock,
    *,
    import_owner: ImportOwner | None = None,
    init_owner: InitOwner | None = None,
    tls_owner: TlsInitOwner | None = None,
) -> int:
    resource.setrlimit(resource.RLIMIT_NOFILE, (selftest.NOFILE, selftest.NOFILE))
    sys.setswitchinterval(SWITCH_INTERVAL_S)
    threading.stack_size(THREAD_STACK_BYTES)
    stop = threading.Event()

    def terminate(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    previous_term = signal.signal(signal.SIGTERM, terminate)
    previous_int = signal.signal(signal.SIGINT, terminate)
    try:
        return serve_unrestored(
            layout,
            clock=clock,
            stop=stop,
            import_owner=import_owner,
            init_owner=init_owner,
            tls_owner=tls_owner,
        )
    finally:
        signal.signal(signal.SIGTERM, previous_term)
        signal.signal(signal.SIGINT, previous_int)


def bootstrap_maintenance(
    *,
    import_owner: ImportOwner | None = None,
    init_owner: InitOwner | None = None,
    tls_owner: TlsInitOwner | None = None,
) -> int:
    """The existing root-only path, never normal serve (the explicit acts' only listener).

    The import owner is composed only with the init owner (``serve_unrestored`` refuses it
    alone); without owners the root listener answers no verb.
    """
    if init_owner is None and import_owner is None:
        return _unrestored_main(production_layout(), SystemClock())
    return _unrestored_main(
        production_layout(),
        SystemClock(),
        import_owner=import_owner,
        init_owner=init_owner,
        tls_owner=tls_owner,
    )


def _serve_main(layout: Layout, clock: Clock, seams: Seams) -> int:
    """The process settings and signal stop of a normal serve run (``main`` and SI9's start)."""
    resource.setrlimit(resource.RLIMIT_NOFILE, (selftest.NOFILE, selftest.NOFILE))
    sys.setswitchinterval(SWITCH_INTERVAL_S)
    threading.stack_size(THREAD_STACK_BYTES)
    stop = threading.Event()

    def _terminate(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _terminate)
    signal.signal(signal.SIGINT, _terminate)
    return serve(layout, clock=clock, boot_id=read_boot_id(), stop=stop, seams=seams)


def bootstrap_bound(bound: BoundState, *, tls_owner: TlsInitOwner | None = None) -> int:
    """SI9 default start once the bootstrap proved the binding: normal serve, never READY.

    Only ``trader_safebox.bootstrap`` reaches this, with the BoundState that
    ``init_owner.verify_bound_state`` built from the Root-finalized held records, the existing
    vault and the existing sbox.db. The vault's own KeyManager supplies the venue keys; the
    status word stays the run's own (KEY_MISSING, LIVE_OFF or HALT), never READY.
    """
    if type(bound) is not BoundState:
        return 78
    clock = SystemClock()
    tls = TlsCa(bound.vault, clock)
    manager = KeyManager(bound.vault, clock)
    seams = replace(
        production_seams(),
        keys=VaultKeys(manager),
        key_manager=manager,
        portal_issuer=tls.issue_portal_leaf,
        portal_public_ca=tls.public_certificate,
        bound_state=bound,
        tls_owner=tls_owner,
    )
    return _serve_main(production_layout(), clock, seams)


def main(argv: Sequence[str] | None = None) -> int:
    """The closed command line: exactly one of COMMANDS, no other argument."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in COMMANDS:
        sys.stderr.write("usage: python -I -m trader_safebox.sbx {selftest|serve}\n")
        return EXIT_USAGE
    clock = SystemClock()
    layout = production_layout()
    if args[0] == "selftest":
        report = selftest.run(
            journal_dir=layout.state / "journal", ledger_path=layout.state / "sbox.db", clock=clock
        )
        words = ("OK" if report.ok else "FAIL", *report.failures, *report.notices)
        sys.stdout.write(" ".join(words) + "\n")
        return EXIT_OK if report.ok else EXIT_FAILED

    try:
        observe_existing_ledger(layout.state / "sbox.db")
    except LedgerError:
        sys.stderr.write("SBOX_STARTUP_UNRESTORED\n")
        return _unrestored_main(layout, clock)

    return _serve_main(layout, clock, production_seams())


if __name__ == "__main__":
    sys.exit(main())
