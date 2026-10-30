"""Option and structure kernels of the risk engine: the exact expiry payoff of the closed set of
option structures, their maximum loss over every expiry price, the refusal of shapes whose loss is
undefined or large, the settlement asset, the outcome at expiry, the fee and legging reserves, the
Greeks grid bound capped by the exact remaining loss, the delta equivalent, and the validation and
freshness of the venue's marks, implied volatilities and Greeks (L0).

Owner document: .cache/fv-design/PLAN.md (program FV, 2026-10-23): section 7.5 (options and
    structures), section 7.9 (the ``options.*`` safety defaults), laws FV-L5 and FV-L11, conflicts
    C-FV7 (a structure is ONE risk object: no per-leg hedge credit) and C-FV8 (no pricer: the
    venue's marks and Greeks with freshness rules, + - x / only), section 16 U-FV-27 (the Greek
    units of each venue) and U-FV-28 (one settlement price per expiry); docs/spec/readme-answers.md
    of 2026-10-23 (the plan accepted with its defaults: Q-FV-6 naked and other undefined-risk
    shorts refused, Q-FV-7 defined-risk structures, Q-FV-21 coin-settled options refused);
    GLOSSARY.md 0.5 (money is Decimal).
Filled in: program FV, task FV3 (wave 0). Pure kernels only: the risk engine calls them from task
FV10, the safe box keeps its own twin (FV11) and the legging executor is FV32's.

What each part computes (the plan's words, then the decisions taken here; each only tightens):

* Vocabulary. ``OptionContract`` holds the instrument facts the kernels need: the underlying index
  ``u``, call or put, the strike ``K``, the settlement time ``T`` (UTC ns), the multiplier ``m``
  (units of the underlying per contract) and the settlement asset, in which the premium is paid
  too (the option rows of the four venues; a leg paid in another asset than it settles in has no
  row here). ``OptionLeg`` is a contract, a side (``eps`` = +1 LONG, -1 SHORT), a quantity ``n`` of
  contracts and a premium ``P`` per unit of the underlying (the order's limit price, or the fill
  price of a held leg). ``StructureKind`` is the closed set of 7.5; a ``Structure`` has one
  underlying, one expiry and one settlement asset, and its legs ARE its kind (``classify``). The
  shapes, legs sorted by strike: LONG_CALL +C; LONG_PUT +P; LONG_STRADDLE +P K, +C K;
  LONG_STRANGLE +P K1, +C K2; CALL_DEBIT_SPREAD +C K1, -C K2; CALL_CREDIT_SPREAD -C K1, +C K2;
  PUT_DEBIT_SPREAD -P K1, +P K2; PUT_CREDIT_SPREAD +P K1, -P K2; IRON_CONDOR +P K1, -P K2, -C K3,
  +C K4, with K1 < K2 < K3 < K4. Decisions: every leg of a kind has the same quantity and the same
  multiplier (the plan's "n each": no ratio); the strikes are strictly ordered except the
  straddle's equal pair (an iron butterfly or a strangle with the call below the put is not in the
  set); the order in which the legs are given is free.
* Payoff at expiry ``Pi(x) = sum eps n m (call: max(x - K, 0); put: max(K - x, 0))`` for ``x >= 0``;
  net premium ``N0 = sum eps n m P`` (positive = paid); slope at infinity ``s_inf = sum over the
  call legs of eps n m``; maximum loss ``L* = N0 - min over x in {0, K_1, ..., K_k} of Pi(x)``,
  exact: ``Pi`` is piecewise linear with kinks only at the strikes and the slope ``s_inf`` beyond
  the last one, so with ``s_inf >= 0`` its minimum over every expiry price lies on that set. A net
  short call (``s_inf < 0``) has no maximum loss: the arithmetic raises, the admission gives
  STRUCTURE_UNBOUNDED. For the long kinds ``L* = N0``, the premium paid.
* Admission (``admissible``): a refusal is a value, every refusal found is listed in catalogue
  order. STRUCTURE_MIXED: more than one underlying, expiry or settlement asset (calendars and
  diagonals). STRUCTURE_KIND_MISMATCH: the legs are not the declared kind (naked shorts, ratios,
  short straddles and strangles; covered calls and cash-secured puts hold no second option leg and
  are not in the set either). STRUCTURE_UNBOUNDED: ``s_inf < 0``. SHORT_OPTION_REFUSED: a net short
  call or a net short put quantity, that is a short leg no long leg of its own type covers, while
  ``options.short_uncovered_allowed`` is false; with the flag true such a shape still matches no
  kind and stays refused (FV-L11, Q-FV-6). COIN_SETTLED_REFUSED: a coin-settled leg while
  ``options.coin_settled_allowed`` is false (7.5 (j)). Decision: COIN_SETTLED_UNMODELLED with the
  flag true: the payoff of a coin-settled option counted in the coin is not the linear payoff of
  this module and the coin-pool rule (Q24) is not decided, so it fails closed.
  The plan's codes (7.7) that FV10 appends for these: RISK.STRUCTURE_UNBOUNDED,
  RISK.SHORT_OPTION_REFUSED, RISK.COIN_SETTLED_REFUSED, RISK.EXPIRY_TOO_CLOSE, RISK.STALE_GREEKS;
  PRICE_OUT_OF_BAND and SPREAD_TOO_WIDE have RiskCode members already; the others are FV10's to
  map.
* Settlement asset (7.5 (j)): USDT and USDC count 1:1 (STABLE); USD and the OKX USD-stable settle
  currency USDG enter through conv (USD): a loss ``x`` counts ``x * max(1, 1 / p)``, ``p`` the
  USDT price in USD (the SI plan's loss factor of conv), rounded UP to ``MONEY_QUANTUM``; any other
  asset is a coin (COIN): refused above, and every money kernel refuses it (``ValueError``). Which
  kernel counts in the book: every loss or reserve that counts against E (``book_loss``,
  ``structure_risk``, ``legging_reserve``, ``greek_grid_loss``, ``stress_loss``) goes through conv
  inside the kernel, which takes ``usdt_usd`` (required for a USD asset). In the settlement asset:
  the exact values (``payoff``, ``net_premium``, ``max_loss``, ``remaining_max_loss``,
  ``expiry_outcome``), the fees (``trade_fee``, ``settle_fee_reserve``, ``fee_reserve``: inputs of
  the reserves above) and the signed exposures (``delta_equivalent``, ``net_vega``): an exposure
  that nets with other positions has no one conservative conversion (scaling a USD leg up by
  ``max(1, 1 / p)`` shrinks a net it offsets), so FV10 converts it by its netting rule.
* Fees (7.5 (l)): the plan's ``fee_open`` and ``fee_close`` per leg are ``rate x u x n x m``, the
  venue's cap ``c`` on the premium applied only where the caller gives it VERIFIED (``min(that, c x
  P x n x m)``); the settlement fee reserve per leg ``= delivery rate x (largest strike + width) x n
  x m`` on the kinds with a short leg (7.5 (b)) and none on the long kinds (7.5 (a)). Decisions:
  the width is the largest strike minus the smallest (the widest reading); the cap on the premium
  binds only the OPEN fee, whose premium is the order's price, and the close fee is reserved
  without it (the premium of the close is not known: a short leg bought back in the money pays
  more than the cap of its entry premium); a venue cap on the delivery fee is not applied (it only
  lowers the fee). Each fee reserve is the plan's formula at the index of the evaluation and the
  plan's settlement base: an ESTIMATE that FV10 re-evaluates at each index, NOT a bound over every
  later index (a venue fee grows with the index; whether to price the close at a stressed index is
  the plan owner's question).
* Per-trade risk (7.5 (a), (b)): ``structure_risk = conv(max(L*, 0) + sum of the leg fees)``, so W
  of a long kind is premium + open and close fees and W_struct of the others is L* + open, close
  and settlement fees. Decision: an ``L*`` below zero (a credit above the width at the order's
  limit prices, an arbitrage a sane book never gives) is reserved as zero, never as a negative
  reserve.
* Legging (7.5 (c)): ``legging_reserve`` is W_struct once every leg is filled; before, it is the
  largest reserve of any legging state. A legging state holds a filled share of each leg, each
  short leg at most its protector's (the long leg of its own type; filling a short leg beyond it is
  refused, ``ValueError``: the coordinator never sends it, FV32), and reserves ``conv(max(L*_held,
  0) + the fees of the held legs)``, each leg's open, close and settlement fees in proportion to
  its filled share. Why the corners suffice: in every legging state the net call quantity is not
  negative, so ``min Pi`` lies on ``{0, K_1, ..., K_k}``; ``N0`` and each ``Pi(x)`` are linear in
  the filled quantities, so ``L*_held`` (linear minus a minimum of linear functions) and the
  reserve (its maximum with 0 plus linear fees) are convex in them, and a convex function takes its
  largest value over the polytope of the legging states at a corner: each protected pair held as
  none, its long leg alone or both legs whole, each other long leg none or whole (nine corners for
  the condor). Decision, tightening 7.5 (c): the plan's ``max(W_struct, sum of the long-leg
  premiums + fees)`` is that maximum for every kind but the IRON_CONDOR, whose wings fill apart: one
  wing whole and the other wing's long leg alone lose the first wing's width minus its own credit
  plus the other long premium (long put 90 at 1, short put 100 at 2, short call 110 at 2, long call
  120 at 1: W_struct 8, the state without the short call 10). The corner maximum is never below the
  plan's value (the whole corner is W_struct; the corner of every long leg alone is the long
  premiums with all their fees). Every partial state gives the same reserve, and an unwind (short
  legs first) passes through the same states, so FV32 holds it while it closes leg by leg too.
  ``short_leg_caps`` gives what each short leg may have filled (its protector's filled quantity: a
  partial long fill caps the short).
* Expiry (7.5 (i)): an entry needs ``T - now >= options.min_time_to_expiry_s`` (EXPIRY_TOO_CLOSE).
  A structure of more than one leg is held to settlement only where the venue's ONE settlement
  price of the expiry is verified (U-FV-28, D-OPT2); otherwise it closes at ``T -
  options.close_before_s`` (``hold_until_utc_ns``). Decision: that rule binds every structure of
  more than one leg. At the settlement price ``x`` (European, automatic cash exercise, no early
  exercise on the four venues): a long leg in the money is EXERCISED and receives ``n m x
  intrinsic``, a short leg in the money is ASSIGNED and pays it, a leg at or out of the money
  EXPIRES worthless; the cash is ``Pi(x)`` and the result before fees ``Pi(x) - N0``.
* Quotes, Greeks and IV (7.5 instrument facts, (e), (f)). ``OptionQuote`` holds the venue's mark,
  mark IV, bid and ask with their IVs, open interest and the four Greeks as the venue gives them,
  with the ``GreekUnits`` row of their source. The normal form is per unit of the underlying:
  ``delta`` per unit move of the index, ``gamma`` per unit move per unit move, ``vega`` per 0.01 of
  IV, ``theta`` per day, IV as a fraction. Every row of ``GREEK_UNITS`` is ASSUMED and unverified
  (U-FV-27): a quote of an unverified row is refused (GREEK_UNITS_UNVERIFIED, ``greeks_refusals``)
  until FV12's fixtures verify the row (FV-L13, the conservative branch), and every kernel that
  reads a quote's Greeks (``greek_grid_loss``, ``stress_loss``, ``delta_equivalent``,
  ``net_vega``) raises on it (``ValueError``): assumed units never become a number. Freshness needs
  the time and the use (the kernels take no clock), so it stays a refusal of ``greeks_refusals``,
  which FV10 asks first. Validation on construction (``ValueError``):
  mark >= 0, mark IV > 0, 0 <= bid <= ask, 0 <= bid IV <= ask IV, open interest >= 0 and, in the
  normal form, a call delta in [0, 1], a put delta in [-1, 0], gamma >= 0, vega >= 0. Freshness
  (``greeks_refusals``, STALE_GREEKS): the time of the mark and IV and the time of the Greeks each
  within ``[now - max age, now]`` (a time in the future is not fresh), 5 s for an entry and 30 s
  for the book stress. Prices and liquidity (``quote_refusals``): a BUY at ``P <= min(ask, V_m (1 +
  price_cap))``, a SELL at ``P >= max(bid, V_m (1 - price_cap))`` (PRICE_OUT_OF_BAND); ``(ask - bid)
  / mid <= max_rel_spread`` (a book with no ask has no mid: SPREAD_TOO_WIDE); ``ask IV - bid IV <=
  max_iv_spread``; ``n <= max_oi_share x open interest``.
* Stress (7.5 (g)): the grid ``dS in {-s_dn, -s_dn / 2, 0, +s_up / 2, +s_up} x u`` and, for every
  leg at once, ``dsigma in {-0.3 sigma, 0, +max(0.5 sigma, 0.10)}`` with ``sigma`` the leg's own
  mark IV, ``dt`` one day; per leg ``dV = eps n m (delta dS + 1/2 gamma dS^2 + vega dsigma / 0.01 +
  theta dt)``; ``greek_grid_loss = max(0, max over the 15 points of -sum dV)``, rounded UP (a grid
  where every point gains is a loss of 0). ``remaining_max_loss = max(0, V_now - min Pi)`` with
  ``V_now = sum eps n m V_m`` (a long single: ``V_now``). ``stress_loss = conv(min(grid, L_rem) +
  fees)``: the Taylor bound may be wrong for large moves, the cap by the exact remaining maximum
  loss keeps it within what the legs can still lose; ``greek_grid_loss`` counts through conv too.
* ``delta_equivalent = sum eps n m delta u`` and ``net_vega = sum eps n m vega``, rounded away from
  zero to ``MONEY_QUANTUM`` (a cap on their size never sees less than the exact value).

Fail closed: a value of the wrong type, a non-finite Decimal or a value outside its domain raises
``ValueError`` (the engine's caller turns it into RISK.CALC_FAILURE); a refusal of a well-formed
request is a value. Exact rationals throughout (Decimal in, ``fractions.Fraction`` inside, one
named rounding out), no float, no I/O, no clock, no option pricer.
"""

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
)
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.risk_money import MONEY_QUANTUM

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

