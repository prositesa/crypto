"""The scope table of the multi-venue build (.cache/mv-design/PLAN.md, task MV0).

The multi-venue plan builds the Bybit and OKX adapters beside the Binance one (the user's decision
of 2026-10-16, docs/spec/readme-answers.md row "All three exchanges built now"). It uses the
mechanism of tests/architecture/rules/scope.py once more: ``MV_PACKAGES`` names the two packages
that may hold code from now on, and ``MV_GRANTS`` names, one by one, the scope findings that a task
of the plan owns. The table starts EMPTY: task MV0 creates both packages with their docstring only,
and no task may add a row it does not name (plan section 5.1, law 9). Every grant names an existing
file, the rule and the exact finding text, and its ``document`` field cites ".cache/mv-design"
(tests/architecture/test_tripwires.py).

``PINNED_MV_RESTRICTED`` is the exact list, as (path, rule, detail), of the rows of a restricted
rule (SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM) that the plan grants, in the
order of ``MV_GRANTS``. It is empty: the venue write paths, the private streams and the sealed
intake come with the tasks that own them (MV17 to MV23), each with its own exact rows.
"""

from tests.architecture.rules.scope import Grant

MV_PLAN = ".cache/mv-design/PLAN.md"
"""The owner document every grant of this table cites."""

MV_PACKAGES = frozenset({"trader.adapters.bybit", "trader.adapters.okx", "trader.sys.venues"})
"""The packages whose docstring names the multi-venue plan and that may therefore hold code (task
MV21 opened trader.sys.venues: its plan section 4.2 row "trader/sys/venues/")."""

_KEY_HELP_LINKS = "src/trader_domain/key_help_links.py"
_MV3 = f"{MV_PLAN} task MV3 (VENUE_LINKS, U-15)"
_MV3_MANAGE = (
    "his API-management page (readme row 'Per-exchange trading switches': a direct link), as an "
    "official page states it; shown on the venue card as text and an anchor; never fetched, never "
    "signed, never taken from data (read on 2026-10-23)"
)
_MV3_HELP = (
    "a pinned official help page shown on the venue card as text and an anchor; never fetched, "
    "never signed, never taken from data (read on 2026-10-23)"
)

_BYBIT_SETTINGS = "src/trader/adapters/bybit/settings.py"
_MV7 = f"{MV_PLAN} task MV7 (settings.py: the ONLY SCOPE-URL grants of the Bybit read adapter)"
_MV7_REASON = (
    "a production origin of the Bybit public read adapter (DOC v5/guide, v5/ws/connect): unsigned "
    "public GETs and public topics only; the transport allows no other origin"
)
_OKX_SETTINGS = "src/trader/adapters/okx/settings.py"
_MV8 = f"{MV_PLAN} task MV8 (settings.py: the ONLY OKX public adapter URL grants)"
_MV8_REASON = "unsigned public REST reads and the existing public/business stream routes, port443"

MV_GRANTS: tuple[Grant, ...] = (
    # task MV3: the pinned pages of VENUE_LINKS, his API-management page and the venue's help page
    # of each of the three venues (Kraken's row and its two grants are task KR3's)
    Grant(
        _KEY_HELP_LINKS,
        "SCOPE-URL",
        "literal 'https://www.binance.com/en/my/settings/api-management'",
        _MV3,
        _MV3_MANAGE,
    ),
    Grant(
        _KEY_HELP_LINKS,
        "SCOPE-URL",
        "literal 'https://www.binance.com/en/support/faq/how-to-create-api-key'",
        _MV3,
        _MV3_HELP,
    ),
    Grant(
        _KEY_HELP_LINKS,
        "SCOPE-URL",
        "literal 'https://www.bybit.com/app/user/api-management'",
        _MV3,
        _MV3_MANAGE,
    ),
    Grant(
        _KEY_HELP_LINKS,
        "SCOPE-URL",
        "literal 'https://www.bybit.com/en/help-center/article/How-to-create-y'",
        _MV3,
        _MV3_HELP,
    ),
    Grant(
        _KEY_HELP_LINKS,
        "SCOPE-URL",
        "literal 'https://www.okx.com/account/my-api'",
        _MV3,
        _MV3_MANAGE,
    ),
    Grant(
        _KEY_HELP_LINKS,
        "SCOPE-URL",
        "literal 'https://www.okx.com/help/api-faq'",
        _MV3,
        _MV3_HELP,
    ),
    # task MV7: the three production origins of the Bybit public read adapter (settings.py)
    Grant(_BYBIT_SETTINGS, "SCOPE-URL", "literal 'https://api.bybit.com'", _MV7, _MV7_REASON),
    Grant(_BYBIT_SETTINGS, "SCOPE-URL", "literal 'https://api.bytick.com'", _MV7, _MV7_REASON),
    Grant(_BYBIT_SETTINGS, "SCOPE-URL", "literal 'wss://stream.bybit.com'", _MV7, _MV7_REASON),
    Grant(_OKX_SETTINGS, "SCOPE-URL", "literal 'https://openapi.okx.com'", _MV8, _MV8_REASON),
    Grant(_OKX_SETTINGS, "SCOPE-URL", "literal 'wss://ws.okx.com:443'", _MV8, _MV8_REASON),
)
"""The scope findings the multi-venue tasks own, one exact row each. Empty after task MV0; task MV3
added the six SCOPE-URL rows of the pinned API-management and help pages, task MV7 the three
production origins of the Bybit read adapter (no restricted rule); tasks MV17 and MV18 the exact
rows of the two keyless trade faces (``_TRADE_FACE_ROWS``)."""

