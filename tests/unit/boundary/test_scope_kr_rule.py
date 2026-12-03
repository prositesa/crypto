"""The scope rules of the Kraken build (.cache/kr-design/PLAN.md, task KR0).

Kraken Derivatives is the fourth venue. Its hosts (futures.kraken.com and the refused
api.kraken.com, demo-futures.kraken.com, api.futures.kraken.com and the former
www.cryptofacilities.com) must be SCOPE-URL findings, and its paths must be judged by a rule that
DENIES BY DEFAULT (the lesson of the multi-venue mutation review MUT-MV-01: an enumerated write list
leaks): every path of the four Kraken Derivatives services is a SCOPE-STREAM finding unless it is a
named read group or a named read endpoint (``KRAKEN_READ_GROUPS``, ``KRAKEN_READS``, pinned below).
Each write and refused path of the plan's safe-box rows ([J]) and of the saved DOC copies
(tests/unit/boundary/data/kraken_paths.txt, README there) must be flagged, each listed read must
stay clean, and so must hold for any unlisted path (a property). The Kraken order names, the
private WebSocket login and its private feeds are SCOPE-STREAM findings too, and the classes of
the later Kraken tasks are reserved.

The review of KR0 added: a segment with any character outside letters, digits, ``_``, ``.`` and
``-`` (``%2F``, ``;``, a backslash, ``:``) and a doubled separator in a base are findings; the
Kraken spot funding API (``funding/vN``) and the classic spot transfer, withdrawal, deposit-address
and Earn paths are findings (law 4 as amended by KR AMENDMENT FV); in the Kraken adapter package
the signing form ``/api/v3/<name>`` is judged as a trading path; the private frames are findings
with white space (``json.dumps``) and as Python data, and the challenge fields as identifiers.
"""

import dataclasses
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.architecture.rules.scope import (
    KRAKEN_ANY_PATH,
    KRAKEN_PATH_FILES,
    KRAKEN_READ_GROUPS,
    KRAKEN_READS,
    LATER_PHASE_CLASSES,
    PHASE_2_GRANTS,
    PHASE_3_GRANTS,
    PHASE_4_GRANTS,
    VENUE_READ_GROUPS,
    VENUE_READS,
    Grant,
    apply_grants,
    kraken_path_denied,
    scan_scope_law,
)
from tests.architecture.rules.scope_kr import (
    KR_GRANTS,
    KR_PACKAGES,
    KR_PLAN,
    PINNED_KR_RESTRICTED,
    PINNED_KR_STREAM,
    pinned_kraken_stream_grants,
)
from tests.architecture.rules.scope_mv import MV_GRANTS, pinned_mv_stream_grants
from tests.architecture.rules.scope_sb import (
    PINNED_SB_CONSENT_STREAM,
    PINNED_SB_GATE_STREAM,
    PINNED_SB_GUARD_STREAM,
    PINNED_SB_PAGE_STREAM,
    PINNED_SB_SIGNING_STREAM,
    SB_GRANTS,
    pinned_safe_box_consent_stream_grants,
    pinned_safe_box_gate_stream_grants,
    pinned_safe_box_guard_stream_grants,
    pinned_safe_box_page_stream_grants,
    pinned_safe_box_signing_stream_grants,
)
from tests.architecture.rules.sources import rules_of, scan_files, scan_text
from tests.conftest import PROJECT_ROOT

DATA: Final = Path(__file__).resolve().parent / "data"


def _rows() -> tuple[tuple[str, str, str], ...]:
    """(kind, method, path) of every row of kraken_paths.txt, in file order."""
    rows: list[tuple[str, str, str]] = []
    for line in DATA.joinpath("kraken_paths.txt").read_text(encoding="utf-8").splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            kind, method, path = text.split()
            rows.append((kind, method, path))
    return tuple(rows)


