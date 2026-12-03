"""FRESH-FACTS-AT-RESTORE-20261121: a restart's fresh final cut keeps the restored period.

The final age check judges a fresh funding observation; a settlement that passed since the
restore cut (another settled print or next settlement time) still refuses the restart.
"""

import pytest

from trader.sys.service.paper_funding import (
    NativePaperFundingCut,
    PaperFundingUnavailableError,
    same_restore_period,
)

_HOUR_MS = 3_600_000
_SETTLED_MS = 1_795_219_200_000


def _cut(mono_ns: int, settled_ms: int) -> NativePaperFundingCut:
    return NativePaperFundingCut(
        utc_ns=mono_ns,
        mono_ns=mono_ns,
        forecasts=(),
        periods=((settled_ms, settled_ms + _HOUR_MS),),
    )


def test_a_fresh_cut_in_the_restored_period_is_the_same_period() -> None:
    same_restore_period(_cut(1, _SETTLED_MS), _cut(9_000_000_000, _SETTLED_MS))


def test_a_settlement_since_the_restore_cut_refuses() -> None:
    with pytest.raises(
        PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
    ):
        same_restore_period(_cut(1, _SETTLED_MS), _cut(9_000_000_000, _SETTLED_MS + _HOUR_MS))
