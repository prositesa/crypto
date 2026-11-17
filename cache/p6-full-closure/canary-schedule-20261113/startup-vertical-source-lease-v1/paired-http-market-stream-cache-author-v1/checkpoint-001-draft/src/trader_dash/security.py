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

import inspect
import json
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from enum import StrEnum
from types import CodeType, FunctionType, MappingProxyType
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
    from collections.abc import Callable, Iterator

PAIR_PATH: Final = "/api/v1/devices/pair"
CSRF_PATH: Final = "/api/v1/device/csrf"
MAX_BODY_BYTES: Final = 1024
_EVENT_BACKLOG: Final = 128
_ABSENT: Final = object()
_CUSTODY: Final = DeviceCustody
_POLICY: Final = retained.PortalRequestPolicy
_FACTS: Final = retained.RequestFacts
# Immutable builtin constructors are independent of mutable exception-subclass storage.
_NATIVE_ERROR_BASE: Final = RuntimeError
_NATIVE_ERROR_NEW: Final = RuntimeError.__new__
_NATIVE_ERROR_INIT: Final = BaseException.__init__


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


@dataclass(frozen=True, slots=True)
class _Definition:
    owner: object = field(repr=False)
    name: str
    function: FunctionType = field(repr=False)
    code: CodeType = field(repr=False)
    namespace: dict[str, object] = field(repr=False)
    bindings: tuple[tuple[str, object], ...] = field(repr=False)

    @classmethod
    def of(cls, owner: object, name: str) -> _Definition:
        function: object = inspect.getattr_static(owner, name, _ABSENT)
        if type(function) is not FunctionType:
            raise _SourceHeldError
        fn = function
        namespace = fn.__globals__
        return cls(
            owner,
            name,
            fn,
            fn.__code__,
            namespace,
            tuple((key, namespace.get(key, _ABSENT)) for key in fn.__code__.co_names),
        )

    def check(self) -> None:
        if (
            inspect.getattr_static(self.owner, self.name, _ABSENT) is not self.function
            or self.function.__code__ is not self.code
            or self.function.__globals__ is not self.namespace
            or any(self.namespace.get(key, _ABSENT) is not value for key, value in self.bindings)
        ):
            raise _SourceHeldError


# This raw declaring capsule never calls the verifier it authenticates. The
# ASGI importer retains this table binding only after this module is complete.
_HTTP_DEFINITION_ORIGIN: Final = (
    _Definition,
    type.__getattribute__(_Definition, "__mro__"),
    tuple(type.__getattribute__(_Definition, "__dict__").items()),
    _Definition.check,
    _Definition.check.__code__,
    _Definition.check.__globals__,
    tuple(
        (key, _Definition.check.__globals__.get(key, _ABSENT))
        for key in _Definition.check.__code__.co_names
    ),
    _Definition.check.__closure__,
)