ROWS: Final = _rows()
DENIED: Final = tuple(sorted({path for kind, _, path in ROWS if kind == "DENY"}))
"""The distinct denied paths (one path can be refused under several methods)."""
READS: Final = tuple(sorted({path for kind, _, path in ROWS if kind == "READ"}))
SPOT: Final = tuple(sorted({path for kind, _, path in ROWS if kind == "SPOT"}))
"""The classic spot paths of law 4 (KR AMENDMENT FV): findings of the ``/private`` rule."""
HOST: Final = "https://futures.kraken.com"
SPOT_HOST: Final = "https://api.kraken.com"
KRAKEN_FILE: Final = "src/trader/adapters/kraken/public_rest.py"
"""A file of the Kraken adapter package (``KRAKEN_PATH_FILES``), where the signing form counts."""
ELSEWHERE: Final = "src/trader/adapters/binance/spot_rest.py"
"""A file outside it, where ``api/v3`` is the Binance spot API (FV plan task FV13)."""

HOSTS = [
    "futures.kraken.com",
    "api.kraken.com",
    "demo-futures.kraken.com",
    "api.futures.kraken.com",
    "www.cryptofacilities.com",
    "wss://futures.kraken.com/ws/v1",
]
# The order and bulk names of the Kraken trading API (plan task KR0, _STREAM_WRITE_NAME), in the
# spellings a request body, an operation label or a path would carry.
WRITE_NAMES = [
    "sendorder",
    "editorder",
    "cancelorder",
    "batchorder",
    "cancelallorders",
    "cancelallordersafter",
    "withdrawaltospotwallet",
    "unwindqueue",
    "assignmentprogram",
    "sendOrder",
    "api/v3/cancelallordersafter",
]
# The private WebSocket of Kraken: its challenge login and the feeds of an authenticated
# subscription (plan [J] "Private WS"); in one token, as a constant would hold them.
PRIVATE_STREAM = [
    "original_challenge",
    "signed_challenge",
    "open_orders_verbose",
    "open_positions",
    "account_log",
    "notifications_auth",
    '{"event":"challenge","api_key":"k"}',
    '{"event":"subscribe","feed":"open_orders"}',
    '"event":"challenge"',
    # the default form of json.dumps, with a space after each separator (review of KR0)
    '{"event": "challenge", "api_key": "k"}',
    '{"event": "subscribe", "feed": "open_orders"}',
    '{"feed": "fills"}',
    '{"feed": "balances"}',
    "{'feed': 'open_positions'}",
    '{"feed" : "notifications_auth"}',
]
# The same frames written as Python data (review of KR0): a dict display, keyword arguments, a
# subscript assignment, and the challenge fields as identifiers (keywords, attributes, names).
PYTHON_FRAMES = [
    (
        'F = dict(event="subscribe", feed="open_orders", api_key=k, original_challenge=c,'
        " signed_challenge=s)\n"
    ),
    'F = {"event": "subscribe", "feed": "open_orders", "api_key": k}\n',
    'F = {"event": "challenge", "api_key": k}\n',
    'F = dict(event="challenge", api_key=k)\n',
    'frame["event"] = "challenge"\n',
    'frame["feed"] = "account_log"\n',
    'send(feed="fills")\n',
    "F = {**base, 'feed': 'open_orders_verbose'}\n",
    "frame.original_challenge = c\n",
    "def sign(signed_challenge: str) -> str: ...\n",
    "originalChallenge = 1\n",
]
# Frames that are public or not frames at all: they stay clean.
CLEAN_FRAMES = [
    'F = {"event": "subscribe", "feed": "ticker", "product_ids": ["PF_XBTUSD"]}\n',
    'F = dict(event="subscribe", feed="book")\n',
    'F = {"event": "heartbeat"}\n',
    'event = "challenge"\n',
    'F = {"open_orders": 1}\n',
    "F = dict(event=event, feed=feed)\n",
    'frame[key] = "challenge"\n',
    'T = \'{"event": "subscribe", "feed": "trade"}\'\n',
]
# Look-alikes that must stay clean: the Phase 2 READ name of the Binance working-orders query and
# the upper case names of guard codes and limit keys, which share the words of two Kraken feeds.
CLEAN_LOOK_ALIKES = [
    "open_orders",
    "OPEN_POSITIONS",
    "GUARD.OPEN_POSITIONS",
    "max_open_positions",
    "coin_m_open_orders",
    "fills",
    "balances",
    "KRAKEN",
    "Kraken",
    "KRAKEN_PF",
    "HMAC_SHA512",
    "api/v3",  # outside the Kraken adapter package: the Binance spot API (FV plan task FV13)
    "/api/v3/exchangeInfo",
]


