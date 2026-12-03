"""FN15 stdout uses the original generic scanner beside native registered masking."""

import io
import json
from typing import cast

import pytest

from tests.security.log_support import isolated_core_log_sinks
from tests.security.test_secret_sinks import CANARIES, VENUE_SECRETS
from tests.security.test_service_log_custody import _SHORT as REGISTERED_SHORT_CANARY
from trader.admin.vault.scrub import Masker
from trader.obs.sink_scanner import SecretKind
from trader.sys.service.app import JsonLog


def _emit(value: str, *, masker: Masker | None = None) -> dict[str, object]:
    with io.StringIO() as stream:
        log = JsonLog(stream)
        if masker is not None:
            log.bind_masker(masker.mask)
        try:
            log.emit("fn15", value=value, venue="BINANCE", sequence=7, missing=None)
            return cast("dict[str, object]", json.loads(stream.getvalue()))
        finally:
            if masker is not None:
                log.bind_masker(None)


def _metadata(record: dict[str, object]) -> None:
    assert set(record) == {"event", "value", "venue", "sequence", "missing"}
    assert record["event"] == "fn15"
    assert record["venue"] == "BINANCE"
    assert record["sequence"] == 7
    assert record["missing"] is None


@pytest.mark.parametrize(("_kind", "canary"), CANARIES)
def test_actual_json_stdout_fully_redacts_every_fn15_canary(_kind: SecretKind, canary: str) -> None:
    record = _emit(canary)
    _metadata(record)
    assert record["value"] == "***"
    assert canary not in json.dumps(record)


@pytest.mark.parametrize(("_kind", "text", "secret"), VENUE_SECRETS)
def test_actual_json_stdout_removes_every_venue_secret_value(
    _kind: SecretKind, text: str, secret: str
) -> None:
    record = _emit(text)
    _metadata(record)
    value = record["value"]
    assert isinstance(value, str)
    assert "***" in value
    assert secret not in value


@pytest.mark.parametrize("text", ["pair_code=ABCD2345", "smtp_password=abcd efgh ijkl mnop"])
def test_pairing_and_spaced_smtp_values_are_not_partial_stdout_leaks(text: str) -> None:
    record = _emit(text)
    _metadata(record)
    assert record["value"] == "***"


def test_actual_registered_mask_stays_before_the_generic_stdout_scan() -> None:
    masker = Masker()
    masker.add(REGISTERED_SHORT_CANARY)
    with isolated_core_log_sinks(io.StringIO()):
        record = _emit(f"label {REGISTERED_SHORT_CANARY}", masker=masker)
        _metadata(record)
        assert record["value"] == "label ***"
    assert REGISTERED_SHORT_CANARY not in json.dumps(record)


def test_safe_operational_metadata_and_text_are_unchanged() -> None:
    text = "BTCUSDT refused: RISK_LIMIT; 0.25R"
    record = _emit(text)
    _metadata(record)
    assert record["value"] == text


def test_a_closed_stdout_stream_error_remains_visible() -> None:
    stream = io.StringIO()
    stream.close()
    with pytest.raises(ValueError, match="closed file"):
        JsonLog(stream).emit("fn15", value="pair_code=ABCD2345")
