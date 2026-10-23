#!/usr/bin/env python3
"""P12-P4 reference script: DSR/PSR, PBO (CSCV), CPCV goldens and the SL-C1 parity fixture.

Scratch data for BT7 (lab_stats, lab_splits), BT8 (ingest recompute), BT13 and BT16 (SL-C1 parity) of
.cache/p12-design/PLAN.md. Not product code and not a test: the owning tasks copy what they need into
tests/.../data/ (tests never read .cache).

Stdlib only. No clock, no network, no random module, no numpy. Rational values are fractions.Fraction;
Phi, Phi^-1, ln, exp and sqrt are decimal.Decimal at high precision. Every irrational output is computed
twice (80 and 120 significant digits) and must agree to the 40 printed places; every Phi value is computed
by two independent series (erf Taylor and Marsaglia 2004) that must agree to 90 places or more.
Synthetic data come from SplitMix64 (no seed-dependent library behaviour).

  C:/Python314/python.exe -I p12_fixtures.py build --research C:/Users/NSDAA/CRYPTO/.cache/research
  C:/Python314/python.exe -I p12_fixtures.py check
"""

# Lint exemptions for this scratch CLI (the project config excludes .cache; checked anyway):
# T201 the CLI reports by print; PLR2004 the golden constants ARE the content; E501 long docstring,
# comment and JSON description lines, and the verbatim copy of hour_close_momentum.py, which keeps
# its original long lines (fenced by fmt: off/on); FBT001 its trades(..., need_vol: bool) signature.
# ruff: noqa: T201, PLR2004, E501, FBT001
# The verbatim research functions use bare dict and unannotated locals, exactly as in the source:
# mypy: disable-error-code="type-arg,var-annotated"

from __future__ import annotations

import argparse
import decimal
import gzip
import hashlib
import itertools
import json
import math
import statistics
import sys
from decimal import Decimal
from fractions import Fraction
from math import comb
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

Num = Fraction | Decimal | int
HERE = Path(__file__).resolve().parent
PLACES = 40  # decimal places printed for irrational values
PRECISIONS = (80, 120)  # every irrational value is computed at both and must agree
LN10 = 2.302585092994046
M64 = (1 << 64) - 1
GAMMA_REF = (
    "0.577215664901532860606512090082402431042159335939923598805767"  # 60 places, cross-check only
)
PI_REF = "3.14159265358979323846264338327950288419716939937510"  # 50 places, cross-check only

# ----------------------------------------------------------------------------------------------------
# serialisation
# ----------------------------------------------------------------------------------------------------


def _enc(o: object, lvl: int = 0) -> str:
    sp = " "
    if isinstance(o, dict):
        if not o:
            return "{}"
        inner = ",\n".join(
            f"{sp * (lvl + 1)}{json.dumps(k)}: {_enc(v, lvl + 1)}" for k, v in o.items()
        )
        return "{\n" + inner + "\n" + sp * lvl + "}"
    if isinstance(o, (list, tuple)):
        if not o:
            return "[]"
        if all(not isinstance(v, (dict, list, tuple)) for v in o):
            return "[" + ", ".join(_enc(v, lvl + 1) for v in o) + "]"
        inner = ",\n".join(sp * (lvl + 1) + _enc(v, lvl + 1) for v in o)
        return "[\n" + inner + "\n" + sp * lvl + "]"
    if isinstance(o, float) and not math.isfinite(o):
        raise ValueError("non-finite float")
    if isinstance(o, (Fraction, Decimal)):
        raise TypeError(f"format {type(o).__name__} explicitly: {o!r}")
    return json.dumps(o)


def dumps(o: object) -> bytes:
    return (_enc(o) + "\n").encode("ascii")


def fs(f: Fraction | int) -> str:
    f = Fraction(f)
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


def ds(x: Decimal | Fraction, places: int = PLACES) -> str:
    ctx = decimal.Context(prec=400, rounding=decimal.ROUND_HALF_EVEN)
    if isinstance(x, Fraction):
        x = ctx.divide(Decimal(x.numerator), Decimal(x.denominator))
    q = x.quantize(Decimal(1).scaleb(-places), context=ctx)
    s = format(q, "f")
    return "0" + s[2:] if s.startswith("-0") and set(s[1:]) <= {"0", "."} else s


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ----------------------------------------------------------------------------------------------------
# high-precision arithmetic (Decimal)
# ----------------------------------------------------------------------------------------------------


def _ctx(prec: int) -> decimal.Context:
    return decimal.Context(
        prec=prec,
        rounding=decimal.ROUND_HALF_EVEN,
        Emin=-999999,
        Emax=999999,
        traps=[decimal.InvalidOperation, decimal.DivisionByZero, decimal.Overflow],
    )


def _pi(prec: int) -> Decimal:
    """Gauss-Legendre (Brent-Salamin) iteration."""
    with decimal.localcontext(_ctx(prec + 10)):
        a, b, t, q = Decimal(1), 1 / Decimal(2).sqrt(), Decimal(1) / 4, Decimal(1)
        for _ in range(prec.bit_length() + 4):
            a1 = (a + b) / 2
            b = (a * b).sqrt()
            t -= q * (a - a1) ** 2
            a = a1
            q *= 2
        r = (a + b) ** 2 / (4 * t)
    with decimal.localcontext(_ctx(prec)):
        return +r


def _euler_gamma(prec: int) -> Decimal:
    """Brent-McMillan algorithm B1: gamma = U/V with error below pi*exp(-4n)."""
    n = int(prec * LN10 / 4) + 3
    with decimal.localcontext(_ctx(prec + 20)):
        nn = Decimal(n * n)
        a = -Decimal(n).ln()
        b = Decimal(1)
        u, v = a, b
        eps = Decimal(10) ** (-(prec + 15))
        k = 0
        while True:
            k += 1
            b = b * nn / (k * k)
            a = (a * nn / k + b) / k
            u += a
            v += b
            if k > n and b <= eps * v and abs(a) <= eps * abs(u):
                break
        g = u / v
    with decimal.localcontext(_ctx(prec)):
        return +g


class HP:
    """Phi, Phi^-1 and the DSR algebra at `prec` significant digits (work precision prec + 30)."""

    def __init__(self, prec: int) -> None:
        self.prec = prec
        self.work = prec + 30
        self.ctx = _ctx(self.work)
        self.pi = _pi(self.work)
        self.gamma = _euler_gamma(self.work)
        with decimal.localcontext(self.ctx):
            self.e = Decimal(1).exp()
            self.sqrt2 = Decimal(2).sqrt()
            self.sqrt_pi = self.pi.sqrt()
            self.sqrt_2pi = (2 * self.pi).sqrt()
            self.tol = Decimal(10) ** (-(prec + 25))
            self.agree = Decimal(10) ** (-(prec + 10))
        self.max_gap = Decimal(0)
        self.cdf_calls = 0
        if not str(self.pi).startswith(PI_REF) or not str(self.gamma).startswith(GAMMA_REF):
            raise AssertionError("pi or gamma disagrees with the reference digits")

    def d(self, x: Fraction | Decimal | int | str) -> Decimal:
        with decimal.localcontext(self.ctx):
            if isinstance(x, Fraction):
                return Decimal(x.numerator) / Decimal(x.denominator)
            return +Decimal(x)

    def _cdf_taylor(self, x: Decimal) -> Decimal:
        # Phi(x) = (1 + erf(x/sqrt2))/2, erf(z) = 2/sqrt(pi) sum (-1)^n z^(2n+1) / (n! (2n+1))
        with decimal.localcontext(self.ctx):
            z = x / self.sqrt2
            z2 = z * z
            s = term = z
            n = 0
            while True:
                n += 1
                term = -term * z2 / n
                add = term / (2 * n + 1)
                s += add
                if n > z2 and abs(add) < self.tol:
                    break
            return (1 + 2 * s / self.sqrt_pi) / 2

    def _cdf_marsaglia(self, x: Decimal) -> Decimal:
        # Phi(x) = 1/2 + phi(x) (x + x^3/3 + x^5/(3*5) + ...)  (Marsaglia 2004, J. Stat. Software 11(4))
        with decimal.localcontext(self.ctx):
            x2 = x * x
            s = term = x
            n = 0
            while True:
                n += 1
                term = term * x2 / (2 * n + 1)
                s += term
                if n > x2 and abs(term) <= self.tol * abs(s):
                    break
            return Decimal(1) / 2 + s * (-x2 / 2).exp() / self.sqrt_2pi

    def cdf(self, x: Decimal | Fraction | int) -> Decimal:
        x = self.d(x)
        if abs(x) > 8:
            raise ValueError("Phi argument outside the verified range |x| <= 8")
        a = self._cdf_taylor(x)
        b = self._cdf_marsaglia(x)
        gap = abs(a - b)
        if gap > self.agree:
            raise AssertionError(f"Phi series disagree at x={x}: {gap}")
        self.max_gap = max(self.max_gap, gap)
        self.cdf_calls += 1
        return a

    def pdf(self, x: Decimal) -> Decimal:
        with decimal.localcontext(self.ctx):
            return (-(x * x) / 2).exp() / self.sqrt_2pi

    def inv(self, p: Decimal | Fraction) -> Decimal:
        p = self.d(p)
        if not 0 < p < 1:
            raise ValueError("Phi^-1 needs 0 < p < 1")
        x = self.d(
            repr(statistics.NormalDist().inv_cdf(float(p)))
        )  # float start only; Newton refines
        stop = Decimal(10) ** (-(self.prec + 20))
        for _ in range(60):
            with decimal.localcontext(self.ctx):
                dx = (self.cdf(x) - p) / self.pdf(x)
                x -= dx
            if abs(dx) < stop:
                return x
        raise AssertionError("Phi^-1 did not converge")

    def sqrt(self, x: Decimal | Fraction | int) -> Decimal:
        with decimal.localcontext(self.ctx):
            return self.d(x).sqrt()

    def emax(self, n: int) -> Decimal:
        """(1 - gamma) Phi^-1(1 - 1/N) + gamma Phi^-1(1 - 1/(N e)): expected max of N std normals."""
        if n < 2:
            raise ValueError("E[max] approximation needs N >= 2 (Phi^-1(0) is -infinity at N = 1)")
        with decimal.localcontext(self.ctx):
            p1 = 1 - Decimal(1) / n
            p2 = 1 - 1 / (n * self.e)
            return (1 - self.gamma) * self.inv(p1) + self.gamma * self.inv(p2)

    def sr0(self, v: Num, n: int) -> Decimal:
        with decimal.localcontext(self.ctx):
            return self.sqrt(v) * self.emax(n)

    def zpsr(self, sr: Num, sr_star: Num, t: int, g3: Num, g4: Num) -> Decimal:
        with decimal.localcontext(self.ctx):
            sr, sr_star, g3, g4 = self.d(sr), self.d(sr_star), self.d(g3), self.d(g4)
            den = 1 - g3 * sr + (g4 - 1) / 4 * sr * sr
            if den <= 0:
                raise ValueError("PSR denominator must be positive")
            return (sr - sr_star) * Decimal(t - 1).sqrt() / den.sqrt()

    def dsr(
        self, sr: Num, t: int, n: int, v: Num, g3: Num, g4: Num
    ) -> tuple[Decimal, Decimal, Decimal]:
        s0 = self.sr0(v, n)
        z = self.zpsr(sr, s0, t, g3, g4)
        return self.cdf(z), s0, z

    def sr_needed(
        self, t: int, n: int, v: Num, g3: Num, g4: Num, target: Num
    ) -> tuple[Decimal, Decimal]:
        """Smallest SR with DSR(SR) = target: the larger root of (SR-SR0)^2 (T-1) = z^2 (1 - g3 SR + (g4-1)/4 SR^2)."""
        z = self.inv(self.d(target))
        s0 = self.sr0(v, n)
        with decimal.localcontext(self.ctx):
            g3d, g4d = self.d(g3), self.d(g4)
            a = (t - 1) - z * z * (g4d - 1) / 4
            b = -2 * (t - 1) * s0 + z * z * g3d
            c = (t - 1) * s0 * s0 - z * z
            sr = (-b + (b * b - 4 * a * c).sqrt()) / (2 * a)
        if abs(self.zpsr(sr, s0, t, g3, g4) - z) > Decimal(10) ** (-(self.prec + 5)):
            raise AssertionError("sr_needed root check failed")
        return sr, s0