def test_the_path_list_is_the_reviewed_one() -> None:
    """Every futures and funding OpenAPI line of the saved DOC copy and every [J] row has a row
    (the review of KR0 regenerated the list from the DOC lines; tests never read the DOC)."""
    assert len(ROWS) == 114
    assert len({(method, path) for _, method, path in ROWS}) == len(ROWS)
    assert sum(kind == "DENY" for kind, _, _ in ROWS) == 67
    assert len(DENIED) == 55
    assert len(READS) == 29
    assert len(SPOT) == 18
    assert set(DENIED).isdisjoint(READS)
    # the DOC copies the plan names, with their own methods and paths
    assert ("DENY", "POST", "/derivatives/api/v3/sendorder") in ROWS
    assert ("DENY", "POST", "/derivatives/api/v3/transfer") in ROWS
    assert ("DENY", "POST", "/derivatives/api/v3/withdrawal") in ROWS
    assert ("DENY", "PUT", "/derivatives/api/v3/leveragepreferences") in ROWS
    # the rows the review of KR0 corrected or added
    assert ("DENY", "GET", "/derivatives/api/v3/unwindqueue") in ROWS
    accept = "/derivatives/api/v3/rfqs/open-rfqs/accept-offer/0b8a7c3e-uid"
    assert ("DENY", "POST", accept) in ROWS
    assert ("DENY", "POST", "/derivatives/api/v3/withdrawaltospotwallet") in ROWS
    assert ("DENY", "GET", "/derivatives/api/v3/subaccounts") in ROWS
    assert ("DENY", "GET", "/derivatives/api/v3/historicalfundingrates") in ROWS
    assert ("DENY", "GET", "/api/history/v3/accountlogcsv") in ROWS
    assert ("DENY", "POST", "/funding/v1/withdrawals") in ROWS
    assert ("SPOT", "POST", "/0/private/WalletTransfer") in ROWS
    assert {kind for kind, _, _ in ROWS} == {"DENY", "READ", "SPOT"}
    assert {method for _, method, _ in ROWS} == {"GET", "POST", "PUT", "DELETE"}
    prefixes = ("/derivatives/api/", "/api/", "/funding/", "/0/private/")
    assert all(path.startswith(prefixes) for _, _, path in ROWS)
    assert all(path.startswith("/0/private/") is (kind == "SPOT") for kind, _, path in ROWS)


@pytest.mark.parametrize("host", HOSTS)
def test_every_kraken_host_is_a_url_finding(host: str) -> None:
    assert "SCOPE-URL" in rules_of(scan_text(scan_scope_law, f"HOST = {host!r}\n"))


@pytest.mark.parametrize("path", DENIED)
def test_every_write_and_refused_path_is_a_stream_finding(path: str) -> None:
    assert kraken_path_denied(path)
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n")) == {"SCOPE-STREAM"}
    # without the leading slash and in upper case it is still found
    bare = path.lstrip("/").upper()
    assert kraken_path_denied(bare)
    assert rules_of(scan_text(scan_scope_law, f"PATH = {bare!r}\n")) == {"SCOPE-STREAM"}
    # inside a URL with a query string: the host and the path are both found
    url = f"{HOST}{path}?symbol=PF_XBTUSD"
    assert rules_of(scan_text(scan_scope_law, f"URL = {url!r}\n")) == {"SCOPE-URL", "SCOPE-STREAM"}


@pytest.mark.parametrize("path", SPOT)
def test_every_spot_transfer_withdrawal_address_and_earn_path_is_a_finding(path: str) -> None:
    """Law 4 as amended by KR AMENDMENT FV: never WalletTransfer, AccountTransfer, Earn, withdrawal
    or address paths on api.kraken.com (the classic spot paths, found by ``/private``)."""
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n")) == {"SCOPE-STREAM"}
    url = f"{SPOT_HOST}{path}"
    assert rules_of(scan_text(scan_scope_law, f"URL = {url!r}\n")) == {"SCOPE-URL", "SCOPE-STREAM"}


