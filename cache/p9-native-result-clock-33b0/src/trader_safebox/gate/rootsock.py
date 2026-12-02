"""root.sock, attest.sock and sbgk.sock: the closed handler tables of the other sockets (SI5).

Owner document: .cache/si-design/PLAN.md 4.4 ("The root wrappers at /container/shell trader-sbox
    ... reach sbox over a second private socket, /run/sbox-local/root.sock (root 0700; uid 0 and
    pid != 0 only)", PC2-17, U26) and the root.sock row of data/peers.toml.

The listener is the same as sbox.sock's (admission at accept: only uid 0 with a pid inside sbox's
PID namespace; one connection). Each frame is the generic v1 request; its verb must be in root's
matrix row and have a registered handler, else the connection closes with no answer. The
handlers themselves (pairing, the phrase, the mail identity, trust-repin, init, restore, the
vault) belong to their own tasks; a handler can only be registered for a verb of root's row.

attest.sock (attestd 1120, at most 2; attest and charter.get, 4.7) and sbgk.sock (deploy and
sictl; the release gatekeeper's verbs) use the same listener and ``serve_table``: a handler can
only be registered for a verb of that socket's matrix rows, the verb must be in the kernel peer's
own row (read_request), and an unregistered verb closes the connection with no answer. Their
handlers are SI6A's (attest) and the gatekeeper's (sbgk) tasks.
"""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.gate.conn import (
    FrameError,
    close_import_descriptors,
    read_import_request,
    read_request,
    send_answer,
)
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.server import ConnectionHandler, ServerError
from trader_safebox.vault.clock import Clock

ATTEST_SOCKET: Final = "attest.sock"
SBGK_SOCKET: Final = "sbgk.sock"
TABLE_SOCKETS: Final = frozenset({ATTEST_SOCKET, SBGK_SOCKET})
ROOT_SOCKET: Final = "root.sock"
ROOT_UID: Final = 0
ROOT_MODE: Final = 0o700

RootHandler = Callable[[Mapping[str, object]], Mapping[str, object]]


def root_verbs() -> frozenset[str]:
    """The verbs of root's row on root.sock (pinned matrix DATA)."""
    peer = socket_policy(ROOT_SOCKET).peers.get(ROOT_UID)
    if peer is None or not peer.pid_in_namespace:
        raise ServerError("root.sock matrix row missing")
    return peer.verbs


def root_handlers(handlers: Mapping[str, RootHandler]) -> Mapping[str, RootHandler]:
    """A closed handler table: a verb outside root's row is refused at composition."""
    if not set(handlers) <= root_verbs():
        raise ServerError("a handler for a verb outside root.sock's row")
    return MappingProxyType(dict(handlers))


def serve_root(handlers: Mapping[str, RootHandler], clock: Clock) -> ConnectionHandler:
    """One generic request after another on the admitted root connection."""
    table = root_handlers(handlers)

    def handle(lease: AcceptedConnection) -> None:
        while True:
            try:
                request = read_request(lease, clock=clock)
            except (FrameError, AdmissionError):
                return
            handler = table.get(request.verb)
            if handler is None:
                lease.close()
                return
            answer = handler(request.payload)
            try:
                send_answer(lease, request.verb, answer)
            except FrameError:
                return

    return handle


TableHandler = Callable[[AcceptedConnection, Mapping[str, object]], Mapping[str, object] | None]


def table_handlers(
    socket_name: str, handlers: Mapping[str, TableHandler]
) -> Mapping[str, TableHandler]:
    """A closed handler table of attest.sock or sbgk.sock: only verbs of its matrix rows."""
    if socket_name not in TABLE_SOCKETS:
        raise ServerError("not a table socket")
    verbs: set[str] = set()
    for peer in socket_policy(socket_name).peers.values():
        verbs |= peer.verbs
    if not set(handlers) <= verbs:
        raise ServerError("a handler for a verb outside the socket's rows")
    return MappingProxyType(dict(handlers))