IV_STEP: Final = Decimal("0.01")
"""The normal vega is the value change for this change of IV (one IV point, 7.5)."""
IV_SHOCK_DOWN: Final = Decimal("0.3")
"""The down IV shock of the stress grid: ``-0.3 x sigma`` (7.5 (g))."""
IV_SHOCK_UP: Final = Decimal("0.5")
"""The up IV shock of the stress grid: ``+max(0.5 x sigma, IV_SHOCK_UP_FLOOR)`` (7.5 (g))."""
IV_SHOCK_UP_FLOOR: Final = Decimal("0.10")
"""The smallest up IV shock of the stress grid (7.5 (g))."""
STRESS_DAYS: Final = 1
"""The time step ``dt`` of the stress grid, in days (7.5 (g))."""
STABLE_SETTLEMENT_ASSETS: Final = frozenset({"USDT", "USDC"})
"""Settlement assets counted 1:1 (7.5 (j))."""
USD_SETTLEMENT_ASSETS: Final = frozenset({"USD", "USDG"})
"""Settlement assets counted through conv: USD (Kraken, OKX USD_UM) and USDG, the OKX USD-stable
settle currency that is neither USDT nor USDC (research okx.md :137; 7.5 (j) "USD and USDS")."""

_EXACT: Final = Context(
    prec=400,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact],
)
"""The context of the exact results (traps ``Inexact``: a value that should be exact and is not
raises instead of being rounded silently). Engineering bound, no document id: 400 digits hold the
sums of products of numbers of at most 40 digits."""
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)
_HALF: Final = Fraction(1, 2)
_SIGNS: Final = MappingProxyType({PositionDirection.LONG: 1, PositionDirection.SHORT: -1})
_ORDER_SIDES: Final = frozenset({Side.BUY, Side.SELL})


# ---------------------------------------------------------------------------------------------
# Closed sets
# ---------------------------------------------------------------------------------------------


class OptionKind(StrEnum):
    """Call or put. The members carry ``_OPTION``: the scope law of tests/architecture
    (SCOPE-STREAM, no grant) forbids the bare HTTP verb as an identifier or a string in src."""

    CALL_OPTION = "CALL_OPTION"
    PUT_OPTION = "PUT_OPTION"


class StructureKind(StrEnum):
    """The closed set of option structures (class C, 7.5); nothing else is traded."""

    LONG_CALL = "LONG_CALL"
    LONG_PUT = "LONG_PUT"
    LONG_STRADDLE = "LONG_STRADDLE"
    LONG_STRANGLE = "LONG_STRANGLE"
    CALL_DEBIT_SPREAD = "CALL_DEBIT_SPREAD"
    PUT_DEBIT_SPREAD = "PUT_DEBIT_SPREAD"
    CALL_CREDIT_SPREAD = "CALL_CREDIT_SPREAD"
    PUT_CREDIT_SPREAD = "PUT_CREDIT_SPREAD"
    IRON_CONDOR = "IRON_CONDOR"