@pytest.mark.parametrize("path", READS)
def test_every_listed_read_stays_clean(path: str) -> None:
    assert not kraken_path_denied(path)
    assert scan_text(scan_scope_law, f"PATH = {path!r}\n") == []
    assert scan_text(scan_scope_law, f"PATH = {path.lstrip('/').upper() + '?count=25'!r}\n") == []
    # inside a URL only the host is found (the composition root's SCOPE-URL grant, later)
    url = f"{HOST}{path}?symbol=PF_XBTUSD"
    assert rules_of(scan_text(scan_scope_law, f"URL = {url!r}\n")) == {"SCOPE-URL"}


@pytest.mark.parametrize("name", WRITE_NAMES)
def test_every_kraken_order_or_bulk_name_is_a_stream_finding(name: str) -> None:
    assert rules_of(scan_text(scan_scope_law, f"NAME = {name!r}\n")) == {"SCOPE-STREAM"}


@pytest.mark.parametrize("text", PRIVATE_STREAM)
def test_the_private_websocket_login_and_feeds_are_stream_findings(text: str) -> None:
    assert rules_of(scan_text(scan_scope_law, f"FRAME = {text!r}\n")) == {"SCOPE-STREAM"}


@pytest.mark.parametrize("source", PYTHON_FRAMES)
def test_the_private_frames_written_as_python_data_are_stream_findings(source: str) -> None:
    assert rules_of(scan_text(scan_scope_law, source)) == {"SCOPE-STREAM"}
    # the same in a file of the Kraken adapter package
    assert rules_of(scan_text(scan_scope_law, source, KRAKEN_FILE)) == {"SCOPE-STREAM"}


@pytest.mark.parametrize("source", CLEAN_FRAMES)
def test_public_frames_and_unrelated_pairs_stay_clean(source: str) -> None:
    assert scan_text(scan_scope_law, source) == []


@pytest.mark.parametrize("text", CLEAN_LOOK_ALIKES)
def test_the_look_alikes_of_the_kraken_names_stay_clean(text: str) -> None:
    assert scan_text(scan_scope_law, f"NAME = {text!r}\n") == []


@pytest.mark.parametrize(
    "path",
    [
        "/derivatives/api/v3",  # a bare base a write could be glued onto
        "/derivatives/api/v3/",
        "/api/history/v3",
        "/api/auth/v1/",
        "/api/charts/v1",
        "/derivatives/api/v4/sendorder",  # every v4 path (mutation K0-8)
        "/derivatives/api/v4/tickers",
        "/derivatives/api/v4/accounts",
        "/derivatives/api/v2/tickers",
        "/api/history/v2/account-log",
        "/api/charts/v2/trade",
        "/api/auth/v2/api-keys/v3/check",
        "/api/auth/v1/api-keys/v3/create",  # every other auth path (mutation K0-9)
        "/api/auth/v1/api-keys/v3/check/extra",
        "/api/auth/v1/api-keys",
        "/derivatives/api/v3/tickers/../sendorder",  # a traversal
        "/derivatives/api/v3/./tickers/../../v3/transfer",
        "/api/charts/v1/../../history/v3/account-log",
        "/derivatives/api/v3/accounts-extra",
        "/derivatives/api/v3/accounts/extra",
        "/derivatives/api/v3/openpositions/close",
        "/derivatives/api/v3/tickers-batch",
        "/api/history/v3/account-log-csv",
        "/api/history/v3/marketplace",
        "/derivatives/api/v3/self-trade-strategy",  # its PUT is refused by name ([J])
        # the review of KR0: a traversal hidden behind a read group by an encoding, a separator or
        # a parameter marker, a doubled separator in a base, and the spot funding API
        "/derivatives/api/v3/tickers%2F..%2Ftransfer",
        "/derivatives/api/v3/tickers/%2e%2e/transfer",
        "/derivatives/api/v3/tickers/%2E%2E/transfer",
        "/derivatives/api/v3/tickers;/../transfer",
        "/derivatives/api/v3/tickers\\..\\transfer",
        "/derivatives/api/v3/tickers/:x/../../transfer",
        "/api/charts/v1/trade%2F..%2F..%2F..%2Fderivatives%2Fapi%2Fv3%2Ftransfer",
        "derivatives//api/v3/transfer",
        "derivatives/api//v3/transfer",
        "/derivatives//api//v3/tickers",
        "api//history/v3/executions",
        "/funding/v1/withdrawals",
        "/0/funding/v1/addresses",
        "/funding/v2/deposit/addresses",
        "/funding/v1",
    ],
)
def test_a_base_a_traversal_another_version_and_any_unlisted_path_are_findings(path: str) -> None:
    assert kraken_path_denied(path)
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n")) == {"SCOPE-STREAM"}


