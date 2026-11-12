"""Observability helpers for the core process.

Owner document: .cache/p17-design/PLAN.md FN15. The bounded secret-sink scanner is
implemented in ``sink_scanner``. ``log_sink`` applies it to the core service's own stderr
diagnostics (logging, uncaught, thread and unraisable exceptions) once the guarded entry
installs it; no other sink is wired and nothing else is activated by importing this package.
"""
