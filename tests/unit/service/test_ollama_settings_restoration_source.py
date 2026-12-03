"""Valid native rows without the actual authenticated FULL never become H authority."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import valid_bootstrap
from tests.unit.store.test_configuration_generation import runtime as runtime  # noqa: PLC0414 -- Existing actual Store fixture.
from trader.store.repos.ollama_settings import _OllamaSettingsPersistence
from trader.sys.service.ollama_current_settings import (
    OllamaCurrentSettingsCapture,
    OllamaCurrentSettingsHeldError,
)
from trader.sys.service.ollama_settings_registration import NativeOllamaSettingsRegistration
from trader.sys.service.promotion_revocation import PromotionRevocationFence
from trader_domain.clock import NS_PER_MS
from trader_domain.ollama_settings_write import OllamaSettingsIntent

if TYPE_CHECKING:
    from trader.store.runtime import ExecutionStoreRuntime


def test_plain_valid_h5_rows_cannot_register_a_current_authenticated_source(
    runtime: ExecutionStoreRuntime,
) -> None:
    intent = OllamaSettingsIntent.model_validate(
        {
            "values": {
                "num_thread": 4,
                "num_ctx": 8192,
                "num_predict": 1024,
                "timeout_s": 120,
                "max_response_bytes": 65536,
            },
            "expected_versions": {
                "num_thread": 0,
                "num_ctx": 0,
                "num_predict": 0,
                "timeout_s": 0,
                "max_response_bytes": 0,
            },
        },
        strict=True,
    )
    deadline = runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    repository = _OllamaSettingsPersistence(runtime.outbox.owner)
    # This is the original explicitly DATA-only lower layer, not a paired issuer.
    runtime.outbox.owner.call(lambda writer: repository._operation(writer, intent, deadline))
    registration = NativeOllamaSettingsRegistration.open(
        runtime, PromotionRevocationFence(runtime.clock)
    )
    reader = OllamaCurrentSettingsCapture(runtime, valid_bootstrap(), registration=registration)
    with pytest.raises(OllamaCurrentSettingsHeldError, match="CAPTURE_UNAVAILABLE"):
        reader.read_registered_data(deadline_ns=deadline)
    assert reader.binding == "UNBOUND"
    assert runtime.outbox.owner.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM config")
    ) == [(5,)]


def test_unbound_existing_reader_never_gains_a_source_from_an_actor_or_constructor(
    runtime: ExecutionStoreRuntime,
) -> None:
    reader = OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(OllamaCurrentSettingsHeldError, match="ORIGINAL_REGISTRATION_REQUIRED"):
        reader.read_registered_data(
            deadline_ns=runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        )
    assert reader.binding == "UNBOUND"