_OPERATIONS: Final = MappingProxyType(
    {
        name: _Definition.of(_CUSTODY, name)
        for name in ("lookup", "check_csrf", "pair", "rotate_csrf", "revoke", "_active")
    }
)
_GRAMMAR: Final = (
    _Definition.of(_POLICY, "__init__"),
    _Definition.of(_POLICY, "__post_init__"),
    _Definition.of(_FACTS, "__init__"),
    _Definition.of(_FACTS, "__post_init__"),
    _Definition.of(retained, "check_request"),
    *(
        _Definition.of(retained, name)
        for name in (
            "_host_with_port",
            "_clients",
            "_value_ok",
            "_fields_well_formed",
            "_method_allowed",
            "_origin_matches",
            "_media_type",
            "_csrf_refusal",
            "_write_refusal",
            "_first_refusal",
            "_expected_csrf",
        )
    ),
    _Definition.of(retained.RequestDecision, "__init__"),
    _Definition.of(retained.RequestDecision, "__post_init__"),
    *(
        _Definition.of(device_policy, name)
        for name in (
            "device_status",
            "_policy",
            "_elapsed",
            "_natural",
        )
    ),
    _Definition.of(retained, "response_headers"),
    _Definition.of(prelude, "write_prelude"),
    _Definition.of(prelude, "_native_write_facts"),
    _Definition.of(device_policy, "device_cookie_from_header"),
    _Definition.of(device_policy, "set_cookie_header"),
)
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
        if type(custody) is not _CUSTODY or type(policy) is not retained.PortalRequestPolicy:
            raise _SourceHeldError
        for definition in (*_GRAMMAR, *_OPERATIONS.values()):
            definition.check()
        if retained.PortalRequestPolicy is not _POLICY or retained.RequestFacts is not _FACTS:
            raise _SourceHeldError
        if (
            CustodyHeldError is not _HTTP_STATIC_ERRORS[-1][0]
            or type(CustodyHeldError) is not type
            or _NATIVE_ERROR_BASE is not RuntimeError
            or _NATIVE_ERROR_NEW is not RuntimeError.__new__
            or _NATIVE_ERROR_INIT is not BaseException.__init__
            or type.__getattribute__(CustodyHeldError, "__mro__")
            != (CustodyHeldError, RuntimeError, Exception, BaseException, object)
            or any(
                name in type.__getattribute__(CustodyHeldError, "__dict__")
                for name in ("__new__", "__init__")
            )
        ):
            raise _SourceHeldError
        static_held = _NATIVE_ERROR_NEW(CustodyHeldError, "PORTAL_STATIC_SOURCE_HELD")
        _NATIVE_ERROR_INIT(static_held, "PORTAL_STATIC_SOURCE_HELD")
        try:
            native_policy = _POLICY(policy.host, policy.allowed_clients)
        except (ValueError, TypeError):
            raise _SourceHeldError from None
        self._custody = self._original_custody = custody
        self._policy = self._original_policy = native_policy
        self._policy_values = (native_policy.host, native_policy.allowed_clients)
        self._events: deque[SecurityEvent] = deque(maxlen=_EVENT_BACKLOG)
        self._dropped_events = 0
        self._check()

    def _check(self) -> None:
        if (
            type(self) is not PortalSecurity
            or DeviceCustody is not _CUSTODY
            or retained.PortalRequestPolicy is not _POLICY
            or retained.RequestFacts is not _FACTS
            or self._custody is not self._original_custody
            or type(self._custody) is not _CUSTODY
            or self._policy is not self._original_policy
            or (self._policy.host, self._policy.allowed_clients) != self._policy_values
        ):
            raise _SourceHeldError
        for definition in (*_GRAMMAR, *_OPERATIONS.values()):
            definition.check()
        if any(
            inspect.getattr_static(self._custody, name, _ABSENT) is not definition.function
            for name, definition in _OPERATIONS.items()
        ):
            raise _SourceHeldError

    def events(self) -> tuple[SecurityEvent, ...]:
        """Redacted pending records; the future HTTP owner must publish/drain them."""
        return tuple(self._events)

    def drain_events(self) -> tuple[SecurityEvent, ...]:
        values = self.events()
        self._events.clear()
        return values

    @property
    def dropped_events(self) -> int:
        return self._dropped_events

    def _refuse(self, code: RefusalCode) -> NoReturn:
        event = SecurityEvent(code, _status(code))
        if len(self._events) == _EVENT_BACKLOG:
            self._dropped_events += 1
        self._events.append(event)
        raise AdmissionRefusedError(event)

    def _metadata(self, facts: retained.RequestFacts, method: WriteMethod) -> None:
        try:
            self._check()
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        partial = prelude.write_prelude(facts, self._policy, method)
        if partial.stage is PreludeStage.REJECT:
            self._refuse(partial.reason)
        try:
            self._check()
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)

    def _call(self, name: str, *arguments: object) -> object:
        self._check()
        try:
            result = _OPERATIONS[name].function(self._custody, *arguments)
        except BaseException as primary:
            try:
                self._check()
            except _EXPECTED_SOURCE:
                BaseException.add_note(primary, "PORTAL_ADMISSION_POSTCHECK_HELD")
            raise
        self._check()
        return result

    def _cookie(self, header: object) -> str:
        try:
            token = device_policy.device_cookie_from_header(header)
        except device_policy.DeviceCookieError:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        if self._call("lookup", token) is None:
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
        if self._call("check_csrf", token, facts.csrf) is not True:
            self._refuse(retained.RequestRefusal.CSRF_MISMATCH)
        if self._call("lookup", token) is None:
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
        self._check()
        if type(facts) is not _FACTS or facts.kind is not retained.RequestKind.HEALTHZ:
            self._refuse(retained.RequestRefusal.MALFORMED)
        try:
            native = _FACTS(**{item.name: getattr(facts, item.name) for item in fields(_FACTS)})
        except (TypeError, ValueError):
            self._refuse(retained.RequestRefusal.MALFORMED)
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)
        self._check()

    @contextmanager
    def healthz(self, facts: retained.RequestFacts) -> Iterator[None]:
        """Fresh public watchdog metadata only; no cookie, CSRF or activity."""
        factory, code, namespace, bindings, closure = _HTTP_HEALTH_FACTORY
        if (
            factory is not _health_scope
            or factory.__code__ is not code
            or factory.__globals__ is not namespace
            or factory.__closure__ is not closure
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise CustodyHeldError("PORTAL_HEALTH_SOURCE_HELD")
        current, hold = factory(self, facts)
        try:
            current()
        except _EXPECTED_SOURCE:
            hold()
        try:
            yield None
        except AdmissionRefusedError:
            raise
        except BaseException as primary:
            try:
                current()
            except AdmissionRefusedError:
                BaseException.add_note(primary, "PORTAL_HEALTH_POSTCHECK_REFUSED")
            except _EXPECTED_SOURCE:
                try:
                    hold()
                except (AdmissionRefusedError, CustodyHeldError):
                    BaseException.add_note(primary, "PORTAL_HEALTH_POSTCHECK_HELD")
            raise
        try:
            current()
        except _EXPECTED_SOURCE:
            hold()

    def _static_error_current(self) -> CustodyHeldError:
        """A fresh operation-local error; no owner retains request traceback history."""
        if type(self) is not PortalSecurity:
            raise _SourceHeldError
        error_class: object = _HTTP_STATIC_ERRORS[-1][0]
        if (
            type(error_class) is not type
            or _NATIVE_ERROR_BASE is not RuntimeError
            or _NATIVE_ERROR_NEW is not RuntimeError.__new__
            or _NATIVE_ERROR_INIT is not BaseException.__init__
            or type.__getattribute__(error_class, "__mro__")
            != (error_class, RuntimeError, Exception, BaseException, object)
        ):
            raise _SourceHeldError
        # Native allocation never dispatches a mutable subclass constructor. Class
        # storage is inspected only after an independent typed error exists.
        held_error = _NATIVE_ERROR_NEW(
            cast("type[CustodyHeldError]", error_class), "PORTAL_STATIC_SOURCE_HELD"
        )
        _NATIVE_ERROR_INIT(held_error, "PORTAL_STATIC_SOURCE_HELD")
        if CustodyHeldError is not error_class or any(
            name in type.__getattribute__(error_class, "__dict__")
            for name in ("__new__", "__init__")
        ):
            raise held_error
        return held_error

    def _static_current(self, facts: retained.RequestFacts) -> None:
        self._check()
        if type(facts) is not _FACTS or facts.kind is not retained.RequestKind.STATIC:
            self._refuse(retained.RequestRefusal.MALFORMED)
        try:
            native = _FACTS(**{item.name: getattr(facts, item.name) for item in fields(_FACTS)})
        except (TypeError, ValueError):
            self._refuse(retained.RequestRefusal.MALFORMED)
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)
        self._check()

    @contextmanager
    def static(self, facts: retained.RequestFacts) -> Iterator[None]:
        """Original STATIC metadata on both sides of one actual consumption."""
        _HTTP_STATIC_ERROR_CURRENT.check()
        held_error = _HTTP_STATIC_ERROR_CURRENT.function(self)
        guard, code, namespace, bindings, closure = _HTTP_STATIC_GUARD
        if (
            guard is not _static_scope
            or guard.__code__ is not code
            or guard.__globals__ is not namespace
            or guard.__closure__ is not closure
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise held_error
        try:
            guard(self, facts, held_error)
        except _EXPECTED_SOURCE:
            raise held_error from None
        try:
            yield None
        except BaseException as primary:
            try:
                if (
                    guard is not _static_scope
                    or guard.__code__ is not code
                    or guard.__globals__ is not namespace
                    or guard.__closure__ is not closure
                    or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
                ):
                    raise held_error
                guard(self, facts, held_error)
            except (AdmissionRefusedError, *_EXPECTED_SOURCE):
                BaseException.add_note(primary, "PORTAL_STATIC_POSTCHECK_REFUSED_OR_HELD")
            raise
        if (
            guard is not _static_scope
            or guard.__code__ is not code
            or guard.__globals__ is not namespace
            or guard.__closure__ is not closure
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise held_error
        try:
            guard(self, facts, held_error)
        except _EXPECTED_SOURCE:
            raise held_error from None

    def _read_current(self, facts: retained.RequestFacts, cookie: object) -> None:
        self._check()
        for owner, name, function, code, bindings in _READ_SOURCES:
            if (
                inspect.getattr_static(owner, name, _ABSENT) is not function
                or function.__code__ is not code
                or any(
                    function.__globals__.get(key, _ABSENT) is not value for key, value in bindings
                )
                or (
                    owner is PortalSecurity
                    and inspect.getattr_static(self, name, _ABSENT) is not function
                )
            ):
                raise _SourceHeldError
        if type(facts) is not _FACTS or facts.kind is not retained.RequestKind.READ:
            self._refuse(retained.RequestRefusal.MALFORMED)
        try:
            native = _FACTS(**{item.name: getattr(facts, item.name) for item in fields(_FACTS)})
        except (TypeError, ValueError):
            self._refuse(retained.RequestRefusal.MALFORMED)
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
        self._check()
        for owner, name, function, code, bindings, closure, contents in _STREAM_SOURCES:
            if (
                inspect.getattr_static(owner, name, _ABSENT) is not function
                or function.__code__ is not code
                or function.__closure__ is not closure
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), contents, strict=True)
                )
                or any(
                    function.__globals__.get(key, _ABSENT) is not value for key, value in bindings
                )
                or (
                    owner is PortalSecurity
                    and inspect.getattr_static(self, name, _ABSENT) is not function
                )
            ):
                raise _SourceHeldError
        if type(facts) is not _FACTS or facts.kind is not retained.RequestKind.STREAM:
            self._refuse(retained.RequestRefusal.MALFORMED)
        try:
            native = _FACTS(**{item.name: getattr(facts, item.name) for item in fields(_FACTS)})
        except (TypeError, ValueError):
            self._refuse(retained.RequestRefusal.MALFORMED)
        decision = retained.check_request(native, self._policy, None)
        if decision.reason is not None:
            self._refuse(decision.reason)
        if native.method != "GET":
            self._refuse(retained.RequestRefusal.METHOD)
        if native.sec_fetch_site is not None and native.sec_fetch_site != retained.SAME_ORIGIN:
            self._refuse(retained.RequestRefusal.SEC_FETCH_SITE)
        if native.origin is not None and not retained._origin_matches(  # noqa: SLF001 -- Original pinned policy helper.
            native.origin,
            self._policy.host,
        ):
            self._refuse(retained.RequestRefusal.ORIGIN)
        self._cookie(cookie)

    @contextmanager
    def paired_stream(self, facts: retained.RequestFacts, cookie: object) -> Iterator[None]:
        """Current stream/send scope; no CSRF, activity write or reusable grant."""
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
        if self._call("lookup", token) is None:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        if self._call("check_csrf", token, csrf) is not True:
            self._refuse(retained.RequestRefusal.CSRF_MISMATCH)
        self._check()
        reply = PrivateDeviceReply(
            csrf,
            device_policy.set_cookie_header(token) if include_cookie else None,
            retained.response_headers(retained.ResponseKind.API),
        )
        self._check()
        if self._call("lookup", token) is None:
            self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
        if self._call("check_csrf", token, csrf) is not True:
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
            credentials = self._call("pair", values["code"])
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
            csrf = self._call("rotate_csrf", token)
            if type(csrf) is not str:
                self._refuse(retained.RequestRefusal.CSRF_UNPAIRED)
            self._metadata(facts, WriteMethod.POST)
            return self._private(token, csrf, include_cookie=False)
        except _EXPECTED_SOURCE:
            self._refuse(AdmissionReason.OWNER_HELD)
        raise AssertionError("unreachable")

    def revoke_device(
        self,
        facts: retained.RequestFacts,
        cookie: object,
        method: WriteMethod,
        digest: str,
    ) -> bool:
        """Ordinary CSRF-protected effect, never reachable through initial pair or rotation."""
        with self.paired_write(facts, cookie, method):
            try:
                changed = self._call("revoke", digest)
                if type(changed) is not bool:
                    raise _SourceHeldError
            except _EXPECTED_SOURCE:
                self._refuse(AdmissionReason.OWNER_HELD)
        return changed