_NAME: Final = st.from_regex(r"[a-z][a-z0-9-]{0,24}", fullmatch=True)


@given(name=_NAME, tail=st.lists(_NAME, max_size=2))
def test_any_unlisted_trading_path_is_denied(name: str, tail: list[str]) -> None:
    """Plan task KR0: any unlisted derivatives/api/v3/<name> is denied, in any case."""
    path = "/".join(["derivatives/api/v3", name, *tail])
    listed = name in KRAKEN_READ_GROUPS["derivatives/api/v3"] or (
        "/".join([name, *tail]) in KRAKEN_READS["derivatives/api/v3"]
    )
    assert kraken_path_denied(f"/{path}") is not listed
    assert kraken_path_denied(f"/{path.upper()}") is not listed
    assert kraken_path_denied(f"{HOST}/{path}?x=1") is not listed


@given(base=st.sampled_from(sorted(KRAKEN_READ_GROUPS)), group=_NAME, name=_NAME)
def test_any_path_outside_the_read_tables_of_any_service_is_denied(
    base: str, group: str, name: str
) -> None:
    groups = KRAKEN_READ_GROUPS[base]
    listed = KRAKEN_ANY_PATH in groups or group in groups or f"{group}/{name}" in KRAKEN_READS[base]
    assert kraken_path_denied(f"/{base}/{group}/{name}") is not listed


_ODD: Final = st.sampled_from(list("%;:\\{}@!$&()*+,=|^~`[]"))


@given(
    group=st.sampled_from(["tickers", "instruments"]),
    head=_NAME,
    odd=_ODD,
    tail=st.sampled_from(["", "..", "../transfer", "2F..%2Fsendorder", "x"]),
)
def test_a_segment_with_any_other_character_is_denied_even_under_a_read_group(
    group: str, head: str, odd: str, tail: str
) -> None:
    """Review of KR0: only letters, digits, ``_``, ``.`` and ``-`` make a segment, so no encoding,
    separator or marker can hide a traversal behind a read group."""
    path = f"/derivatives/api/v3/{group}/{head}{odd}{tail}"
    assert kraken_path_denied(path)
    assert kraken_path_denied(f"{HOST}{path}")


@given(version=st.integers(min_value=0, max_value=99), name=_NAME)
def test_every_version_the_tables_do_not_name_admits_nothing(version: int, name: str) -> None:
    for base in ("derivatives/api", "api/history", "api/auth", "api/charts", "funding"):
        listed = f"{base}/v{version}" in KRAKEN_READ_GROUPS
        if not listed:
            assert kraken_path_denied(f"/{base}/v{version}/{name}")
            assert kraken_path_denied(f"/{base}/v{version}/tickers")


def test_the_read_tables_are_exactly_the_reviewed_ones() -> None:
    """A row is added only by the task of the plan that names that read (plan law 11)."""
    assert dict(KRAKEN_READ_GROUPS) == {
        "derivatives/api/v3": {"tickers", "instruments"},
        "api/history/v3": {"market"},
        "api/auth/v1": set(),
        "api/charts/v1": {KRAKEN_ANY_PATH},
    }
    assert dict(KRAKEN_READS) == {
        "derivatives/api/v3": {
            "orderbook",
            "history",
            "historical-funding-rates",
            "accounts",
            "openpositions",
            "openorders",
            "fills",
            "notifications",
            "trading/instruments",
        },
        "api/history/v3": {"executions", "orders", "triggers", "positions", "account-log"},
        "api/auth/v1": {"api-keys/v3/check"},
        "api/charts/v1": set(),
    }
    assert KRAKEN_ANY_PATH == "*"
    with pytest.raises(TypeError):
        KRAKEN_READS["derivatives/api/v3"] = frozenset({"sendorder"})  # type: ignore[index]
    with pytest.raises(TypeError):
        KRAKEN_READ_GROUPS["derivatives/api/v4"] = frozenset({KRAKEN_ANY_PATH})  # type: ignore[index]