# ----------------------------------------------------------------------------------------------------
# SplitMix64 and exact moments
# ----------------------------------------------------------------------------------------------------


def splitmix64(seed: int) -> Iterator[int]:
    state = seed & M64
    while True:
        state = (state + 0x9E3779B97F4A7C15) & M64
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        yield z ^ (z >> 31)


SPLITMIX64_SEED0 = (0xE220A8397B1DCDAF, 0x6E789E6AA1B965F4, 0x06C45D188009454F)


def ints(seed: int, count: int, lo: int, hi: int) -> list[int]:
    g = splitmix64(seed)
    return [lo + next(g) % (hi - lo + 1) for _ in range(count)]


def isqrt_exact(n: int) -> int | None:
    if n < 0:
        return None
    r = math.isqrt(n)
    return r if r * r == n else None


def moments(xs: Sequence[int | Fraction]) -> dict[str, Fraction]:
    """Population (biased) central moments: m_k = sum (x - mean)^k / T."""
    t = len(xs)
    mean = Fraction(sum(xs), t)
    dev = [Fraction(x) - mean for x in xs]
    m2 = sum((d * d for d in dev), Fraction(0)) / t
    m3 = sum((d * d * d for d in dev), Fraction(0)) / t
    m4 = sum((d * d * d * d for d in dev), Fraction(0)) / t
    return {"mean": mean, "m2": m2, "m3": m3, "m4": m4}


def frac_sqrt(f: Fraction) -> Fraction | None:
    a, b = isqrt_exact(f.numerator), isqrt_exact(f.denominator)
    return None if a is None or b is None else Fraction(a, b)


def pvar(xs: Sequence[Fraction]) -> Fraction:
    m = Fraction(sum(xs), len(xs))
    return sum(((x - m) * (x - m) for x in xs), Fraction(0)) / len(xs)


def svar(xs: Sequence[Fraction]) -> Fraction:
    m = Fraction(sum(xs), len(xs))
    return sum(((x - m) * (x - m) for x in xs), Fraction(0)) / (len(xs) - 1)


# ----------------------------------------------------------------------------------------------------
# DSR / PSR goldens
# ----------------------------------------------------------------------------------------------------

SERIES_SEED_BASE = (
    1_000  # first SplitMix64 seed >= this whose series has a rational sqrt(m2) and positive mean
)
SERIES_T = 24
LEDGER_SEED = 7  # SplitMix64 seed of the 20-trial ledger example


def find_series() -> tuple[int, list[int]]:
    seed = SERIES_SEED_BASE
    while True:
        xs = ints(seed, SERIES_T, -10, 25)
        s = sum(xs)
        if s > 0 and isqrt_exact(SERIES_T * sum(x * x for x in xs) - s * s):
            return seed, xs
        seed += 1


PAPER_V = Fraction(1, 2) / 250  # V[SR] of the paper's worked example: 1/2 annual over 250 periods


def _paper_sr(hp: HP) -> Decimal:
    with decimal.localcontext(hp.ctx):
        return Decimal("2.5") / Decimal(250).sqrt()


def _dsr_psr_core(hp: HP) -> dict[str, Any]:
    """PSR core (BT7 "PSR core z^2 = 200/201")."""
    sr, t, g3, g4 = Fraction(1, 10), 101, Fraction(0), Fraction(3)
    z2 = (sr - 0) ** 2 * (t - 1) / (1 - g3 * sr + (g4 - 1) / 4 * sr * sr)
    if z2 != Fraction(200, 201):
        raise AssertionError("PSR core golden")
    z = hp.zpsr(sr, 0, t, g3, g4)
    return {
        "inputs": {"sr": fs(sr), "sr_star": "0", "t": t, "g3": fs(g3), "g4": fs(g4)},
        "z_squared": fs(z2),
        "z": ds(z),
        "psr": ds(hp.cdf(z)),
        "note": "inputs reconstructed: the plan pins only z^2 = 200/201; these moments give it exactly",
    }


def _dsr_paper_worked_example(hp: HP) -> dict[str, Any]:
    """Bailey and Lopez de Prado (2014) worked example."""
    sr_d = _paper_sr(hp)
    v = PAPER_V
    em = hp.emax(100)
    p_dsr, s0, zz = hp.dsr(sr_d, 1250, 100, v, -3, 10)
    if round(float(s0), 4) != 0.1132 or round(float(p_dsr), 4) != 0.9004:
        raise AssertionError("paper worked example not reproduced")
    with decimal.localcontext(hp.ctx):
        s0_ann = s0 * Decimal(250).sqrt()
    return {
        "source": "Bailey and Lopez de Prado 2014, The Deflated Sharpe Ratio, J. Portfolio Management 40(5); "
        "the paper prints SR0 0.1132 and DSR 0.9004",
        "inputs": {
            "sr_annual": "5/2",
            "periods_per_year": 250,
            "sr": "5/2 / sqrt(250)",
            "sr_decimal": ds(sr_d),
            "t": 1250,
            "n": 100,
            "v_annual": "1/2",
            "v": fs(v),
            "g3": "-3",
            "g4": "10",
        },
        "e_max_z": ds(em),
        "sr0": ds(s0),
        "sr0_annualised": ds(s0_ann),
        "z": ds(zz),
        "dsr": ds(p_dsr),
        "rounded_4dp": {"sr0": "0.1132", "dsr": "0.9004"},
    }


def _dsr_expected_max(hp: HP) -> list[dict[str, Any]]:
    """Expected maximum of N standard normals (the bracket of SR0)."""
    return [
        {"n": n, "e_max_z": ds(hp.emax(n))}
        for n in (2, 3, 5, 10, 20, 30, 100, 240, 300, 1000, 10**4, 10**5, 10**6)
    ]


def _dsr_monotone_in_n(hp: HP) -> dict[str, Any]:
    """DSR non-increasing in N (paper example with N varied)."""
    sr_d = _paper_sr(hp)
    v = PAPER_V
    mono = []
    prev = None
    for n in (2, 3, 5, 10, 30, 100, 300, 1000, 10**4, 10**5, 10**6):
        val, s0n, _ = hp.dsr(sr_d, 1250, n, v, -3, 10)
        if prev is not None and not val < prev:
            raise AssertionError("DSR not decreasing in N")
        prev = val
        mono.append({"n": n, "sr0": ds(s0n), "dsr": ds(val)})
    return {
        "inputs": "paper worked example with N varied",
        "rows": mono,
        "n_equals_1": {
            "status": "UNDEFINED_BY_FORMULA",
            "why": "the formula is undefined at N = 1 (Phi^-1(1 - 1/1) = Phi^-1(0) = -infinity); its limit as N "
            "goes to 1 from above is SR0 = -infinity, so DSR = Phi(+infinity) = 1; with the exact E[max of 1 std "
            "normal] = 0 instead of the formula, the value is PSR(SR* = 0), given in psr_at_sr_star_0 for "
            "reference only; the plan does not pin which handling BT7 uses",
            "psr_at_sr_star_0": ds(hp.cdf(hp.zpsr(sr_d, 0, 1250, -3, 10))),
        },
    }


def _dsr_hurdle_table(hp: HP) -> dict[str, Any]:
    """Hurdle table (validation-stats tables.py table 1; plan 4.5 quotes three cells)."""
    rows: list[dict[str, Any]] = []
    for n in (10, 100, 1000, 10**4, 10**5):
        for t_obs in (200, 500, 1000, 2000, 5000):
            need, s0h = hp.sr_needed(t_obs, n, Fraction(1, t_obs), 0, 3, Fraction(95, 100))
            with decimal.localcontext(hp.ctx):
                mean_r = need * Decimal("1.3")
            rows.append(
                {
                    "n": n,
                    "t": t_obs,
                    "sr0": ds(s0h),
                    "sr_needed": ds(need),
                    "mean_r_needed_at_sd_1_3": ds(mean_r),
                }
            )
    quoted = {(10, 1000): "0.133", (1000, 1000): "0.202", (100000, 1000): "0.249"}
    for r in rows:
        q = quoted.get((r["n"], r["t"]))
        if q is not None and f"{Decimal(r['mean_r_needed_at_sd_1_3']):.3f}" != q:
            raise AssertionError(f"plan hurdle {q} not reproduced at {r['n']}, {r['t']}")
    fat, s0f = hp.sr_needed(1000, 1000, Fraction(1, 1000), -1, 8, Fraction(95, 100))
    with decimal.localcontext(hp.ctx):
        fat_r = fat * Decimal("1.3")
    if f"{fat:.4f}" != "0.1601" or f"{fat_r:.3f}" != "0.208":
        raise AssertionError("fat-tail hurdle not reproduced")
    return {
        "inputs": "V = 1/T, g3 = 0, g4 = 3, target DSR 95/100; mean R = SR x 1.3 (sd 1.3R)",
        "plan_quoted": {"n10_t1000": "0.133", "n1000_t1000": "0.202", "n100000_t1000": "0.249"},
        "rows": rows,
        "fat_tail": {
            "inputs": {
                "n": 1000,
                "t": 1000,
                "v": "1/1000",
                "g3": "-1",
                "g4": "8",
                "target": "95/100",
            },
            "sr0": ds(s0f),
            "sr_needed": ds(fat),
            "mean_r_needed_at_sd_1_3": ds(fat_r),
            "tables_out": "SR needed 0.1601 (0.208 R)",
        },
    }


def _dsr_v_rule(hp: HP) -> list[dict[str, Any]]:
    """V rule: V = max(cross-trial variance, 1/T), both variance conventions shown."""
    v_cases = []
    for name, srs in (
        ("variance_dominates", [Fraction(x, 100) for x in (10, 15, -5, 20, 0, 5, 25, -10, 30, 10)]),
        ("floor_dominates", [Fraction(x, 1000) for x in (10, 15, 20, 5, 10)]),
    ):
        t_obs = 500
        vp, vs = pvar(srs), svar(srs)
        floor = Fraction(1, t_obs)
        best = max(srs)
        case: dict[str, Any] = {
            "name": name,
            "trial_srs": [fs(x) for x in srs],
            "t": t_obs,
            "n": len(srs),
            "best_sr": fs(best),
            "g3": "0",
            "g4": "3",
            "one_over_t": fs(floor),
            "variance_population": fs(vp),
            "variance_sample": fs(vs),
        }
        for label, var in (("population", vp), ("sample", vs)):
            vv = max(var, floor)
            val, s0v, _ = hp.dsr(best, t_obs, len(srs), vv, 0, 3)
            case[f"v_{label}"] = fs(vv)
            case[f"v_{label}_branch"] = "variance" if var > floor else "one_over_t"
            case[f"sr0_{label}"] = ds(s0v)
            case[f"dsr_{label}"] = ds(val)
        v_cases.append(case)
    return v_cases


