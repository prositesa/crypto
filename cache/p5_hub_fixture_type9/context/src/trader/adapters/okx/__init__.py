"""The OKX adapter: V5 USDT-margined swaps (listing segment OKX_SWAP, venue OKX).

Owner document: the multi-venue plan of 2026-10-16, .cache/mv-design/PLAN.md (sections 4.2 and
4.6, tasks MV8, MV10, MV13, MV18, MV19 and MV22) and its evidence .cache/mv-design/okx-v5.
Filled in: the multi-venue build. The task MV0 creates this package with its docstring only; the
public read side (MV8), the signing and key reads (MV10) and the announcements reader (MV13) fill
it first. Its write side (MV18) exists only behind the venue licence of its verifier row.
Step 1b adds nothing here unless the phase above names Phase 1.

Bounds that hold before the first line of code: tests/architecture/rules/scope_mv.py lists this
package (``MV_PACKAGES``) with NO grant (``MV_GRANTS`` is empty), so every network import, host,
order name or private path in it is a scope finding; the import contracts AR-D-06-SEAM-MV and
AR-D-06-WS-MV keep HTTP and WebSocket libraries out of it, and AR-MV-INDEP keeps the three venue
adapters independent of one another.
"""
