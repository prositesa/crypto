"""Where the key model comes from, and what the instructions say about it.

The model is configuration (``sec.exchange_key.model``). The composition root reads it, the wiring
hands it to ``exchange status``, and the instructions a person reads (the ctl docstring, the usage
and the output of ``key generate``) no longer tell the user to make a reading-only key when one key
carries the trading permissions.
"""

import inspect

import pytest

from tests.unit.config.support import row, valid_bootstrap
from tests.unit.ctl.support import LABEL, clean_wiring, new_clock, run_ctl
from tests.unit.vault.support import canary
from trader.admin.ctl import entry, exchange, exit_codes
from trader.admin.ctl.real_wiring import BinanceWiring, production_key_model, production_settings
from trader.admin.ctl.wiring import ExchangeWiring
from trader.admin.vault.commands import PERMISSION_NOTE
from trader.admin.vault.fileformat import FileKeys
from trader.admin.vault.keypairs import KeyManager
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.production import ProductionVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.vaultkey import IntakeProblem
from trader.config import ConfigError, IssueKind, build_settings
from trader.config import keys as k
from trader_domain.key_model import ExchangeKeyModel

SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE
FUTURES_ONLY = ExchangeKeyModel.SINGLE_KEY_FUTURES
FULL = ExchangeKeyModel.SINGLE_KEY_FULL_TRADING


def _wiring(model: ExchangeKeyModel) -> BinanceWiring:
    vault = InMemoryVault()
    return BinanceWiring(
        keys=KeyManager(vault, new_clock()),
        vault=vault,
        clock=new_clock(),
        masker=Masker(),
        settings=production_settings(),
        key_model=model,
    )


# --- the model reaches the status command --------------------------------------------------------


def test_the_production_model_is_the_registry_default_which_is_the_users_decision() -> None:
    assert production_key_model() is FULL
    assert production_key_model() is k.SEC_EXCHANGE_KEY_MODEL.default.value


@pytest.mark.parametrize("model", ExchangeKeyModel, ids=lambda model: model.value)
def test_a_stored_value_is_the_one_in_force(model: ExchangeKeyModel) -> None:
    settings = build_settings(
        valid_bootstrap(), [row(k.SEC_EXCHANGE_KEY_MODEL, f'"{model.value}"')]
    )
    assert production_key_model(settings) is model


def test_an_unknown_stored_value_never_reaches_the_wiring() -> None:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [row(k.SEC_EXCHANGE_KEY_MODEL, '"BOTH_KEYS_AT_ONCE"')])
    assert IssueKind.INVALID_VALUE in caught.value.kinds


@pytest.mark.parametrize("model", ExchangeKeyModel, ids=lambda model: model.value)
def test_the_real_wiring_answers_with_the_model_it_was_given(model: ExchangeKeyModel) -> None:
    assert _wiring(model).key_model() is model


def test_the_wiring_has_no_default_model_so_a_caller_cannot_forget_it() -> None:
    parameter = inspect.signature(BinanceWiring).parameters["key_model"]
    assert parameter.default is inspect.Parameter.empty
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY


def test_the_protocol_asks_for_the_model() -> None:
    assert "key_model" in dir(ExchangeWiring)