def _dsr_series_end_to_end(hp: HP) -> dict[str, Any]:
    """End-to-end exact series: every moment rational, z^2 rational."""
    seed, xs = find_series()
    mo = moments(xs)
    sd = frac_sqrt(mo["m2"])
    if sd is None or sd == 0:
        raise AssertionError("series search")
    sr_s = mo["mean"] / sd
    g3_s = mo["m3"] / (mo["m2"] * sd)
    g4_s = mo["m4"] / (mo["m2"] * mo["m2"])
    t_s = len(xs)
    z2_s = sr_s**2 * (t_s - 1) / (1 - g3_s * sr_s + (g4_s - 1) / 4 * sr_s**2)
    z_s = hp.zpsr(sr_s, 0, t_s, g3_s, g4_s)
    dsr_s, s0_s, zd_s = hp.dsr(sr_s, t_s, 10, Fraction(1, t_s), g3_s, g4_s)
    return {
        "series_tenths_of_r": xs,
        "generator": f"SplitMix64 seed {seed} (first seed >= {SERIES_SEED_BASE} with T*sum(x^2) - sum(x)^2 a perfect "
        f"square and sum(x) > 0), x = -10 + next() mod 36, T = {SERIES_T}",
        "t": t_s,
        "mean": fs(mo["mean"]),
        "m2": fs(mo["m2"]),
        "sd_population": fs(sd),
        "m3": fs(mo["m3"]),
        "m4": fs(mo["m4"]),
        "sr": fs(sr_s),
        "g3": fs(g3_s),
        "g4_raw": fs(g4_s),
        "psr_vs_0": {"z_squared": fs(z2_s), "z": ds(z_s), "psr": ds(hp.cdf(z_s))},
        "dsr_n10_v_1_over_t": {
            "n": 10,
            "v": fs(Fraction(1, t_s)),
            "sr0": ds(s0_s),
            "z": ds(zd_s),
            "dsr": ds(dsr_s),
        },
        "scale_invariance": "the series in R (x/10) gives the same SR, g3, g4 and z",
    }


def _dsr_gate_clause(hp: HP) -> list[dict[str, Any]]:
    """Gate clause: DSR_family >= 0.95 AND DSR_global >= 0.50."""
    gate_rows = []
    for sr_g, n_fam, n_glob in (
        (Fraction(3, 20), 10, 240),
        (Fraction(9, 100), 10, 240),
        (Fraction(11, 100), 10, 100000),
    ):
        t_obs, g3g, g4g = 1000, Fraction(2, 5), Fraction(29, 20)
        fam, s0a, _ = hp.dsr(sr_g, t_obs, n_fam, Fraction(1, t_obs), g3g, g4g)
        glob, s0b, _ = hp.dsr(sr_g, t_obs, n_glob, Fraction(1, t_obs), g3g, g4g)
        ok_f, ok_g = fam >= Decimal("0.95"), glob >= Decimal("0.5")
        gate_rows.append(
            {
                "inputs": {
                    "sr": fs(sr_g),
                    "t": t_obs,
                    "g3": fs(g3g),
                    "g4": fs(g4g),
                    "v": fs(Fraction(1, t_obs)),
                    "n_family": n_fam,
                    "n_global": n_glob,
                },
                "sr0_family": ds(s0a),
                "dsr_family": ds(fam),
                "sr0_global": ds(s0b),
                "dsr_global": ds(glob),
                "family_pass": ok_f,
                "global_pass": ok_g,
                "verdict": "PASS" if ok_f and ok_g else "FAIL",
            }
        )
    verdicts = [(r["family_pass"], r["global_pass"]) for r in gate_rows]
    if verdicts != [(True, True), (False, True), (True, False)]:
        raise AssertionError(f"gate clause rows changed: {verdicts}")
    return gate_rows


def _dsr_ledger_example(hp: HP) -> dict[str, Any]:
    """Trial ledger example and the M12-14 mutant values."""
    raw = ints(LEDGER_SEED, 20, -100, 200)
    srs_l = [Fraction(x, 1000) for x in raw]
    t_obs = 500
    best = max(srs_l)
    v_all = max(pvar(srs_l), Fraction(1, t_obs))
    good, s0_all, _ = hp.dsr(best, t_obs, len(srs_l), v_all, 0, 3)
    passing = [x for x in srs_l if x > 0]
    v_pass = max(pvar(passing), Fraction(1, t_obs))
    mut_pass, _, _ = hp.dsr(best, t_obs, len(passing), v_pass, 0, 3)
    mut_n1 = hp.cdf(hp.zpsr(best, 0, t_obs, 0, 3))
    if not (mut_pass > good and mut_n1 > good):
        raise AssertionError("ledger mutants do not move the value")
    return {
        "trial_srs": [fs(x) for x in srs_l],
        "generator": f"SplitMix64 seed {LEDGER_SEED}, SR = (-100 + next() mod 301)/1000, 20 trials",
        "t": t_obs,
        "g3": "0",
        "g4": "3",
        "best_sr": fs(best),
        "n": len(srs_l),
        "v": fs(v_all),
        "v_rule": "population variance against 1/T",
        "sr0": ds(s0_all),
        "dsr": ds(good),
        "mutant_values": {
            "M12-14_passing_trials_only": {
                "n": len(passing),
                "v": fs(v_pass),
                "dsr": ds(mut_pass),
                "rule": "only trials with SR > 0 counted",
            },
            "M12-14_n_equals_1": {"dsr": ds(mut_n1), "rule": "no deflation: PSR against 0"},
        },
    }


def dsr_doc(hp: HP) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "fixture": "P12-P4 DSR and PSR goldens",
        "plan": ".cache/p12-design/PLAN.md 4.5 (DSR) and BT7 tests (PSR core z^2 = 200/201; goldens SR0 0.1132, "
        "DSR 0.9004; DSR non-increasing in N); hurdle numbers of 4.5 (0.133R, 0.202R, 0.249R at n_eff 1,000)",
        "formulas": {
            "psr": "PSR(SR*) = Phi( (SR - SR*) * sqrt(T - 1) / sqrt(1 - g3*SR + (g4 - 1)/4 * SR^2) )",
            "sr0": "SR0 = sqrt(V) * ( (1 - gamma) * Phi^-1(1 - 1/N) + gamma * Phi^-1(1 - 1/(N*e)) )",
            "dsr": "DSR = PSR(SR0)",
            "v_rule": "V = max(cross-trial variance of the trials' SR, 1/T)",
            "gate": "DSR_family >= 95/100 AND DSR_global >= 1/2",
            "sr_needed": "larger root of a SR^2 + b SR + c = 0 with z = Phi^-1(target), a = (T-1) - z^2 (g4-1)/4, "
            "b = -2 (T-1) SR0 + z^2 g3, c = (T-1) SR0^2 - z^2",
        },
        "conventions": {
            "sr": "per observation (per episode), never annualised; T = number of observations (n_eff in the program)",
            "g3": "skewness m3 / m2^(3/2) from population (biased) central moments",
            "g4": "RAW kurtosis m4 / m2^2 (3 for a normal distribution), not excess kurtosis",
            "sample_sr": "series goldens use SR = mean / sqrt(m2) with the population m2",
            "numbers": "p/q strings are exact; decimal strings are rounded half-even to 40 places",
        },
        "constants": {
            "euler_gamma": ds(hp.gamma),
            "pi": ds(hp.pi),
            "e": ds(hp.e),
            "phi_inv_0_95": ds(hp.inv(Fraction(95, 100))),
        },
    }

    doc["psr_core"] = _dsr_psr_core(hp)
    doc["paper_worked_example"] = _dsr_paper_worked_example(hp)
    doc["expected_max"] = _dsr_expected_max(hp)
    doc["monotone_in_n"] = _dsr_monotone_in_n(hp)
    doc["hurdle_table"] = _dsr_hurdle_table(hp)
    doc["v_rule"] = _dsr_v_rule(hp)
    doc["series_end_to_end"] = _dsr_series_end_to_end(hp)
    doc["gate_clause"] = _dsr_gate_clause(hp)
    doc["ledger_example"] = _dsr_ledger_example(hp)
    return doc


# ----------------------------------------------------------------------------------------------------
# PBO by CSCV
# ----------------------------------------------------------------------------------------------------

ORACLE_3X4 = [
    [3, 3, -3, 1],
    [-3, -1, 0, -1],
    [3, -3, 1, 0],
]  # validation-stats/oracle_search.py, config x block
S12_T, S12_CANDIDATES, S12_S = 360, 16, 12
S12_SEED_BASE = 100  # first seed >= this whose noise matrix is tie-free for both metrics
S12_PLANTED_DELTA = 150  # column 0 shifted by +150 (0.15 R) per row
SMALL_SEED_BASE = 200
NO_EDGE_SEED_BASE = 300


class Perf:
    __slots__ = ("mean", "var")

    def __init__(self, s: int, q: int, n: int) -> None:
        self.mean = Fraction(s, n)
        self.var = Fraction(q, n) - self.mean * self.mean


def mean_cmp(a: Perf, b: Perf) -> int:
    return (a.mean > b.mean) - (a.mean < b.mean)


def sharpe_cmp(a: Perf, b: Perf) -> int:
    """Exact comparison of mean/sqrt(var); a zero-variance zero-mean column (CASH) has Sharpe 0."""
    sa = (a.mean > 0) - (a.mean < 0)
    sb = (b.mean > 0) - (b.mean < 0)
    if sa != sb:
        return (sa > sb) - (sa < sb)
    if sa == 0:
        return 0
    if a.var == 0 or b.var == 0:
        raise ValueError("zero variance with a non-zero mean")
    lhs, rhs = a.mean * a.mean * b.var, b.mean * b.mean * a.var
    c = (lhs > rhs) - (lhs < rhs)
    return c if sa > 0 else -c


CMP: dict[str, Callable[[Perf, Perf], int]] = {"mean": mean_cmp, "sharpe": sharpe_cmp}


