"""Current-device WRITE admission, unhooked from native HTTP/TLS/Core.

Only actual original custody operations establish cookie/hash-CSRF facts. The
ordinary write scope yields None, never a reusable grant. Initial pair and
CSRF rotation are separate routes: rotation requires the current cookie and
old valid stored-hash CSRF. Lost raw CSRF requires genuine one-use re-pairing.
Only initial code exchange is bootstrap. No seen/GET or
background activity mutation exists here. Native HTTP must supply actual peer
metadata/unique headers and re-enter admission at its real consumption points.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Literal, NoReturn, cast

from trader_dash.devices import (
    CustodyHeldError,
    DeviceCredentials,
    DeviceCustody,
    DeviceLimitRefusedError,
    PairingRefusedError,
)
from trader_domain import portal_devices as device_policy
from trader_domain import portal_http_prelude as prelude
from trader_domain import portal_security as retained
from trader_domain.portal_http_prelude import PreludeStage, WriteMethod

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_dash.devices import OriginalRotationDrain, PromotionRotationTicket
    from trader_dash.promotion_revocation import PromotionDeviceRevoker

PAIR_PATH: Final = "/api/v1/devices/pair"
CSRF_PATH: Final = "/api/v1/device/csrf"
MAX_BODY_BYTES: Final = 1024


class AdmissionReason(StrEnum):
    OWNER_HELD = "OWNER_HELD"
    ROUTE = "ROUTE"
    PAIR_UNAVAILABLE = "PAIR_UNAVAILABLE"
    PAIR_WRONG = "PAIR_WRONG"
    PAIR_LOCKED_OUT = "PAIR_LOCKED_OUT"
    PAIR_REPLAYED = "PAIR_REPLAYED"
    PAIR_EXPIRED = "PAIR_EXPIRED"
    DEVICE_LIMIT = "DEVICE_LIMIT"


RefusalCode = retained.RequestRefusal | AdmissionReason


def _status(code: RefusalCode) -> int:
    if type(code) is retained.RequestRefusal:
        return retained.REFUSAL_STATUS[code]
    if code is AdmissionReason.OWNER_HELD:
        return 503
    if code is AdmissionReason.ROUTE:
        return 404
    return 403


@dataclass(frozen=True, slots=True)
class SecurityEvent:
    code: RefusalCode
    status: int
    kind: Literal["SECURITY_EVENT"] = "SECURITY_EVENT"


class AdmissionRefusedError(RuntimeError):
    """One fixed redacted event per refusal; no raw request material."""

    def __init__(self, event: SecurityEvent) -> None:
        self.event = event
        super().__init__("PORTAL_REQUEST_REFUSED:" + event.code.value)


class _SourceHeldError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("PORTAL_ADMISSION_SOURCE_HELD")


class _BodyRefusedError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class PrivateDeviceReply:
    csrf: str = field(repr=False)
    set_cookie: str | None = field(repr=False)
    headers: tuple[tuple[str, str], ...]


_EXPECTED_SOURCE: Final = (OSError, CustodyHeldError, _SourceHeldError)


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    values: dict[str, object] = {}
    for key, value in rows:
        if key in values:
            raise _BodyRefusedError
        values[key] = value
    return values


def _constant(_text: str) -> object:
    raise _BodyRefusedError


def _body(raw: bytes, keys: frozenset[str]) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BODY_BYTES:
        raise _BodyRefusedError
    value: object = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
    )
    if type(value) is not dict or value.keys() != keys:
        raise _BodyRefusedError
    return cast("dict[str, object]", value)


class PortalSecurity:
    """One original owned consumer, no caller metadata verdict/cached auth DTO."""

    def __init__(
        self,
        custody: DeviceCustody,
        policy: retained.PortalRequestPolicy = retained.DEFAULT_REQUEST_POLICY,
    ) -> None:
        if type(custody) is not DeviceCustody or type(policy) is not retained.PortalRequestPolicy:
            raise _SourceHeldError
        try:
            native_policy = retained.PortalRequestPolicy(policy.host, policy.allowed_clients)
        except (ValueError, TypeError):
            raise _SourceHeldError from None
        self._custody = custody
        self._policy = native_policy

    def _refuse(self, code: RefusalCode) -> NoReturn:
        event = SecurityEvent(code, _status(code))
        raise AdmissionRefusedError(event)

    def _metadata(self, facts: retained.RequestFacts, method: WriteMethod) -> None:
        partial = prelude.write_prelude(facts, self._policy, method)
        if partial.stage is PreludeStage.REJECT:
            self._refuse(partial.reason)

    def _cookie(self, header: object) -> str:
        try:
            token = device_policy.device_cookie_from_header(header)
        except device_policy.DeviceCookieError:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        if self._custody.lookup(token) is None:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        return token

    def _ordinary(
        self,
        facts: retained.RequestFacts,
        cookie: object,
        method: WriteMethod,
    ) -> None:
        self._metadata(facts, method)
        if facts.csrf is None:
            self._refuse(retained.RequestRefusal.CSRF_MISSING)
        token = self._cookie(cookie)
        if self._custody.check_csrf(token, facts.csrf) is not True:
            self._refuse(retained.RequestRefusal.CSRF_MISMATCH)
        if self._custody.lookup(token) is None:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)

    @contextmanager
    def paired_write(
        self,
        facts: retained.RequestFacts,
        cookie: object,
        method: WriteMethod,
    ) -> Iterator[None]:
        """Fresh effect/reply scope only; yields no grant and refreshes no activity.

        The future native adapter must enter at its actual effect and private
        reply points, never store this generator as authority across work.
        """
        try:
            self._ordinary(facts, cookie, method)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        try:
            yield None
        except AdmissionRefusedError:
            # The protected effect already emitted its first redacted refusal.
            raise
        except BaseException as primary:
            try:
                self._ordinary(facts, cookie, method)
            except AdmissionRefusedError:
                BaseException.add_note(primary, "PORTAL_ADMISSION_REVOKED_DURING_EFFECT")
            except _EXPECTED_SOURCE:
                try:
                    self._refuse(AdmissionReason.OWNER_HELD)
                except AdmissionRefusedError:
                    BaseException.add_note(primary, "PORTAL_ADMISSION_POSTCHECK_HELD")
            raise
        try:
            self._ordinary(facts, cookie, method)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)

    def _health_current(self, facts: retained.RequestFacts) -> None:
        if (
            type(facts) is not retained.RequestFacts
            or facts.kind is not retained.RequestKind.HEALTHZ
        ):
            self._refuse(retained.RequestRefusal.MALFORMED)
        native = facts
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)

    @contextmanager
    def healthz(self, facts: retained.RequestFacts) -> Iterator[None]:
        """Current public watchdog metadata; no cookie, CSRF or activity."""
        try:
            self._health_current(facts)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        try:
            yield None
        except AdmissionRefusedError:
            raise
        except BaseException as primary:
            try:
                self._health_current(facts)
            except AdmissionRefusedError:
                BaseException.add_note(primary, "PORTAL_HEALTH_POSTCHECK_REFUSED")
            except _EXPECTED_SOURCE:
                try:
                    self._refuse(AdmissionReason.OWNER_HELD)
                except AdmissionRefusedError:
                    BaseException.add_note(primary, "PORTAL_HEALTH_POSTCHECK_HELD")
            raise
        try:
            self._health_current(facts)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)

    def _static_current(self, facts: retained.RequestFacts) -> None:
        if (
            type(facts) is not retained.RequestFacts
            or facts.kind is not retained.RequestKind.STATIC
        ):
            self._refuse(retained.RequestRefusal.MALFORMED)
        native = facts
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)

    @contextmanager
    def static(self, facts: retained.RequestFacts) -> Iterator[None]:
        """Current STATIC metadata on both sides of actual consumption."""
        try:
            self._static_current(facts)
        except _EXPECTED_SOURCE:
            raise CustodyHeldError("PORTAL_STATIC_SOURCE_HELD") from None
        try:
            yield None
        except BaseException as primary:
            try:
                self._static_current(facts)
            except (AdmissionRefusedError, *_EXPECTED_SOURCE):
                BaseException.add_note(primary, "PORTAL_STATIC_POSTCHECK_REFUSED_OR_HELD")
            raise
        try:
            self._static_current(facts)
        except _EXPECTED_SOURCE:
            raise CustodyHeldError("PORTAL_STATIC_SOURCE_HELD") from None

    def _read_current(self, facts: retained.RequestFacts, cookie: object) -> None:
        if type(facts) is not retained.RequestFacts or facts.kind is not retained.RequestKind.READ:
            self._refuse(retained.RequestRefusal.MALFORMED)
        native = facts
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)
        if native.method != "GET":
            self._refuse(retained.RequestRefusal.METHOD)
        if native.sec_fetch_site is not None and native.sec_fetch_site != retained.SAME_ORIGIN:
            self._refuse(retained.RequestRefusal.SEC_FETCH_SITE)
        self._cookie(cookie)

    @contextmanager
    def paired_read(self, facts: retained.RequestFacts, cookie: object) -> Iterator[None]:
        """Current read/send scope; no CSRF, activity write or reusable grant."""
        try:
            self._read_current(facts, cookie)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        try:
            yield None
        except AdmissionRefusedError:
            raise
        except BaseException as primary:
            try:
                self._read_current(facts, cookie)
            except AdmissionRefusedError:
                BaseException.add_note(primary, "PORTAL_READ_POSTCHECK_REFUSED")
            except _EXPECTED_SOURCE:
                try:
                    self._refuse(AdmissionReason.OWNER_HELD)
                except AdmissionRefusedError:
                    BaseException.add_note(primary, "PORTAL_READ_POSTCHECK_HELD")
            raise
        try:
            self._read_current(facts, cookie)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)

    def _stream_current(self, facts: retained.RequestFacts, cookie: object) -> None:
        if (
            type(facts) is not retained.RequestFacts
            or facts.kind is not retained.RequestKind.STREAM
        ):
            self._refuse(retained.RequestRefusal.MALFORMED)
        native = facts
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)
        if native.method != "GET":
            self._refuse(retained.RequestRefusal.METHOD)
        if native.sec_fetch_site is not None and native.sec_fetch_site != retained.SAME_ORIGIN:
            self._refuse(retained.RequestRefusal.SEC_FETCH_SITE)
        if native.origin is not None and not retained._origin_matches(  # noqa: SLF001 -- Exact external Origin grammar shared with the existing request policy.
            native.origin,
            self._policy.host,
        ):
            self._refuse(retained.RequestRefusal.ORIGIN)
        self._cookie(cookie)

    @contextmanager
    def paired_stream(self, facts: retained.RequestFacts, cookie: object) -> Iterator[None]:
        """Current read/send scope; no CSRF, activity write or reusable grant."""
        try:
            self._stream_current(facts, cookie)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        try:
            yield None
        except AdmissionRefusedError:
            raise
        except BaseException as primary:
            try:
                self._stream_current(facts, cookie)
            except AdmissionRefusedError:
                BaseException.add_note(primary, "PORTAL_STREAM_POSTCHECK_REFUSED")
            except _EXPECTED_SOURCE:
                try:
                    self._refuse(AdmissionReason.OWNER_HELD)
                except AdmissionRefusedError:
                    BaseException.add_note(primary, "PORTAL_STREAM_POSTCHECK_HELD")
            raise
        try:
            self._stream_current(facts, cookie)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)

    def _initial_metadata(self, facts: retained.RequestFacts, path: str, expected: str) -> None:
        self._metadata(facts, WriteMethod.POST)
        if type(path) is not str or path != expected:
            self._refuse(AdmissionReason.ROUTE)

    def _read_body(self, body: bytes, keys: frozenset[str]) -> dict[str, object]:
        try:
            return _body(body, keys)
        except (ValueError, TypeError, UnicodeError):
            self._refuse(retained.RequestRefusal.MALFORMED)

    def _private(self, token: str, csrf: str, *, include_cookie: bool) -> PrivateDeviceReply:
        if self._custody.lookup(token) is None:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        if self._custody.check_csrf(token, csrf) is not True:
            self._refuse(retained.RequestRefusal.CSRF_MISMATCH)
        reply = PrivateDeviceReply(
            csrf,
            device_policy.set_cookie_header(token) if include_cookie else None,
            retained.response_headers(retained.ResponseKind.API),
        )
        if self._custody.lookup(token) is None:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        if self._custody.check_csrf(token, csrf) is not True:
            self._refuse(retained.RequestRefusal.CSRF_MISMATCH)
        return reply

    def initial_pair(
        self,
        facts: retained.RequestFacts,
        path: str,
        body: bytes,
    ) -> PrivateDeviceReply:
        self._initial_metadata(facts, path, PAIR_PATH)
        values = self._read_body(body, frozenset({"code"}))
        try:
            # Malformed bounded code VALUES reach the original attempt counter.
            credentials = self._custody.pair(values["code"])
            if type(credentials) is not DeviceCredentials:
                raise _SourceHeldError
            return self._private(credentials.token, credentials.csrf, include_cookie=True)
        except PairingRefusedError as refused:
            code = (
                AdmissionReason.PAIR_UNAVAILABLE
                if refused.outcome is None
                else AdmissionReason("PAIR_" + refused.outcome.value)
            )
            self._refuse(code)
        except DeviceLimitRefusedError:
            self._refuse(AdmissionReason.DEVICE_LIMIT)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        raise AssertionError("unreachable")

    def rotate_csrf(
        self,
        facts: retained.RequestFacts,
        path: str,
        cookie: object,
        body: bytes,
    ) -> PrivateDeviceReply:
        self._initial_metadata(facts, path, CSRF_PATH)
        self._read_body(body, frozenset())
        try:
            # The original current cookie AND old hash must admit this write.
            # Completion checks the newly committed hash, not the replaced one.
            self._ordinary(facts, cookie, WriteMethod.POST)
            token = self._cookie(cookie)
            csrf = self._custody.rotate_csrf(token)
            if type(csrf) is not str:
                self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
            self._metadata(facts, WriteMethod.POST)
            return self._private(token, csrf, include_cookie=False)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        raise AssertionError("unreachable")

    def _begin_promotion_rotation(
        self,
        facts: retained.RequestFacts,
        path: str,
        cookie: object,
        body: bytes,
    ) -> PromotionRotationTicket:
        self._initial_metadata(facts, path, CSRF_PATH)
        self._read_body(body, frozenset())
        try:
            self._ordinary(facts, cookie, WriteMethod.POST)
            token = self._cookie(cookie)
            ticket = self._custody.begin_promotion_rotation(token)
            if ticket is None:
                self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        else:
            return ticket

    def _finish_promotion_rotation(
        self,
        facts: retained.RequestFacts,
        path: str,
        cookie: object,
        body: bytes,
        ticket: PromotionRotationTicket,
        source: OriginalRotationDrain,
    ) -> PrivateDeviceReply:
        self._initial_metadata(facts, path, CSRF_PATH)
        self._read_body(body, frozenset())
        try:
            self._ordinary(facts, cookie, WriteMethod.POST)
            token = self._cookie(cookie)
            csrf = self._custody.finish_promotion_rotation(token, ticket, source)
            self._metadata(facts, WriteMethod.POST)
            return self._private(token, csrf, include_cookie=False)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        raise AssertionError("unreachable")

    async def rotate_csrf_async(
        self,
        facts: retained.RequestFacts,
        path: str,
        cookie: object,
        body: bytes,
        *,
        revoker: PromotionDeviceRevoker,
        deadline_ns: int,
    ) -> PrivateDeviceReply:
        """Internal original rotation capability; no HTTP route is installed here."""
        return await revoker.rotate_csrf(self, facts, path, cookie, body, deadline_ns=deadline_ns)