_MV17 = (
    f"{MV_PLAN} task MV17 (MV_GRANTS: SCOPE-TRADE defines in trade_face.py; SCOPE-STREAM literals)"
)
_MV18 = f"{MV_PLAN} task MV18 (the OKX trade face, its write table; P5 AMENDMENT 5)"
_FACE_REASON = (
    "the keyless VenueWrites face: every verb mints VenueLicence(v) first (NOT_SENT VENUE_LOCKED "
    "without it) and sends one structured gate.write frame through the shared base core; no HTTP, "
    "signing, credential or default authority"
)
_TABLE_REASON = (
    "exact builder vocabulary of one SI2 allow-list row (id, method, path); not an HTTP route, a "
    "registry approval or a signing input: the SafeBox builds and signs the request itself"
)
_BYBIT_TABLE = "src/trader/adapters/bybit/trade_endpoints.py"
_BYBIT_FACE = "src/trader/adapters/bybit/trade_face.py"
_BYBIT_RECON = "src/trader/adapters/bybit/recon_reads.py"
_RECON_REASON = (
    "an exact signed READ path of the Bybit recon (DOC v5); the K5 rule catches v5/order/* and "
    "the write tables share that prefix, so each read gets its own row; sent only as gate.read "
    "(GET under a listed SafeBox prefix), never written"
)
_OKX_TABLE = "src/trader/adapters/okx/trade_endpoints.py"
_OKX_FACE = "src/trader/adapters/okx/trade_face.py"
_FACE_VERBS = ("submit_order", "cancel_order", "amend_order", "set_leverage", "set_margin_type")
_TRADE_FACE_ROWS: tuple[Grant, ...] = (
    Grant(_BYBIT_TABLE, "SCOPE-STREAM", "literal 'POST'", _MV17, _TABLE_REASON),
    *(
        Grant(_BYBIT_TABLE, "SCOPE-STREAM", f"literal '{path}'", _MV17, _TABLE_REASON)
        for path in (
            "/v5/order/create",
            "/v5/order/cancel",
            "/v5/position/trading-stop",
            "/v5/position/set-leverage",
        )
    ),
    *(
        Grant(_BYBIT_RECON, "SCOPE-STREAM", f"literal '{path}'", _MV17, _RECON_REASON)
        for path in ("/v5/order/realtime", "/v5/order/history", "/v5/execution/list")
    ),
    Grant(_BYBIT_FACE, "SCOPE-LATER", "class BybitTradeFace", _MV17, _FACE_REASON),
    *(Grant(_BYBIT_FACE, "SCOPE-TRADE", f"defines {v}", _MV17, _FACE_REASON) for v in _FACE_VERBS),
    Grant(_OKX_TABLE, "SCOPE-STREAM", "literal 'POST'", _MV18, _TABLE_REASON),
    *(
        Grant(_OKX_TABLE, "SCOPE-STREAM", f"literal '{path}'", _MV18, _TABLE_REASON)
        for path in (
            "/api/v5/trade/order",
            "/api/v5/trade/cancel-order",
            "/api/v5/trade/order-algo",
            "/api/v5/trade/cancel-algos",
            "/api/v5/account/set-leverage",
        )
    ),
    Grant(_OKX_FACE, "SCOPE-LATER", "class OkxTradeFace", _MV18, _FACE_REASON),
    *(Grant(_OKX_FACE, "SCOPE-TRADE", f"defines {v}", _MV18, _FACE_REASON) for v in _FACE_VERBS),
)
MV_GRANTS += _TRADE_FACE_ROWS

