"""The scrubber hook (SECURITY.md section 12): patterns, exact values, and the logging filter."""

import logging
from urllib.parse import quote

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    PatternScrubber,
    TransportFault,
)
from trader.adapters.base.transport.common import FaultFactory, describe_cause
from trader.adapters.base.transport.scrub import ScrubbingLogFilter

KEY = "kD9fLq2Zx7Vb3NmP0sRtYu8WaCe5HjGi1OlKpQwErTyUiOpAsDfGhJkLzXcVbNm1"  # synthetic
SIGNATURE = (  # synthetic
    "aap36wD5loVXizxvvPI3wz9Cjqwmb3KVbxoym0XeWG1jZq8umqrnSk8H8dkL"
    "QeySjgVY91Ufs+BGCW+4sZjQEpgAfjM76riNxjlD3coGGEsPsT2lG39R/1q7"
    "2zpDs8pYcQ4A692NgHO1zXcgScTGgdkjp+rp2bcddKjyz5XBrBM="
)


def test_a_signature_parameter_loses_its_value() -> None:
    scrubber = PatternScrubber()
    text = f"GET /fapi/v1/account?timestamp=1&recvWindow=5000&signature={quote(SIGNATURE, safe='')}"
    out = scrubber.scrub(text)
    assert "signature=***" in out
    assert "aap36wD5" not in out
    assert "timestamp=1&recvWindow=5000" in out


def test_the_key_header_loses_its_value() -> None:
    out = PatternScrubber().scrub(f"headers: X-MBX-APIKEY: {KEY} and x-mbx-apikey={KEY}")
    assert KEY not in out
    assert out.count("***") >= 2


def test_pem_blocks_and_bearer_tokens_are_replaced() -> None:
    pem = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIKey\n-----END PRIVATE KEY-----"
    out = PatternScrubber().scrub(f"before {pem} after Bearer abcdef1234567890")
    assert "MC4CAQ" not in out
    assert "abcdef1234567890" not in out
    assert out.startswith("before ")


def test_an_unterminated_pem_block_is_cut_to_the_end() -> None:
    out = PatternScrubber().scrub("x -----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2Vw")
    assert "MC4CAQ" not in out


def test_a_long_key_alphabet_run_is_replaced_even_without_a_name() -> None:
    out = PatternScrubber().scrub(f"error near {KEY} while connecting")
    assert KEY not in out
    assert "error near" in out
    assert "while connecting" in out


def test_ordinary_text_is_left_alone() -> None:
    text = "GET https://fapi.binance.com/fapi/v1/time params=[symbol,timestamp] -> 200 in 12 ms"
    assert PatternScrubber().scrub(text) == text


def test_registered_secrets_are_replaced_raw_and_percent_encoded() -> None:
    secret = "my-api-key/with+odd=chars-1234"
    scrubber = PatternScrubber([secret])
    out = scrubber.scrub(f"raw {secret} encoded {quote(secret, safe='')} end")
    assert secret not in out
    assert quote(secret, safe="") not in out
    assert out == "raw *** encoded *** end"


def test_a_short_secret_is_not_registered_because_it_would_corrupt_text() -> None:
    scrubber = PatternScrubber(["abc"])
    assert scrubber.scrub("abc abc") == "abc abc"


def test_the_longest_registered_form_wins() -> None:
    scrubber = PatternScrubber()
    scrubber.register("prefix-1234567")
    scrubber.register("prefix-1234567-and-more")
    assert scrubber.scrub("x prefix-1234567-and-more y") == "x *** y"


@given(st.text(min_size=8, max_size=50))
def test_a_registered_secret_is_replaced_as_a_whole(secret: str) -> None:
    assert PatternScrubber([secret]).scrub(secret) == "***"


def test_scrubbing_is_idempotent() -> None:
    scrubber = PatternScrubber([KEY])
    once = scrubber.scrub(f"a {KEY} b signature=abc123")
    assert scrubber.scrub(once) == once


@pytest.mark.parametrize("level", [logging.DEBUG, logging.INFO, logging.WARNING])
def test_the_log_filter_scrubs_message_and_arguments(level: int) -> None:
    record = logging.LogRecord(
        "httpx2",
        level,
        __file__,
        1,
        'HTTP Request: %s %s "%s"',
        ("GET", f"https://h/x?signature={SIGNATURE}", "HTTP/1.1 200 OK"),
        None,
    )
    assert ScrubbingLogFilter(PatternScrubber()).filter(record) is True
    assert SIGNATURE not in record.getMessage()
    assert "signature=***" in record.getMessage()
    assert record.args is None


def test_faults_pass_their_text_through_the_scrubber() -> None:
    factory = FaultFactory(PatternScrubber([KEY]))
    built = factory.build(
        FaultPhase.READ,
        FaultClass.RESET,
        FaultReason.PEER_CLOSED,
        f"GET https://h/x?token={KEY}",
        ValueError(KEY),
    )
    assert KEY not in str(built)
    assert KEY not in built.description
    assert built.cause_type == "ValueError"  # the cause is reduced to its type name
    leaky = TransportFault(
        FaultPhase.WRITE, FaultClass.TIMEOUT, FaultReason.DEADLINE_EXPIRED, f"leak {KEY}", KEY
    )
    cleaned = factory.rescrub(leaky)
    assert KEY not in str(cleaned)
    assert (cleaned.phase, cleaned.fault_class, cleaned.reason) == (
        FaultPhase.WRITE,
        FaultClass.TIMEOUT,
        FaultReason.DEADLINE_EXPIRED,
    )


def test_a_cause_with_an_error_number_is_described_by_type_and_number_only() -> None:
    assert (
        describe_cause(ConnectionResetError(10054, f"reset {KEY}")) == "ConnectionResetError[10054]"
    )
    assert describe_cause(RuntimeError(KEY)) == "RuntimeError"


def test_extra_maskers_run_first_and_compose_with_the_patterns() -> None:
    def vault_like_mask(text: str) -> str:
        return text.replace("VAULT-KNOWN-VALUE", "***")

    scrubber = PatternScrubber(extra=[vault_like_mask])
    out = scrubber.scrub(f"a VAULT-KNOWN-VALUE b signature={SIGNATURE}")
    assert "VAULT-KNOWN-VALUE" not in out
    assert "signature=***" in out
