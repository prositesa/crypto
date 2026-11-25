"""Proposed paired native Registry control; no provider or readiness authority.

Every spy call constructs a real validated Registry. Original files, journal,
admin value parsing and close paths remain the subjects; no I/O is substituted.
"""

from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import test_account_properties as properties
from tests.unit.brain.test_admin import request, rows, status
from trader.agent.brain.journal import BrainJournal
from trader.config.errors import ConfigError
from trader.config.keys import default_registry as native_default_registry
from trader.config.registry import Registry
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw

if TYPE_CHECKING:
    from trader.config.settings import Settings


class _ControlledBodyError(RuntimeError):
    """Exercise the original owners' exceptional unwind without altering it."""


def _exercise_actual_values(
    journal: BrainJournal, files: admin.SettingsFile, controller: admin.BrainAdmin
) -> None:
    assert type(status(controller)) is aw.AdminStateV2
    accepted = controller.handle(request(files))
    assert type(accepted) is aw.AdminStateV2
    assert accepted.state == "APPLIED"
    assert len(rows(journal)) == 1
    digest = files.current_digest
    invalid = (aw.SettingChangeV2(key="ai.early.cadence_s", value=True),)
    with pytest.raises(ConfigError):
        files.validate_values(invalid)
    refused = controller.handle(request(files, changes=invalid))
    assert type(refused) is aw.AdminRefusedV2
    assert refused.code == "SETTINGS_REFUSED"
    assert files.current_digest == digest
    assert len(rows(journal)) == 1
    files.check()


@pytest.mark.parametrize("body_raises", [False, True], ids=("normal-close", "body-error-close"))
def test_account_owners_reuses_native_schema_and_restores_factory(
    tmp_path: Path, body_raises: bool
) -> None:
    constructions = 0

    def counted_native_registry() -> Registry:
        nonlocal constructions
        native = native_default_registry()
        constructions += 1
        return native

    # One completed native construction, including its definition/default checks.
    prepared = counted_native_registry()
    assert constructions == 1
    files: admin.SettingsFile | None = None
    base: Settings | None = None
    with pytest.MonkeyPatch.context() as patch:
        # This is the binding account_owners must restore, observed by behavior.
        patch.setattr(admin, "default_registry", counted_native_registry)
        # The one-line mutant's ordinary dependency resolves to the same spy.
        patch.setattr(properties, "default_registry", counted_native_registry)
        with ExitStack() as expected:
            if body_raises:
                expected.enter_context(pytest.raises(_ControlledBodyError))
            with properties.account_owners(tmp_path, prepared) as (
                base,
                _clock,
                journal,
                _runtime,
                files,
                controller,
            ):
                _exercise_actual_values(journal, files, controller)
                if body_raises:
                    raise _ControlledBodyError
        # Assert after real operations and cleanup: the mutant still does both.
        assert files is not None
        with pytest.raises(admin.SettingsRefusedError):
            files.check()
        assert constructions == 1
        assert base is not None
        restored, _models = admin.snapshot(base)
        assert restored.configured_cadence_s == 900
        assert constructions == 2
    # The outer test patch also unwinds to the original native factory behavior.
    restored, _models = admin.snapshot(base)
    assert restored.configured_cadence_s == 900
    assert constructions == 2