def cscv(matrix: Sequence[Sequence[int]], s_blocks: int, metric: str) -> list[dict[str, Any]]:
    """Bailey, Borwein, Lopez de Prado and Zhu (2017) CSCV over a T x N matrix (rows = time)."""
    t_rows, n_cols = len(matrix), len(matrix[0])
    if t_rows % s_blocks:
        raise ValueError("T must be a multiple of S in these goldens")
    m = t_rows // s_blocks
    bsum = [
        [sum(matrix[r][j] for r in range(b * m, (b + 1) * m)) for j in range(n_cols)]
        for b in range(s_blocks)
    ]
    bsq = [
        [sum(matrix[r][j] ** 2 for r in range(b * m, (b + 1) * m)) for j in range(n_cols)]
        for b in range(s_blocks)
    ]
    cmp = CMP[metric]
    out = []
    for combo in itertools.combinations(range(s_blocks), s_blocks // 2):
        oos = tuple(b for b in range(s_blocks) if b not in combo)
        n_half = m * len(combo)
        isp = [
            Perf(sum(bsum[b][j] for b in combo), sum(bsq[b][j] for b in combo), n_half)
            for j in range(n_cols)
        ]
        oosp = [
            Perf(sum(bsum[b][j] for b in oos), sum(bsq[b][j] for b in oos), n_half)
            for j in range(n_cols)
        ]
        star = 0
        for j in range(1, n_cols):
            if cmp(isp[j], isp[star]) > 0:
                star = j
        is_ties = sum(1 for j in range(n_cols) if j != star and cmp(isp[j], isp[star]) == 0)
        rank = 1 + sum(1 for j in range(n_cols) if cmp(oosp[j], oosp[star]) < 0)
        oos_ties = sum(1 for j in range(n_cols) if j != star and cmp(oosp[j], oosp[star]) == 0)
        out.append(
            {
                "is": combo,
                "oos": oos,
                "star": star,
                "rank": rank,
                "ties": is_ties + oos_ties,
                "isp": isp,
                "oosp": oosp,
            }
        )
    return out


def pbo_of(rows: list[dict[str, Any]], n_cols: int) -> Fraction:
    # w = rank/(N+1) <= 1/2  <=>  lambda = ln(w/(1-w)) <= 0
    return Fraction(sum(1 for r in rows if 2 * r["rank"] <= n_cols + 1), len(rows))


def pbo_summary(rows: list[dict[str, Any]], n_cols: int, cash_col: int | None) -> dict[str, Any]:
    c = len(rows)
    lam_le0 = sum(1 for r in rows if 2 * r["rank"] <= n_cols + 1)
    out: dict[str, Any] = {
        "combinations": c,
        "lambda_le_0": lam_le0,
        "pbo": fs(Fraction(lam_le0, c)),
        "pbo_decimal": ds(Fraction(lam_le0, c), 12),
        "ties": sum(r["ties"] for r in rows),
    }
    if cash_col is not None:
        cb = sum(1 for r in rows if r["star"] == cash_col)
        out["cash_best"] = cb
        out["cash_best_fraction"] = fs(Fraction(cb, c))
        out["no_edge"] = 2 * cb >= c
    return out


def pbo_mutants(
    matrix: list[list[int]], s_blocks: int, metric: str, cash_col: int | None
) -> dict[str, str]:
    rows = cscv(matrix, s_blocks, metric)
    n_cols = len(matrix[0])
    c = len(rows)
    flipped = Fraction(sum(1 for r in rows if 2 * r["rank"] >= n_cols + 1), c)  # counts lambda >= 0
    strict = Fraction(sum(1 for r in rows if 2 * r["rank"] < n_cols + 1), c)  # lambda < 0 only
    cut_rows = [r for r in rows if 0 in r["is"]]  # each (J, complement) pair once
    cut = pbo_of(cut_rows, n_cols)
    out = {
        "logit_sign_flipped": fs(flipped),
        "boundary_strict_lambda_lt_0": fs(strict),
        "combinations_cut_to_block0_in_is": fs(cut),
    }
    if cash_col is not None:
        no_cash = [[v for j, v in enumerate(row) if j != cash_col] for row in matrix]
        out["cash_column_dropped"] = fs(pbo_of(cscv(no_cash, s_blocks, metric), n_cols - 1))
    return out


def tie_free(matrix: list[list[int]], s_blocks: int, metrics: Sequence[str]) -> bool:
    try:
        return all(sum(r["ties"] for r in cscv(matrix, s_blocks, m)) == 0 for m in metrics)
    except ValueError:
        return False


def noise_matrix(
    seed: int, t_rows: int, n_cand: int, lo: int, hi: int, drift: int = 0
) -> list[list[int]]:
    vals = ints(seed, t_rows * n_cand, lo, hi)
    return [[vals[r * n_cand + j] + drift for j in range(n_cand)] + [0] for r in range(t_rows)]


def first_tie_free(
    base: int, make: Callable[[int], list[list[int]]], s_blocks: int, metrics: Sequence[str]
) -> int:
    seed = base
    while not tie_free(make(seed), s_blocks, metrics):
        seed += 1
    return seed


def combo_table(rows: list[dict[str, Any]], *, with_perf: bool) -> list[dict[str, Any]]:
    out = []
    for i, r in enumerate(rows):
        e: dict[str, Any] = {
            "c": i,
            "is": list(r["is"]),
            "oos": list(r["oos"]),
            "star": r["star"],
            "rank": r["rank"],
        }
        if with_perf:
            e["is_mean"] = [fs(p.mean) for p in r["isp"]]
            e["oos_mean"] = [fs(p.mean) for p in r["oosp"]]
        out.append(e)
    return out


def pbo_doc() -> dict[str, Any]:
    doc: dict[str, Any] = {
        "fixture": "P12-P4 PBO (CSCV) goldens",
        "plan": ".cache/p12-design/PLAN.md 4.5 (PBO: CSCV, S = 12, 924 combinations, CASH column, NO_EDGE at >= 50% "
        "CASH-best, >= 16 candidates) and BT7 (3x4 matrix gives 2/3; noise about 0.5; planted edge low; mutations "
        "M12-16 combinations cut or logit sign flipped, CASH column dropped)",
        "source": "Bailey, Borwein, Lopez de Prado and Zhu 2017, The Probability of Backtest Overfitting, "
        "J. Computational Finance 20(4); CSCV",
        "algorithm": [
            "M is T x N: rows are consecutive observations (time), columns are candidates; CASH is a column of zeros",
            "split the rows into S contiguous blocks of T/S rows (block b = rows b*T/S .. (b+1)*T/S - 1)",
            (
                "for every combination J of S/2 blocks (itertools.combinations order): IS = rows of J pooled, "
                "OOS = rows of the complement pooled"
            ),
            (
                "performance per column on IS and OOS: 'mean' = pooled mean; 'sharpe' = pooled mean / pooled "
                "population sd (CASH: 0)"
            ),
            "n* = the IS-best column; rank = 1 + number of columns whose OOS performance is strictly below n*'s",
            "w = rank / (N + 1); lambda = ln(w / (1 - w)); N counts every column including CASH",
            "PBO = (number of combinations with lambda <= 0, i.e. 2*rank <= N + 1) / C(S, S/2)",
            "NO_EDGE when CASH is the IS-best in at least half of the combinations",
        ],
        "conventions": {
            "boundary": "lambda = 0 (w = 1/2) counts as overfit; the plan's 3x4 golden (2/3) requires it",
            "ties": "every golden here is tie-free for its metric(s) ('ties': 0); the tie rule is left to BT7",
            "blocks": "T is a multiple of S in every golden; unequal blocks are not covered",
            "cash_in_n": "CASH is one of the N columns (16 candidates + CASH = 17 in the S = 12 goldens)",
        },
        "combinatorics": {
            "C(8,4)": comb(8, 4),
            "C(10,5)": comb(10, 5),
            "C(12,6)": comb(12, 6),
            "C(16,8)": comb(16, 8),
            "note": "the paper prints 12,780 for S = 16; C(16,8) is 12,870",
        },
    }

    # the 3x4 oracle (config x block block-sums -> one row per block)
    mat = [[ORACLE_3X4[j][b] for j in range(3)] for b in range(4)]
    rows = cscv(mat, 4, "mean")
    summ = pbo_summary(rows, 3, None)
    if summ["pbo"] != "2/3" or summ["ties"]:
        raise AssertionError("3x4 oracle")
    doc["oracle_3x4"] = {
        "source": ".cache/p12-design/validation-stats/oracle_search.py (seed 5)",
        "matrix_rows_are_blocks": mat,
        "s": 4,
        "metric": "mean",
        "summary": summ,
        "per_combination": combo_table(rows, with_perf=True),
        "mutant_values": pbo_mutants(mat, 4, "mean", None),
        "note": "two of the four overfit combinations sit at w = 1/2; flipping the logit sign also gives 2/3 here, so "
        "the S = 12 goldens are the ones that kill that mutation",
    }

    # small CASH golden: 4 candidates + CASH, S = 6, T = 12
    def small(seed: int) -> list[list[int]]:
        return noise_matrix(seed, 12, 4, -5, 5)

    seed_s = first_tie_free(SMALL_SEED_BASE, small, 6, ("mean", "sharpe"))
    mat_s = small(seed_s)
    doc["cash_small"] = {
        "generator": f"SplitMix64 seed {seed_s} (first tie-free seed >= {SMALL_SEED_BASE}); x = -5 + next() mod 11, "
        "row-major over 4 candidates; column 4 = CASH",
        "matrix": mat_s,
        "s": 6,
        "cash_col": 4,
        "metrics": {},
    }
    for metric in ("mean", "sharpe"):
        rows = cscv(mat_s, 6, metric)
        doc["cash_small"]["metrics"][metric] = {
            "summary": pbo_summary(rows, 5, 4),
            "per_combination": combo_table(rows, with_perf=metric == "mean"),
            "mutant_values": pbo_mutants(mat_s, 6, metric, 4),
        }

    # NO_EDGE golden: 4 candidates with a negative drift + CASH
    def no_edge(seed: int) -> list[list[int]]:
        return noise_matrix(seed, 12, 4, -5, 5, drift=-2)

    seed_n = first_tie_free(NO_EDGE_SEED_BASE, no_edge, 6, ("mean",))
    mat_n = no_edge(seed_n)
    rows = cscv(mat_n, 6, "mean")
    summ_n = pbo_summary(rows, 5, 4)
    if not summ_n["no_edge"]:
        raise AssertionError("NO_EDGE golden")
    doc["no_edge_small"] = {
        "generator": f"SplitMix64 seed {seed_n} (first tie-free seed >= {NO_EDGE_SEED_BASE}); x = -7 + next() mod 11 "
        "(drift -2), column 4 = CASH",
        "matrix": mat_n,
        "s": 6,
        "cash_col": 4,
        "metric": "mean",
        "summary": summ_n,
        "per_combination": combo_table(rows, with_perf=False),
    }

    # S = 12: 16 candidates + CASH, T = 360, noise and planted edge
    def s12(seed: int) -> list[list[int]]:
        return noise_matrix(seed, S12_T, S12_CANDIDATES, -1000, 1000)

    def planted(m: list[list[int]]) -> list[list[int]]:
        return [[v + (S12_PLANTED_DELTA if j == 0 else 0) for j, v in enumerate(row)] for row in m]

    seed12 = S12_SEED_BASE
    while not (
        tie_free(s12(seed12), S12_S, ("mean", "sharpe"))
        and tie_free(planted(s12(seed12)), S12_S, ("mean", "sharpe"))
    ):
        seed12 += 1
    noise = s12(seed12)
    doc["s12"] = {
        "generator": f"SplitMix64 seed {seed12} (first seed >= {S12_SEED_BASE} tie-free for both matrices and both "
        f"metrics); x = -1000 + next() mod 2001 (R in thousandths), row-major over {S12_CANDIDATES} candidates; "
        f"column {S12_CANDIDATES} = CASH",
        "t": S12_T,
        "s": S12_S,
        "rows_per_block": S12_T // S12_S,
        "cash_col": S12_CANDIDATES,
        "noise_matrix": noise,
        "planted_rule": f"planted = noise with column 0 + {S12_PLANTED_DELTA} on every row",
        "cases": {},
    }
    for name, m in (("noise", noise), ("planted", planted(noise))):
        case: dict[str, Any] = {}
        for metric in ("mean", "sharpe"):
            rows = cscv(m, S12_S, metric)
            case[metric] = {
                "summary": pbo_summary(rows, S12_CANDIDATES + 1, S12_CANDIDATES),
                "star_rank_by_combination": [[r["star"], r["rank"]] for r in rows],
                "mutant_values": pbo_mutants(m, S12_S, metric, S12_CANDIDATES),
            }
        doc["s12"]["cases"][name] = case
    pl = Fraction(doc["s12"]["cases"]["planted"]["mean"]["summary"]["pbo"])
    nz = Fraction(doc["s12"]["cases"]["noise"]["mean"]["summary"]["pbo"])
    if not pl < Fraction(1, 5) < nz:
        raise AssertionError(f"planted {pl} / noise {nz} not on the expected sides of 1/5")
    return doc


# ----------------------------------------------------------------------------------------------------
# CPCV
# ----------------------------------------------------------------------------------------------------

DAY = 86_400
FUNDING_TOL_S = 15
CPCV10_SEED_BASE = 500
CPCV10_EPISODES = 300


def cpcv_design(n: int, k: int) -> tuple[list[tuple[int, ...]], list[list[int]]]:
    splits = list(itertools.combinations(range(n), k))
    phi = k * comb(n, k) // n
    paths = [[-1] * n for _ in range(phi)]
    for g in range(n):
        tests = [i for i, s in enumerate(splits) if g in s]
        if len(tests) != phi or phi != comb(n - 1, k - 1):
            raise AssertionError("path count")
        for p, i in enumerate(tests):
            paths[p][g] = i
    return splits, paths


def cpcv_groups(
    window: int, max_hold: int, lookback: int, n_default: int = 10, n_min: int = 6
) -> tuple[int | str, Fraction]:
    h = max(Fraction(max_hold), Fraction(lookback), Fraction(window, 100))
    if Fraction(window, n_default) >= 3 * h:
        return n_default, h
    n = math.floor(Fraction(window) / (3 * h))
    return (n if n >= n_min else "NOT_APPLICABLE"), h


def purge_embargo(
    episodes: Sequence[tuple[int, int]],
    w0: int,
    w1: int,
    n: int,
    test_groups: Sequence[int],
    h: Fraction,
    *,
    purge_on: bool = True,
) -> dict[str, list[int]]:
    length = Fraction(w1 - w0, n)
    blocks = [(w0 + g * length, w0 + (g + 1) * length) for g in test_groups]
    out: dict[str, list[int]] = {"test": [], "purged": [], "embargoed": [], "train": []}
    for i, (t, e) in enumerate(episodes):
        if math.floor((t - w0) / length) in test_groups:
            out["test"].append(i)
            continue
        purge = purge_on and any(t < b1 and e + FUNDING_TOL_S >= b0 for b0, b1 in blocks)
        embargo = any(b1 <= t < b1 + h for _, b1 in blocks)
        if purge and embargo:
            raise AssertionError("purge and embargo overlap")
        out["purged" if purge else "embargoed" if embargo else "train"].append(i)
    return out


SMALL_EPISODES = [
    (100, 900),
    (9000, 9984),
    (9000, 9985),
    (9500, 10300),
    (10000, 10600),
    (10899, 11500),
    (10900, 11000),
    (15000, 15500),
    (19999, 20500),
    (20000, 20100),
    (25000, 25900),
    (29100, 29985),
    (30000, 30500),
    (35000, 35010),
    (39990, 40005),
    (40005, 40100),
    (45000, 45600),
    (49985, 49999),
    (50000, 50001),
    (55000, 55900),
    (59500, 59999),
]


def percentile_type7(xs: Sequence[Fraction], p: Fraction) -> Fraction:
    s = sorted(xs)
    h = (len(s) - 1) * p
    lo = math.floor(h)
    return s[lo] + (h - lo) * (s[min(lo + 1, len(s) - 1)] - s[lo])


def percentile_nearest_rank(xs: Sequence[Fraction], p: Fraction) -> Fraction:
    s = sorted(xs)
    return s[max(math.ceil(p * len(s)), 1) - 1]


def cpcv10_data(seed: int) -> tuple[list[tuple[int, int]], list[list[int]]]:
    w = 365 * DAY
    g = splitmix64(seed)
    raw = []
    for _ in range(CPCV10_EPISODES):
        t = next(g) % (w - 3600)
        raw.append((t, t + 60 + next(g) % 3541))
    length = w // 10
    for gi in range(1, 10):  # deterministic boundary episodes so that purging is exercised
        b = gi * length
        raw.append((b - 1800, b + 1799))  # spans the boundary
        raw.append((b - 1000, b - FUNDING_TOL_S))  # e + 15 == b0: purged by the >= rule
    eps = sorted(raw)
    r = []
    for v in range(3):
        row = []
        for t, _ in eps:
            grp = t // length
            favoured = (v == 0 and grp <= 3) or (v == 1 and 4 <= grp <= 6) or (v == 2 and grp >= 7)
            row.append(-1500 + next(g) % 3001 + (300 if favoured else 0))
        r.append(row)
    return eps, r


def cpcv10_eval(seed: int) -> dict[str, Any] | None:
    eps, r = cpcv10_data(seed)
    if len({t for t, _ in eps}) != len(eps):
        return None
    w = 365 * DAY
    n_groups, h = cpcv_groups(w, 3600, 7 * DAY)
    splits, paths = cpcv_design(10, 2)
    per_split: list[dict[str, Any]] = []
    for s in splits:
        pe = purge_embargo(eps, 0, w, 10, s, h)
        means = [Fraction(sum(r[v][i] for i in pe["train"]), len(pe["train"])) for v in range(3)]
        best = max(range(3), key=lambda v: means[v])
        if sum(1 for m in means if m == means[best]) != 1:
            return None
        per_split.append({"sets": pe, "means": means, "selected": best})
    length = w // 10
    groups = [[i for i, (t, _) in enumerate(eps) if t // length == gi] for gi in range(10)]
    path_means = []
    for p in paths:
        tot = sum(r[per_split[p[gi]]["selected"]][i] for gi in range(10) for i in groups[gi])
        path_means.append(Fraction(tot, len(eps)))
    if len({ps["selected"] for ps in per_split}) < 2:
        return None
    return {
        "eps": eps,
        "r": r,
        "h": h,
        "n_groups": n_groups,
        "per_split": per_split,
        "path_means": path_means,
        "splits": splits,
        "paths": paths,
    }


def cpcv_doc() -> dict[str, Any]:
    doc: dict[str, Any] = {
        "fixture": "P12-P4 CPCV goldens",
        "plan": ".cache/p12-design/PLAN.md 4.5 (purge if t_i < b1 and e_i + 15 s >= b0; embargo h = max(max_hold, "
        "feature lookback, 1% of the window); CPCV N 10, k 2, 45 splits, 9 paths; J = 10th percentile of path mean "
        "R_net; group shorter than 3 x embargo -> N = floor(window / (3 x embargo)) >= 6 else NOT_APPLICABLE) and BT7",
        "source": "Lopez de Prado 2018, Advances in Financial Machine Learning, ch. 7 (purging, embargo) and ch. 12 "
        "(combinatorial purged cross-validation)",
        "conventions": {
            "groups": "N contiguous groups of equal TIME length L = window/N over [W0, W1); an episode belongs to the "
            "group of its entry time t_i: floor((t_i - W0)/L)",
            "splits": "itertools.combinations(range(N), k) order; split index = position in that list",
            "paths": "phi = k*C(N,k)/N paths; for group g, the splits that test g in split order are assigned to "
            "paths 0..phi-1; paths[p][g] = split index",
            "purge": "a non-test episode is purged if, for some test group block [b0, b1): t_i < b1 and "
            "e_i + 15 >= b0 (seconds)",
            "embargo": "a non-test, non-purged episode is embargoed if, for some test group block, b1 <= t_i < b1 + h "
            "(half-open; the plan does not pin the right end)",
            "adjacent_test_groups": "treated as separate blocks; the result equals treating them as one block",
            "train": "all episodes minus test, purged and embargoed",
            "j_percentile": "the plan does not pin the 10th-percentile rule on 9 paths; both nearest-rank (= the "
            "minimum) and Hyndman-Fan type 7 (linear) are given",
        },
    }
    designs = {}
    for n, k in ((10, 2), (8, 2), (6, 2)):
        splits, paths = cpcv_design(n, k)
        designs[f"N{n}_k{k}"] = {
            "splits": len(splits),
            "paths": len(paths),
            "tests_per_group": comb(n - 1, k - 1),
            "split_groups": [list(s) for s in splits],
            "path_split_index": paths,
        }
    if designs["N10_k2"]["splits"] != 45 or designs["N10_k2"]["paths"] != 9:
        raise AssertionError("45 splits and 9 paths")
    doc["designs"] = designs

    fb = []
    for label, window, hold, look in (
        ("365d hold 1h lookback 7d", 365 * DAY, 3600, 7 * DAY),
        ("360d lookback 12d: group = 3h exactly", 360 * DAY, 3600, 12 * DAY),
        ("360d lookback 12d + 1s", 360 * DAY, 3600, 12 * DAY + 1),
        ("365d lookback 14d", 365 * DAY, 3600, 14 * DAY),
        ("365d lookback 20d: N = 6", 365 * DAY, 3600, 20 * DAY),
        ("365d lookback 21d", 365 * DAY, 3600, 21 * DAY),
        ("90d hold 60min lookback 1d", 90 * DAY, 3600, DAY),
        ("365d hold 30d (class C)", 365 * DAY, 30 * DAY, 0),
        ("1000d: 1% of the window dominates", 1000 * DAY, 3600, DAY),
    ):
        n_g, h = cpcv_groups(window, hold, look)
        fb.append(
            {
                "case": label,
                "window_s": window,
                "max_hold_s": hold,
                "lookback_s": look,
                "embargo_s": fs(h),
                "group_s_at_10": fs(Fraction(window, 10)),
                "n": n_g,
            }
        )
    if [r["n"] for r in fb] != [10, 10, 9, 8, 6, "NOT_APPLICABLE", 10, "NOT_APPLICABLE", 10]:
        raise AssertionError("fallback table")
    doc["fallback"] = {
        "rule": "N = 10 unless window/10 < 3h; then N = floor(window/(3h)) if >= 6",
        "rows": fb,
    }

    # small handcrafted purge/embargo golden: N = 6, k = 2
    w0, w1, n6 = 0, 60_000, 6
    n_s, h_s = cpcv_groups(w1 - w0, 900, 300, n_default=6)
    if n_s != 6 or h_s != 900:
        raise AssertionError("small CPCV embargo")
    splits6, _ = cpcv_design(6, 2)
    small_rows: list[dict[str, Any]] = []
    for i, s in enumerate(splits6):
        pe = purge_embargo(SMALL_EPISODES, w0, w1, n6, s, h_s)
        small_rows.append({"split": i, "test_groups": list(s), **pe})
    by_pair = {tuple(r["test_groups"]): r for r in small_rows}
    must = {  # boundary facts the episodes were built for (hand-computed, then asserted)
        (0, 1): {"purged": [], "embargoed": [9]},
        (1, 2): {"purged": [2, 3], "embargoed": [12]},
        (0, 2): {"purged": [8], "embargoed": [4, 5, 12]},
        (2, 3): {"purged": [8], "embargoed": [15]},
        (3, 4): {"purged": [11], "embargoed": [18]},
        (4, 5): {"purged": [14], "embargoed": []},
        (0, 5): {"purged": [17], "embargoed": [4, 5]},
    }
    for pair, want in must.items():
        for key, ids in want.items():
            if by_pair[pair][key] != ids:
                raise AssertionError(f"small CPCV {pair} {key}: {by_pair[pair][key]} != {ids}")
    doc["purge_embargo_small"] = {
        "window": [w0, w1],
        "n": n6,
        "k": 2,
        "group_length_s": fs(Fraction(w1 - w0, n6)),
        "max_hold_s": 900,
        "lookback_s": 300,
        "embargo_s": fs(h_s),
        "episodes_entry_exit_s": [list(e) for e in SMALL_EPISODES],
        "boundary_cases": {
            "1": "e = 9984: e + 15 = 9999 < 10000, kept when group 1 is tested",
            "2": "e = 9985: e + 15 = 10000 >= 10000, purged when group 1 is tested",
            "3": "spans 10000, purged when group 1 is tested",
            "4": "t = 10000 is group 1 (half-open groups); embargoed when group 0 is tested",
            "5": "t = 10899 < 10000 + 900, embargoed when group 0 is tested",
            "6": "t = 10900 = b1 + h, kept (half-open embargo)",
            "8": "t = 19999 group 1, exit 20500: purged when group 2 is tested",
            "9": "t = 20000 = b1 of group 1: embargoed when group 1 is tested and group 2 is not",
            "11": "e + 15 = 30000, purged when group 3 is tested",
            "12": "t = 30000: embargoed when group 2 is tested and group 3 is not",
            "14": "39990 -> 40005 spans 40000: purged when group 4 is tested",
            "15": "t = 40005: embargoed when group 3 is tested and group 4 is not",
            "17": "e + 15 = 50014: purged when group 5 is tested",
            "18": "t = 50000: embargoed when group 4 is tested and group 5 is not",
        },
        "splits": small_rows,
    }

    # N = 10 generated golden with a 3-variant re-tune and the path statistic J
    seed = CPCV10_SEED_BASE
    res = cpcv10_eval(seed)
    while res is None:
        seed += 1
        res = cpcv10_eval(seed)
    pm = res["path_means"]
    if not all(
        sum(len(ps["sets"][key]) for ps in res["per_split"]) > 0 for key in ("purged", "embargoed")
    ):
        raise AssertionError("the N = 10 golden must exercise both purge and embargo")
    doc["cpcv10"] = {
        "generator": f"SplitMix64 seed {seed} (first seed >= {CPCV10_SEED_BASE} with distinct entry times, a unique "
        "best variant in every split and at least two different selections); per episode t = next() mod "
        f"(365 d - 3600), hold = 60 + next() mod 3541 s, {CPCV10_EPISODES} episodes; plus, for each group boundary "
        "b = g*L (g = 1..9), the episodes (b - 1800, b + 1799) and (b - 1000, b - 15); all sorted by t; then per "
        "variant v and episode (in sorted order) R = -1500 + next() mod 3001 (+300 when v is favoured in the "
        "episode's group: v0 groups 0-3, v1 groups 4-6, v2 groups 7-9), R in thousandths",
        "window": [0, 365 * DAY],
        "n": res["n_groups"],
        "k": 2,
        "max_hold_s": 3600,
        "lookback_s": 7 * DAY,
        "embargo_s": fs(res["h"]),
        "episodes_entry_exit_s": [list(e) for e in res["eps"]],
        "r_by_variant": res["r"],
        "selection_rule": "per split, the variant with the highest pooled mean R over the TRAIN episodes (golden "
        "rule only, not the product's plateau selection)",
        "splits": [
            {
                "split": i,
                "test_groups": list(res["splits"][i]),
                "counts": {k2: len(v2) for k2, v2 in ps["sets"].items()},
                "purged": ps["sets"]["purged"],
                "embargoed": ps["sets"]["embargoed"],
                "train_mean_by_variant": [fs(m) for m in ps["means"]],
                "selected": ps["selected"],
            }
            for i, ps in enumerate(res["per_split"])
        ],
        "path_mean_r": [fs(m) for m in pm],
        "j_nearest_rank_p10": fs(percentile_nearest_rank(pm, Fraction(1, 10))),
        "j_type7_p10": fs(percentile_type7(pm, Fraction(1, 10))),
        "mutant_values": cpcv10_mutants(res),
    }
    return doc


def cpcv10_mutants(res: dict[str, Any]) -> dict[str, Any]:
    eps, w = res["eps"], 365 * DAY

    def totals(h: Fraction, *, purge: bool = True) -> dict[str, int]:
        sets = [purge_embargo(eps, 0, w, 10, s, h, purge_on=purge) for s in res["splits"]]
        return {key: sum(len(x[key]) for x in sets) for key in ("purged", "embargoed", "train")}

    return {
        "golden_totals_over_45_splits": totals(res["h"]),
        "M12-13_no_purge": totals(res["h"], purge=False),
        "M12-13_embargo_0": totals(Fraction(0)),
        "embargo_1_percent_of_window_only": totals(Fraction(w, 100)),
    }


# ----------------------------------------------------------------------------------------------------
# SL-C1 parity: verbatim pure functions of .cache/research/hour_close_momentum.py (sha256 a4dc18df...)
# ----------------------------------------------------------------------------------------------------

LOOKBACK_H = 168
ENTRY_MINUTES = (50, 54, 56, 58)
KS = (0.0, 0.5, 1.0, 1.5, 2.0)
TAKER_BPS = 5.0
MAKER_BPS = 2.0
SCRIPT_SHA256 = "a4dc18df5251855719d2f537c72f16d9cc54cf48c0deffab559a2b274a4a3a3e"
SYMBOLS = ("BTCUSDT", "ETHUSDT")


# fmt: off
def hours(rows: list[list[float]]) -> list[dict]:
    """Complete hours only: 60 consecutive minutes starting at minute 0."""
    by = {}
    for ot, o, c, v in rows:
        by.setdefault(ot // 3_600_000, {})[(ot // 60_000) % 60] = (o, c, v)
    out = []
    for h in sorted(by):
        m = by[h]
        if len(m) == 60:
            out.append({"h": h, "o": [m[i][0] for i in range(60)], "c": [m[i][1] for i in range(60)], "v": [m[i][2] for i in range(60)]})
    return out


_features: dict[tuple[int, int], list[tuple[int, float, float, float, float, float]]] = {}


def features(hs: list[dict], entry: int) -> list[tuple[int, float, float, float, float, float]]:
    """Per hour after the lookback: (index, hour-to-date log return, its trailing sigma, last-5-minute volume,
    its trailing mean, forward log return to the close). Trailing values use only the previous LOOKBACK_H hours."""
    key = (id(hs), entry)
    if key not in _features:
        htd = [math.log(x["c"][entry - 1] / x["o"][0]) for x in hs]
        v5 = [sum(x["v"][entry - 5:entry]) for x in hs]
        out = []
        s1 = sum(htd[:LOOKBACK_H])
        s2 = sum(r * r for r in htd[:LOOKBACK_H])
        sv = sum(v5[:LOOKBACK_H])
        for i in range(LOOKBACK_H, len(hs)):
            mean = s1 / LOOKBACK_H
            sigma = math.sqrt(max(s2 / LOOKBACK_H - mean * mean, 0.0))
            fwd = math.log(hs[i]["c"][59] / hs[i]["c"][entry - 1])
            out.append((i, htd[i], sigma, v5[i], sv / LOOKBACK_H, fwd))
            s1 += htd[i] - htd[i - LOOKBACK_H]
            s2 += htd[i] ** 2 - htd[i - LOOKBACK_H] ** 2
            sv += v5[i] - v5[i - LOOKBACK_H]
        _features[key] = out
    return _features[key]


def trades(hs: list[dict], entry: int, k: float, need_vol: bool) -> list[tuple[int, float]]:
    """(hour index, gross return in bps of the momentum trade) for every hour that fires."""
    out = []
    for i, r, sigma, v5, v5_mean, fwd in features(hs, entry):
        if r == 0 or abs(r) <= k * sigma:
            continue
        if need_vol and v5 <= 2 * v5_mean:
            continue
        out.append((i, math.copysign(1, r) * fwd * 1e4))
    return out


def summary(g: list[float], cost: float) -> dict:
    if not g:
        return {"n": 0}
    m = statistics.fmean(g)
    sd = statistics.pstdev(g) if len(g) > 1 else 0.0
    return {
        "n": len(g),
        "gross_bps": round(m, 2),
        "hit": round(sum(x > 0 for x in g) / len(g), 3),
        "t": round(m / (sd / math.sqrt(len(g))), 2) if sd else 0.0,
        "net_taker_bps": round(m - cost, 2),
        "net_maker_bps": round(m - 2 * MAKER_BPS, 2),
    }


def script_results(data: dict[str, list[dict]], spr: dict[str, float], syms: list[str]) -> dict[str, Any]:
    """The grid and walk-forward loop of main(), verbatim apart from the network-free inputs."""
    results: dict[str, Any] = {"grid": []}
    for need_vol in (False, True):
        for entry in ENTRY_MINUTES:
            for k in KS:
                first, second, per_sym = [], [], {}
                for s in syms:
                    hs = data[s]
                    half = (LOOKBACK_H + len(hs)) // 2  # halves of the tradable hours, after the lookback
                    cost = 2 * TAKER_BPS + spr[s]
                    ts = trades(hs, entry, k, need_vol)
                    a = [g - cost for i, g in ts if i < half]
                    b = [g - cost for i, g in ts if i >= half]
                    first += [(g, cost) for i, g in ts if i < half]
                    second += [(g, cost) for i, g in ts if i >= half]
                    per_sym[s] = {"first_net": round(statistics.fmean(a), 2) if a else None, "second_net": round(statistics.fmean(b), 2) if b else None, "n": len(ts)}
                avg_cost = statistics.fmean([c for _, c in first + second]) if first + second else 0
                row = {
                    "vol_filter": need_vol, "entry_minute": entry, "k": k,
                    "first_half": summary([g for g, _ in first], avg_cost),
                    "second_half": summary([g for g, _ in second], avg_cost),
                    "symbols_net_positive_both_halves": sum(1 for v in per_sym.values() if (v["first_net"] or -1) > 0 and (v["second_net"] or -1) > 0),
                }
                results["grid"].append(row)
    best = max((r for r in results["grid"] if r["first_half"].get("n", 0) >= 30), key=lambda r: abs(r["first_half"]["gross_bps"]))
    side = "momentum" if best["first_half"]["gross_bps"] > 0 else "reversal"
    sgn = 1 if side == "momentum" else -1
    oos = best["second_half"]
    results["walk_forward"] = {
        "chosen_on_first_half": {k: best[k] for k in ("vol_filter", "entry_minute", "k")}, "side": side,
        "first_half_gross_bps": sgn * best["first_half"]["gross_bps"],
        "second_half_gross_bps": sgn * oos.get("gross_bps", 0), "second_half_n": oos.get("n"),
        "second_half_net_taker_bps": round(sgn * oos.get("gross_bps", 0) - (oos.get("gross_bps", 0) - oos.get("net_taker_bps", 0)), 2),
        "second_half_net_maker_bps": round(sgn * oos.get("gross_bps", 0) - 2 * MAKER_BPS, 2),
        "second_half_t": sgn * oos.get("t", 0),
    }
    return results


# fmt: on

# ---- exact re-computation (Decimal ln at 60 digits; Fraction for simple returns) ---------------------------

PARITY_CTX = _ctx(60)


def hours_exact(rows: list[list[Any]]) -> list[dict]:
    by: dict[int, dict[int, tuple[Decimal, Decimal, Decimal]]] = {}
    for ot, o, c, v in rows:
        by.setdefault(ot // 3_600_000, {})[(ot // 60_000) % 60] = (
            Decimal(o),
            Decimal(c),
            Decimal(v),
        )
    out = []
    for h in sorted(by):
        m = by[h]
        if len(m) == 60:
            out.append(
                {
                    "h": h,
                    "o": [m[i][0] for i in range(60)],
                    "c": [m[i][1] for i in range(60)],
                    "v": [m[i][2] for i in range(60)],
                }
            )
    return out


def exact_rows(hs: list[dict], entry: int) -> list[dict[str, Any]]:
    """Per tradable hour: log quantities in Decimal (60 digits) and simple-return quantities as Fractions."""
    with decimal.localcontext(PARITY_CTX):
        htd = [(x["c"][entry - 1] / x["o"][0]).ln() for x in hs]
        v5 = [sum(x["v"][entry - 5 : entry], Decimal(0)) for x in hs]
        rs = [Fraction(x["c"][entry - 1]) / Fraction(x["o"][0]) - 1 for x in hs]
        out = []
        for i in range(LOOKBACK_H, len(hs)):
            w = htd[i - LOOKBACK_H : i]
            mean = sum(w, Decimal(0)) / LOOKBACK_H
            var = sum((r * r for r in w), Decimal(0)) / LOOKBACK_H - mean * mean
            ws = rs[i - LOOKBACK_H : i]
            mean_s = sum(ws, Fraction(0)) / LOOKBACK_H
            var_s = sum((r * r for r in ws), Fraction(0)) / LOOKBACK_H - mean_s * mean_s
            v5_sum = sum(
                v5[i - LOOKBACK_H : i], Decimal(0)
            )  # exact: few decimal digits, 60-digit context
            c_in, c_out = hs[i]["c"][entry - 1], hs[i]["c"][59]
            fwd = (c_out / c_in).ln()
            out.append(
                {
                    "i": i,
                    "open_ms": hs[i]["h"] * 3_600_000,
                    "o0": hs[i]["o"][0],
                    "c_in": c_in,
                    "c_out": c_out,
                    "htd": htd[i],
                    "sigma": max(var, Decimal(0)).sqrt(),
                    "v5": v5[i],
                    "v5_sum": v5_sum,
                    "v5m": v5_sum / LOOKBACK_H,
                    "fwd": fwd,
                    "fwd_bps": fwd * 10000,
                    "r_s": rs[i],
                    "var_s": var_s,
                    "fwd_s": Fraction(c_out) / Fraction(c_in) - 1,
                }
            )
    return out


def vol_blocks(row: dict[str, Any]) -> bool:
    # v5 <= 2 * (sum / 168)  <=>  168 * v5 <= 2 * sum, exact in the 60-digit context
    with decimal.localcontext(PARITY_CTX):
        return bool(LOOKBACK_H * row["v5"] <= 2 * row["v5_sum"])


def fires_log(row: dict[str, Any], k: Fraction, *, need_vol: bool) -> bool:
    with decimal.localcontext(PARITY_CTX):
        if (
            row["htd"] == 0
            or abs(row["htd"]) <= Decimal(k.numerator) / Decimal(k.denominator) * row["sigma"]
        ):
            return False
    return not (need_vol and vol_blocks(row))


def fires_simple(row: dict[str, Any], k: Fraction, *, need_vol: bool) -> bool:
    r = row["r_s"]
    if r == 0 or r * r <= k * k * row["var_s"]:  # |r| <= k sigma, exact (both sides >= 0)
        return False
    return not (need_vol and vol_blocks(row))


class ParityData:
    """Inputs shared by the grid builders: symbols, float hours, exact rows and the half boundaries."""

    def __init__(
        self,
        syms: list[str],
        data_f: dict[str, list[dict]],
        ex: dict[tuple[str, int], list[dict[str, Any]]],
        halves: dict[str, int],
    ) -> None:
        self.syms = syms
        self.data_f = data_f
        self.ex = ex
        self.halves = halves


class ParityStats:
    """Running extremes over the grid (reported under 'verification')."""

    def __init__(self) -> None:
        self.worst_b = Decimal(0)
        self.worst_c = Decimal(0)
        self.n_set_diff = 0
        self.min_rel_k: tuple[Decimal, str, int, str, int] | None = None
        self.min_rel_v: tuple[Decimal, str, int, int] | None = None

    def margins(
        self, s: str, e: int, kf: float, rows: list[dict[str, Any]], *, need_vol: bool
    ) -> None:
        k = Fraction(str(kf))
        with decimal.localcontext(PARITY_CTX):
            for r in rows:
                if k > 0 and r["htd"] != 0 and r["sigma"] > 0:
                    ks = Decimal(k.numerator) / Decimal(k.denominator) * r["sigma"]
                    rel = abs(abs(r["htd"]) - ks) / ks
                    if self.min_rel_k is None or rel < self.min_rel_k[0]:
                        self.min_rel_k = (rel, s, e, str(kf), r["i"])
                if need_vol:
                    relv = abs(r["v5"] - 2 * r["v5m"]) / (2 * r["v5m"])
                    if self.min_rel_v is None or relv < self.min_rel_v[0]:
                        self.min_rel_v = (relv, s, e, r["i"])


def _absdiff(f: Fraction, d: Decimal) -> Decimal:
    with decimal.localcontext(PARITY_CTX):
        return abs(Decimal(f.numerator) / Decimal(f.denominator) - d)


def _parity_features(pd: ParityData) -> dict[str, list[list[object]]]:
    tables: dict[str, list[list[object]]] = {}
    tol = Decimal("1e-15")
    for s in pd.syms:
        for e in ENTRY_MINUTES:
            fl = {f[0]: f for f in features(pd.data_f[s], e)}
            rows: list[list[object]] = []
            for r in pd.ex[(s, e)]:
                f = fl[r["i"]]
                if (
                    abs(Decimal(repr(f[1])) - r["htd"]) > tol
                    or abs(Decimal(repr(f[5])) - r["fwd"]) > tol
                ):
                    raise AssertionError("float and exact log returns disagree")
                rows.append(
                    [
                        r["i"],
                        r["open_ms"],
                        str(r["o0"]),
                        str(r["c_in"]),
                        str(r["c_out"]),
                        str(r["v5"]),
                        ds(r["htd"], 30),
                        ds(r["sigma"], 30),
                        ds(r["v5m"], 30),
                        ds(r["fwd_bps"], 26),
                    ]
                )
            tables[f"{s}_E{e}"] = rows
    return tables


def _parity_half(
    srow_half: dict[str, Any],
    g_float: list[float],
    rows_log: list[dict[str, Any]],
    rows_simple: list[dict[str, Any]],
    st: ParityStats,
) -> dict[str, Any]:
    if len(rows_log) != srow_half["n"] or len(g_float) != len(rows_log):
        raise AssertionError("trade count differs from the script")
    blk: dict[str, Any] = {
        "n": len(rows_log),
        "script": {kk: srow_half.get(kk) for kk in ("gross_bps", "hit", "t")},
    }
    a_exact = None
    if rows_log:
        with decimal.localcontext(PARITY_CTX):
            a_exact = sum(
                ((1 if r["htd"] > 0 else -1) * r["fwd"] * 10000 for r in rows_log), Decimal(0)
            ) / len(rows_log)
        b_exact = sum(
            ((1 if r["r_s"] > 0 else -1) * r["fwd_s"] * 10000 for r in rows_log), Fraction(0)
        ) / len(rows_log)
        a_float = statistics.fmean(g_float)
        if abs(Decimal(repr(a_float)) - a_exact) > Decimal("1e-9"):
            raise AssertionError("float mean drifts from exact mean")
        if abs(Decimal(str(srow_half["gross_bps"])) - a_exact) > Decimal("0.005"):
            raise AssertionError("exact mean not within rounding of the script value")
        blk["gross_bps_float"] = a_float
        blk["gross_bps_exact_log"] = ds(a_exact, 30)
        blk["gross_bps_simple_pnl"] = ds(b_exact, 30)
        st.worst_b = max(st.worst_b, _absdiff(b_exact, a_exact))
    if rows_simple:
        c_exact = sum(
            ((1 if r["r_s"] > 0 else -1) * r["fwd_s"] * 10000 for r in rows_simple), Fraction(0)
        ) / len(rows_simple)
        blk["variant_simple_trigger"] = {"n": len(rows_simple), "gross_bps": ds(c_exact, 30)}
        if a_exact is not None:
            st.worst_c = max(st.worst_c, _absdiff(c_exact, a_exact))
    else:
        blk["variant_simple_trigger"] = {"n": 0}
    return blk


def _parity_config(
    pd: ParityData, srow: dict[str, Any], st: ParityStats, *, need_vol: bool, e: int, kf: float
) -> dict[str, Any]:
    k = Fraction(str(kf))
    entry: dict[str, Any] = {"vol_filter": need_vol, "entry_minute": e, "k": str(kf)}
    fired_log: dict[str, list[int]] = {}
    fired_simple: dict[str, list[int]] = {}
    for s in pd.syms:
        fl_ids = [i for i, _ in trades(pd.data_f[s], e, kf, need_vol)]
        xs_ids = [r["i"] for r in pd.ex[(s, e)] if fires_log(r, k, need_vol=need_vol)]
        if fl_ids != xs_ids:
            raise AssertionError(
                f"float and exact trigger decisions differ: {s} E{e} k{kf} vol{need_vol}"
            )
        fired_log[s] = xs_ids
        fired_simple[s] = [r["i"] for r in pd.ex[(s, e)] if fires_simple(r, k, need_vol=need_vol)]
        st.margins(s, e, kf, pd.ex[(s, e)], need_vol=need_vol)
    if fired_simple != fired_log:
        st.n_set_diff += 1
    for half_name in ("first_half", "second_half"):
        first = half_name == "first_half"
        g_float = [
            g
            for s in pd.syms
            for i, g in trades(pd.data_f[s], e, kf, need_vol)
            if (i < pd.halves[s]) == first
        ]
        rows_log = [
            r
            for s in pd.syms
            for r in pd.ex[(s, e)]
            if r["i"] in fired_log[s] and (r["i"] < pd.halves[s]) == first
        ]
        rows_simple = [
            r
            for s in pd.syms
            for r in pd.ex[(s, e)]
            if r["i"] in fired_simple[s] and (r["i"] < pd.halves[s]) == first
        ]
        entry[half_name] = _parity_half(srow[half_name], g_float, rows_log, rows_simple, st)
    entry["fired_hours"] = fired_log
    if fired_simple != fired_log:
        entry["fired_hours_simple_trigger"] = fired_simple
    return entry


def parity_doc(raw_klines: dict[str, bytes], script_out: dict[str, Any]) -> dict[str, Any]:
    _features.clear()
    syms = [s for s, _ in script_out["universe"]]
    if tuple(syms) != SYMBOLS:
        raise AssertionError("universe")
    spr = script_out["spread_bps"]
    data_f = {s: hours(json.loads(raw_klines[s])) for s in syms}
    res = script_results(data_f, spr, syms)
    if res["grid"] != script_out["grid"] or res["walk_forward"] != script_out["walk_forward"]:
        raise AssertionError("the float pipeline does not reproduce the stored script output")
    data_x = {s: hours_exact(json.loads(raw_klines[s], parse_float=Decimal)) for s in syms}
    n_hours = {s: len(data_x[s]) for s in syms}
    halves = {s: (LOOKBACK_H + n_hours[s]) // 2 for s in syms}
    ex = {(s, e): exact_rows(data_x[s], e) for s in syms for e in ENTRY_MINUTES}
    pd = ParityData(syms, data_f, ex, halves)
    feat_tables = _parity_features(pd)
    st = ParityStats()
    script_grid = {(r["vol_filter"], r["entry_minute"], r["k"]): r for r in script_out["grid"]}
    grid = [
        _parity_config(pd, script_grid[(need_vol, e, kf)], st, need_vol=need_vol, e=e, kf=kf)
        for need_vol in (False, True)
        for e in ENTRY_MINUTES
        for kf in KS
    ]
    min_rel_k, min_rel_v = st.min_rel_k, st.min_rel_v
    worst_b, worst_c, n_set_diff = st.worst_b, st.worst_c, st.n_set_diff
    if min_rel_k is None or min_rel_v is None:
        raise AssertionError("no margin computed")
    return {
        "fixture": "P12-P4 SL-C1 parity fixture (BT16 step 2, RESEARCH_PARITY)",
        "plan": ".cache/p12-design/PLAN.md BT16: 'with the RESEARCH_PARITY profile (latency 0, costs 0, fill at signal "
        "close, exit at bar close ...), reproduce the script's gross bps on its cached top-2 12-day klines to 0.01 bps'",
        "source": {
            "script": "slc1_parity/source/hour_close_momentum.py (copy of .cache/research/hour_close_momentum.py)",
            "script_sha256": SCRIPT_SHA256,
            "output": "slc1_parity/source/hour_close_momentum-top2-12d.json (copy of .cache/research/)",
            "klines": {
                s: f"slc1_parity/{s}-12d.json.gz (gzip of .cache/research/klines/{s}-12d.json)"
                for s in syms
            },
        },
        "profile_research_parity": {
            "latency_s": 0,
            "costs_bps": 0,
            "entry_fill": "close of minute E-1 of the hour (the signal bar)",
            "exit_fill": "close of minute 59 of the same hour",
            "allowed": "ONLY in the parity test, never for a gate (plan BT16)",
        },
        "rule": {
            "bars": "Binance USD-M 1m klines [open_time_ms, open, close, volume]; complete hours only (60 minutes)",
            "signal": "r = ln(close[E-1] / open[0]) of the hour; sigma = population sd of r at the same E over the "
            "previous 168 complete hours; enter in the sign of r when r != 0 and |r| > k * sigma",
            "vol_filter": "also require sum(volume[E-5..E-1]) > 2 * its mean over the previous 168 hours",
            "gross_bps": "sign(r) * ln(close[59] / close[E-1]) * 10^4 per trade; the mean over trades in the half",
            "halves": "hour index i (0-based over complete hours) < (168 + hours) // 2 is the first half",
            "grid": "vol_filter in (false, true) x E in (50, 54, 56, 58) x k in (0, 0.5, 1, 1.5, 2): 40 configurations",
        },
        "hours": n_hours,
        "half_index": halves,
        "first_hour_open_ms": {s: data_x[s][0]["h"] * 3_600_000 for s in syms},
        "spread_bps_script": spr,
        "walk_forward_script": script_out["walk_forward"],
        "verification": {
            "float_pipeline_equals_stored_output": True,
            "float_and_exact_trigger_decisions_equal": True,
            "min_relative_margin_sigma_rule": {
                "value": ds(min_rel_k[0], 20),
                "where": {
                    "symbol": min_rel_k[1],
                    "entry_minute": min_rel_k[2],
                    "k": min_rel_k[3],
                    "hour_index": min_rel_k[4],
                },
            },
            "min_relative_margin_volume_rule": {
                "value": ds(min_rel_v[0], 20),
                "where": {
                    "symbol": min_rel_v[1],
                    "entry_minute": min_rel_v[2],
                    "hour_index": min_rel_v[3],
                },
            },
            "max_abs_diff_simple_pnl_vs_log_bps": ds(worst_b, 12),
            "max_abs_diff_simple_trigger_vs_log_bps": ds(worst_c, 12),
            "configs_with_different_fired_sets_under_simple_trigger": n_set_diff,
        },
        "fields": {
            "gross_bps_float": "the script's own float mean (unrounded); its round(., 2) is script.gross_bps",
            "gross_bps_exact_log": "the same mean with Decimal ln at 60 digits from the exact decimal prices: THE PARITY "
            "TARGET (tolerance 0.01 bps)",
            "gross_bps_simple_pnl": "same trades, PnL as sign*(close[59]/close[E-1] - 1)*10^4 (exact rational)",
            "variant_simple_trigger": "trigger AND PnL on simple returns c/o - 1 (exact rational decisions)",
            "fired_hours": "hour indices i that fire, per symbol (both halves)",
            "features": "[i, hour_open_ms, open0, close[E-1], close[59], v5, r (ln), sigma, v5_mean, fwd_bps (ln)]",
        },
        "grid": grid,
        "features": feat_tables,
    }


# ----------------------------------------------------------------------------------------------------
# build / check
# ----------------------------------------------------------------------------------------------------

GZ = {s: HERE / "slc1_parity" / f"{s}-12d.json.gz" for s in SYMBOLS}
SRC_SCRIPT = HERE / "slc1_parity" / "source" / "hour_close_momentum.py"
SRC_OUT = HERE / "slc1_parity" / "source" / "hour_close_momentum-top2-12d.json"
RAW_SHA = {
    "BTCUSDT": "083317a68c621f70d78d321cbb9541465da2a0438b88c6db3219351537965a80",
    "ETHUSDT": "0fa1aafa7e24a5d5f4f4a7145de3bcf43592ccba26195f10f0907fdc2198c95d",
}
OUT_SHA = "e79fd24d8b97355d8b5dce8e7bbb07724e770709371de51e01ec199f946c9d0f"


def dsr_both() -> tuple[bytes, dict[str, Any]]:
    docs, gaps = [], []
    for p in PRECISIONS:
        hp = HP(p)
        docs.append(dumps(dsr_doc(hp)))
        gaps.append((p, hp.cdf_calls, hp.max_gap))
    if docs[0] != docs[1]:
        raise AssertionError("DSR goldens differ between 80 and 120 digits")
    info = {
        f"prec{p}": {"phi_calls": n, "max_taylor_marsaglia_gap": f"{g:.3e}"} for p, n, g in gaps
    }
    return docs[0], info


def generate() -> dict[str, bytes]:
    raw = {s: gzip.decompress(GZ[s].read_bytes()) for s in SYMBOLS}
    for s in SYMBOLS:
        if sha(raw[s]) != RAW_SHA[s]:
            raise AssertionError(f"{s} klines sha256 mismatch")
    if sha(SRC_SCRIPT.read_bytes()) != SCRIPT_SHA256 or sha(SRC_OUT.read_bytes()) != OUT_SHA:
        raise AssertionError("source copies sha256 mismatch")
    dsr_bytes, info = dsr_both()
    print(f"  DSR: identical at {PRECISIONS[0]} and {PRECISIONS[1]} digits; {info}", flush=True)
    files = {
        "dsr_goldens.json": dsr_bytes,
        "pbo_goldens.json": dumps(pbo_doc()),
        "cpcv_goldens.json": dumps(cpcv_doc()),
        "slc1_parity/slc1_parity.json": dumps(parity_doc(raw, json.loads(SRC_OUT.read_bytes()))),
    }
    inputs = {
        "slc1_parity/source/hour_close_momentum.py": SRC_SCRIPT.read_bytes(),
        "slc1_parity/source/hour_close_momentum-top2-12d.json": SRC_OUT.read_bytes(),
    }
    manifest = {
        "fixture": "P12-P4 manifest: sha256 of every generated JSON file and of the two source copies; the klines "
        ".gz files are verified only by the sha256 of their decompressed bytes (raw_sha256), not of the gzip bytes; "
        "README.md and p12_fixtures.py are not listed",
        "generated": {k: {"bytes": len(v), "sha256": sha(v)} for k, v in sorted(files.items())},
        "inputs": {k: {"bytes": len(v), "sha256": sha(v)} for k, v in sorted(inputs.items())},
        "klines": {
            f"slc1_parity/{s}-12d.json.gz": {
                "raw_bytes": len(raw[s]),
                "raw_sha256": RAW_SHA[s],
                "original": f".cache/research/klines/{s}-12d.json",
            }
            for s in SYMBOLS
        },
    }
    files["MANIFEST.json"] = dumps(manifest)
    return files


def cmd_build(research: Path) -> int:
    (HERE / "slc1_parity" / "source").mkdir(parents=True, exist_ok=True)
    for s in SYMBOLS:
        raw = (research / "klines" / f"{s}-12d.json").read_bytes()
        if sha(raw) != RAW_SHA[s]:
            raise AssertionError(f"{s}: research klines changed")
        GZ[s].write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    for src, dst in (
        (research / "hour_close_momentum.py", SRC_SCRIPT),
        (research / "hour_close_momentum-top2-12d.json", SRC_OUT),
    ):
        dst.write_bytes(src.read_bytes())
    files = generate()
    for name, data in files.items():
        (HERE / name).write_bytes(data)
        print(f"  wrote {name} ({len(data):,} bytes, sha256 {sha(data)[:16]})")
    return 0


def cmd_check() -> int:
    checks, fails = 0, 0
    first = splitmix64(0)
    got = tuple(next(first) for _ in range(3))
    checks += 1
    if got != SPLITMIX64_SEED0:
        fails += 1
        print("FAIL splitmix64 seed-0 vector")
    files = generate()
    for name, data in files.items():
        checks += 1
        on_disk = (HERE / name).read_bytes() if (HERE / name).exists() else b""
        if on_disk == data:
            print(f"PASS {name} ({len(data):,} bytes)")
        else:
            fails += 1
            print(f"FAIL {name}: regenerated bytes differ from the file")
    for s in SYMBOLS:
        checks += 1
        if sha(gzip.decompress(GZ[s].read_bytes())) != RAW_SHA[s]:
            fails += 1
            print(f"FAIL {s} klines")
    print(f"{checks} checks, " + ("ALL PASS" if not fails else f"{fails} FAILED"))
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--research", type=Path, required=True)
    sub.add_parser("check")
    a = ap.parse_args(argv)
    return cmd_build(a.research) if a.cmd == "build" else cmd_check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