_TWO_LEG = "src/trader/execution/two_leg.py"
_MV23 = f"{MV_PLAN} task MV23 (the two-leg coordinator, section 4.7; public name TwoLegCoordinator)"
_TWO_LEG_REASON = (
    "the reserved MV23 class: it orders the legs of one approved pair through injected LegVenue "
    "ports only (entries under the pair's approval, reduce-only SYSTEM closes); no HTTP, signing, "
    "credential, risk arithmetic or default authority"
)
MV_GRANTS += (Grant(_TWO_LEG, "SCOPE-LATER", "class TwoLegCoordinator", _MV23, _TWO_LEG_REASON),)
_REGISTRY = "src/trader/sys/venues/registry.py"
_MV21 = f"{MV_PLAN} task MV21 (Public names: VenueRegistry, VenueBundle, build_registry)"
_REGISTRY_REASON = (
    "the reserved name of the per-venue composition: it holds the ports the service hands in "
    "(one governor, clock gate, account reader, breaker and lanes per venue) and builds no "
    "adapter, signer, request or stream"
)
MV_GRANTS += (Grant(_REGISTRY, "SCOPE-LATER", "class VenueRegistry", _MV21, _REGISTRY_REASON),)

PINNED_MV_RESTRICTED: tuple[tuple[str, str, str], ...] = (
    (_BYBIT_TABLE, "SCOPE-STREAM", "literal 'POST'"),
    (_BYBIT_TABLE, "SCOPE-STREAM", "literal '/v5/order/create'"),
    (_BYBIT_TABLE, "SCOPE-STREAM", "literal '/v5/order/cancel'"),
    (_BYBIT_TABLE, "SCOPE-STREAM", "literal '/v5/position/trading-stop'"),
    (_BYBIT_TABLE, "SCOPE-STREAM", "literal '/v5/position/set-leverage'"),
    (_BYBIT_RECON, "SCOPE-STREAM", "literal '/v5/order/realtime'"),
    (_BYBIT_RECON, "SCOPE-STREAM", "literal '/v5/order/history'"),
    (_BYBIT_RECON, "SCOPE-STREAM", "literal '/v5/execution/list'"),
    (_BYBIT_FACE, "SCOPE-LATER", "class BybitTradeFace"),
    (_BYBIT_FACE, "SCOPE-TRADE", "defines submit_order"),
    (_BYBIT_FACE, "SCOPE-TRADE", "defines cancel_order"),
    (_BYBIT_FACE, "SCOPE-TRADE", "defines amend_order"),
    (_BYBIT_FACE, "SCOPE-TRADE", "defines set_leverage"),
    (_BYBIT_FACE, "SCOPE-TRADE", "defines set_margin_type"),
    (_OKX_TABLE, "SCOPE-STREAM", "literal 'POST'"),
    (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/order'"),
    (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/cancel-order'"),
    (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/order-algo'"),
    (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/cancel-algos'"),
    (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/account/set-leverage'"),
    (_OKX_FACE, "SCOPE-LATER", "class OkxTradeFace"),
    (_OKX_FACE, "SCOPE-TRADE", "defines submit_order"),
    (_OKX_FACE, "SCOPE-TRADE", "defines cancel_order"),
    (_OKX_FACE, "SCOPE-TRADE", "defines amend_order"),
    (_OKX_FACE, "SCOPE-TRADE", "defines set_leverage"),
    (_OKX_FACE, "SCOPE-TRADE", "defines set_margin_type"),
    ("src/trader/execution/two_leg.py", "SCOPE-LATER", "class TwoLegCoordinator"),
    ("src/trader/sys/venues/registry.py", "SCOPE-LATER", "class VenueRegistry"),
)
"""The restricted-rule rows of ``MV_GRANTS``, as (path, rule, detail): empty after task MV0; the
exact rows of the MV17 and MV18 trade faces, MV23's coordinator class and task MV21's reserved
class VenueRegistry, written out literally (not derived from the table)."""


def pinned_mv_stream_grants() -> tuple[Grant, ...]:
    """The SCOPE-STREAM rows of the two trade faces' write tables, BY IDENTITY (the objects in
    ``MV_GRANTS``), and only while they equal the literal pins of ``PINNED_MV_RESTRICTED``."""
    rows = tuple(grant for grant in _TRADE_FACE_ROWS if grant.rule == "SCOPE-STREAM")
    pinned = [row for row in PINNED_MV_RESTRICTED if row[1] == "SCOPE-STREAM"]
    if [(grant.path, grant.rule, grant.detail) for grant in rows] != pinned:
        raise AssertionError("the MV17/MV18 stream rows differ from their pins")
    if any(not grant.path.endswith(("/trade_endpoints.py", "/recon_reads.py")) for grant in rows):
        raise AssertionError("an MV stream row outside a write table or the recon reads")
    return rows
