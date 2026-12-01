"""Core-owned private read projection; deliberately unhooked from Admin/wire/HTTP.

Reads use the same actual runtime/files/journal/Clock owners. No read activates,
refreshes, cancels, dispatches or installs. All readiness and unavailable identity/
model-catalogue facts remain explicit unknowns.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, cast
from urllib.parse import urlsplit

from trader.agent.brain.accounts import AccountBook, AccountRow, Activation
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import ProviderBook
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError, SignInView
from trader.config.brain_keys import MODEL_KEYS
from trader.sys.service.brain_admin import SettingsFile, SettingsRefusedError
from trader_domain.brain_catalog import TERMS_REGISTER_VERSION, recheck_due, terms_of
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
from trader_domain.brain_status import book_display
from trader_domain.brain_wire import SIGNIN_FINAL_STATES, SignInState
from trader_domain.clock import utc_datetime_from_ns

if TYPE_CHECKING:
    from trader_domain.brain_records import ProviderStateRecord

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
            _require(
                condition=type(self._journal) is BrainJournal
                and files._journal is self._journal  # noqa: SLF001 -- Composition: the settings file shares the runtime journal.
                and self._journal._clock is self._clock  # noqa: SLF001 -- Composition: the journal uses the runtime clock.
            )
            self._check()
        except _KNOWN_SOURCE_REFUSALS:
            raise PrivateProjectionRefusedError from None

    def _check(self) -> None:
        _require(condition=self._runtime.available)
        self._files.check()
        settings, models = SettingsFile.preview(self._files, self._files.values)
        _require(
            condition=self._runtime.settings == settings and self._runtime._models == models  # noqa: SLF001 -- Compare the actual configured runtime values.
        )

    def _now(self) -> int:
        result: object = self._clock.now_utc_ns()
        _require(condition=type(result) is int and 0 <= result <= 2**63 - 1)
        return cast("int", result)

    def _stamp(self) -> tuple[object, ...]:
        self._check()
        return (
            self._files.generation,
            self._files.current_digest,
            self._files.record_hash,
            self._files.storage_revision,
            self._journal.tip,
            self._runtime.settings,
            tuple(self._runtime._specs.items()),  # noqa: SLF001 -- Immutable provider values in the coherent read stamp.
        )

    def _signin(self, query: PortalRead) -> SignInView | None:
        if query.session_id is None:
            return None
        self._check()
        try:
            view: object = self._runtime.signin_view(query.session_id)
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
        spec = self._runtime._specs.get(view.provider_id)  # noqa: SLF001 -- Same runtime installation catalogue.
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
    def signin_display(signin: PortalSignIn | None) -> PortalSignIn | None:
        """Additive private displays show challenge material only while WAITING_USER."""
        if signin is None or signin.state is SignInState.WAITING_USER:
            return signin
        return PortalSignIn.model_validate(
            {
                **{name: getattr(signin, name) for name in PortalSignIn.model_fields},
                "url": None,
                "user_code": None,
                "needs_paste": False,
            },
            strict=True,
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

    def read_snapshot(self, query: PortalRead) -> tuple[BrainPortalView, PortalLastState | None]:
        """The v2 display and provider-wide state share one original coherent builder."""
        if type(query) is not PortalRead:
            raise PrivateProjectionRefusedError
        try:
            query = PortalRead.model_validate(
                {name: getattr(query, name) for name in PortalRead.model_fields}, strict=True
            )
            return self._build(query, include_provider_state=True)
        except _KNOWN_SOURCE_REFUSALS:
            raise PrivateProjectionRefusedError from None

    def _read(self, query: PortalRead) -> BrainPortalView:
        return self._build(query, include_provider_state=False)[0]

    def _build(
        self, query: PortalRead, *, include_provider_state: bool
    ) -> tuple[BrainPortalView, PortalLastState | None]:
        stamp = self._stamp()
        if query.expected_journal_tip is not None:
            _require(condition=query.expected_journal_tip == self._journal.tip)
        if query.expected_settings_generation is not None:
            _require(condition=query.expected_settings_generation == self._files.generation)
        started = self._now()
        self._check()
        book = AccountBook.of(self._journal)
        states = ProviderBook(self._journal)
        provider_state = (
            _state(states.state_record(query.provider_id, None)) if include_provider_state else None
        )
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
        now = self._now()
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
            signin=(
                self.signin_display(self._challenge(signin, now))
                if include_provider_state
                else self._challenge(signin, now)
            ),
        )
        private_view_bytes(view)
        _require(condition=self._stamp() == stamp and self._signin(query) == signin)
        return view, provider_state
