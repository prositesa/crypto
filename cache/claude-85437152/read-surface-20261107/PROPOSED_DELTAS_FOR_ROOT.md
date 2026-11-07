# Proposed deltas for Root (excluded files), from claude/p5-read-surface (2026-11-07)

Claude 85437152 did NOT edit any of these files. Each delta is optional for this branch's own
tests (all pass with the base bytes); each is what the read surface needs to be served in
production. Source of truth for the new APIs: src/trader/sys/service/admin_reads.py,
native_risk_reads.py, admin_composition.py on claude/p5-read-surface.

## 1. src/trader/sys/service/app.py (UID production factory owner): bind the integrity observer

Reason: PR83 review MINOR. A tampered audit chain / materialized row seen by an admin read now
reaches `StoreAdminReads(integrity=...)`, but production composition passes no observer, so the
event is still only an UNAVAILABLE reply. The observer runs on the event loop and gets a closed
verb string (never error text). Logging is the minimum; voiding LIVE on it (P5 AMENDMENT 3
"a DB or audit failure") is Root's decision on the control owner.

Root's stack (129..142) already changes AdminServerFactory to `(store, *, settings=None)` and
calls `compose_admin(self._store, authority=authority)`. On that stack the delta is:

```diff
--- a/src/trader/sys/service/admin_composition.py   (Root stack version)
+++ b/src/trader/sys/service/admin_composition.py
@@ class AdminServerFactory:
-    def __init__(self, store: ExecutionStoreRuntime, *, settings: Settings | None = None) -> None:
+    def __init__(
+        self,
+        store: ExecutionStoreRuntime,
+        *,
+        settings: Settings | None = None,
+        integrity: IntegrityObserver | None = None,
+    ) -> None:
         if type(store) is not ExecutionStoreRuntime:
             raise ValueError("Admin server factory needs the actual execution Store runtime")
-        self._store, self._settings = store, settings
+        self._store, self._settings, self._integrity = store, settings, integrity
@@
-            admin = compose_admin(self._store, authority=authority)
+            admin = compose_admin(self._store, authority=authority, integrity=self._integrity)
```
```diff
--- a/src/trader/sys/service/app.py
+++ b/src/trader/sys/service/app.py
@@ def production_ports(settings: Settings, descriptor: KeyDescriptor, log: JsonLog) -> ServicePorts:
-        server_factory=AdminServerFactory(store),
+        server_factory=AdminServerFactory(
+            store,
+            integrity=lambda verb: log.emit("admin_read", state="INTEGRITY_FAILED", verb=verb),
+        ),
```
(Merge note: admin_composition.py is in Claude's lease; the train resolves its add/add of the
SafetyRuntime factory body from Root's stack with compose_admin's new keyword arguments here.)

## 2. src/trader/sys/service/app.py: risk.status needs the actual DurableRiskPublication

Reason: risk.status is served only from `compose_admin(store, publication=<the actual
DurableRiskPublication of this same Store>)` (NativeRiskReads checks the writer/clock/binding
identities). Production composes no DurableRiskPublication yet; whoever composes it in the
service (P6 OMS/financial owner) passes the SAME object to the admin factory, e.g.
`AdminServerFactory(store, ..., publication=durable)` -> `compose_admin(..., publication=...)`.
No delta can be written before that owner exists; nothing is fabricated meanwhile
(risk.status stays UNAVAILABLE, tested by test_composition_never_invents_authority_or_financial_state).

## 3. src/trader/store/repos/risk_publication.py: NO change needed

PR87 added `observe_head(timeout_ms=...)` here (a writer job with a caller wait whose timed-out
reads stayed queued on the single writer: review minor 3). The read surface no longer needs it:
NativeRiskReads compares the newest risk_publication row in the reader's own mode=ro snapshot.
Recommendation: do not adopt PR87's observe_head delta.

## 4. Optional, src/trader/risk/durable_repository.py (Codex PR134 lease, not Root-excluded)

NativeRiskReads reads `DurableRiskRepository._publication/_root/_digest` (same pair as the
private `_capture_published`) with a bounded `acquire(timeout=...)`, because every public read
(`read`, `financial_digest`) waits on the plain Lock without a bound while a commit holds it
across a writer round trip. A public bounded twin would remove the private access:

```diff
+    def capture_published_within(
+        self, timeout_s: float
+    ) -> tuple[_Root, str] | None:
+        """The published root and its digest, or None when the lock is busy past timeout_s."""
+        if not self._publication.acquire(timeout=timeout_s):
+            return None
+        try:
+            return self._root, self._digest
+        finally:
+            self._publication.release()
```

## 5. Note for Root's AuthorityState (stack 129..142, authority.py)

Root's stack makes `live_authorized`/`lva`/`venue_authorized` take `_lifetime_lock` (RLock),
which `go_live`/`restore`/`mint_venue` hold across the audit write (a writer round trip).
`live.status` reads `live_authorized` on the event loop: if a grant ever runs on another
thread, a live.status read waits on that lock for the whole audit write. Today grants run on
the same loop, so this is a note, not a finding.