def serve_table(
    socket_name: str, handlers: Mapping[str, TableHandler], clock: Clock
) -> ConnectionHandler:
    """One generic request after another; the handler sees the kernel peer's lease."""
    table = table_handlers(socket_name, handlers)

    def handle(lease: AcceptedConnection) -> None:
        while True:
            try:
                request = read_request(lease, clock=clock)
            except (FrameError, AdmissionError):
                return
            handler = table.get(request.verb)
            answer = None if handler is None else handler(lease, request.payload)
            if answer is None:
                lease.close()
                return
            try:
                send_answer(lease, request.verb, answer)
            except FrameError:
                return

    return handle


RootDescriptorOwner = Callable[
    [AcceptedConnection, Mapping[str, object], tuple[int, ...]], Mapping[str, object]
]


def serve_root_owned(  # noqa: C901, PLR0915 -- Keep the old Root acts and the finite native-FD routes in one admission table.
    handlers: Mapping[str, RootHandler],
    clock: Clock,
    *,
    native_handlers: Mapping[str, TableHandler],
    descriptor_handlers: Mapping[str, RootDescriptorOwner],
    charter_complete: Callable[[Mapping[str, object]], Mapping[str, object]] | None = None,
) -> ConnectionHandler:
    """Actual normal Root verbs plus native health/export; old acts keep their table.

    Only the closed release.export frame may receive the three public read-only
    descriptors. Received FDs close before any answer; an export uses one exchange.
    Ordinary/native read/explicit-init verbs keep the existing sequential framing.
    """
    plain = root_handlers(handlers)
    native = MappingProxyType(dict(native_handlers))
    owners = MappingProxyType(dict(descriptor_handlers))
    if ("charter.confirm" in owners) != (charter_complete is not None):
        raise ServerError("charter confirmation retirement owner refused")
    if set(native) != {"release.health", "approval.initialize"} or set(owners) not in (
        {"release.export"},
        {"release.export", "tls.initialize"},
        {"release.export", "charter.confirm"},
        {"release.export", "tls.initialize", "charter.confirm"},
    ):
        raise ServerError("native Root production table refused")
    if (set(native) | set(owners)) & set(plain) or not (
        set(native) | (set(owners) - {"tls.initialize"})
    ) <= root_verbs():
        raise ServerError("native Root verb unavailable")

    def handle(lease: AcceptedConnection) -> None:  # noqa: C901, PLR0912 -- Each branch preserves one actual received-FD owner/cleanup boundary.
        while True:
            owned: tuple[int, ...] = ()
            primary: BaseException | None = None
            answer: Mapping[str, object] | None
            try:
                request, owned = read_import_request(
                    lease,
                    clock=clock,
                    descriptor_verbs=frozenset(owners) - {"tls.initialize"},
                    descriptor_operations=frozenset({("vault", "tls.initialize")})
                    if "tls.initialize" in owners
                    else frozenset(),
                )
                operation = (
                    "tls.initialize"
                    if request.verb == "vault"
                    and request.payload.get("operation") == "tls.initialize"
                    else request.verb
                )
                if operation in owners:
                    answer = owners[operation](lease, request.payload, owned)
                elif request.verb in native:
                    answer = native[request.verb](lease, request.payload)
                    if answer is None:
                        return
                else:
                    selected = plain.get(request.verb)
                    if selected is None:
                        return
                    answer = selected(request.payload)
                closing, owned = owned, ()
                try:
                    close_import_descriptors(closing)
                except FrameError as failure:
                    raise ServerError("root descriptor retirement failed") from failure
                if operation == "charter.confirm":
                    if charter_complete is None or answer is None:
                        raise ServerError("charter confirmation retirement owner unavailable")  # noqa: TRY301 -- Keep retirement failure in the owned boundary.
                    answer = charter_complete(answer)
                send_answer(lease, request.verb, answer)
                if operation in owners:
                    return
            except (FrameError, AdmissionError):
                return
            except BaseException as failure:
                primary = failure
                raise
            finally:
                if owned:
                    try:
                        close_import_descriptors(owned)
                    except BaseException:
                        if primary is None:
                            raise
                        primary.add_note("ROOT_EXPORT_DESCRIPTOR_RETIREMENT_FAILED")

    return handle


