"""The Bybit adapter: V5 USDT linear perpetuals (listing segment BYBIT_LINEAR, venue BYBIT).

Owner document: the multi-venue plan of 2026-10-16, .cache/mv-design/PLAN.md (sections 4.2 and
4.6, tasks MV7, MV9, MV13, MV17, MV19 and MV22) and its evidence .cache/mv-design/bybit-v5.
Filled in: the multi-venue build. The task MV0 creates this package with its docstring only; the
public read side (MV7), the signing and key reads (MV9) and the announcements reader (MV13) fill
it first. Its write side (MV17) exists only behind the venue licence of its verifier row.
Step 1b adds nothing here unless the phase above names Phase 1.

Bounds that hold before the first line of code: tests/architecture/rules/scope_mv.py lists this
package (``MV_PACKAGES``) with NO grant (``MV_GRANTS`` is empty), so every network import, host,
order name or private path in it is a scope finding; the import contracts AR-D-06-SEAM-MV and
AR-D-06-WS-MV keep HTTP and WebSocket libraries out of it, and AR-MV-INDEP keeps the three venue
adapters independent of one another.
"""