def test_the_entry_point_wires_the_production_model(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[BinanceWiring] = []

    def capture(_context: object, wiring: BinanceWiring, _argv: object) -> int:
        seen.append(wiring)
        return 0

    monkeypatch.setattr(entry, "guard_process", lambda: None)
    monkeypatch.setattr(
        entry,
        "production_vault",
        lambda clock, **_kwargs: ProductionVault(
            InMemoryVault(),
            Masker(),
            FileKeys(None, None, (IntakeProblem.KEY_MISSING,)),
            "/data/vault",
            0,
            "trader",
            clock,
        ),
    )
    monkeypatch.setattr(entry, "run", capture)
    assert entry.main(["exchange", "status"]) == 0
    assert [wiring.key_model() for wiring in seen] == [FULL]


# --- what the instructions say -------------------------------------------------------------------


STEP_2 = (
    "2. In Binance (API Management) create a self-generated (Ed25519) API key and paste the public "
    "key. Which permissions to tick depends on the key model, the configuration key "
    '"sec.exchange_key.model" (SECURITY SC-D03). Until the stored configuration is read (Phase 5) '
    "the model in force is the default, SINGLE_KEY_FULL_TRADING, and there is deliberately no "
    "command-line switch for it: "
    "SINGLE_KEY_FULL_TRADING (the default; your decision of 2026-10-10): ONE key that keeps every "
    "trading permission you chose (Enable Reading, Enable Futures, Spot and Margin trading, "
    "Margin, Universal Transfer). Withdrawals and internal transfer must stay OFF, and so must "
    "portfolio margin. Each trading permission that is on is a WARN, and so is Enable Futures "
    "when it is off (the product trades futures only), and so is the key model itself: any "
    "process that can read the Vault can place orders at the exchange once an order path exists. "
    "The software live lock still refuses every order. Options and FIX API trading are named by "
    "no decision of yours: each one that is on is a WARN, to be seen and decided. "
    "SINGLE_KEY_FUTURES: ONE key with Enable Reading and Enable Futures; Spot and Margin "
    "trading, Margin, Universal Transfer, Options and FIX API trading must be OFF (a FAIL "
    "otherwise). "
    'SEPARATE_READ_TRADE (the original design): a READ key with "Enable Reading" ONLY: no futures '
    "trading, no withdrawals, no transfers. A READ key with the futures permission on is a FAIL "
    'of "exchange status" (SC-D03 (2): a read key reads only). '
    "Binance then shows an API key id. Under every model a withdrawal, internal transfer or "
    "portfolio margin permission that is on is a FAIL."
)
"""Step 2 of the instructions in the docstring of the ctl, typed in whole, with no reference to
the module. The comment marks and the line breaks of the docstring are not part of the text."""


def _step_2(doc: str) -> str:
    flat = " ".join(doc.replace("#", " ").split())
    start = flat.index("2. In Binance")
    return flat[start : flat.index(" 3. Store that id")]


def test_the_docstring_gives_the_permissions_of_each_key_model_word_for_word() -> None:
    assert _step_2(exchange.__doc__ or "") == STEP_2


def test_the_docstring_says_the_default_is_in_force_until_phase_5_and_no_switch_exists() -> None:
    step = _step_2(exchange.__doc__ or "")
    assert "Until the stored configuration is read (Phase 5)" in step
    assert "the model in force is the default, SINGLE_KEY_FULL_TRADING" in step
    assert "there is deliberately no command-line switch for it" in step
    assert production_key_model().value in step


def test_the_reading_only_instruction_is_left_to_the_separate_design_alone() -> None:
    doc = exchange.__doc__ or ""
    needle = 'Enable Reading" ONLY'
    assert needle in doc  # the original design is still described
    assert doc.index(needle) > doc.index("SEPARATE_READ_TRADE (the original design)")
    assert doc.count(needle) == 1
    assert 'paste the\n    #    public key, tick "Enable Reading" ONLY' not in doc


def test_the_usage_no_longer_calls_the_stored_key_a_read_key() -> None:
    text = "\n".join(exchange.usage_lines())
    assert "READ key" not in text
    assert "read key" not in text
    assert "stored key" in text


def test_the_exit_code_notes_say_what_a_warn_does_and_does_not_do() -> None:
    doc = exit_codes.__doc__ or ""
    assert "Key model 2026-10-10" in doc
    assert "they do not change the exit code" in doc
    assert "withdrawals, internal transfer and portfolio margin stay FAIL (1)" in doc


PERMISSION_LINES = (
    "Permissions at Binance depend on the key model (sec.exchange_key.model). Under every",
    "model withdrawals, internal transfer and portfolio margin must stay OFF.",
    "Until the stored configuration is read (Phase 5) the model in force is the default,",
    "SINGLE_KEY_FULL_TRADING; there is deliberately no command-line switch for it.",
    "SINGLE_KEY_FULL_TRADING (the default): you may keep the permissions",
    "you chose (Enable Reading, Enable Futures, Spot and Margin trading, Margin, Universal",
    "Transfer). Options and FIX API trading are named by no decision: ON is a WARN.",
    "SINGLE_KEY_FUTURES: Enable Reading and Enable Futures only.",
    "SEPARATE_READ_TRADE (the original design): a read key enables",
    "reading only.",
)
"""What ``key generate`` tells the user to tick, typed in line by line."""


def test_the_permission_note_is_exactly_these_lines() -> None:
    assert PERMISSION_NOTE == PERMISSION_LINES


def test_the_futures_only_line_asks_for_reading_and_futures_and_nothing_else() -> None:
    lines = [line for line in PERMISSION_NOTE if line.startswith("SINGLE_KEY_FUTURES:")]
    assert lines == ["SINGLE_KEY_FUTURES: Enable Reading and Enable Futures only."]
    assert "everything" not in " ".join(PERMISSION_NOTE).lower()


def test_the_permission_note_says_the_default_is_in_force_until_phase_5_and_no_switch_exists() -> (
    None
):
    text = " ".join(PERMISSION_NOTE)
    assert "Until the stored configuration is read (Phase 5)" in text
    assert "the model in force is the default, SINGLE_KEY_FULL_TRADING;" in text
    assert "there is deliberately no command-line switch for it" in text


def test_the_key_generation_output_gives_permissions_by_key_model() -> None:
    result = run_ctl(["key", "generate", LABEL], clean_wiring(canary("KEYID")))
    out = result.stdout
    assert result.code == 0
    for line in PERMISSION_LINES:
        assert line in out.splitlines()
    assert "For a read key, enable reading only." not in out
    assert "SINGLE_KEY_FULL_TRADING (the default): you may keep the permissions" in out
    assert "withdrawals, internal transfer and portfolio margin must stay OFF" in " ".join(
        out.split()
    )
    assert "SEPARATE_READ_TRADE (the original design): a read key enables" in out
    assert "sec.exchange_key.model" in out
    assert "-4057" in out  # the format note is still there


def test_the_permission_note_fits_a_console_line() -> None:
    assert all(len(line) <= 100 for line in PERMISSION_NOTE)
    assert [model.value in " ".join(PERMISSION_NOTE) for model in ExchangeKeyModel] == [True] * 3
