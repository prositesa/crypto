"""One fixed run through every LE1 kernel, hashed (PLAN LE1 Determinism; arm64 golden).

Inputs are literal rationals, never the seeded worlds, so the bytes depend only on the Decimal
kernel. Every value enters the hash as its quantised decimal text.
"""

from decimal import Decimal

from trader_domain.canonical_json import canonical_sha256
from trader_domain.learn_seq import CusumState, EbEProcess, ELondBudget, MixtureEta, h_for_arl0
from trader_domain.learn_stats import (
    DecayedMoments,
    Observation,
    dersimonian_laird_n0,
    design_effect,
    hac_factor,
    n_eff,
    n_required_fixed,
    normal_quantile,
    shrink,
    wilson,
)

D = Decimal
DAY_NS = 86_400_000_000_000
STREAM_LENGTH = 80


def bounded_stream() -> tuple[Decimal, ...]:
    """x_t = (7t mod 11)/10 in [0, 1]: crosses the lambda cap near t = 17 and leaves it."""
    return tuple(D(7 * t % 11) / 10 for t in range(1, STREAM_LENGTH + 1))


def r_stream() -> tuple[Decimal, ...]:
    """Dimensionless R from the same pattern, centred at -0.2R with values out to +/-4.2R."""
    return tuple(D(7 * t % 11) * D("0.84") - D("4.4") for t in range(1, 3 * STREAM_LENGTH + 1))


def kernel_values() -> dict[str, object]:
    eb = EbEProcess(alpha=D("0.05"))
    for x in bounded_stream():
        eb = eb.update(x)
    cusum = CusumState.register(
        mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600), fir=True
    )
    upper = CusumState.register(
        mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600), upper=True
    )
    for value in r_stream():
        cusum = cusum.update(value)
        upper = upper.update(value)
    moments = DecayedMoments.build(
        (
            Observation(index * DAY_NS, f"obs-{index:03d}", value)
            for index, value in enumerate(r_stream()[:120])
        ),
        now_ns=130 * DAY_NS,
        half_life_ns=60 * DAY_NS,
        max_window_observations=200,
    )
    budget = ELondBudget(alpha=D("0.1"))
    thresholds = []
    for log_e in (D(4), D(1), D(5), D(0)):
        thresholds.append(str(budget.next_threshold))
        budget, _ = budget.advance(log_e_value=log_e)
    # Runs of four equal values: positive within-cluster and serial dependence, so neither
    # correction sits at its floor of one.
    values = tuple(D((index // 4) % 3) - D("0.9") for index in range(60))
    clusters = tuple(f"c{index // 6}" for index in range(60))
    prior = dersimonian_laird_n0(
        (D(0), D(2), D(4)),
        (D(1),) * 3,
        within_variance=D(600),
        minimum=D(50),
        maximum=D(1000),
        fallback=D(180),
    )
    mixture = MixtureEta(alpha=D("0.05"), rho=D(100))
    interval = wilson(7, 20)
    if interval is None:
        raise AssertionError("a Wilson interval of 20 trials exists")
    return {
        "eb": {key: str(value) for key, value in eb.snapshot().items()},
        "cusum": [str(cusum.h), str(cusum.k), str(cusum.score), str(upper.score)],
        "moments": [
            [str(item.count), str(item.mean), str(item.variance), str(item.kish)]
            for item in moments.snapshot()
        ],
        "deff": str(design_effect(values, clusters)),
        "hac": str(hac_factor(values, lags=3)),
        "n_eff": str(n_eff((D(1), D("0.5"), D("0.25")), deff=D("1.5"), hac=D("1.2"))),
        "prior": [str(prior.n0), str(prior.tau_squared)],
        "shrink": [str(shrink(D("0.2"), D("1.3"), D(40), D("0.01"), D(180)).mean)],
        "wilson": [str(interval.lower), str(interval.upper)],
        "h": [
            str(h_for_arl0(D("0.15") / D("2.6"), D(600))),
            str(h_for_arl0(D("0.15") / D("2.6"), D(2000))),
            str(h_for_arl0(D("0.6") / D("2.6"), D(2000))),
        ],
        "e_lond": thresholds,
        "mixture": [
            str(mixture.boundary(D(400))),
            str(mixture.n_needed(mu=D("0.2"), sd=D("1.3"), observed=10, maximum=1_000_000)),
        ],
        "quantile": [
            str(normal_quantile(D("0.975"))),
            str(n_required_fixed(D("0.1"), D("1.3"), D("0.05"), D("0.8"))),
        ],
    }


def kernel_fingerprint() -> str:
    return canonical_sha256(kernel_values())