def test_the_shared_reads_and_the_read_sent_by_post_need_exact_grants() -> None:
    """GET leveragepreferences, pnlpreferences and self-trade-strategy share a path with a write,
    and orders/status is read by POST: none is listed, so the task that owns it grants it exactly
    (KR7, KR16, KR19)."""
    for name in ("leveragepreferences", "pnlpreferences", "self-trade-strategy", "orders/status"):
        assert name not in KRAKEN_READS["derivatives/api/v3"]
        assert kraken_path_denied(f"/derivatives/api/v3/{name}")


def test_the_multi_venue_rule_is_untouched() -> None:
    """Task KR0 adds a rule beside the V5 rule of MV0; it changes neither of its tables."""
    assert dict(VENUE_READ_GROUPS) == {
        "": {"market", "public"},
        "api/": {"public", "market", "support"},
        "ws/": {"public"},
    }
    assert set(VENUE_READS) == {"", "api/", "ws/"}
    assert not kraken_path_denied("/api/v5/trade/order")  # the V5 rule judges it, not this one
    assert not kraken_path_denied("v5")


@pytest.mark.parametrize(
    ("path", "denied"),
    [
        ("/api/v3/transfer", True),
        ("/api/v3/withdrawal", True),
        ("/api/v3/leveragepreferences", True),
        ("/api/v3/subaccount/0b8a7c3e-uid/trading-enabled", True),
        ("/api/v3/self-trade-strategy", True),
        ("/api/v3", True),
        ("/api/v3/", True),
        ("/API/V3/TRANSFER", True),
        ("/api/v3/tickers%2F..%2Ftransfer", True),
        ("/api/v3/tickers/../transfer", True),
        ("api//v3/tickers", True),
        ("/api/v3/orderbook", False),
        ("/api/v3/tickers", False),
        ("/api/v3/tickers/PF_XBTUSD", False),
        ("/api/v3/instruments/status", False),
        ("/api/v3/openpositions", False),
    ],
)
def test_the_signing_form_is_a_trading_path_in_the_kraken_package(path: str, denied: bool) -> None:
    """Review of KR0: Kraken signs ``endpointPath``, the trading path without ``/derivatives``
    (DOC futures REST "Endpoint Path": ``/api/v3/orderbook``). In the Kraken adapter package it is
    judged by the trading tables, whole or as a ``+`` chain; elsewhere the rule leaves it alone."""
    assert kraken_path_denied(path, signing=True) is denied
    assert not kraken_path_denied(path)
    expected = {"SCOPE-STREAM"} if denied else set()
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n", KRAKEN_FILE)) == expected
    chain = f"PATH = {path[:4]!r} + {path[4:]!r}\n"
    assert rules_of(scan_text(scan_scope_law, chain, KRAKEN_FILE)) == expected
    assert not any(
        "api/v3" in finding.detail.lower()
        for finding in scan_text(scan_scope_law, f"PATH = {path!r}\n", ELSEWHERE)
    )


def test_the_signing_form_files_are_the_kraken_adapter_package() -> None:
    """The safe-box rows of Kraken (KR15) add their files in the task that writes them."""
    assert KRAKEN_PATH_FILES == ("src/trader/adapters/kraken/",)
    assert {f"src/{name.replace('.', '/')}/" for name in KR_PACKAGES} == set(KRAKEN_PATH_FILES)
    assert KRAKEN_FILE.startswith(KRAKEN_PATH_FILES)
    assert not ELSEWHERE.startswith(KRAKEN_PATH_FILES)
    # an f-string that puts a replacement field right after the base is a finding (a bare base)
    source = 'PATH = f"/api/v3/{name}"\n'
    assert rules_of(scan_text(scan_scope_law, source, KRAKEN_FILE)) == {"SCOPE-STREAM"}
    assert scan_text(scan_scope_law, source, ELSEWHERE) == []
    # a docstring is prose, also in the Kraken package
    assert scan_text(scan_scope_law, '"""Signs /api/v3/transfer."""\n', KRAKEN_FILE) == []