LONG_PREMIUM_KINDS: Final = frozenset(
    {
        StructureKind.LONG_CALL,
        StructureKind.LONG_PUT,
        StructureKind.LONG_STRADDLE,
        StructureKind.LONG_STRANGLE,
    }
)
"""The kinds of 7.5 (a): long legs only, the loss is the premium plus the trade fees."""


class SettlementClass(StrEnum):
    """How an amount of a settlement asset enters the book (7.5 (j))."""

    STABLE = "STABLE"
    """USDT, USDC: 1:1."""
    USD = "USD"
    """USD and the USD-stable settle currency USDG: through conv."""
    COIN = "COIN"
    """Any other asset: coin-settled, refused."""


class OptionRefusal(StrEnum):
    """Why an option request is refused, in catalogue order (a result lists them in this order)."""

    STRUCTURE_MIXED = "STRUCTURE_MIXED"
    """More than one underlying, expiry or settlement asset (calendars, diagonals)."""
    STRUCTURE_KIND_MISMATCH = "STRUCTURE_KIND_MISMATCH"
    """The legs are not the declared kind of the closed set."""
    STRUCTURE_UNBOUNDED = "STRUCTURE_UNBOUNDED"
    """A net short call: the loss has no bound (slope at infinity below zero)."""
    SHORT_OPTION_REFUSED = "SHORT_OPTION_REFUSED"
    """A short leg that no long leg of its own type covers (options.short_uncovered_allowed)."""
    COIN_SETTLED_REFUSED = "COIN_SETTLED_REFUSED"
    """A coin-settled leg while options.coin_settled_allowed is false."""
    COIN_SETTLED_UNMODELLED = "COIN_SETTLED_UNMODELLED"
    """A coin-settled leg with the flag true: no coin-pool rule exists here (Q24 open)."""
    EXPIRY_TOO_CLOSE = "EXPIRY_TOO_CLOSE"
    """Less than options.min_time_to_expiry_s to the settlement time."""
    GREEK_UNITS_UNVERIFIED = "GREEK_UNITS_UNVERIFIED"
    """The units row of the quote's Greek source is not verified (U-FV-27)."""
    STALE_GREEKS = "STALE_GREEKS"
    """The mark, IV or Greeks are older than options.greeks_max_age_s, or from the future."""
    PRICE_OUT_OF_BAND = "PRICE_OUT_OF_BAND"
    """The limit price is beyond the touch or beyond options.price_cap from the mark."""
    SPREAD_TOO_WIDE = "SPREAD_TOO_WIDE"
    """(ask - bid) / mid above options.max_rel_spread, or no ask at all."""
    IV_SPREAD_TOO_WIDE = "IV_SPREAD_TOO_WIDE"
    """ask IV - bid IV above options.max_iv_spread."""
    OPEN_INTEREST_SHARE = "OPEN_INTEREST_SHARE"
    """The quantity is above options.max_oi_share of the open interest."""


class GreekSource(StrEnum):
    """Where a quote's Greeks come from: a venue and, for OKX, its Black-Scholes form."""

    BINANCE = "BINANCE"
    BYBIT = "BYBIT"
    OKX_BS = "OKX_BS"
    """OKX's ``deltaBS``, ``gammaBS``, ``vegaBS``, ``thetaBS``. Its price-adjusted (PA) forms are
    coin-denominated Greeks, not a rescaling of the normal form, so they have no row."""
    KRAKEN = "KRAKEN"


class GreekUse(StrEnum):
    """What a quote is used for: its maximum age (7.5 (f))."""

    ENTRY = "ENTRY"
    STRESS = "STRESS"


class LegOutcome(StrEnum):
    """What happens to a leg at its settlement price (7.5 (i))."""

    EXERCISED = "EXERCISED"
    """A long leg in the money: receives its intrinsic value in cash."""
    ASSIGNED = "ASSIGNED"
    """A short leg in the money: pays its intrinsic value in cash."""
    EXPIRED = "EXPIRED"
    """A leg at or out of the money: expires worthless."""


# ---------------------------------------------------------------------------------------------
# Checks and exact conversions
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal")
    return value


def _any_sign(value: object, what: str) -> Fraction:
    return Fraction(_decimal(value, what))