def serve_root_init(
    initializer: RootDescriptorOwner,
    clock: Clock,
    *,
    importer: RootDescriptorOwner | None = None,
    tls_initializer: RootDescriptorOwner | None = None,
) -> ConnectionHandler:
    """The explicit SI9 init verb (and the import verb when composed); nothing else.

    The only root maintenance handler of the explicit acts: the import verb is composed here
    with the init owner (the bootstrap always passes both). The import owner finishes its owned
    stage before returning; the Root retains its own descriptors/lock for independent final
    attestation. Exactly one exchange per connection. The first frame of ``init`` must carry
    exactly three read-only descriptors (INIT_INTENT, pins.json, INIT_BASIS, checked by the init
    owner); they are closed on every malformed, cancelled or disconnected path, and BEFORE the
    answer is sent, so a cleanup failure never becomes a clean BOUND receipt. No key descriptor,
    file service or other verb exists here.
    """
    verbs = root_verbs()
    if "init" not in verbs or (importer is not None and "vault.import_legacy" not in verbs):
        raise ServerError("root init verb unavailable")
    owners: dict[str, RootDescriptorOwner] = {"init": initializer}
    if importer is not None:
        owners["vault.import_legacy"] = importer
    table = MappingProxyType(owners)
    descriptor_verbs = frozenset(table)
    operations = (
        frozenset({("vault", "tls.initialize")}) if tls_initializer is not None else frozenset()
    )

    def handle(lease: AcceptedConnection) -> None:
        owned: tuple[int, ...] = ()
        try:
            request, owned = read_import_request(
                lease,
                clock=clock,
                descriptor_verbs=descriptor_verbs,
                descriptor_operations=operations,
            )
            owner = (
                tls_initializer
                if request.verb == "vault" and request.payload.get("operation") == "tls.initialize"
                else table.get(request.verb)
            )
            if owner is None:
                return
            answer = owner(lease, request.payload, owned)
            closing, owned = owned, ()
            close_import_descriptors(closing)
            send_answer(lease, request.verb, answer)
        except (OSError, ValueError):
            return
        finally:
            if owned:
                closing, owned = owned, ()
                close_import_descriptors(closing)
        # The listener closes the lease/socket after this ONE exchange.

    return handle


def serve_root_import(
    importer: Callable[
        [AcceptedConnection, Mapping[str, object], tuple[int, ...]], Mapping[str, object]
    ],
    clock: Clock,
) -> ConnectionHandler:
    """Only the explicit import verb has a producer; every other verb stays unavailable.

    The import owner finishes its owned stage before returning. Received FDs are
    closed BEFORE sending a result, so cleanup failure cannot become a clean ACK.
    The Root retains its own descriptors/lock for independent final attestation.
    """
    if "vault.import_legacy" not in root_verbs():
        raise ServerError("root import verb unavailable")

    def handle(lease: AcceptedConnection) -> None:
        owned: tuple[int, ...] = ()
        try:
            request, owned = read_import_request(lease, clock=clock)
            if request.verb != "vault.import_legacy":
                return
            answer = importer(lease, request.payload, owned)
            closing, owned = owned, ()
            close_import_descriptors(closing)
            send_answer(lease, request.verb, answer)
        except (OSError, ValueError):
            return
        finally:
            if owned:
                closing, owned = owned, ()
                close_import_descriptors(closing)
        # The listener closes the lease/socket after this ONE import exchange.

    return handle
