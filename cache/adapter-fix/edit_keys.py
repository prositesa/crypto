import pathlib

p = pathlib.Path("src/trader/config/keys.py")
s = p.read_text(encoding="utf-8")

# 1. module docstring: say that Phase 2 added keys here.
old = '''Owner document: the document named in each key's ``source`` (GLOSSARY.md 2.14 maps namespaces to
    owners); the user's answers in ``spec/readme-answers.md`` win over README defaults.
Filled in: Phase 1 (AR-P-01, Step 1b). A later phase adds the keys it owns here and nowhere else
    (GL 4.1 single-definition rule). Keys of a later phase are NOT registered yet, so they are
    refused as unknown until their phase adds them.'''
new = '''Owner document: the document named in each key's ``source`` (GLOSSARY.md 2.14 maps namespaces to
    owners); the user's answers in ``spec/readme-answers.md`` win over README defaults.
Filled in: Phase 1 (AR-P-01, Step 1b); Phase 2 (AR-P-02) added ``PHASE_2_KEYS`` (the exchange read
    path: ``exec.recv_window_ms``, ``rate.ip_weight_fraction``, ``rate.order_fraction``,
    ``time.offset_alarm_ms``, ``time.resync_interval_s``). A later phase adds the keys it owns here
    and nowhere else (GL 4.1 single-definition rule), and removes their rows from
    ``trader.config.deferred`` in the same change. Keys of a later phase are NOT registered yet, so
    they are refused as unknown until their phase adds them.'''
assert old in s
s = s.replace(old, new)

# 2. import of the clock defaults (one definition: the clock module keeps its constants).
old = '''from trader.config.vocab import (
    ConfirmPolicy,'''
new = '''from trader.config.vocab import (
    ConfirmPolicy,'''
assert old in s
old_tail = '''    PositionPolicy,
    ProviderId,
)
'''
new_tail = '''    PositionPolicy,
    ProviderId,
)
from trader_domain.clock import (
    DEFAULT_MAX_SAMPLE_AGE_S,
    DEFAULT_OFFSET_ALARM_MS,
    DEFAULT_RESYNC_INTERVAL_S,
)
'''
assert old_tail in s
s = s.replace(old_tail, new_tail, 1)

# 3. the float factory after text_key
old = '''def subset_check(allowed: frozenset[str]) -> ValueCheck:'''
new = '''def fraction_key(name: str, *, default: float, source: str) -> Key[float]:
    """A class H ratio in (0, 1]: GL 0.5 writes ratios and fractions as floats, never money."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)],
        type_name="float",
        default=with_default(default),
        source=source,
    )


def subset_check(allowed: frozenset[str]) -> ValueCheck:'''
assert old in s
s = s.replace(old, new, 1)

# 4. the keys, before STEP_1B_KEYS
old = '''STEP_1B_KEYS: Final[tuple[AnyKey, ...]] = ('''
new = '''# --- the exchange read path (Phase 2, AR-P-02) -----------------------------------------------
# One definition each (GL 4.1). The Binance read adapter takes its defaults from here
# (``trader.adapters.binance.settings``) and the composition root builds its settings from the
# configuration (``trader.admin.ctl.real_wiring``), so a changed value reaches the signed request.
RECV_WINDOW_DEFAULT_MS: Final = 5000
RECV_WINDOW_MAX_MS: Final = 60_000  # BX-TIME-01: the largest recvWindow the account endpoints list
RATE_IP_WEIGHT_FRACTION_DEFAULT: Final = 0.5
RATE_ORDER_FRACTION_DEFAULT: Final = 0.5

EXEC_RECV_WINDOW_MS: Final = int_key(
    "exec.recv_window_ms",
    default=RECV_WINDOW_DEFAULT_MS,
    le=RECV_WINDOW_MAX_MS,
    source="EX section 13, BX-CFG-02, BX-TIME-01: Binance recommends 5000 or less",
)
RATE_IP_WEIGHT_FRACTION: Final = fraction_key(
    "rate.ip_weight_fraction",
    default=RATE_IP_WEIGHT_FRACTION_DEFAULT,
    source="EX section 13, BX-CFG-14: the share of the live IP weight pool the governor may spend",
)
RATE_ORDER_FRACTION: Final = fraction_key(
    "rate.order_fraction",
    default=RATE_ORDER_FRACTION_DEFAULT,
    source="EX section 13, BX-CFG-14: the share of the live order-count pool (read by Phase 5)",
)
TIME_OFFSET_ALARM_MS: Final = int_key(
    "time.offset_alarm_ms",
    default=DEFAULT_OFFSET_ALARM_MS,
    source="BX-CFG-03: an offset above the alarm blocks new intents (RC-S10)",
)
# The estimator refuses a sample age below the resync interval (``ClockOffsetPolicy``), so the
# interval is bounded by the default sample age: a larger value could not be built (fail closed
# here, at validation, rather than at the first command).
TIME_RESYNC_INTERVAL_S: Final = int_key(
    "time.resync_interval_s",
    default=DEFAULT_RESYNC_INTERVAL_S,
    le=DEFAULT_MAX_SAMPLE_AGE_S,
    source="BX-CFG-03: how often the clock offset is measured again",
)

PHASE_2_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_RECV_WINDOW_MS,
    RATE_IP_WEIGHT_FRACTION,
    RATE_ORDER_FRACTION,
    TIME_OFFSET_ALARM_MS,
    TIME_RESYNC_INTERVAL_S,
)

STEP_1B_KEYS: Final[tuple[AnyKey, ...]] = ('''
assert old in s
s = s.replace(old, new, 1)

# 5. registry
old = '''def default_registry() -> Registry:
    """Build the Step 1b registry. Pure: a new, validated object on every call."""
    return Registry(STEP_1B_KEYS, families=STEP_1B_FAMILIES)'''
new = '''REGISTERED_KEYS: Final[tuple[AnyKey, ...]] = (*STEP_1B_KEYS, *PHASE_2_KEYS)


def default_registry() -> Registry:
    """Build the registry of every registered key. Pure: a new, validated object on every call."""
    return Registry(REGISTERED_KEYS, families=STEP_1B_FAMILIES)'''
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