def _positive(value: object, what: str) -> Fraction:
    number = _any_sign(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return number


def _not_negative(value: object, what: str) -> Fraction:
    number = _any_sign(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return number


def _unit(value: object, what: str) -> Fraction:
    """A rate or a share in [0, 1]."""
    number = _not_negative(value, what)
    if number > 1:
        raise ValueError(f"{what} lies in [0, 1]")
    return number


def _integer(value: object, minimum: int, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{what} is an integer of at least {minimum}")
    return value


def _typed[T](value: object, kind: type[T], what: str) -> T:
    """``value`` when it is a ``kind``, else ``ValueError`` (the one error of this module)."""
    if isinstance(value, kind):
        return value
    raise ValueError(f"{what} is a {kind.__name__}")


def _flag(value: object, what: str) -> bool:
    return _typed(value, bool, what)


def _text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{what} is a non-empty name")
    return value


def _sign(side: object) -> int:
    if not isinstance(side, PositionDirection) or side not in _SIGNS:
        raise ValueError("a leg's side is LONG or SHORT")
    return _SIGNS[side]


def _exact(value: Fraction) -> Decimal:
    """The Decimal of a rational whose denominator divides a power of ten (else ``Inexact``)."""
    return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))


def _up(value: Fraction) -> Decimal:
    """A loss, a reserve or a fee: rounded UP to ``MONEY_QUANTUM``."""
    count = math.ceil(value / Fraction(MONEY_QUANTUM))
    return _EXACT.multiply(Decimal(count), MONEY_QUANTUM)


def _away(value: Fraction) -> Decimal:
    """A signed exposure: rounded away from zero to ``MONEY_QUANTUM``."""
    size = _up(abs(value))
    return size.copy_negate() if value < 0 else size


# ---------------------------------------------------------------------------------------------
# Contracts, legs and structures
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionContract:
    """The facts of one option instrument the kernels use (7.5 instrument facts)."""

    underlying: str
    kind: OptionKind
    strike: Decimal
    expiry_utc_ns: int
    multiplier: Decimal
    settlement_asset: str

    def __post_init__(self) -> None:
        """A named underlying and asset, a call or put, positive strike and multiplier."""
        _text(self.underlying, "the underlying")
        _typed(self.kind, OptionKind, "an option's kind")
        _positive(self.strike, "the strike")
        _integer(self.expiry_utc_ns, 0, "the settlement time")
        _positive(self.multiplier, "the multiplier")
        _text(self.settlement_asset, "the settlement asset")


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionLeg:
    """One leg: a contract, a side, a number of contracts and a premium per unit of the
    underlying in the settlement asset (the order's limit price or the held leg's fill price)."""

    contract: OptionContract
    side: PositionDirection
    qty: Decimal
    premium: Decimal

    def __post_init__(self) -> None:
        """An OptionContract, LONG or SHORT, a positive quantity, a premium of zero or more."""
        _typed(self.contract, OptionContract, "a leg's contract")
        _sign(self.side)
        _positive(self.qty, "the quantity")
        _not_negative(self.premium, "the premium")

    @property
    def kind(self) -> OptionKind:
        """Call or put."""
        return self.contract.kind

    @property
    def strike(self) -> Decimal:
        """The strike K."""
        return self.contract.strike

    @property
    def multiplier(self) -> Decimal:
        """The multiplier m."""
        return self.contract.multiplier

    @property
    def expiry_utc_ns(self) -> int:
        """The settlement time T."""
        return self.contract.expiry_utc_ns

    @property
    def underlying(self) -> str:
        """The underlying index u."""
        return self.contract.underlying

    @property
    def settlement_asset(self) -> str:
        """The asset of the premium and of the cash settlement."""
        return self.contract.settlement_asset

    @property
    def sign(self) -> int:
        """eps: +1 for a long leg, -1 for a short one."""
        return _SIGNS[self.side]


def _units(leg: OptionLeg) -> Fraction:
    """n x m: the leg's size in units of the underlying."""
    return Fraction(leg.qty) * Fraction(leg.multiplier)


def _signed(leg: OptionLeg) -> Fraction:
    """eps x n x m."""
    return leg.sign * _units(leg)


def _intrinsic(contract: OptionContract, price: Fraction) -> Fraction:
    strike = Fraction(contract.strike)
    if contract.kind is OptionKind.CALL_OPTION:
        return max(price - strike, _ZERO)
    return max(strike - price, _ZERO)


def _leg_tuple(value: object) -> tuple[OptionLeg, ...]:
    """A non-empty list or tuple of OptionLeg."""
    if not isinstance(value, list | tuple) or not value:
        raise ValueError("legs are a non-empty list or tuple of OptionLeg")
    legs = tuple(value)
    if any(not isinstance(leg, OptionLeg) for leg in legs):
        raise ValueError("legs are a non-empty list or tuple of OptionLeg")
    return legs


def _groups(legs: Sequence[OptionLeg]) -> set[tuple[str, int, str]]:
    return {(leg.underlying, leg.expiry_utc_ns, leg.settlement_asset) for leg in legs}


def _payoff_legs(value: object) -> tuple[OptionLeg, ...]:
    """The legs of one expiry payoff: a Structure's, or legs of one underlying, one expiry and
    one settlement asset that is not a coin."""
    if isinstance(value, Structure):
        return value.legs
    legs = _leg_tuple(value)
    if len(_groups(legs)) != 1:
        raise ValueError("the legs of one payoff share one underlying, expiry and settlement asset")
    if settlement_class(legs[0].settlement_asset) is SettlementClass.COIN:
        raise ValueError("a coin-settled payoff is not modelled (options.coin_settled_allowed)")
    return legs


_PATTERNS: Final = MappingProxyType(
    {
        StructureKind.LONG_CALL: ((OptionKind.CALL_OPTION, PositionDirection.LONG),),
        StructureKind.LONG_PUT: ((OptionKind.PUT_OPTION, PositionDirection.LONG),),
        StructureKind.LONG_STRADDLE: (
            (OptionKind.PUT_OPTION, PositionDirection.LONG),
            (OptionKind.CALL_OPTION, PositionDirection.LONG),
        ),
        StructureKind.LONG_STRANGLE: (
            (OptionKind.PUT_OPTION, PositionDirection.LONG),
            (OptionKind.CALL_OPTION, PositionDirection.LONG),
        ),
        StructureKind.CALL_DEBIT_SPREAD: (
            (OptionKind.CALL_OPTION, PositionDirection.LONG),
            (OptionKind.CALL_OPTION, PositionDirection.SHORT),
        ),
        StructureKind.PUT_DEBIT_SPREAD: (
            (OptionKind.PUT_OPTION, PositionDirection.SHORT),
            (OptionKind.PUT_OPTION, PositionDirection.LONG),
        ),
        StructureKind.CALL_CREDIT_SPREAD: (
            (OptionKind.CALL_OPTION, PositionDirection.SHORT),
            (OptionKind.CALL_OPTION, PositionDirection.LONG),
        ),
        StructureKind.PUT_CREDIT_SPREAD: (
            (OptionKind.PUT_OPTION, PositionDirection.LONG),
            (OptionKind.PUT_OPTION, PositionDirection.SHORT),
        ),
        StructureKind.IRON_CONDOR: (
            (OptionKind.PUT_OPTION, PositionDirection.LONG),
            (OptionKind.PUT_OPTION, PositionDirection.SHORT),
            (OptionKind.CALL_OPTION, PositionDirection.SHORT),
            (OptionKind.CALL_OPTION, PositionDirection.LONG),
        ),
    }
)
"""Each kind's legs sorted by strike (puts before calls, long before short at one strike)."""
_KIND_ORDER: Final = MappingProxyType({OptionKind.PUT_OPTION: 0, OptionKind.CALL_OPTION: 1})
_SIDE_ORDER: Final = MappingProxyType({PositionDirection.LONG: 0, PositionDirection.SHORT: 1})


def _strikes_fit(kind: StructureKind, strikes: Sequence[Decimal]) -> bool:
    pairs = list(itertools.pairwise(strikes))
    if kind is StructureKind.LONG_STRADDLE:
        return all(low == high for low, high in pairs)
    return all(low < high for low, high in pairs)


def classify(legs: Sequence[OptionLeg]) -> StructureKind | None:
    """The kind of the closed set that ``legs`` form, or None (in any order of the legs).

    Raises:
        ValueError: ``legs`` is not a non-empty list or tuple of OptionLeg.
    """
    every = _leg_tuple(legs)
    if len(_groups(every)) != 1:
        return None
    first = every[0]
    if any(leg.qty != first.qty or leg.multiplier != first.multiplier for leg in every):
        return None
    ordered = sorted(
        every, key=lambda leg: (leg.strike, _KIND_ORDER[leg.kind], _SIDE_ORDER[leg.side])
    )
    shape = tuple((leg.kind, leg.side) for leg in ordered)
    strikes = [leg.strike for leg in ordered]
    for kind, pattern in _PATTERNS.items():
        if shape == pattern and _strikes_fit(kind, strikes):
            return kind
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Structure:
    """A structure of the closed set: one underlying, one expiry, one settlement asset (not a
    coin), and legs that form exactly ``kind``. It is ONE risk object (C-FV7)."""

    kind: StructureKind
    legs: tuple[OptionLeg, ...]

    def __post_init__(self) -> None:
        """The legs are a tuple that forms ``kind``."""
        _typed(self.kind, StructureKind, "a structure's kind")
        legs = _payoff_legs(_typed(self.legs, tuple, "a structure's legs"))
        if classify(legs) is not self.kind:
            raise ValueError(f"the legs do not form a {self.kind}")

    @property
    def underlying(self) -> str:
        """The underlying index of every leg."""
        return self.legs[0].underlying

    @property
    def expiry_utc_ns(self) -> int:
        """The settlement time of every leg."""
        return self.legs[0].expiry_utc_ns

    @property
    def settlement_asset(self) -> str:
        """The settlement asset of every leg."""
        return self.legs[0].settlement_asset


def _structure(value: object) -> Structure:
    return _typed(value, Structure, "the structure")


# ---------------------------------------------------------------------------------------------
# The safety terms (class H, section 7.9) and the admission
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionTerms:
    """The ``options.*`` numbers of 7.9 the kernels read (each his class-H value)."""

    short_uncovered_allowed: bool
    coin_settled_allowed: bool
    min_time_to_expiry_s: int
    close_before_s: int
    price_cap: Decimal
    max_rel_spread: Decimal
    max_iv_spread: Decimal
    max_oi_share: Decimal
    greeks_max_age_entry_s: int
    greeks_max_age_stress_s: int

    def __post_init__(self) -> None:
        """Flags are bools, times positive integers, shares in their domains."""
        _flag(self.short_uncovered_allowed, "short_uncovered_allowed")
        _flag(self.coin_settled_allowed, "coin_settled_allowed")
        for name in (
            "min_time_to_expiry_s",
            "close_before_s",
            "greeks_max_age_entry_s",
            "greeks_max_age_stress_s",
        ):
            _integer(getattr(self, name), 1, name)
        if _unit(self.price_cap, "price_cap") >= 1:
            raise ValueError("price_cap lies in [0, 1)")
        _positive(self.max_rel_spread, "max_rel_spread")
        _positive(self.max_iv_spread, "max_iv_spread")
        if _positive(self.max_oi_share, "max_oi_share") > 1:
            raise ValueError("max_oi_share lies in (0, 1]")


PLAN_TERMS: Final = OptionTerms(
    short_uncovered_allowed=False,
    coin_settled_allowed=False,
    min_time_to_expiry_s=86_400,
    close_before_s=7_200,
    price_cap=Decimal("0.05"),
    max_rel_spread=Decimal("0.10"),
    max_iv_spread=Decimal("0.05"),
    max_oi_share=Decimal("0.05"),
    greeks_max_age_entry_s=5,
    greeks_max_age_stress_s=30,
)
"""The proposed defaults of 7.9 (not financial advice, to be calibrated); the values in force are
his, held by the safe box, read by FV10 from the options.* keys."""


def _terms(value: object) -> OptionTerms:
    return _typed(value, OptionTerms, "the option terms")


@dataclass(frozen=True, slots=True, kw_only=True)
class StructureAdmission:
    """The admission of a structure request: the Structure, or the refusals (never both)."""

    structure: Structure | None
    refusals: tuple[OptionRefusal, ...]

    def __post_init__(self) -> None:
        """Exactly one of a Structure or refusals; refusals distinct and in catalogue order."""
        given = _typed(self.refusals, tuple, "the refusals")
        if any(not isinstance(refusal, OptionRefusal) for refusal in given):
            raise ValueError("refusals are a tuple of OptionRefusal")
        if self.refusals != tuple(code for code in OptionRefusal if code in self.refusals):
            raise ValueError("refusals are distinct and in catalogue order")
        if self.structure is not None:
            _structure(self.structure)
        if (self.structure is None) == (not self.refusals):
            raise ValueError("an admission holds a Structure or refusals, never both or none")

    @property
    def admitted(self) -> bool:
        """True when the request is a Structure."""
        return self.structure is not None


def _net_units(legs: Sequence[OptionLeg], kind: OptionKind) -> Fraction:
    """sum of eps x n x m over the legs of ``kind``."""
    return sum((_signed(leg) for leg in legs if leg.kind is kind), _ZERO)


def admissible(
    kind: StructureKind, legs: Sequence[OptionLeg], terms: OptionTerms
) -> StructureAdmission:
    """Admit ``legs`` as a ``kind`` structure, or give every refusal found (module docstring).

    Raises:
        ValueError: ``kind`` is not a StructureKind, ``legs`` not a non-empty list or tuple of
            OptionLeg, ``terms`` not an OptionTerms.
    """
    _typed(kind, StructureKind, "the declared kind")
    every = _leg_tuple(legs)
    _terms(terms)
    found: set[OptionRefusal] = set()
    mixed = len(_groups(every)) != 1
    if mixed:
        found.add(OptionRefusal.STRUCTURE_MIXED)
    if mixed or classify(every) is not kind:
        found.add(OptionRefusal.STRUCTURE_KIND_MISMATCH)
    calls = _net_units(every, OptionKind.CALL_OPTION)
    puts = _net_units(every, OptionKind.PUT_OPTION)
    if calls < 0:
        found.add(OptionRefusal.STRUCTURE_UNBOUNDED)
    if min(calls, puts) < 0 and not terms.short_uncovered_allowed:
        found.add(OptionRefusal.SHORT_OPTION_REFUSED)
    if any(settlement_class(leg.settlement_asset) is SettlementClass.COIN for leg in every):
        found.add(
            OptionRefusal.COIN_SETTLED_UNMODELLED
            if terms.coin_settled_allowed
            else OptionRefusal.COIN_SETTLED_REFUSED
        )
    refusals = tuple(code for code in OptionRefusal if code in found)
    if refusals:
        return StructureAdmission(structure=None, refusals=refusals)
    return StructureAdmission(structure=Structure(kind=kind, legs=every), refusals=())


# ---------------------------------------------------------------------------------------------
# Payoff at expiry and the maximum loss
# ---------------------------------------------------------------------------------------------


def _payoff(legs: Sequence[OptionLeg], price: Fraction) -> Fraction:
    return sum((_signed(leg) * _intrinsic(leg.contract, price) for leg in legs), _ZERO)


def _net_premium(legs: Sequence[OptionLeg]) -> Fraction:
    return sum((_signed(leg) * Fraction(leg.premium) for leg in legs), _ZERO)


def _kinks(legs: Sequence[OptionLeg]) -> tuple[Fraction, ...]:
    """0 and every strike, ascending: where the minimum of a bounded payoff lies."""
    return (_ZERO, *sorted({Fraction(leg.strike) for leg in legs}))


def _min_payoff(legs: Sequence[OptionLeg]) -> Fraction:
    """The minimum of the payoff over every expiry price (``s_inf >= 0`` required)."""
    if _net_units(legs, OptionKind.CALL_OPTION) < 0:
        raise ValueError("a net short call has no maximum loss (slope at infinity below zero)")
    return min(_payoff(legs, price) for price in _kinks(legs))


def _max_loss(legs: Sequence[OptionLeg]) -> Fraction:
    return _net_premium(legs) - _min_payoff(legs)


def payoff(legs: Structure | Sequence[OptionLeg], x: Decimal) -> Decimal:
    """``Pi(x)``, the cash the legs settle for at the settlement price ``x`` (exact).

    Raises:
        ValueError: legs that are not one payoff (``_payoff_legs``) or a negative ``x``.
    """
    every = _payoff_legs(legs)
    return _exact(_payoff(every, _not_negative(x, "the settlement price")))


def net_premium(legs: Structure | Sequence[OptionLeg]) -> Decimal:
    """``N0 = sum eps n m P``: positive when the legs cost premium, negative for a credit."""
    return _exact(_net_premium(_payoff_legs(legs)))


def slope_at_infinity(legs: Structure | Sequence[OptionLeg]) -> Decimal:
    """``s_inf = sum over the call legs of eps n m``; below zero the loss has no bound."""
    return _exact(_net_units(_payoff_legs(legs), OptionKind.CALL_OPTION))


def kink_prices(legs: Structure | Sequence[OptionLeg]) -> tuple[Decimal, ...]:
    """0 and the distinct strikes, ascending: the prices at which ``max_loss`` looks."""
    return tuple(_exact(price) for price in _kinks(_payoff_legs(legs)))


def max_loss(legs: Structure | Sequence[OptionLeg]) -> Decimal:
    """``L* = N0 - min over {0, K_1, ..., K_k} of Pi(x)``, exact, in the settlement asset.

    Raises:
        ValueError: legs that are not one payoff, or a net short call (no maximum loss).
    """
    return _exact(_max_loss(_payoff_legs(legs)))


# ---------------------------------------------------------------------------------------------
# The settlement asset
# ---------------------------------------------------------------------------------------------


def settlement_class(asset: str) -> SettlementClass:
    """STABLE (USDT, USDC), USD (USD, USDG) or COIN (any other asset).

    Raises:
        ValueError: ``asset`` is not a non-empty name.
    """
    name = _text(asset, "the settlement asset")
    if name in STABLE_SETTLEMENT_ASSETS:
        return SettlementClass.STABLE
    if name in USD_SETTLEMENT_ASSETS:
        return SettlementClass.USD
    return SettlementClass.COIN


def _conv_loss(value: Fraction, asset: str, usdt_usd: object) -> Fraction:
    """A loss in ``asset`` counted in the book: 1:1, or ``x max(1, 1 / p)`` through conv."""
    rate = None if usdt_usd is None else _positive(usdt_usd, "the USDT price in USD")
    match settlement_class(asset):
        case SettlementClass.STABLE:
            return value
        case SettlementClass.USD:
            if rate is None:
                raise ValueError("a USD amount needs the USDT price in USD (conv)")
            return value * max(_ONE, 1 / rate)
        case _:
            raise ValueError("a coin-settled amount is not modelled (options.coin_settled_allowed)")


def book_loss(amount: Decimal, asset: str, *, usdt_usd: Decimal | None) -> Decimal:
    """A loss of ``amount`` in ``asset`` as the book counts it: exact for USDT and USDC, through
    conv (``x max(1, 1 / p)``, rounded UP to ``MONEY_QUANTUM``) for USD and USDG.

    Raises:
        ValueError: a negative amount, a coin asset, or a USD asset without a positive
            ``usdt_usd``.
    """
    value = _not_negative(amount, "a loss")
    if settlement_class(asset) is SettlementClass.STABLE:
        _conv_loss(value, asset, usdt_usd)
        return _exact(value)
    return _up(_conv_loss(value, asset, usdt_usd))


# ---------------------------------------------------------------------------------------------
# Fees and the per-trade risk
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class LegFees:
    """The fees reserved for one leg, in its settlement asset (7.5 (l))."""

    open_fee: Decimal
    close_fee: Decimal
    settle_fee: Decimal

    def __post_init__(self) -> None:
        """Every fee is a finite Decimal of zero or more."""
        for name in ("open_fee", "close_fee", "settle_fee"):
            _not_negative(getattr(self, name), name)

    @property
    def total(self) -> Decimal:
        """open + close + settlement fee (exact)."""
        return _exact(
            Fraction(self.open_fee) + Fraction(self.close_fee) + Fraction(self.settle_fee)
        )


def _fees(value: object, count: int) -> tuple[LegFees, ...]:
    if not isinstance(value, list | tuple) or len(value) != count:
        raise ValueError("the fees are a list or tuple of LegFees, one per leg")
    fees = tuple(value)
    if any(not isinstance(fee, LegFees) for fee in fees):
        raise ValueError("the fees are a list or tuple of LegFees, one per leg")
    return fees


def _fee_sum(fees: Sequence[LegFees]) -> Fraction:
    return sum((Fraction(fee.total) for fee in fees), _ZERO)


def trade_fee(
    leg: OptionLeg, *, fee_rate: Decimal, index: Decimal, premium_cap: Decimal | None = None
) -> Decimal:
    """``rate x u x n x m``, or ``min(that, cap x P x n x m)`` where the venue's cap on the
    premium is VERIFIED and given (7.5 (l)); exact, in the settlement asset. With the cap it is the
    OPEN fee of an order whose premium ``P`` is its price; ``fee_reserve`` reserves the close fee
    without the cap (the premium of the close is not known).

    Raises:
        ValueError: a leg that is not an OptionLeg, a rate or cap outside [0, 1], an index that
            is not above zero.
    """
    _typed(leg, OptionLeg, "the leg of a fee")
    fee = _unit(fee_rate, "the fee rate") * _positive(index, "the index") * _units(leg)
    if premium_cap is not None:
        fee = min(fee, _unit(premium_cap, "the premium cap") * Fraction(leg.premium) * _units(leg))
    return _exact(fee)


def settle_fee_reserve(structure: Structure, *, delivery_rate: Decimal) -> tuple[Decimal, ...]:
    """Per leg, ``rate x (largest strike + width) x n x m`` for a kind with a short leg, 0 for a
    long kind (7.5 (a) has no settlement term); the width is the largest strike minus the
    smallest. Exact.

    Raises:
        ValueError: not a Structure, or a rate outside [0, 1].
    """
    every = _structure(structure)
    rate = _unit(delivery_rate, "the delivery rate")
    if every.kind in LONG_PREMIUM_KINDS:
        return tuple(Decimal(0) for _ in every.legs)
    strikes = [Fraction(leg.strike) for leg in every.legs]
    basis = 2 * max(strikes) - min(strikes)
    return tuple(_exact(rate * basis * _units(leg)) for leg in every.legs)


def fee_reserve(
    structure: Structure,
    *,
    fee_rate: Decimal,
    delivery_rate: Decimal,
    index: Decimal,
    premium_cap: Decimal | None = None,
) -> tuple[LegFees, ...]:
    """The fees reserved for every leg, in leg order, in the settlement asset: ``trade_fee`` to
    open (with the cap where given), ``trade_fee`` without the cap to close, and
    ``settle_fee_reserve`` (an ESTIMATE at ``index``, module docstring).

    Raises:
        ValueError: as ``trade_fee`` and ``settle_fee_reserve``.
    """
    every = _structure(structure)
    settle = settle_fee_reserve(every, delivery_rate=delivery_rate)
    fees = []
    for leg, settle_fee in zip(every.legs, settle, strict=True):
        open_fee = trade_fee(leg, fee_rate=fee_rate, index=index, premium_cap=premium_cap)
        close_fee = trade_fee(leg, fee_rate=fee_rate, index=index)
        fees.append(LegFees(open_fee=open_fee, close_fee=close_fee, settle_fee=settle_fee))
    return tuple(fees)


def structure_risk(
    structure: Structure, fees: Sequence[LegFees], *, usdt_usd: Decimal | None = None
) -> Decimal:
    """W (7.5 (a)) or W_struct (7.5 (b)) as the book counts it: ``conv(max(L*, 0) + sum of the
    leg fees)``, rounded UP to ``MONEY_QUANTUM``.

    Raises:
        ValueError: not a Structure, fees that are not one LegFees per leg, a USD settlement
            asset without ``usdt_usd``.
    """
    every = _structure(structure)
    loss = max(_max_loss(every.legs), _ZERO) + _fee_sum(_fees(fees, len(every.legs)))
    return _up(_conv_loss(loss, every.settlement_asset, usdt_usd))


# ---------------------------------------------------------------------------------------------
# Legging (7.5 (c); the executor is FV32's)
# ---------------------------------------------------------------------------------------------


def _protector(structure: Structure, position: int) -> int:
    """The position of the long leg of the same type that protects the short leg at
    ``position`` (exactly one in every kind of the closed set that has a short leg)."""
    short = structure.legs[position]
    return next(
        index
        for index, leg in enumerate(structure.legs)
        if leg.kind is short.kind and leg.side is PositionDirection.LONG
    )


def _filled(structure: Structure, filled: object) -> tuple[Fraction, ...]:
    """The filled quantity of every leg, each in [0, n], no short above its protector's."""
    if not isinstance(filled, list | tuple) or len(filled) != len(structure.legs):
        raise ValueError("the filled quantities are one Decimal per leg")
    amounts = tuple(_not_negative(amount, "a filled quantity") for amount in filled)
    for position, (leg, amount) in enumerate(zip(structure.legs, amounts, strict=True)):
        if amount > Fraction(leg.qty):
            raise ValueError("a leg is filled above its quantity")
        if (
            leg.side is PositionDirection.SHORT
            and amount > amounts[_protector(structure, position)]
        ):
            raise ValueError("a short leg is filled beyond the long leg that protects it")
    return amounts


def short_leg_caps(structure: Structure, filled: Sequence[Decimal]) -> tuple[Decimal, ...]:
    """What each leg may have filled now: a long leg its quantity, a short leg its protector's
    filled quantity (a partial long fill caps the short leg, 7.5 (c)).

    Raises:
        ValueError: not a Structure, or filled quantities that are not a legging state.
    """
    every = _structure(structure)
    amounts = _filled(every, filled)
    return tuple(
        leg.qty if leg.side is PositionDirection.LONG else _exact(amounts[_protector(every, i)])
        for i, leg in enumerate(every.legs)
    )


def _corners(structure: Structure) -> list[tuple[int, ...]]:
    """The corners of the legging states: every set of whole legs (by position) that holds the
    protector of each short leg it holds (module docstring)."""
    positions = range(len(structure.legs))
    return [
        held
        for size in range(len(structure.legs) + 1)
        for held in itertools.combinations(positions, size)
        if all(
            structure.legs[position].side is PositionDirection.LONG
            or _protector(structure, position) in held
            for position in held
        )
    ]


def _held_reserve(structure: Structure, held: Sequence[int], fees: Sequence[LegFees]) -> Fraction:
    """``max(L*, 0) + fees`` of the whole legs at the positions ``held`` (0 when none)."""
    if not held:
        return _ZERO
    legs = [structure.legs[position] for position in held]
    return max(_max_loss(legs), _ZERO) + _fee_sum([fees[position] for position in held])


def legging_reserve(
    structure: Structure,
    filled: Sequence[Decimal],
    fees: Sequence[LegFees],
    *,
    usdt_usd: Decimal | None = None,
) -> Decimal:
    """The reserve while the legs are sent (7.5 (c), tightened, module docstring): W_struct once
    every leg is filled, else the largest ``conv(max(L*, 0) + fees)`` of the corners of the
    legging states, rounded UP to ``MONEY_QUANTUM``; never below W_struct or the plan's
    ``sum of the long-leg premiums + fees``.

    Raises:
        ValueError: as ``structure_risk``, or filled quantities that are not a legging state.
    """
    every = _structure(structure)
    amounts = _filled(every, filled)
    leg_fees = _fees(fees, len(every.legs))
    corners = [tuple(range(len(every.legs)))]
    if any(amount < Fraction(leg.qty) for leg, amount in zip(every.legs, amounts, strict=True)):
        corners = _corners(every)
    reserve = max(_held_reserve(every, held, leg_fees) for held in corners)
    return _up(_conv_loss(reserve, every.settlement_asset, usdt_usd))


# ---------------------------------------------------------------------------------------------
# Expiry: entry window, holding to settlement, exercise and assignment
# ---------------------------------------------------------------------------------------------


def expiry_refusal(
    structure: Structure, *, now_utc_ns: int, terms: OptionTerms
) -> OptionRefusal | None:
    """EXPIRY_TOO_CLOSE when ``T - now < options.min_time_to_expiry_s`` (7.5 (i)), else None.

    Raises:
        ValueError: not a Structure, a time that is not an integer of zero or more, bad terms.
    """
    every = _structure(structure)
    now = _integer(now_utc_ns, 0, "the time")
    window = _terms(terms).min_time_to_expiry_s * NS_PER_S
    return OptionRefusal.EXPIRY_TOO_CLOSE if every.expiry_utc_ns - now < window else None


def hold_until_utc_ns(
    structure: Structure, *, one_settlement_price: bool, terms: OptionTerms
) -> int:
    """When the structure must be closed: its settlement time T for one leg, or where the
    venue's one settlement price of the expiry is verified (U-FV-28); else ``T -
    options.close_before_s`` (7.5 (i)).

    Raises:
        ValueError: not a Structure, a flag that is not a bool, bad terms.
    """
    every = _structure(structure)
    verified = _flag(one_settlement_price, "one_settlement_price")
    if len(every.legs) == 1 or verified:
        return every.expiry_utc_ns
    return every.expiry_utc_ns - _terms(terms).close_before_s * NS_PER_S


@dataclass(frozen=True, slots=True, kw_only=True)
class LegSettlement:
    """What one leg does at the settlement price: its outcome and its signed cash."""

    outcome: LegOutcome
    cash: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpiryOutcome:
    """The settlement of a set of legs at one price (European, automatic, cash, 7.5 (i))."""

    settlement_price: Decimal
    asset: str
    legs: tuple[LegSettlement, ...]
    cash: Decimal
    """The cash of every leg together: ``Pi(x)``."""
    pnl: Decimal
    """``Pi(x) - N0``, before fees."""


def expiry_outcome(
    legs: Structure | Sequence[OptionLeg], settlement_price: Decimal
) -> ExpiryOutcome:
    """Exercise, assignment and expiry of every leg at ``settlement_price`` (module docstring).

    Raises:
        ValueError: legs that are not one payoff, or a negative settlement price.
    """
    every = _payoff_legs(legs)
    price = _not_negative(settlement_price, "the settlement price")
    settled = []
    for leg in every:
        value = _intrinsic(leg.contract, price)
        if value == 0:
            outcome = LegOutcome.EXPIRED
        elif leg.side is PositionDirection.LONG:
            outcome = LegOutcome.EXERCISED
        else:
            outcome = LegOutcome.ASSIGNED
        settled.append(LegSettlement(outcome=outcome, cash=_exact(_signed(leg) * value)))
    cash = _payoff(every, price)
    return ExpiryOutcome(
        settlement_price=settlement_price,
        asset=every[0].settlement_asset,
        legs=tuple(settled),
        cash=_exact(cash),
        pnl=_exact(cash - _net_premium(every)),
    )


# ---------------------------------------------------------------------------------------------
# Quotes: marks, IV, Greeks, their units, validation and freshness
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GreekUnits:
    """How a Greek source writes its numbers, against the normal form (U-FV-27)."""

    per_contract: bool
    """The Greeks are for one contract (m units of the underlying), not for one unit."""
    iv_unit: Decimal
    """The fraction one IV number stands for: 1 (0.55 is 55 %) or 0.01 (55 is 55 %)."""
    vega_iv_step: Decimal
    """The IV change, as a fraction, the source's vega is for (0.01: one IV point)."""
    theta_days: int
    """The days the source's theta is for (1: per day; 365: per year)."""
    verified: bool
    """True only after FV12's fixtures and a numerical cross-check confirm the row."""

    def __post_init__(self) -> None:
        """Bools are bools, the steps above zero, at least one day."""
        _flag(self.per_contract, "per_contract")
        _positive(self.iv_unit, "iv_unit")
        _positive(self.vega_iv_step, "vega_iv_step")
        _integer(self.theta_days, 1, "theta_days")
        _flag(self.verified, "verified")


_ASSUMED_UNITS: Final = GreekUnits(
    per_contract=False,
    iv_unit=Decimal(1),
    vega_iv_step=IV_STEP,
    theta_days=1,
    verified=False,
)
GREEK_UNITS: Final[Mapping[GreekSource, GreekUnits]] = MappingProxyType(
    {
        GreekSource.BINANCE: _ASSUMED_UNITS,
        GreekSource.BYBIT: _ASSUMED_UNITS,
        GreekSource.OKX_BS: _ASSUMED_UNITS,
        GreekSource.KRAKEN: _ASSUMED_UNITS,
    }
)
"""ASSUMED rows (per unit, IV as a fraction, vega per IV point, theta per day), every one
UNVERIFIED (U-FV-27): a quote that uses one is refused until FV12 verifies its row (FV-L13)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionQuote:
    """The venue's facts of one option at one time: prices per unit of the underlying in the
    settlement asset (as ``OptionLeg.premium``), IVs and Greeks in the units of ``units``."""

    contract: OptionContract
    mark: Decimal
    mark_iv: Decimal
    bid: Decimal
    ask: Decimal
    bid_iv: Decimal
    ask_iv: Decimal
    open_interest: Decimal
    delta: Decimal
    gamma: Decimal
    vega: Decimal
    theta: Decimal
    units: GreekUnits
    marks_utc_ns: int
    greeks_utc_ns: int

    def __post_init__(self) -> None:
        """Types, the price and IV order, and the Greek domains of the normal form."""
        _typed(self.contract, OptionContract, "a quote's contract")
        _typed(self.units, GreekUnits, "a quote's units")
        _integer(self.marks_utc_ns, 0, "the time of the mark")
        _integer(self.greeks_utc_ns, 0, "the time of the Greeks")
        _check_prices(self)
        _check_greeks(self)


def _check_prices(quote: OptionQuote) -> None:
    _not_negative(quote.mark, "the mark")
    _positive(quote.mark_iv, "the mark IV")
    if _not_negative(quote.bid, "the bid") > _not_negative(quote.ask, "the ask"):
        raise ValueError("the bid is above the ask")
    if _not_negative(quote.bid_iv, "the bid IV") > _not_negative(quote.ask_iv, "the ask IV"):
        raise ValueError("the bid IV is above the ask IV")
    _not_negative(quote.open_interest, "the open interest")


def _check_greeks(quote: OptionQuote) -> None:
    for name in ("delta", "gamma", "vega", "theta"):
        _any_sign(getattr(quote, name), name)
    delta, gamma, vega, _theta = _normal_greeks(quote)
    low, high = (_ZERO, _ONE) if quote.contract.kind is OptionKind.CALL_OPTION else (-_ONE, _ZERO)
    if not low <= delta <= high:
        raise ValueError("a call delta lies in [0, 1] and a put delta in [-1, 0]")
    if gamma < 0 or vega < 0:
        raise ValueError("gamma and vega of an option are not negative")


def _normal_greeks(quote: OptionQuote) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    """delta, gamma, vega (per 0.01 IV) and theta (per day), per unit of the underlying."""
    units = quote.units
    per = Fraction(quote.contract.multiplier) if units.per_contract else _ONE
    vega_scale = Fraction(IV_STEP) / Fraction(units.vega_iv_step)
    return (
        Fraction(quote.delta) / per,
        Fraction(quote.gamma) / per,
        Fraction(quote.vega) * vega_scale / per,
        Fraction(quote.theta) / units.theta_days / per,
    )


def _normal_iv(quote: OptionQuote, value: Decimal) -> Fraction:
    return Fraction(value) * Fraction(quote.units.iv_unit)


def _quotes(value: object, legs: Sequence[OptionLeg]) -> tuple[OptionQuote, ...]:
    """One OptionQuote per leg, each of the leg's contract and of a VERIFIED units row (the
    quotes of the kernels that read Greeks: assumed units never become a number, FV-L13)."""
    if not isinstance(value, list | tuple) or len(value) != len(legs):
        raise ValueError("the quotes are a list or tuple of OptionQuote, one per leg")
    quotes = tuple(value)
    for leg, quote in zip(legs, quotes, strict=True):
        if not isinstance(quote, OptionQuote) or quote.contract != leg.contract:
            raise ValueError("each quote is an OptionQuote of its leg's contract")
        if not quote.units.verified:
            raise ValueError("a quote's Greek units row is not verified (U-FV-27)")
    return quotes


def greeks_refusals(
    quotes: Sequence[OptionQuote], *, now_utc_ns: int, use: GreekUse, terms: OptionTerms
) -> tuple[OptionRefusal, ...]:
    """GREEK_UNITS_UNVERIFIED when a quote's units row is not verified; STALE_GREEKS when the
    time of a quote's mark and IV or of its Greeks is not within ``[now - max age, now]``, the
    max age ``options.greeks_max_age_s`` of ``use`` (7.5 (f)).

    Raises:
        ValueError: not a non-empty list or tuple of OptionQuote, a bad time, use or terms.
    """
    if (
        not isinstance(quotes, list | tuple)
        or not quotes
        or any(not isinstance(quote, OptionQuote) for quote in quotes)
    ):
        raise ValueError("the quotes are a non-empty list or tuple of OptionQuote")
    now = _integer(now_utc_ns, 0, "the time")
    every = _terms(terms)
    _typed(use, GreekUse, "a quote's use")
    seconds = (
        every.greeks_max_age_entry_s if use is GreekUse.ENTRY else every.greeks_max_age_stress_s
    )
    max_age = seconds * NS_PER_S
    found: set[OptionRefusal] = set()
    if any(not quote.units.verified for quote in quotes):
        found.add(OptionRefusal.GREEK_UNITS_UNVERIFIED)
    times = [time for quote in quotes for time in (quote.marks_utc_ns, quote.greeks_utc_ns)]
    if any(not 0 <= now - time <= max_age for time in times):
        found.add(OptionRefusal.STALE_GREEKS)
    return tuple(code for code in OptionRefusal if code in found)


def _band_ok(quote: OptionQuote, side: Side, price: Fraction, cap: Fraction) -> bool:
    mark = Fraction(quote.mark)
    if side is Side.BUY:
        return price <= min(Fraction(quote.ask), mark * (1 + cap))
    return price >= max(Fraction(quote.bid), mark * (1 - cap))


def quote_refusals(
    quote: OptionQuote, *, side: Side, price: Decimal, qty: Decimal, terms: OptionTerms
) -> tuple[OptionRefusal, ...]:
    """The price and liquidity rules of 7.5 (e) for one leg's order (module docstring).

    Raises:
        ValueError: not an OptionQuote, a side other than BUY or SELL, a price or quantity that
            is not above zero, bad terms.
    """
    _typed(quote, OptionQuote, "the quote")
    if _typed(side, Side, "the order side") not in _ORDER_SIDES:
        raise ValueError("an order side is BUY or SELL")
    limit = _positive(price, "the price")
    size = _positive(qty, "the quantity")
    every = _terms(terms)
    found: set[OptionRefusal] = set()
    if not _band_ok(quote, side, limit, Fraction(every.price_cap)):
        found.add(OptionRefusal.PRICE_OUT_OF_BAND)
    bid, ask = Fraction(quote.bid), Fraction(quote.ask)
    if ask == 0 or (ask - bid) / ((ask + bid) / 2) > Fraction(every.max_rel_spread):
        found.add(OptionRefusal.SPREAD_TOO_WIDE)
    iv_spread = _normal_iv(quote, quote.ask_iv) - _normal_iv(quote, quote.bid_iv)
    if iv_spread > Fraction(every.max_iv_spread):
        found.add(OptionRefusal.IV_SPREAD_TOO_WIDE)
    if size > Fraction(every.max_oi_share) * Fraction(quote.open_interest):
        found.add(OptionRefusal.OPEN_INTEREST_SHARE)
    return tuple(code for code in OptionRefusal if code in found)


# ---------------------------------------------------------------------------------------------
# Stress, remaining loss, delta equivalent and vega (7.5 (g), (h))
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class StressGrid:
    """The underlying's index ``u`` and its P4 stress moves per side (fractions of ``u``)."""

    index: Decimal
    s_dn: Decimal
    s_up: Decimal

    def __post_init__(self) -> None:
        """A positive index, a down move in (0, 1], a positive up move."""
        _positive(self.index, "the index")
        if _positive(self.s_dn, "the down move") > 1:
            raise ValueError("the down move lies in (0, 1]")
        _positive(self.s_up, "the up move")

    @property
    def price_moves(self) -> tuple[Decimal, ...]:
        """``{-s_dn, -s_dn / 2, 0, +s_up / 2, +s_up} x u``, exact."""
        down = Fraction(self.s_dn) * Fraction(self.index)
        up = Fraction(self.s_up) * Fraction(self.index)
        return tuple(_exact(move) for move in (-down, -down * _HALF, _ZERO, up * _HALF, up))