@pytest.mark.parametrize("name", ["KrakenTradeFace", "KrakenUserStream"])
def test_the_classes_of_later_kraken_tasks_are_reserved(name: str) -> None:
    assert name in LATER_PHASE_CLASSES
    assert rules_of(scan_text(scan_scope_law, f"class {name}: ...\n")) == {"SCOPE-LATER"}


SCRUB_FILE: Final = "src/trader/adapters/base/transport/scrub.py"
KR4_STREAM_ROWS: Final = (
    (SCRUB_FILE, "SCOPE-STREAM", "literal 'original_challenge'"),
    (SCRUB_FILE, "SCOPE-STREAM", "literal 'signed_challenge'"),
)
"""Task KR4: the two challenge fields that the transport scrubber names to redact them."""


def test_the_kraken_table_names_the_package_its_plan_and_the_kr4_rows_only() -> None:
    assert {"trader.adapters.kraken"} == KR_PACKAGES
    assert KR_PLAN == ".cache/kr-design/PLAN.md"
    assert [(grant.path, grant.rule, grant.detail) for grant in KR_GRANTS] == list(KR4_STREAM_ROWS)
    assert PINNED_KR_RESTRICTED == KR4_STREAM_ROWS
    assert PINNED_KR_STREAM == KR4_STREAM_ROWS
    for grant in KR_GRANTS:
        assert "task KR4" in grant.document
        assert "KR AMENDMENT 2026-10-23" in grant.document
        assert grant.reason.startswith("redaction only")


def test_the_scrubber_rows_are_real_findings_of_the_stream_rule() -> None:
    """The two challenge fields, as the scrubber holds them, are SCOPE-STREAM findings with the
    exact text the rows name (so the rows are needed, and a stale row would fail the gate)."""
    source = 'FIELDS = ("api_key", "original_challenge", "signed_challenge")\n'
    findings = scan_text(scan_scope_law, source, SCRUB_FILE)
    assert sorted((f.path, f.rule, f.detail) for f in findings) == list(KR4_STREAM_ROWS)
    assert apply_grants(findings, pinned_kraken_stream_grants()) == []


def test_only_the_pinned_rows_of_the_kraken_table_itself_are_exempt() -> None:
    """KR AMENDMENT 2026-10-23: the raw tripwire honours a row only when it IS a row of KR_GRANTS
    (identity, not equality), names SCOPE-STREAM and is pinned."""
    assert pinned_kraken_stream_grants() == KR_GRANTS
    assert all(a is b for a, b in zip(pinned_kraken_stream_grants(), KR_GRANTS, strict=True))
    copy = dataclasses.replace(KR_GRANTS[0])
    assert copy == KR_GRANTS[0]
    assert copy is not KR_GRANTS[0]
    assert pinned_kraken_stream_grants(table=(copy,)) == ()  # an equal copy exempts nothing
    unpinned = Grant(SCRUB_FILE, "SCOPE-STREAM", "literal 'open_positions'", KR_PLAN, "x")
    grants = (*KR_GRANTS, unpinned)
    assert pinned_kraken_stream_grants(grants) == KR_GRANTS  # a row that is not pinned
    url_row = Grant(SCRUB_FILE, "SCOPE-URL", "literal 'original_challenge'", KR_PLAN, "x")
    pin = (*PINNED_KR_STREAM, (SCRUB_FILE, "SCOPE-URL", "literal 'original_challenge'"))
    assert pinned_kraken_stream_grants((url_row,), pin) == ()  # another rule
    other_file = dataclasses.replace(KR_GRANTS[0], path="src/trader/adapters/kraken/x.py")
    assert pinned_kraken_stream_grants((other_file,)) == ()  # pinned for scrub.py only
    findings = scan_text(scan_scope_law, 'F = "original_challenge"\n', SCRUB_FILE)
    assert findings
    assert apply_grants(findings, pinned_kraken_stream_grants(table=(copy,))) == findings
    elsewhere = scan_text(scan_scope_law, 'F = "original_challenge"\n', KRAKEN_FILE)
    assert elsewhere
    assert apply_grants(elsewhere, pinned_kraken_stream_grants()) == elsewhere


