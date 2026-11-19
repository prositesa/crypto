"""Core-owned private read projection; deliberately unhooked from Admin/wire/HTTP.

Reads use the same actual runtime/files/journal/Clock and original defining
operations. No read activates, refreshes, cancels, dispatches or installs. All
readiness and unavailable identity/model-catalogue facts remain explicit unknowns.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from types import CodeType, FunctionType, GetSetDescriptorType, MethodType
from typing import TYPE_CHECKING, Final, cast
from urllib.parse import urlsplit

from trader.agent.brain.accounts import AccountBook, AccountRow, Activation
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import ProviderBook
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError, SignInView
from trader.config.brain_keys import MODEL_KEYS
from trader.sys.service.brain_admin import SettingsFile, SettingsRefusedError
from trader_domain.brain_catalog import TERMS_REGISTER_VERSION, ProviderId, recheck_due, terms_of
from trader_domain.brain_portal_view import (
    BrainPortalView,
    PortalAccount,
    PortalActivation,
    PortalLastState,
    PortalModels,
    PortalRead,
    PortalSettingsIdentity,
    PortalSignIn,
    PortalTerms,
    PrivateProjectionRefusedError,
    private_view_bytes,
)
from trader_domain.brain_specs import ProviderSpec
from trader_domain.brain_status import book_display
from trader_domain.brain_wire import SIGNIN_FINAL_STATES
from trader_domain.clock import utc_datetime_from_ns

if TYPE_CHECKING:
    from trader_domain.brain_records import ProviderStateRecord

_ABSENT: Final = object()
_KNOWN_SOURCE_REFUSALS: Final = (
    OSError,
    JournalBrokenError,
    SettingsRefusedError,
    RuntimeRefusedError,
    ValueError,
    TypeError,
)


def _require(*, condition: bool) -> None:
    if not condition:
        raise PrivateProjectionRefusedError


@dataclass(frozen=True, slots=True)
class _Definition:
    kind: type[object] = field(repr=False)
    name: str
    raw: object = field(repr=False)
    function: FunctionType = field(repr=False)
    code: CodeType = field(repr=False)
    namespace: dict[str, object] = field(repr=False)
    bindings: tuple[tuple[str, object], ...] = field(repr=False)

    @classmethod
    def of(cls, kind: type[object], name: str) -> _Definition:
        raw: object = inspect.getattr_static(kind, name, _ABSENT)
        function: object = raw
        if isinstance(raw, property):
            function = raw.fget
        elif isinstance(raw, classmethod):
            function = raw.__func__
        if type(function) is not FunctionType:
            raise PrivateProjectionRefusedError
        namespace = function.__globals__
        return cls(
            kind,
            name,
            raw,
            function,
            function.__code__,
            namespace,
            tuple((name, namespace.get(name, _ABSENT)) for name in function.__code__.co_names),
        )

    def check(self) -> None:
        _require(
            condition=inspect.getattr_static(self.kind, self.name, _ABSENT) is self.raw
            and self.function.__code__ is self.code
            and self.function.__globals__ is self.namespace
            and all(self.namespace.get(name, _ABSENT) is value for name, value in self.bindings)
        )


_DEFINITIONS: Final = tuple(
    _Definition.of(kind, name)
    for kind, names in (
        (BrainRuntime, ("signin_view", "available")),
        (
            SettingsFile,
            (
                "check",
                "effective_values",
                "preview",
                "values",
                "generation",
                "current_digest",
                "record_hash",
                "storage_revision",
            ),
        ),
        (BrainJournal, ("replay", "tip")),
        (
            AccountBook,
            ("__init__", "of", "accounts", "account", "current", "waiting", "_at", "digest"),
        ),
        (ProviderBook, ("__init__", "rebuild", "_healthy", "state_record")),
    )
    for name in names
)


@dataclass(frozen=True, slots=True)
class _ClockOperation:
    owner: object = field(repr=False)
    operation: MethodType = field(repr=False)
    definition: _Definition = field(repr=False)

    @classmethod
    def of(cls, clock: object) -> _ClockOperation:
        operation: object = getattr(clock, "now_utc_ns", _ABSENT)
        _require(condition=type(operation) is MethodType)
        bound = cast("MethodType", operation)
        definition = _Definition.of(type(clock), "now_utc_ns")
        _require(condition=bound.__self__ is clock and bound.__func__ is definition.function)
        return cls(clock, bound, definition)

    def check(self, clock: object) -> None:
        self.definition.check()
        _require(condition=clock is self.owner)
        bound: object = getattr(clock, "now_utc_ns", _ABSENT)
        _require(
            condition=clock is self.owner
            and type(bound) is MethodType
            and bound.__self__ is self.owner
            and bound.__func__ is self.definition.function
        )

    def read(self) -> int:
        self.check(self.owner)
        try:
            result: object = self.operation()
        except BaseException as primary:
            try:
                self.check(self.owner)
            except PrivateProjectionRefusedError:
                BaseException.add_note(primary, "PRIVATE_SOURCE_POSTCHECK_REFUSED")
            raise
        self.check(self.owner)
        _require(condition=type(result) is int and 0 <= result <= 2**63 - 1)
        return cast("int", result)


def _owner_field(owner: object, name: str) -> object:
    """Read native owner storage, without a caller DTO or attribute interceptor."""
    descriptor: object = inspect.getattr_static(owner, "__dict__", _ABSENT)
    if type(descriptor) is not GetSetDescriptorType:
        raise PrivateProjectionRefusedError
    raw: object = descriptor.__get__(owner, type(owner))
    _require(condition=type(raw) is dict)
    return cast("dict[str, object]", raw).get(name, _ABSENT)


def _specs(runtime: BrainRuntime) -> dict[ProviderId, ProviderSpec]:
    raw = _owner_field(runtime, "_specs")
    _require(condition=type(raw) is dict)
    values = cast("dict[object, object]", raw)
    _require(
        condition=all(
            type(provider) is ProviderId and type(spec) is ProviderSpec
            for provider, spec in values.items()
        )
    )
    return cast("dict[ProviderId, ProviderSpec]", values)


def _activation(row: Activation | None) -> PortalActivation | None:
    if row is None:
        return None
    return PortalActivation(
        account_id=row.account_id,
        reason=row.reason,
        recorded_utc_ns=row.recorded_utc_ns,
        activation_generation=row.generation,
        effective_utc_ns=row.effective_utc_ns,
    )


def _state(row: ProviderStateRecord | None) -> PortalLastState | None:
    if row is None:
        return None
    return PortalLastState(
        state=row.state,
        display=book_display(row.state),
        at_utc_ns=row.at_utc_ns,
        cause=row.cause,
        until_utc_ns=row.until_utc_ns,
        disabled_reason=row.disabled_reason,
    )


def _account(row: AccountRow, state: ProviderStateRecord | None, now: int) -> PortalAccount:
    _require(condition=row.added_utc_ns <= now and (state is None or state.at_utc_ns <= now))
    record = None if row.plan is None else terms_of(row.provider_id, row.plan)
    terms = PortalTerms(
        register_version=TERMS_REGISTER_VERSION,
        status=row.terms_status if record is None else record.status,
        reason=None if record is None else record.reason,
        source=None if record is None else record.source,
        checked_utc=None if record is None else record.checked_utc,
        warn=None if record is None else recheck_due(record, utc_datetime_from_ns(now).date()),
        recheck_note=None if record is None else record.recheck_note,
    )
    return PortalAccount(
        provider_id=row.provider_id,
        account_id=row.account_id,
        plan=row.plan,
        added_utc_ns=row.added_utc_ns,
        removed_utc_ns=row.removed_utc_ns,
        terms=terms,
        last_state=_state(state),
    )


class BrainPortalProjection:
    """Read-only original-owner producer; construction authenticates no IPC caller."""

    def __init__(self, runtime: BrainRuntime, files: SettingsFile) -> None:
        try:
            _require(condition=type(runtime) is BrainRuntime and type(files) is SettingsFile)
            self._runtime, self._files = runtime, files
            self._journal, self._clock = runtime.journal, runtime.clock
            _require(condition=type(self._journal) is BrainJournal)
            self._clock_operation = _ClockOperation.of(self._clock)
            for definition in _DEFINITIONS:
                definition.check()
            signin: object = runtime.signin_view
            check: object = files.check
            _require(condition=type(signin) is MethodType and type(check) is MethodType)
            self._signin_operation = cast("MethodType", signin)
            self._files_check = cast("MethodType", check)
            self._check()
        except _KNOWN_SOURCE_REFUSALS:
            raise PrivateProjectionRefusedError from None

    def _check(self) -> None:
        for definition in _DEFINITIONS:
            definition.check()
        _require(
            condition=type(self._runtime) is BrainRuntime
            and type(self._files) is SettingsFile
            and type(self._journal) is BrainJournal
            and self._runtime.journal is self._journal
            and self._runtime.clock is self._clock
            and _owner_field(self._files, "_journal") is self._journal
            and _owner_field(self._journal, "_clock") is self._clock
            and self._runtime.available
            and self._signin_operation.__self__ is self._runtime
            and self._signin_operation.__func__ is BrainRuntime.signin_view
            and self._files_check.__self__ is self._files
            and self._files_check.__func__ is SettingsFile.check
        )
        self._clock_operation.check(self._clock)
        bound: object = self._runtime.signin_view
        _require(
            condition=type(bound) is MethodType
            and bound.__self__ is self._runtime
            and bound.__func__ is self._signin_operation.__func__
        )
        self._files_check()
        settings, models = SettingsFile.preview(self._files, self._files.values)
        _require(
            condition=self._runtime.settings == settings
            and _owner_field(self._runtime, "_models") == models
        )

    def _stamp(self) -> tuple[object, ...]:
        self._check()
        return (
            self._files.generation,
            self._files.current_digest,
            self._files.record_hash,
            self._files.storage_revision,
            self._journal.tip,
            id(self._runtime.settings),
            tuple((provider, id(spec)) for provider, spec in _specs(self._runtime).items()),
        )

    def _signin(self, query: PortalRead) -> SignInView | None:
        if query.session_id is None:
            return None
        self._check()
        try:
            view: object = self._signin_operation(query.session_id)
        except BaseException as primary:
            try:
                self._check()
            except _KNOWN_SOURCE_REFUSALS:
                BaseException.add_note(primary, "PRIVATE_SOURCE_POSTCHECK_REFUSED")
            raise
        self._check()
        if type(view) is not SignInView:
            raise PrivateProjectionRefusedError
        _require(
            condition=view.provider_id is query.provider_id
            and view.account_id == query.account_id
            and view.session_id == query.session_id
        )
        return view

    def _challenge(self, view: SignInView | None, now: int) -> PortalSignIn | None:
        if view is None:
            return None
        spec = _specs(self._runtime).get(view.provider_id)
        if spec is None:
            raise PrivateProjectionRefusedError
        _require(condition=view.url is None or urlsplit(view.url).hostname in spec.login_url_hosts)
        expired = view.expires_utc_ns is not None and now >= view.expires_utc_ns
        clear = expired or view.state in SIGNIN_FINAL_STATES
        return PortalSignIn(
            provider_id=view.provider_id,
            account_id=view.account_id,
            session_id=view.session_id,
            state=view.state,
            url=None if clear else view.url,
            user_code=None if clear else view.user_code,
            needs_paste=False if clear else view.needs_paste,
            expires_utc_ns=view.expires_utc_ns,
            challenge_expired=expired,
        )

    @staticmethod
    def _page(
        book: AccountBook, query: PortalRead
    ) -> tuple[tuple[AccountRow, ...], int, str | None]:
        rows = tuple(sorted(book.accounts(query.provider_id), key=lambda row: row.account_id))
        total = len(rows)
        if query.account_id is not None:
            rows = tuple(row for row in rows if row.account_id == query.account_id)
            _require(condition=len(rows) == 1)
        if query.after_account_id is not None:
            ids = tuple(row.account_id for row in rows)
            _require(condition=query.after_account_id in ids)
            rows = rows[ids.index(query.after_account_id) + 1 :]
        page = rows[: query.page_size]
        return page, total, page[-1].account_id if len(rows) > len(page) else None

    def read(self, query: PortalRead) -> BrainPortalView:
        """One coherent bounded read; no caller-supplied observation is accepted."""
        if type(query) is not PortalRead:
            raise PrivateProjectionRefusedError
        try:
            query = PortalRead.model_validate(
                {name: getattr(query, name) for name in PortalRead.model_fields}, strict=True
            )
            return self._read(query)
        except _KNOWN_SOURCE_REFUSALS:
            raise PrivateProjectionRefusedError from None

    def _read(self, query: PortalRead) -> BrainPortalView:
        stamp = self._stamp()
        if query.expected_journal_tip is not None:
            _require(condition=query.expected_journal_tip == self._journal.tip)
        if query.expected_settings_generation is not None:
            _require(condition=query.expected_settings_generation == self._files.generation)
        started = self._clock_operation.read()
        self._check()
        book = AccountBook.of(self._journal)
        states = ProviderBook(self._journal)
        page, total, cursor = self._page(book, query)
        values = SettingsFile.effective_values(self._files, self._files.values)
        models = {
            role: values.get(MODEL_KEYS[query.provider_id, role].name)
            if (query.provider_id, role) in MODEL_KEYS
            else None
            for role in ("forecaster", "advisor", "final")
        }
        signin = self._signin(query)
        if signin is not None:
            _require(condition=all(row.removed_utc_ns is None for row in page))
        now = self._clock_operation.read()
        _require(condition=now >= started)
        _require(condition=self._stamp() == stamp and self._signin(query) == signin)
        view = BrainPortalView(
            as_of_utc_ns=now,
            provider_id=query.provider_id,
            settings=PortalSettingsIdentity(
                generation=self._files.generation,
                sha256=self._files.current_digest,
                record_hash=self._files.record_hash,
                storage_revision=self._files.storage_revision,
            ),
            journal_tip=self._journal.tip,
            accounts_sha256=book.digest(),
            active=_activation(book.current(query.provider_id, now)),
            pending=_activation(book.waiting(query.provider_id, now)),
            models=PortalModels.model_validate(models, strict=True),
            accounts=tuple(
                _account(row, states.state_record(query.provider_id, row.account_id), now)
                for row in page
            ),
            total_accounts=total,
            next_after_account_id=cursor,
            signin=self._challenge(signin, now),
        )
        private_view_bytes(view)
        _require(condition=self._stamp() == stamp and self._signin(query) == signin)
        return view


# Declared by the actual loaded producer, before any constructor or Admin bind.
# This finite capsule covers only the two direct module-owned field producers;
# it does not recursively qualify their dependencies or authenticate a caller.
_FIELD_SOURCES: Final = tuple(
    (
        name,
        function,
        function.__code__,
        function.__globals__,
        tuple((key, function.__globals__.get(key)) for key in function.__code__.co_names),
    )
    for name, source in (("_activation", _activation), ("_account", _account))
    for function in (cast("FunctionType", source),)
)