def _book_legs(value: object) -> tuple[OptionLeg, ...]:
    """Legs of one underlying and one settlement asset that is not a coin (any expiries)."""
    legs = _leg_tuple(value.legs if isinstance(value, Structure) else value)
    if len({(leg.underlying, leg.settlement_asset) for leg in legs}) != 1:
        raise ValueError("the legs of one stress share one underlying and settlement asset")
    if settlement_class(legs[0].settlement_asset) is SettlementClass.COIN:
        raise ValueError("a coin-settled leg is not modelled (options.coin_settled_allowed)")
    return legs


def _iv_moves(quote: OptionQuote) -> tuple[Fraction, Fraction, Fraction]:
    sigma = _normal_iv(quote, quote.mark_iv)
    up = max(Fraction(IV_SHOCK_UP) * sigma, Fraction(IV_SHOCK_UP_FLOOR))
    return (-Fraction(IV_SHOCK_DOWN) * sigma, _ZERO, up)


def _grid_loss(
    legs: Sequence[OptionLeg], quotes: Sequence[OptionQuote], grid: StressGrid
) -> Fraction:
    greeks = [_normal_greeks(quote) for quote in quotes]
    shocks = [_iv_moves(quote) for quote in quotes]
    step = Fraction(IV_STEP)
    worst = _ZERO
    for move in grid.price_moves:
        d_s = Fraction(move)
        for scenario in range(len(shocks[0])):
            total = _ZERO
            for leg, (delta, gamma, vega, theta), shock in zip(legs, greeks, shocks, strict=True):
                change = delta * d_s + _HALF * gamma * d_s * d_s + vega * shock[scenario] / step
                total += _signed(leg) * (change + theta * STRESS_DAYS)
            worst = max(worst, -total)
    return worst