def _static_scope(
    security: PortalSecurity, facts: retained.RequestFacts, held_error: CustodyHeldError
) -> None:
    """Authenticate only original STATIC delegates before invoking the current check."""
    for error_class, original_mro, bindings in _HTTP_STATIC_ERRORS:
        actual_mro = type.__getattribute__(error_class, "__mro__")
        namespace = type.__getattribute__(error_class, "__dict__")
        if (
            len(actual_mro) != len(original_mro)
            or any(
                actual is not original
                for actual, original in zip(actual_mro, original_mro, strict=True)
            )
            or len(namespace) != len(bindings)
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise held_error
    for definition, closure, contents in _HTTP_STATIC_PATH:
        function = definition.function
        namespace = definition.namespace
        original = (
            namespace.get(definition.name, _ABSENT)
            if definition.owner is None
            else inspect.getattr_static(definition.owner, definition.name, _ABSENT)
        )
        if (
            original is not function
            or function.__code__ is not definition.code
            or function.__globals__ is not namespace
            or any(namespace.get(key, _ABSENT) is not value for key, value in definition.bindings)
            or (
                definition.owner is PortalSecurity
                and inspect.getattr_static(security, definition.name, _ABSENT) is not function
            )
            or function.__closure__ is not closure
        ):
            raise held_error
        cells = function.__closure__ or ()
        try:
            authentic = len(cells) == len(contents) and all(
                cell.cell_contents is value for cell, value in zip(cells, contents, strict=True)
            )
        except ValueError:
            authentic = False
        if not authentic:
            raise held_error
    _HTTP_STATIC_CURRENT.function(security, facts)


def _health_scope(
    security: PortalSecurity, facts: retained.RequestFacts
) -> tuple[Callable[[], None], Callable[[], NoReturn]]:
    """Retain this request's finite source verifier before any protected await."""
    origins = _HTTP_HEALTH_PATH
    error_origins = _HTTP_HEALTH_ERRORS
    original_type = PortalSecurity
    static = inspect.getattr_static
    missing = _ABSENT
    held_error = CustodyHeldError("PORTAL_HEALTH_SOURCE_HELD")
    held_reason = AdmissionReason.OWNER_HELD
    current_definition = origins[0][0]
    refusal_definition = origins[2][0]

    def errors_authentic() -> bool:
        for error_class, original_mro, bindings in error_origins:
            actual_mro = type.__getattribute__(error_class, "__mro__")
            current = type.__getattribute__(error_class, "__dict__")
            if (
                len(actual_mro) != len(original_mro)
                or any(
                    actual is not original
                    for actual, original in zip(actual_mro, original_mro, strict=True)
                )
                or len(current) != len(bindings)
                or any(current.get(key, missing) is not value for key, value in bindings)
            ):
                return False
        return True

    def authentic(definition: _Definition, closure: object, contents: tuple[object, ...]) -> bool:
        function = definition.function
        namespace = definition.namespace
        original = (
            namespace.get(definition.name, missing)
            if definition.owner is None
            else static(definition.owner, definition.name, missing)
        )
        if (
            original is not function
            or function.__code__ is not definition.code
            or function.__globals__ is not namespace
            or any(namespace.get(key, missing) is not value for key, value in definition.bindings)
            or (
                definition.owner is original_type
                and static(security, definition.name, missing) is not function
            )
        ):
            return False
        actual_closure = function.__closure__
        if actual_closure is not closure:
            return False
        cells = actual_closure or ()
        try:
            return len(cells) == len(contents) and all(
                cell.cell_contents is value for cell, value in zip(cells, contents, strict=True)
            )
        except ValueError:
            return False

    def hold() -> NoReturn:
        if not errors_authentic() or not all(authentic(*origin) for origin in origins[2:]):
            raise held_error
        refusal_definition.function(security, held_reason)
        raise held_error

    def current() -> None:
        if not errors_authentic() or not all(authentic(*origin) for origin in origins):
            raise held_error
        current_definition.function(security, facts)

    return current, hold


# Original READ operations are declared here, not adopted from a later binding.
# Excluding this capsule's own name avoids a self-reference during initialization.
_READ_SOURCES: Final = tuple(
    (
        owner,
        name,
        function,
        function.__code__,
        tuple(
            (key, function.__globals__.get(key, _ABSENT))
            for key in function.__code__.co_names
            if key != "_READ_SOURCES"
        ),
    )
    for owner, name in (
        (PortalSecurity, "_read_current"),
        (PortalSecurity, "paired_read"),
        (PortalSecurity.paired_read, "__wrapped__"),
    )
    for function in (cast("FunctionType", inspect.getattr_static(owner, name)),)
)

_STREAM_SOURCES: Final = tuple(
    (
        owner,
        name,
        function,
        function.__code__,
        tuple(
            (key, function.__globals__.get(key, _ABSENT))
            for key in function.__code__.co_names
            if key != "_STREAM_SOURCES"
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for owner, name in (
        (PortalSecurity, "_stream_current"),
        (PortalSecurity, "paired_stream"),
        (PortalSecurity.paired_stream, "__wrapped__"),
    )
    for function in (cast("FunctionType", inspect.getattr_static(owner, name)),)
)


# Finite directly consumed HTTP parser/delegate origins. Old WRITE/bootstrap
# methods stay byte-exact; the native adapter checks these before consuming them.
_HTTP_HEALTH_CURRENT: Final = _Definition.of(PortalSecurity, "_health_current")
_HTTP_HEALTH_ERRORS: Final = tuple(
    (
        error_class,
        type.__getattribute__(error_class, "__mro__"),
        tuple(type.__getattribute__(error_class, "__dict__").items()),
    )
    for error_class in (SecurityEvent, AdmissionRefusedError, _SourceHeldError)
)
_HTTP_HEALTH_PATH: Final = tuple(
    (
        definition,
        definition.function.__closure__,
        tuple(cell.cell_contents for cell in definition.function.__closure__ or ()),
    )
    for definition in (
        _HTTP_HEALTH_CURRENT,
        _Definition.of(PortalSecurity, "_check"),
        _Definition.of(PortalSecurity, "_refuse"),
        _Definition.of(_Definition, "check"),
        _Definition(
            None,
            "_status",
            cast("FunctionType", _status),
            _status.__code__,
            _status.__globals__,
            tuple(
                (key, _status.__globals__.get(key, _ABSENT)) for key in _status.__code__.co_names
            ),
        ),
        _Definition.of(SecurityEvent, "__init__"),
        _Definition.of(AdmissionRefusedError, "__init__"),
        _Definition.of(_SourceHeldError, "__init__"),
    )
)
_HTTP_HEALTH_FACTORY: Final = (
    _health_scope,
    _health_scope.__code__,
    _health_scope.__globals__,
    tuple(
        (key, _health_scope.__globals__.get(key, _ABSENT))
        for key in _health_scope.__code__.co_names
    ),
    _health_scope.__closure__,
)
_HTTP_STATIC_CURRENT: Final = _Definition.of(PortalSecurity, "_static_current")
_HTTP_STATIC_ERRORS: Final = tuple(
    (
        error_class,
        type.__getattribute__(error_class, "__mro__"),
        tuple(type.__getattribute__(error_class, "__dict__").items()),
    )
    for error_class in (SecurityEvent, AdmissionRefusedError, _SourceHeldError, CustodyHeldError)
)
_HTTP_STATIC_ERROR_CURRENT: Final = _Definition.of(PortalSecurity, "_static_error_current")
_HTTP_STATIC_GENERATOR: Final = _Definition.of(PortalSecurity.static, "__wrapped__").function
_HTTP_STATIC_PATH: Final = tuple(
    (
        definition,
        definition.function.__closure__,
        tuple(cell.cell_contents for cell in definition.function.__closure__ or ()),
    )
    for definition in (
        _HTTP_STATIC_CURRENT,
        _Definition.of(PortalSecurity, "_check"),
        _Definition.of(PortalSecurity, "_refuse"),
        _Definition.of(_Definition, "check"),
        _Definition(
            None,
            "_status",
            cast("FunctionType", _status),
            _status.__code__,
            _status.__globals__,
            tuple(
                (key, _status.__globals__.get(key, _ABSENT)) for key in _status.__code__.co_names
            ),
        ),
        _Definition.of(SecurityEvent, "__init__"),
        _Definition.of(AdmissionRefusedError, "__init__"),
        _Definition.of(_SourceHeldError, "__init__"),
        _Definition.of(PortalSecurity, "static"),
        # Only the cyclic table name is excluded here. The complete original
        # body/global binding is independently captured below and by app._SOURCES
        # after module import; HTTP checks it before STATIC entry and after awaits.
        _Definition(
            PortalSecurity.static,
            "__wrapped__",
            _HTTP_STATIC_GENERATOR,
            _HTTP_STATIC_GENERATOR.__code__,
            _HTTP_STATIC_GENERATOR.__globals__,
            tuple(
                (key, _HTTP_STATIC_GENERATOR.__globals__.get(key, _ABSENT))
                for key in _HTTP_STATIC_GENERATOR.__code__.co_names
                if key != "_HTTP_STATIC_GUARD"
            ),
        ),
        _HTTP_STATIC_ERROR_CURRENT,
    )
)
_HTTP_STATIC_GUARD: Final = (
    _static_scope,
    _static_scope.__code__,
    _static_scope.__globals__,
    tuple(
        (key, _static_scope.__globals__.get(key, _ABSENT))
        for key in _static_scope.__code__.co_names
    ),
    _static_scope.__closure__,
)
_HTTP_METHOD_SOURCES: Final = tuple(
    _Definition.of(PortalSecurity, name)
    for name in (
        "_check",
        "_metadata",
        "_read_body",
        "_ordinary",
        "_cookie",
        "_call",
        "paired_write",
        "_stream_current",
        "paired_stream",
        "_health_current",
        "healthz",
        "_static_current",
        "static",
        "_static_error_current",
    )
)
_HTTP_WRITE_BODY: Final = _Definition.of(PortalSecurity.paired_write, "__wrapped__")
_HTTP_WRITE_CLOSURE: Final = PortalSecurity.paired_write.__closure__
_HTTP_HEALTH_BODY: Final = _Definition.of(PortalSecurity.healthz, "__wrapped__")
_HTTP_HEALTH_CLOSURE: Final = PortalSecurity.healthz.__closure__
_HTTP_STATIC_BODY: Final = _Definition.of(PortalSecurity.static, "__wrapped__")
_HTTP_STATIC_CLOSURE: Final = PortalSecurity.static.__closure__
_HTTP_STREAM_BODY: Final = _Definition.of(PortalSecurity.paired_stream, "__wrapped__")
_HTTP_STREAM_CLOSURE: Final = PortalSecurity.paired_stream.__closure__
_HTTP_JSON_SOURCES: Final = tuple(
    (
        name,
        function,
        function.__code__,
        tuple((key, function.__globals__.get(key, _ABSENT)) for key in function.__code__.co_names),
    )
    for name, source in (("_body", _body), ("_pairs", _pairs), ("_constant", _constant))
    for function in (cast("FunctionType", source),)
)
_HTTP_JSON_LOADS: Final = _Definition.of(json, "loads")
_HTTP_HEADERS: Final = _Definition.of(retained, "response_headers")


def http_source_declarations() -> None:
    """Reject changed finite metadata/body sources; this grants no admission."""
    try:
        for definition in _HTTP_METHOD_SOURCES:
            definition.check()
        _HTTP_STREAM_BODY.check()
        if (
            PortalSecurity.paired_stream.__closure__ is not _HTTP_STREAM_CLOSURE
            or _HTTP_STREAM_CLOSURE is None
            or len(_HTTP_STREAM_CLOSURE) != 1
            or _HTTP_STREAM_CLOSURE[0].cell_contents is not _HTTP_STREAM_BODY.function
        ):
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
        _HTTP_WRITE_BODY.check()
        if (
            PortalSecurity.paired_write.__closure__ is not _HTTP_WRITE_CLOSURE
            or _HTTP_WRITE_CLOSURE is None
            or len(_HTTP_WRITE_CLOSURE) != 1
        ):
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
        try:
            write_body = _HTTP_WRITE_CLOSURE[0].cell_contents
        except ValueError as error:
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD") from error
        if write_body is not _HTTP_WRITE_BODY.function:
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
        _HTTP_HEALTH_BODY.check()
        if (
            PortalSecurity.healthz.__closure__ is not _HTTP_HEALTH_CLOSURE
            or _HTTP_HEALTH_CLOSURE is None
            or len(_HTTP_HEALTH_CLOSURE) != 1
        ):
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
        try:
            health_body = _HTTP_HEALTH_CLOSURE[0].cell_contents
        except ValueError as error:
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD") from error
        if health_body is not _HTTP_HEALTH_BODY.function:
            raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
        for name, function, code, bindings in _HTTP_JSON_SOURCES:
            if (
                function.__globals__.get(name, _ABSENT) is not function
                or function.__code__ is not code
                or any(
                    function.__globals__.get(key, _ABSENT) is not value for key, value in bindings
                )
            ):
                raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
        _HTTP_JSON_LOADS.check()
        _HTTP_HEADERS.check()
    except _SourceHeldError:
        raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD") from None


def http_source_check(security: PortalSecurity) -> None:
    """Same actual owner/delegates, not a cached paired or metadata verdict."""
    owner: object
    verifier: object
    owner, mro, class_bindings, verifier, code, namespace, bindings, closure = (
        _HTTP_DEFINITION_ORIGIN
    )
    # Native/raw inspection precedes every dynamic _Definition.check lookup.
    # Complete class storage also retains native instance method lookup, while
    # the finite actual receivers reject instance-level check shadows.
    if (
        _Definition is not owner
        or type(owner) is not type
        or type(verifier) is not FunctionType
        or type.__getattribute__(owner, "__mro__") is not mro
        or len(type.__getattribute__(owner, "__dict__")) != len(class_bindings)
        or any(
            type.__getattribute__(owner, "__dict__").get(key, _ABSENT) is not value
            for key, value in class_bindings
        )
        or inspect.getattr_static(owner, "check", _ABSENT) is not verifier
        or verifier.__code__ is not code
        or verifier.__globals__ is not namespace
        or verifier.__closure__ is not closure
        or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        or any(
            type(definition) is not owner
            or inspect.getattr_static(definition, "check", _ABSENT) is not verifier
            for definition in (
                _HTTP_STATIC_ERROR_CURRENT,
                *_HTTP_METHOD_SOURCES,
                _HTTP_WRITE_BODY,
                _HTTP_STREAM_BODY,
                _HTTP_HEALTH_BODY,
                _HTTP_STATIC_BODY,
                _HTTP_JSON_LOADS,
                _HTTP_HEADERS,
                *_GRAMMAR,
                *_OPERATIONS.values(),
            )
        )
    ):
        # A verifier cannot attest to its own first invocation. This source-only
        # refusal uses the independent native error boundary, never that verifier
        # or a mutable error constructor/header callback.
        error_class: object = _HTTP_STATIC_ERRORS[-1][0]
        if (
            type(error_class) is not type
            or _NATIVE_ERROR_BASE is not RuntimeError
            or _NATIVE_ERROR_NEW is not RuntimeError.__new__
            or _NATIVE_ERROR_INIT is not BaseException.__init__
            or type.__getattribute__(error_class, "__mro__")
            != (error_class, RuntimeError, Exception, BaseException, object)
        ):
            raise _SourceHeldError
        held_error = _NATIVE_ERROR_NEW(
            cast("type[CustodyHeldError]", error_class), "PORTAL_HTTP_VERIFIER_SOURCE_HELD"
        )
        _NATIVE_ERROR_INIT(held_error, "PORTAL_HTTP_VERIFIER_SOURCE_HELD")
        raise held_error
    _HTTP_STATIC_ERROR_CURRENT.check()
    _HTTP_STATIC_ERROR_CURRENT.function(security)
    http_source_declarations()
    _HTTP_STATIC_BODY.check()
    if (
        PortalSecurity.static.__closure__ is not _HTTP_STATIC_CLOSURE
        or _HTTP_STATIC_CLOSURE is None
        or len(_HTTP_STATIC_CLOSURE) != 1
    ):
        raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
    try:
        static_body = _HTTP_STATIC_CLOSURE[0].cell_contents
    except ValueError as error:
        raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD") from error
    if static_body is not _HTTP_STATIC_BODY.function:
        raise CustodyHeldError("PORTAL_HTTP_DECLARATIONS_HELD")
    if type(security) is not PortalSecurity or any(
        inspect.getattr_static(security, definition.name, _ABSENT) is not definition.function
        for definition in _HTTP_METHOD_SOURCES
    ):
        raise CustodyHeldError("PORTAL_HTTP_DELEGATE_HELD")
    try:
        _HTTP_METHOD_SOURCES[0].function(security)
    except _SourceHeldError:
        raise CustodyHeldError("PORTAL_HTTP_OWNER_HELD") from None
