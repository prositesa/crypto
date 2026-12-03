"""POLICY-IDENTITY-EXCLUDES-OBSERVATION-TIMES-20261122 controls.

A restart builds its financial policy again, with new observation times (ceilings.as_of_ns read
at the start, instruments[].profile.latency_ns measured at the start). The loader reads paper.db's
first audited policy on a read-only handle and keeps it when nothing else differs.
"""

import asyncio
import hashlib
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.paper.test_financial_root import financial_rig, open_position
from trader.admin.ctl.virtual_account import _seed_config
from trader.config import ConfigRow, Settings, build_settings
from trader.config.keys import (
    EXEC_REPORT_WAIT_MS,
    PAPER_STARTING_EQUITY_USD,
    PROTECT_VERIFY_DEADLINE_MS,
    REGISTERED_KEYS,
    STEP_1B_FAMILIES,
)
from trader.config.registry import Registry
from trader.config.settings import DEFAULT_VERSION
from trader.store.repos.paper_financial import stored_first_policy
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    _adopt_protection_default_policy,
    _adopt_stored_policy,
    _native_flat_policy_identity,
)
from trader_domain.paper_financial import PaperFinancialPolicy, encode_financial
from trader_domain.risk_intent import RiskBook

_COMPANIONS = ("", "-wal", "-shm")


def _files(database: Path) -> dict[str, tuple[bool, str | None]]:
    """paper.db and its WAL companions: whether each exists, and its bytes' digest."""
    result = {}
    for suffix in _COMPANIONS:
        path = database.with_name(database.name + suffix)
        result[suffix] = (
            path.exists(),
            hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None,
        )
    return result


def _restarted(policy: PaperFinancialPolicy) -> PaperFinancialPolicy:
    """The same configuration built at a later start: only the two observation times moved."""
    return policy.model_copy(
        update={
            "ceilings": replace(policy.ceilings, as_of_ns=policy.ceilings.as_of_ns + 1),
            "instruments": tuple(
                row.model_copy(
                    update={
                        "profile": row.profile.model_copy(
                            update={"latency_ns": row.profile.latency_ns + 7}
                        )
                    }
                )
                for row in policy.instruments
            ),
        }
    )


def _changed_ceiling(policy: PaperFinancialPolicy) -> PaperFinancialPolicy:
    values = dict(policy.ceilings.values)
    key, value = next((key, value) for key, value in values.items() if type(value) is Decimal)
    assert type(value) is Decimal
    values[key] = value + 1
    return policy.model_copy(update={"ceilings": replace(policy.ceilings, values=values)})


def _changed_fee(policy: PaperFinancialPolicy) -> PaperFinancialPolicy:
    first, *rest = policy.instruments
    profile = first.profile.model_copy(
        update={"taker_fee": first.profile.taker_fee + Decimal("0.0001")}
    )
    return policy.model_copy(
        update={"instruments": (first.model_copy(update={"profile": profile}), *rest)}
    )


def test_restart_keeps_paper_db_first_policy_read_only(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "identity") as f:
            await open_position(f)
            database = f.r.owner.settings.path
            before = _files(database)
            stored = stored_first_policy(
                database.parent, busy_timeout_ms=f.r.owner.settings.busy_timeout_ms
            )
            # The read-only handle creates and changes no file: paper.db, -wal, -shm.
            assert _files(database) == before
            assert stored is not None
            assert encode_financial(stored) == encode_financial(f.policy)
            fresh = _restarted(f.policy)
            assert encode_financial(fresh) != encode_financial(stored)
            assert _adopt_stored_policy(stored, fresh) is stored

    asyncio.run(scenario())


@pytest.mark.parametrize("change", [_changed_ceiling, _changed_fee], ids=["ceiling", "fee"])
def test_any_other_policy_difference_keeps_the_refusal(tmp_path: Path, change: object) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "changed") as f:
            await open_position(f)
            stored = stored_first_policy(
                f.r.owner.settings.path.parent, busy_timeout_ms=f.r.owner.settings.busy_timeout_ms
            )
            assert stored is not None
            assert callable(change)
            fresh = change(_restarted(f.policy))
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match="PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED",
            ):
                _adopt_stored_policy(stored, fresh)

    asyncio.run(scenario())


def test_without_financial_history_the_start_keeps_its_own_policy(tmp_path: Path) -> None:
    assert stored_first_policy(tmp_path / "fresh", busy_timeout_ms=1000) is None


