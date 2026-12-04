"""BT21's clipped-R unit bridge into the original LE1 bounded e-process.

The ordered observations, clip bounds and alpha are explicit caller inputs.
This arithmetic establishes no PAPER/STRESS2 provenance, coverage, conditional
null assumptions or permission. The original supplier must establish those facts.
No return is doubled and no sign or win-rate observation replaces its magnitude.
"""

from __future__ import annotations

from decimal import Decimal, localcontext
from typing import TYPE_CHECKING

from trader_domain.lab_report_numeric import statistical_values
from trader_domain.learn_seq import EbEProcess
from trader_domain.learn_stats import LEARN_CTX, native_decimal, winsor

if TYPE_CHECKING:
    from collections.abc import Sequence

    from trader_domain.lab_report_numeric import ReportNumber


def clipped_r_eprocess(
    values: Sequence[ReportNumber],
    *,
    lower_r: Decimal,
    upper_r: Decimal,
    alpha: Decimal,
    max_values: int,
) -> EbEProcess:
    """Feed the supplied order to LE1 for the target mean(LE1 clipped R) > zero.

    LE1 winsor includes its original 1e-12 quantization. Its quantized endpoints
    are therefore the actual observation support, including non-grid policies.
    For positive width, x=(clipped-L)/(U-L) and null_mean=-L/(U-L), so the null
    target remains mean(clipped R)<=0. No statistical kernel is reimplemented.

    If both effective endpoints are zero, every known clipped value is zero.
    Its neutral unit mapping is the original kernel's null point for each input;
    this preserves count/log_e=0/e=1. Missing observations are never mapped to it.
    The original e_value() display limitation remains None, without exp or cap.
    """
    observed = statistical_values(values, max_values=max_values)
    lower_r, upper_r = native_decimal(lower_r), native_decimal(upper_r)
    zero = Decimal(0)
    if not lower_r < upper_r or not lower_r <= zero <= upper_r:
        raise ValueError("the explicit clip interval must contain zero and have positive width")
    with localcontext(LEARN_CTX):
        lower_support = winsor(lower_r, lower=lower_r, upper=upper_r)
        upper_support = winsor(upper_r, lower=lower_r, upper=upper_r)
        width = upper_support - lower_support
        process = (
            EbEProcess(alpha=alpha)
            if width == 0
            else EbEProcess(alpha=alpha, null_mean=-lower_support / width)
        )
        for value in observed:
            clipped = winsor(value, lower=lower_r, upper=upper_r)
            point = process.null_mean if width == 0 else (clipped - lower_support) / width
            process = process.update(point)
        return process
