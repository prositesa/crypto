"""The scope table of the Kraken build (.cache/kr-design/PLAN.md, task KR0).

The Kraken plan adds Kraken Derivatives as the fourth venue beside Binance, Bybit and OKX (the
user's decision of 2026-10-16, docs/spec/readme-answers.md row "Kraken added as a fourth exchange,
the same as the others"). It uses the mechanism of tests/architecture/rules/scope.py once more:
``KR_PACKAGES`` names the package that may hold code from now on, and ``KR_GRANTS`` names, one by
one, the scope findings that a task of the plan owns. The table started EMPTY: task KR0 created the
package with its docstring only, and no task may add a row it does not name (plan section 5.1,
law 11). Every grant names an existing file, the rule and the exact finding text, and its
``document`` field cites ".cache/kr-design" (tests/architecture/test_tripwires.py).

``PINNED_KR_RESTRICTED`` is the exact list, as (path, rule, detail), of the rows of a restricted
rule (SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM) that the plan grants, in the
order of ``KR_GRANTS``. The Kraken write paths, the private stream and the key reads come with the
tasks that own them (KR7, KR16, KR17 and KR19), each with its own exact rows. The multi-venue table
(scope_mv.py) is not touched by this plan.

SCOPE-STREAM rows (KR AMENDMENT 2026-10-23, docs/spec/readme-answers.md "Kraken in the SAFE BOX
wire and the KR0 decisions approved"): the raw tripwire of tests/architecture/test_tripwires.py
(``test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it``) looks at
the SCOPE-STREAM findings BEFORE any grant, so an ordinary grant cannot hide one. A Kraken task
that must name a piece of the private side therefore adds its row to ``KR_GRANTS`` AND pins it in
``PINNED_KR_STREAM``; the raw tripwire exempts exactly the rows that ``pinned_kraken_stream_grants``
returns: rows of ``KR_GRANTS`` itself (the same objects, checked by identity), of rule SCOPE-STREAM,
whose (path, rule, detail) is pinned. A copy of a row, a row of another table or a row that is not
pinned exempts nothing. Each pinned row owns exactly ONE finding of its file (a second use of the
literal there is new code that the tripwire reports), and no other table holds a SCOPE-STREAM row
(tests/unit/boundary/test_scope_kr_rule.py, review of KR4).

Task KR4 (the transport and stream seam rows for Kraken) adds the first two rows: the scrubber of
the transport names the challenge fields of a Kraken private WebSocket subscription
(``original_challenge`` and ``signed_challenge``) so that their values never reach a log line or a
fault text. It is redaction only; nothing subscribes, signs or sends them.
"""

from tests.architecture.rules.scope import Grant

KR_PLAN = ".cache/kr-design/PLAN.md"
"""The owner document every grant of this table cites."""

KR_PACKAGES = frozenset({"trader.adapters.kraken"})
"""The package whose docstring names the Kraken plan and that may therefore hold code."""

STREAM_RULE = "SCOPE-STREAM"
"""The rule whose grants the raw tripwire honours only through ``PINNED_KR_STREAM``."""

_SCRUB = "src/trader/adapters/base/transport/scrub.py"
_KR4 = f"{KR_PLAN} task KR4 (scrub of the Kraken private WebSocket fields); KR AMENDMENT 2026-10-23"
_KR4_REASON = (
    "redaction only: the transport scrubber removes the value of this Kraken private WebSocket "
    "field from every log line and fault text; nothing subscribes, signs or sends it"
)
_KR4_ORIGINAL_CHALLENGE = Grant(
    _SCRUB, STREAM_RULE, "literal 'original_challenge'", _KR4, _KR4_REASON
)
_KR4_SIGNED_CHALLENGE = Grant(_SCRUB, STREAM_RULE, "literal 'signed_challenge'", _KR4, _KR4_REASON)

KR_GRANTS: tuple[Grant, ...] = (_KR4_ORIGINAL_CHALLENGE, _KR4_SIGNED_CHALLENGE)
"""The scope findings the Kraken tasks own, one exact row each. Empty after task KR0; task KR4
added the two SCOPE-STREAM rows of the scrubber."""

PINNED_KR_RESTRICTED: tuple[tuple[str, str, str], ...] = (
    (_SCRUB, STREAM_RULE, "literal 'original_challenge'"),
    (_SCRUB, STREAM_RULE, "literal 'signed_challenge'"),
)
"""The restricted-rule rows of ``KR_GRANTS``, as (path, rule, detail), in order. Empty after task
KR0; task KR4 added the two SCOPE-STREAM rows of the scrubber."""

PINNED_KR_STREAM: tuple[tuple[str, str, str], ...] = (
    (_SCRUB, STREAM_RULE, "literal 'original_challenge'"),
    (_SCRUB, STREAM_RULE, "literal 'signed_challenge'"),
)
"""The SCOPE-STREAM rows of ``KR_GRANTS`` that the raw tripwire may exempt, as (path, rule,
detail), in the order of ``KR_GRANTS`` (KR AMENDMENT 2026-10-23). Task KR4: the two challenge
fields that the scrubber redacts."""


def pinned_kraken_stream_grants(
    grants: tuple[Grant, ...] = KR_GRANTS,
    pinned: tuple[tuple[str, str, str], ...] = PINNED_KR_STREAM,
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """The grants the raw SCOPE-STREAM tripwire exempts: the rows of ``table`` (default: every
    row of ``grants``) that are, BY IDENTITY, rows of ``grants``, whose rule is SCOPE-STREAM and
    whose (path, rule, detail) is in ``pinned``. Anything else in ``table`` is left out, so it
    exempts nothing and the tripwire reports its finding."""
    rows = grants if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in grants)
        and grant.rule == STREAM_RULE
        and (grant.path, grant.rule, grant.detail) in pinned
    )
