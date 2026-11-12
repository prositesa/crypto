"""Observability and secret-sink helpers for the core process (Phase 18 FN15, FN17, FN20).

Owner document: .cache/p17-design/PLAN.md FN15, FN17 and FN20. The modules:

- ``sink_scanner``: the bounded scanner and redactor of secret-SHAPED text.
- ``log_sink``: applies the scanner to the core service's own stderr diagnostics (logging,
  uncaught, thread and unraisable exceptions) once the guarded entry installs it.
- ``byte_sweep``: finds REGISTERED canary values, raw and transformed, in bytes, files and trees.
- ``proc_sweep``: sweeps /proc/<pid>/cmdline and environ for canaries and secret-shaped text.
- ``prompt_guard``: the fail-closed prompt predicate built on the scanner (not wired).
- ``untrusted_text``: strips hidden characters from untrusted text and lints card text.

Importing this package, or any of these modules, activates nothing: no sink is installed, no
hook replaced and no store, process or prompt swept. ``log_sink`` acts only when the guarded
entry calls its installer; every other module is a detector or a pure function its caller runs.
"""