def greek_grid_loss(
    legs: Structure | Sequence[OptionLeg],
    quotes: Sequence[OptionQuote],
    grid: StressGrid,
    *,
    usdt_usd: Decimal | None = None,
) -> Decimal:
    """``conv(max(0, max over the 15 grid points of -sum dV))`` (7.5 (g)), rounded UP; legs of
    one underlying and settlement asset, any expiries (a book). Freshness is
    ``greeks_refusals``' (FV10 asks it first).

    Raises:
        ValueError: legs of more than one underlying or asset, a coin asset, quotes that are not
            one per leg of its contract or whose units row is not verified, a grid that is not a
            StressGrid, a USD asset without ``usdt_usd``.
    """
    every = _book_legs(legs)
    _typed(grid, StressGrid, "the grid")
    loss = _grid_loss(every, _quotes(quotes, every), grid)
    return _up(_conv_loss(loss, every[0].settlement_asset, usdt_usd))


def _remaining(legs: Sequence[OptionLeg], marks: Sequence[Fraction]) -> Fraction:
    now = sum((_signed(leg) * mark for leg, mark in zip(legs, marks, strict=True)), _ZERO)
    return max(now - _min_payoff(legs), _ZERO)


def remaining_max_loss(legs: Structure | Sequence[OptionLeg], marks: Sequence[Decimal]) -> Decimal:
    """``L_rem = max(0, V_now - min Pi)`` with ``V_now = sum eps n m V_m``, exact (7.5 (g)).

    Raises:
        ValueError: legs that are not one payoff, a net short call, marks that are not one
            Decimal of zero or more per leg.
    """
    every = _payoff_legs(legs)
    if not isinstance(marks, list | tuple) or len(marks) != len(every):
        raise ValueError("the marks are one Decimal per leg")
    values = [_not_negative(mark, "a mark") for mark in marks]
    return _exact(_remaining(every, values))


