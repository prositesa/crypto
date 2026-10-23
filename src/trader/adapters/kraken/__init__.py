"""The Kraken adapter: Kraken Derivatives multi-collateral linear perpetuals settled in USD
(listing segment KRAKEN_PF, venue KRAKEN).

Owner document: the Kraken plan of 2026-10-16, .cache/kr-design/PLAN.md (sections 4.1, 4.2, 4.6
and 4.7, tasks KR6, KR7, KR11, KR16, KR17 and KR19) and its evidence under .cache/kr-design.
Filled in: the Kraken build. The task KR0 creates this package with its docstring only; the
public read side (KR6), the key, account and preference reads (KR7) and the announcements reader
(KR11) fill it first. Its trade face (KR16) and private stream (KR17) exist only behind the venue
licence of its drill row.
Step 1b adds nothing here unless the phase above names Phase 1.

Bounds that hold before the first line of code: tests/architecture/rules/scope_kr.py lists this
package (``KR_PACKAGES``) with NO grant for it (the only rows of ``KR_GRANTS`` are task KR4's two
redaction rows in the transport's scrub.py), so every network import, Kraken host, order name,
private feed or unlisted Kraken path in it is a scope finding (the default-deny
rule ``kraken_path_denied`` of tests/architecture/rules/scope.py); the import contracts
AR-D-06-SEAM-KR and AR-D-06-WS-KR keep HTTP and WebSocket libraries out of it, AR-MV-INDEP keeps
the four venue adapters independent of one another, and AR-SB-03 keeps signing out of it (the
HMAC-SHA512 signer lives in the safe box).
"""
