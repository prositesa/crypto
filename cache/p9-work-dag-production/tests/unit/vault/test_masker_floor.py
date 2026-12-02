"""A short or blank entry at a hidden prompt must not corrupt the message that refuses it (SAFE-04).

Before the floor, a mistyped ``e`` was registered with the output masker like any secret, and the
refusal came out as ``***rror: th*** valu*** is short***r than 8 byt***s; nothing was stor***d``.
The expected texts below are written out in full, so the tests compare against the real sentence and
not against whatever the masker made of it.
"""

import pytest

from tests.unit.vault.support import FaultyVault, canary, run
from trader.admin.vault.commands import EXIT_FAILURE, MIN_SECRET_BYTES
from trader.admin.vault.errors import InvalidApiKeyIdError, VaultUnavailableError
from trader.admin.vault.keypairs import KeyManager, validate_api_key_id
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import MIN_MASKED_BYTES, Masker
from trader.admin.vault.secret import Secret
from trader_domain.clock import ManualClock

API_KEY_ID = "Ab1" * 21 + "x"
SENTENCE = "error: the value is shorter than 8 bytes; nothing was stored"
TOO_SHORT = f"error: the value is shorter than {MIN_SECRET_BYTES} bytes; nothing was stored\n"
WHITE_SPACE = (
    "error: the value starts or ends with white space; paste it again; nothing was stored\n"
)
DIFFER = "error: the two entries differ; nothing was stored\n"
# Characters that occur in every one of the messages above, white space and digits among them.
TYPED_BY_MISTAKE = ["e", "r", "o", "a", "s", "t", "-", ";", ":", "7", "8", "0", "ee", "eeeeeee"]


# -- the masker -------------------------------------------------------------------------------


def test_the_floor_of_the_masker_is_the_minimum_of_a_secret() -> None:
    assert MIN_MASKED_BYTES == MIN_SECRET_BYTES
    assert MIN_MASKED_BYTES > 1


@pytest.mark.parametrize("length", range(MIN_MASKED_BYTES))
@pytest.mark.parametrize("character", ["e", " ", "7", "r"])
def test_a_value_below_the_floor_is_not_registered_whatever_its_type(
    character: str, length: int
) -> None:
    value = character * length
    candidates: list[bytes | bytearray | str | Secret] = [
        value,
        value.encode(),
        bytearray(value.encode()),
    ]
    if length:
        candidates.append(Secret.from_text(value))
    for candidate in candidates:
        masker = Masker()
        masker.add(candidate)
        assert masker.mask(SENTENCE) == SENTENCE


def test_a_multi_byte_value_is_counted_in_bytes() -> None:
    six_bytes = "€€"  # two characters, six bytes
    masker = Masker()
    masker.add(six_bytes)
    assert masker.mask(f"x{six_bytes}y") == f"x{six_bytes}y"


@pytest.mark.parametrize("character", ["e", "7", "x"])
def test_a_value_at_the_floor_is_still_masked(character: str) -> None:
    value = character * MIN_MASKED_BYTES
    masker = Masker()
    masker.add(value)
    assert masker.mask(f"a {value} b") == "a *** b"


def test_a_short_value_does_not_hide_the_long_one_registered_next_to_it() -> None:
    long_value = canary()
    masker = Masker()
    masker.add("e")
    masker.add(long_value)
    assert masker.mask(f"{SENTENCE} {long_value}") == f"{SENTENCE} ***"


# -- the commands -----------------------------------------------------------------------------


@pytest.mark.parametrize("typed", TYPED_BY_MISTAKE)
def test_secret_set_refuses_a_short_entry_with_the_whole_sentence(typed: str) -> None:
    vault = InMemoryVault()
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[typed, typed])
    assert result.code == EXIT_FAILURE
    assert result.stderr == TOO_SHORT
    assert result.stdout == ""
    assert vault.names() == ()


@pytest.mark.parametrize("typed", ["", " ", "\t", "   ", " " * 12, " e      "])
def test_secret_set_refuses_a_blank_or_padded_entry_with_the_whole_sentence(typed: str) -> None:
    vault = InMemoryVault()
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[typed, typed])
    assert result.code == EXIT_FAILURE
    assert result.stderr in (TOO_SHORT, WHITE_SPACE)
    assert result.stderr == (WHITE_SPACE if typed != typed.strip() else TOO_SHORT)
    assert vault.names() == ()


def test_a_blank_entry_is_not_registered_so_padding_in_later_output_is_untouched() -> None:
    result = run(["secret", "set", "fred_api_key"], hidden=[" " * 12, " " * 12])
    padding = f"label{' ' * 12}status"
    assert result.context.masker.mask(padding) == padding


@pytest.mark.parametrize("pair", [("e", "r"), ("7", "8"), ("ee", "e"), ("e", "eeeeeeeee")])
def test_two_different_short_entries_report_the_difference_in_whole_words(
    pair: tuple[str, str],
) -> None:
    result = run(["secret", "set", "fred_api_key"], hidden=list(pair))
    assert result.code == EXIT_FAILURE
    assert result.stderr == DIFFER


@pytest.mark.parametrize("typed", TYPED_BY_MISTAKE)
def test_set_id_refuses_a_short_entry_with_the_whole_sentence(typed: str) -> None:
    vault = InMemoryVault()
    KeyManager(vault, ManualClock(0)).generate("binance_read")
    with pytest.raises(InvalidApiKeyIdError) as caught:
        validate_api_key_id(typed)
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[typed, typed])
    assert result.code == EXIT_FAILURE
    assert result.stderr == f"error: {caught.value}\n"
    assert KeyManager(vault, ManualClock(0)).api_key_id("binance_read") is None


def test_a_real_secret_typed_after_a_slip_is_still_masked() -> None:
    value = canary()
    first = run(["secret", "set", "fred_api_key"], hidden=["e", "e"])
    assert first.stderr == TOO_SHORT
    second = run(["secret", "set", "fred_api_key"], hidden=[value, value])
    assert second.context.masker.mask(f"leak {value}") == "leak ***"


def test_the_trimmed_form_of_a_pasted_key_id_is_masked_too() -> None:
    """``key set-id`` stores the trimmed text; an error that carries it must not show it."""
    inner = InMemoryVault()
    KeyManager(inner, ManualClock(0)).generate("binance_read")
    vault = FaultyVault(
        inner, fail={"store": VaultUnavailableError(f"store failed for {API_KEY_ID}")}
    )
    padded = f"  {API_KEY_ID}\t"
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[padded, padded])
    assert result.code == EXIT_FAILURE
    assert API_KEY_ID not in result.everything
    assert result.stderr == "error: store failed for ***\n"