def stress_loss(
    legs: Structure | Sequence[OptionLeg],
    quotes: Sequence[OptionQuote],
    grid: StressGrid,
    fees: Sequence[LegFees],
    *,
    usdt_usd: Decimal | None = None,
) -> Decimal:
    """``Loss_stress = conv(min(Loss_grid, L_rem) + fees)`` of one position (7.5 (g)), rounded
    UP; the fees are those still to be paid (a held leg's open fee given as zero), the marks the
    quotes'.

    Raises:
        ValueError: as ``greek_grid_loss`` and ``remaining_max_loss``, fees not one per leg.
    """
    every = _payoff_legs(legs)
    _typed(grid, StressGrid, "the grid")
    marks = _quotes(quotes, every)
    leg_fees = _fees(fees, len(every))
    grid_loss = _grid_loss(every, marks, grid)
    remaining = _remaining(every, [Fraction(quote.mark) for quote in marks])
    loss = min(grid_loss, remaining) + _fee_sum(leg_fees)
    return _up(_conv_loss(loss, every[0].settlement_asset, usdt_usd))


def delta_equivalent(
    legs: Structure | Sequence[OptionLeg], quotes: Sequence[OptionQuote], index: Decimal
) -> Decimal:
    """``X = sum eps n m delta u``, the legs' delta in the settlement asset (FV-L5; FV10
    converts it by its netting rule), rounded away from zero to ``MONEY_QUANTUM``.

    Raises:
        ValueError: as ``greek_grid_loss`` (an unverified units row included), an index that is
            not above zero.
    """
    every = _book_legs(legs)
    marks = _quotes(quotes, every)
    u = _positive(index, "the index")
    exposure = sum(
        (
            _signed(leg) * _normal_greeks(quote)[0] * u
            for leg, quote in zip(every, marks, strict=True)
        ),
        _ZERO,
    )
    return _away(exposure)


def net_vega(legs: Structure | Sequence[OptionLeg], quotes: Sequence[OptionQuote]) -> Decimal:
    """``sum eps n m vega`` per 0.01 of IV in the settlement asset (the vega cap of 7.5 (h)
    bounds its size), rounded away from zero to ``MONEY_QUANTUM``.

    Raises:
        ValueError: as ``greek_grid_loss`` (an unverified units row included).
    """
    every = _book_legs(legs)
    marks = _quotes(quotes, every)
    vega = sum(
        (_signed(leg) * _normal_greeks(quote)[2] for leg, quote in zip(every, marks, strict=True)),
        _ZERO,
    )
    return _away(vega)