def _protection_default_settings(verify_ms: int, documents: tuple[ConfigRow, ...] = ()) -> Settings:
    """Real typed settings DATA for this pure policy comparison, not a Profile owner."""
    registry = Registry(
        (
            replace(key, default=replace(key.default, value=verify_ms))
            if key.name == PROTECT_VERIFY_DEADLINE_MS.name
            else key
            for key in REGISTERED_KEYS
        ),
        families=STEP_1B_FAMILIES,
    )
    return build_settings(valid_bootstrap(), documents, registry=registry)


def _policy_with_settings_identity(
    policy: PaperFinancialPolicy, settings: Settings, documents: tuple[ConfigRow, ...] = ()
) -> PaperFinancialPolicy:
    seed = _seed_config(settings, documents, RiskBook.PAPER)
    identity = _native_flat_policy_identity(settings, seed)
    return policy.model_copy(
        update={
            "policy_id": "NATIVE-FLAT-" + identity,
            "pools": (policy.pools[0].model_copy(update={"seed_id": "PAPER-CORE-" + identity}),),
        }
    )


def test_only_original_default10_to35_fingerprint_reuses_the_unchanged_financial_policy(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "protection-default") as fixture:
            old = _protection_default_settings(10_000)
            current = _protection_default_settings(35_000)
            assert old.version_of(PROTECT_VERIFY_DEADLINE_MS) == DEFAULT_VERSION
            assert current.version_of(PROTECT_VERIFY_DEADLINE_MS) == DEFAULT_VERSION
            stored = _policy_with_settings_identity(fixture.policy, old)
            fresh = _policy_with_settings_identity(_restarted(fixture.policy), current)
            original = encode_financial(stored)
            assert fresh.policy_id != stored.policy_id
            with pytest.raises(NativePaperFinancialUnavailableError):
                _adopt_stored_policy(stored, fresh)
            seed = _seed_config(current, (), RiskBook.PAPER)
            assert _adopt_protection_default_policy(stored, fresh, current, seed) is stored
            assert encode_financial(stored) == original

    asyncio.run(scenario())


@pytest.mark.parametrize("change", [_changed_ceiling, _changed_fee], ids=["ceiling", "fee"])
def test_default_upgrade_does_not_adopt_changed_financial_bindings(
    tmp_path: Path, change: object
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "protection-binding") as fixture:
            old = _protection_default_settings(10_000)
            current = _protection_default_settings(35_000)
            stored = _policy_with_settings_identity(fixture.policy, old)
            fresh = _policy_with_settings_identity(_restarted(fixture.policy), current)
            assert callable(change)
            fresh = change(fresh)
            original = encode_financial(stored)
            with pytest.raises(NativePaperFinancialUnavailableError) as caught:
                _adopt_protection_default_policy(
                    stored, fresh, current, _seed_config(current, (), RiskBook.PAPER)
                )
            assert caught.value.args == ("PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED",)
            assert encode_financial(stored) == original

    asyncio.run(scenario())


@pytest.mark.parametrize("changed", ["other-setting", "protection-row", "seed-origin"])
def test_default_upgrade_keeps_all_other_versions_and_seed_provenance_bound(
    tmp_path: Path, changed: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / changed) as fixture:
            old = _protection_default_settings(10_000)
            documents = (
                {
                    "other-setting": row(EXEC_REPORT_WAIT_MS, "9000", actor=HUMAN),
                    "protection-row": row(PROTECT_VERIFY_DEADLINE_MS, "35000", actor=HUMAN),
                    "seed-origin": row(PAPER_STARTING_EQUITY_USD, '"10000"', actor=HUMAN),
                }[changed],
            )
            current = _protection_default_settings(35_000, documents)
            assert current.version_of(EXEC_REPORT_WAIT_MS) == (
                1 if changed == "other-setting" else 0
            )
            assert current.version_of(PROTECT_VERIFY_DEADLINE_MS) == (
                1 if changed == "protection-row" else 0
            )
            assert current.version_of(PAPER_STARTING_EQUITY_USD) == (
                1 if changed == "seed-origin" else 0
            )
            stored = _policy_with_settings_identity(fixture.policy, old)
            fresh = _policy_with_settings_identity(_restarted(fixture.policy), current, documents)
            original = encode_financial(stored)
            seed = _seed_config(current, documents, RiskBook.PAPER)
            with pytest.raises(NativePaperFinancialUnavailableError) as caught:
                _adopt_protection_default_policy(stored, fresh, current, seed)
            assert caught.value.args == ("PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED",)
            assert encode_financial(stored) == original

    asyncio.run(scenario())
