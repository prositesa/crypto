"""P5 E16 LG-3: the GO LIVE package holds exactly the eight M§77 items; locked before Phase 19.

AMENDMENT 3 removed the typed phrase (one press on the page with the fresh package hash);
AMENDMENT 5 moved the press to the safe-box page, so this is core's display copy.
"""

import dataclasses
from decimal import Decimal

import pytest

from tests.unit.control.support import (
    ALL_PHASES,
    CEILING_SHA,
    EARLY_PHASES,
    OTHER_SHA,
    START_NS,
    inputs,
    package,
    venue_figures,
)
from trader.sys.control.golive_package import (
    GOLIVE_ITEMS,
    LOCKED_MESSAGE,
    GoLiveError,
    GoLiveLocked,
    GoLivePackage,
    LimitFigure,
    PackageItem,
    PermissionRead,
    PressBlocker,
    ReconFact,
    build_golive_package,
    mask_key_id,
    missing_phases,
    press_blockers,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.venues import VenueId


def test_lg3_exactly_the_eight_items_in_the_m77_order() -> None:
    assert GOLIVE_ITEMS == (
        "exchange",
        "masked_account",
        "balance",
        "risk_per_trade",
        "maximum_exposure",
        "leverage",
        "daily_loss_limit",
        "withdrawal_permission",
    )
    built = package()
    assert len(built.items) == 8
    assert tuple(item.name for item in built.items) == GOLIVE_ITEMS
    assert built.recon is ReconFact.MATCH  # a labelled core fact, never a ninth item
    assert press_blockers(built) == ()


@pytest.mark.parametrize("extra", ["recon", "exchange"])
def test_a_ninth_line_or_a_duplicate_is_refused(extra: str) -> None:
    built = package()
    items = (*built.items, PackageItem(name=extra, rows=("x",)))
    with pytest.raises(GoLiveError, match="eight"):
        dataclasses.replace(built, items=items)
    with pytest.raises(GoLiveError, match="eight"):
        dataclasses.replace(built, items=built.items[:7])


@pytest.mark.parametrize("phases", [(), EARLY_PHASES, tuple(range(1, 19)), (1, *range(3, 20))])
def test_locked_until_all_phases_pass(phases: tuple[int, ...]) -> None:
    answer = build_golive_package(inputs(phases=phases))
    assert type(answer) is GoLiveLocked
    assert answer.message == LOCKED_MESSAGE
    assert answer.code is RiskCode.LIVE_NOT_AUTHORIZED
    assert set(answer.missing_phases) == set(range(1, 20)) - set(phases)


def test_a_live_requires_below_19_is_all_missing() -> None:
    assert missing_phases(ALL_PHASES, 5) == tuple(range(1, 20))
    assert missing_phases(ALL_PHASES, 21) == tuple(range(1, 20))
    assert missing_phases(ALL_PHASES, 19) == ()


def test_the_key_id_is_masked_and_fingerprints_shown() -> None:
    built = package()
    account = built.items[1].rows[0]
    assert "KEYIDABCDEFGH1234" not in account
    assert "****1234" in account
    assert "a" * 16 in account
    assert "b" * 16 in account
    assert mask_key_id("short") == "****"


def test_per_venue_sub_rows_in_the_fixed_venue_order() -> None:
    built = package(venues=(venue_figures(VenueId.OKX), venue_figures(VenueId.BINANCE)))
    assert built.items[0].rows == ("BINANCE", "OKX")
    assert built.venues == (VenueId.BINANCE, VenueId.OKX)
    assert built.items[7].rows == ("BINANCE: OFF", "OKX: OFF")


def test_balance_and_limits_rows() -> None:
    built = package()
    assert built.items[2].rows == ("BINANCE: USDT 812.50; total at mark 812.50 USD",)
    assert built.items[5].rows == ("ceiling 5", "step 3")
    with pytest.raises(GoLiveError, match="step"):
        LimitFigure(ceiling=Decimal(1), step=Decimal(2))


def test_a_permission_read_older_than_the_page_is_not_fresh() -> None:
    stale = venue_figures(read_ns=START_NS - 10)
    built = package(venues=(stale,), opened_ns=START_NS - 1)
    assert built.withdrawal_permissions == ((VenueId.BINANCE, PermissionRead.UNKNOWN),)
    assert PressBlocker.WITHDRAWAL_PERMISSION_NOT_OFF in press_blockers(built)


@pytest.mark.parametrize(
    ("kwargs", "blocker"),
    [
        ({"recon": ReconFact.NOT_MATCH}, PressBlocker.RECON_NOT_MATCH),
        ({"recon": ReconFact.UNKNOWN}, PressBlocker.RECON_NOT_MATCH),
        ({"profile": "REHEARSAL"}, PressBlocker.POLICY_NOT_PRODUCTION),
        ({"profile": "production"}, PressBlocker.POLICY_NOT_PRODUCTION),
        (
            {"venues": (venue_figures(permission=PermissionRead.ON),)},
            PressBlocker.WITHDRAWAL_PERMISSION_NOT_OFF,
        ),
        ({"venues": ()}, PressBlocker.NO_VENUE),
    ],
)
def test_press_blockers(kwargs: dict[str, object], blocker: PressBlocker) -> None:
    assert blocker in press_blockers(package(**kwargs))


def test_the_hash_is_stable_and_binds_every_displayed_fact() -> None:
    first = package()
    assert package().sha256 == first.sha256
    assert package(ceiling_sha=OTHER_SHA).sha256 != first.sha256
    assert package(recon=ReconFact.NOT_MATCH).sha256 != first.sha256
    assert package(venues=(venue_figures(permission=PermissionRead.ON),)).sha256 != first.sha256
    with pytest.raises(GoLiveError, match="hash"):
        dataclasses.replace(first, sha256=OTHER_SHA)
    with pytest.raises(GoLiveError, match="hash"):
        dataclasses.replace(first, policy_profile="REHEARSAL")
    assert first.ceiling_set_sha256 == CEILING_SHA


def test_malformed_inputs_are_refused() -> None:
    with pytest.raises(GoLiveError):
        build_golive_package("inputs")  # type: ignore[arg-type]
    with pytest.raises(GoLiveError, match="one row per venue"):
        inputs(venues=(venue_figures(), venue_figures()))
    with pytest.raises(GoLiveError, match="SHA-256"):
        dataclasses.replace(venue_figures(), account_fingerprint="A" * 64)
    with pytest.raises(GoLiveError):
        press_blockers("package")  # type: ignore[arg-type]
    assert type(package()) is GoLivePackage
