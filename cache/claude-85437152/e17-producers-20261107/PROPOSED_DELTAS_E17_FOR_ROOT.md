# Proposed deltas for Root/UID: E17 AdminServerFactory control-owner input (not applied)

From: Claude 85437152, branch `claude/p5-e17-producers` (base `origin/claude/train-20261107b` 9b2e9134d).
Date: 2026-11-07. Status: PROPOSED. Nothing below is in any source file of this branch; Root/UID decide
and apply it in their own hunks (decision F1).
Canonical path: `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/e17-producers-20261107/PROPOSED_DELTAS_E17_FOR_ROOT.md`.
It replaces the earlier E17 deltas that targeted PR142 `AdminServerFactory(store, *, settings)` and UID 6f43d1e13.
It is NOT `PROPOSED_DELTAS_FOR_ROOT.md` in the same folder: that path holds the MV21 staged-registry deltas
D1-D6 and must stay untouched.

Target (binding F1): the CURRENT UID aggregate `90e048aa999e61818fc2269681e9accf257ea5b2`
(`origin/codex/p5-live-runtime-inputs`), file `src/trader/sys/service/admin_composition.py`,
sha256 `8300de58f9969e07c9efad902d017b9013e5ee8ebbcb013aef4e0d66269b2140`, 429 lines. Its
settings/bootstrap/Safety/native paths (`_AdminLifetime`, `bind_lifetime`, `require_execution_safety`,
`reap`, the non-bootstrap `__call__`) are preserved; every delta below only adds.

## What the branch delivers (usable as-is by these deltas)

```python
# trader.sys.control.actions (F6 release)
class ControlDesk:
    @property
    def authority(self) -> AuthorityState: ...      # identity read only, no setter, no I/O

# trader.sys.service.admin_composition
@dataclass(frozen=True, slots=True, kw_only=True)
class AdminControls:
    desk: ControlDesk | None = None          # exact type
    resumer: RiskResumer | None = None       # async resume_human
    limits: LimitsWriter | None = None       # async set_limit
    recon: ReconResolver | None = None       # sync resolve
    run_id: Callable[[], str] | None = None  # callable

def compose_admin(store, *, authority=None, publication=None, integrity=None,
                  controls: AdminControls | None = None) -> AdminApi
# controls not exact -> ValueError("Admin composition needs exact AdminControls")
# controls.desk set and (authority is None or controls.desk.authority is not authority)
#   -> AdminApiError("ADMIN_DESK_AUTHORITY_MISMATCH"), before any Store I/O
```

Merge note: the branch's `compose_admin` hunk (UID lines 51-81) is the only overlap; the UID aggregate
did not change that function. The import blocks need a trivial union (`inspect`; `dataclass` is
imported by both, add `replace`; `AdminApiError`, `LimitsWriter`, `ReconResolver`, `RiskResumer` from
`trader.admin.api.api`; `ControlDesk` from `trader.sys.control.actions`).

## Delta 1: `_AdminLifetime.__init__` (UID lines 103-122): one field

```python
        self._controls: AdminControls | None = None
```

## Delta 2: `_AdminLifetime.require_execution_authority` (new, after `require_execution_safety`)

```python
    async def require_execution_authority(self) -> AuthorityState:
        """The SAME AuthorityState the retained worker captured in open_safety.

        Metadata only: it never reads safety.control.authority (that may block) and never on
        the Core loop; pending/error/absent cannot release a desk.
        """
        await asyncio.shield(self._startup)
        if not self._current():
            raise SafetyLifetimeRevokedError("ADMIN_SAFETY_LIFETIME_REVOKED")
        snapshot = self._safety
        if snapshot is None:
            raise RuntimeInputsPendingError("NATIVE_SAFETY_OWNER_UNAVAILABLE")
        return snapshot.authority
```

## Delta 3: `_AdminLifetime.bind_controls` (new): one-shot, complete snapshot replacement

```python
    async def bind_controls(self, controls: AdminControls) -> None:
        """Recompose ONE complete snapshot with the actual effect owners on the SAME authority.

        Never mutates a served AdminPorts; a late or stale result is never published.
        """
        if self._controls is not None:
            raise AdminApiError("ADMIN_CONTROLS_ALREADY_BOUND")
        self._controls = controls  # consumed even when the bind below refuses: no second bind
        await asyncio.shield(self._startup)
        if not self._current():
            raise SafetyLifetimeRevokedError("ADMIN_SAFETY_LIFETIME_REVOKED")
        snapshot = self._safety
        authority = None if snapshot is None else snapshot.authority
        if controls.desk is not None:
            if authority is None:
                # Absent authority (no existing Safety state): ONLY the desk is dropped;
                # STOP LIVE stays UNAVAILABLE, the other owners are still bound.
                controls = replace(controls, desk=None)
            elif controls.desk.authority is not authority:
                # A desk on another AuthorityState is a wiring error: refuse loudly.
                raise AdminApiError("ADMIN_DESK_AUTHORITY_MISMATCH")
        publication = self._publication

        def recompose() -> AdminApi:
            return compose_admin(
                self._store,
                authority=authority,
                publication=publication,
                integrity=self.integrity_failed,
                controls=controls,
            )

        api = await self._native(recompose)
        if type(api) is not AdminApi:
            raise TypeError("ADMIN_NATIVE_SNAPSHOT_REQUIRED")
        if not self._current() or self._safety is not snapshot:
            return  # withdrawn, retired or replaced meanwhile: no late stale publication
        if snapshot is not None:
            self._safety = _SafetySnapshot(snapshot.owner, snapshot.authority, api)
        self._api = api
```