def test_each_pinned_kraken_stream_row_hides_exactly_one_finding() -> None:
    """Review of KR4: a grant matches by (path, rule, detail), so a pinned row would hide EVERY
    use of its literal in its file. Each row owns exactly one finding: a second use of a challenge
    field in scrub.py (building a private frame, say) is a new finding that fails the raw
    tripwire. Every later KR row (KR7, KR16, KR19) is held to the same count."""
    exempt = pinned_kraken_stream_grants()
    files = sorted({PROJECT_ROOT / grant.path for grant in exempt})
    findings = scan_files(scan_scope_law, files)
    for grant in exempt:
        assert sum(grant.matches(finding) for finding in findings) == 1, grant.detail


def test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant() -> None:
    """Retain the exact KR2 identity oracle alongside the pinned SI4 pure signing rows and the
    pinned SI5 gate I/O rows and SI7 local SQL DELETE (.cache/si-design/PLAN.md 4.4 User streams,
    4.5 G18, 4.6 and SI7 consent ledger; scope_sb
    PINNED_SB_GATE_STREAM, each row's occurrence count pinned in test_tripwires.py): sbox's own
    listenKey and private sessions; and the one SI8 page row (4.8: sbweb's inbound POST in
    approve/web.py; scope_sb PINNED_SB_PAGE_STREAM, its occurrence count pinned in
    test_tripwires.py). The KR rule stays: no other table, and no equal copy of a pinned row,
    exempts a stream finding (.cache/kr-design/PLAN.md KR AMENDMENT 2026-10-23, KR4
    IMPLEMENTATION RECONCILIATION 2026-10-24)."""
    every_table = PHASE_2_GRANTS + PHASE_3_GRANTS + PHASE_4_GRANTS + MV_GRANTS + SB_GRANTS
    every_table += KR_GRANTS
    stream_rows = [grant for grant in every_table if grant.rule == "SCOPE-STREAM"]
    kraken = pinned_kraken_stream_grants()
    signing = pinned_safe_box_signing_stream_grants()
    gate = pinned_safe_box_gate_stream_grants()
    consent = pinned_safe_box_consent_stream_grants()
    guard = pinned_safe_box_guard_stream_grants()
    page = pinned_safe_box_page_stream_grants()
    assert len(kraken) == len(PINNED_KR_STREAM) == 2
    assert len(signing) == len(PINNED_SB_SIGNING_STREAM) == 9
    assert len(gate) == len(PINNED_SB_GATE_STREAM) == 32
    assert all(row.path.startswith("src/trader_safebox/gate/") for row in gate)
    assert pinned_safe_box_gate_stream_grants(tuple(dataclasses.replace(r) for r in gate)) == ()
    assert PINNED_SB_CONSENT_STREAM == (
        ("src/trader_safebox/ledger.py", "SCOPE-STREAM", "literal 'DELETE'"),
    )
    assert len(consent) == len(PINNED_SB_CONSENT_STREAM) == 1
    assert (
        pinned_safe_box_consent_stream_grants(tuple(dataclasses.replace(r) for r in consent)) == ()
    )
    # 7 SI6 guard reads plus the 5 economic/recovery GETs of 8424ffcfb9 (4.5 U20).
    assert len(guard) == len(PINNED_SB_GUARD_STREAM) == 12
    assert all(row.path == "src/trader_safebox/guard/shell.py" for row in guard)
    assert pinned_safe_box_guard_stream_grants(tuple(dataclasses.replace(r) for r in guard)) == ()
    assert [(row.path, row.rule, row.detail) for row in page] == [
        ("src/trader_safebox/approve/web.py", "SCOPE-STREAM", "identifier POST"),
    ]
    assert len(page) == len(PINNED_SB_PAGE_STREAM) == 1
    assert pinned_safe_box_page_stream_grants(tuple(dataclasses.replace(r) for r in page)) == ()
    # Preserve the identity-owned SI7 consent row and SI8 page row alongside the
    # existing signing, gate, guard, MV and Kraken stream rows.
    exempt = pinned_mv_stream_grants() + signing + gate + guard + consent + page + kraken
    assert len(stream_rows) == len(exempt)
    assert all(sum(row is grant for grant in exempt) == 1 for row in stream_rows)