Why this shape: the authority identity check runs on the loop before any job and reads only the
worker-captured `_SafetySnapshot.authority` and the new `ControlDesk.authority` property (identity, no
I/O); `compose_admin` (with its `core_writer` probe) runs as one retained native job exactly like
`initial_snapshot`/`open_safety`; `_current()` keeps holding after the swap because the owner and
authority are the same objects; `_retire` still voids `snapshot.authority`.

## Delta 4: `AdminServerFactory` (UID lines 324-429): one field and two forwarding methods

```python
    # __init__, after self._lifetime:
        self._controls_bound = False

    async def require_execution_authority(
        self, bootstrap: ProductionExecutionBootstrap
    ) -> AuthorityState:
        if self._bootstrap is not bootstrap or self._lifetime is None:
            raise TypeError("ADMIN_EXECUTION_LIFETIME_CHANGED")
        return await self._lifetime.require_execution_authority()

    async def bind_controls(
        self, bootstrap: ProductionExecutionBootstrap, controls: AdminControls
    ) -> None:
        """Bind the actual effect owners ONCE to the bootstrap lifetime. Grants nothing."""
        if type(controls) is not AdminControls:
            raise ValueError("Admin server factory needs exact AdminControls")
        if self._bootstrap is not bootstrap or self._lifetime is None:
            raise TypeError("ADMIN_EXECUTION_LIFETIME_CHANGED")
        if self._controls_bound:
            raise AdminApiError("ADMIN_CONTROLS_ALREADY_BOUND")
        self._controls_bound = True
        await self._lifetime.bind_controls(controls)
```

The non-bootstrap `__call__` path (settings only) is unchanged and binds no controls: its AuthorityState
is created inside `__call__`, so no desk built before it can be on that authority. The earlier
`_admitted` proposal that silently dropped a desk on a DIFFERENT authority is withdrawn, and with it
`ADMIN_CONTROLS_AFTER_COMPOSITION_REFUSED` (the bind is a late whole-snapshot recompose, not a
pre-composition input).

## Consumer order (UID app)

```python
safety = await factory.require_execution_safety(bootstrap)          # existing
# ... execution start; the native Orders constructor runs off the loop BEFORE the paired loan
authority = await factory.require_execution_authority(bootstrap)    # worker-captured snapshot
desk = ControlDesk(authority=authority, entry_gate=..., safebox=..., procedures=...)  # no I/O
await factory.bind_controls(
    bootstrap, AdminControls(desk=desk, run_id=..., resumer=..., limits=..., recon=...)
)
```

`safety.control.authority` is never fetched on the Core loop (F6 precision, Root 12:02). Equivalent
alternative: build the ControlDesk inside a retained native job from `safety.control.authority`; the
bind's identity check against `_SafetySnapshot.authority` then proves it is the same object.

Owners that do not exist in src today (design F6; none is built by these deltas): a `resume_human`
adapter over `ResumeDriver.resume(..., actor=ResumeActor.HUMAN)`, a `(book, venue) -> Recon.resolve()`
map, the limits writer (the one E17 config verb, still to be agreed), and a run-id source. Each stays
`None` (verbs UNAVAILABLE, no audit row) until genuine.

## Tests to add with the deltas (UID file `tests/unit/service/test_admin_composition.py`)

1. `bind_controls` twice -> `ADMIN_CONTROLS_ALREADY_BOUND`; wrong bootstrap / no lifetime ->
   `ADMIN_EXECUTION_LIFETIME_CHANGED`; non-exact controls -> ValueError.
2. Desk on the snapshot authority (from `require_execution_authority`): `live.stop` DONE and that
   AuthorityState voided; the previously served AdminApi object is not mutated (its ports still `None`).
3. Desk on ANOTHER AuthorityState -> `ADMIN_DESK_AUTHORITY_MISMATCH` raised at bind; served api
   unchanged; no compose job started.
4. Absent Safety state (`_safety is None`): the bind drops only the desk, a bound recon still reaches
   its port after its audit row, `live.stop` UNAVAILABLE.
5. Withdrawal (`integrity_failed`) or retirement while the recompose job runs: nothing published.
6. A spy on `ControlRuntime.authority` records no read on the loop thread during
   `require_execution_authority` and `bind_controls`.
