"""Cached immutable adaptation reads; Store publication precedes every cache swap."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING

from trader.learn.adapt.models import AdaptControl
from trader.store.repos.learn_adapt import AdaptSnapshot, AdaptStoreError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_adapt import MultiplierQuery

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.store.repos.learn_adapt import LearnAdaptRepository
    from trader_domain.contract_family import ContractFamily
    from trader_domain.learn_adapt import CellKey
    from trader_domain.learn_vocab import FreezeMode


@dataclass(frozen=True, slots=True)
class AdaptView:
    stored: AdaptSnapshot
    control: AdaptControl


def control_of(snapshot: AdaptSnapshot) -> AdaptControl:
    if snapshot.event_json is None:
        return AdaptControl(freeze=None, baseline_set_id=None)
    event = loads_strict(snapshot.event_json)
    if type(event) is not dict or type(event.get("control")) is not dict:
        raise AdaptStoreError("ADAPT_CONTROL_ORIGINAL_UNAVAILABLE")
    return AdaptControl.model_validate_json(canonical_bytes(event["control"]), strict=True)


class AdaptBook:
    """One reference for readers. No lock covers Store work, an await or other I/O."""

    def __init__(self, repository: LearnAdaptRepository) -> None:
        self.repository = repository
        self._lock = Lock()
        self._view: AdaptView | None = None

    @property
    def view(self) -> AdaptView | None:
        with self._lock:
            return self._view

    def install(self, committed: AdaptSnapshot) -> AdaptView:
        """Accept only the completed Store result, preserving monotonic concurrent reads."""
        control = control_of(committed)
        if committed.manifest is not None:
            # Persisted definitions are original DTOs; they do not establish
            # the actual P10 native catalogue/runtime code join.
            control = AdaptControl(
                freeze=control.freeze,
                baseline_set_id=control.baseline_set_id,
                safe_holds=tuple(
                    sorted({*control.safe_holds, "ADAPT_REGISTERED_RULES_UNAVAILABLE"})
                ),
                pins=control.pins,
            )
        incoming = AdaptView(committed, control)
        with self._lock:
            current = self._view
            if current is not None:
                old = (current.stored.config_version, current.stored.event_sequence)
                new = (committed.config_version, committed.event_sequence)
                if new < old:
                    return current
                if new == old and committed != current.stored:
                    self._view = None
                    raise AdaptStoreError("ADAPT_COMMITTED_REVISION_CHANGED")
            self._view = incoming
        return incoming

    async def recover(self, *, deadline_ns: int) -> AdaptView:
        """Reload the original audited pointer/set; missing facts never become a new seed."""
        try:
            committed = await self.repository.capture(deadline_ns=deadline_ns)
            return self.install(committed)
        except BaseException:
            self.hold("ADAPT_RECOVERY_FAILED")
            raise

    def hold(self, cause: str) -> None:
        """A restrictive local alarm survives until an actual verified reload succeeds."""
        with self._lock:
            current = self._view
            if current is None:
                return
            control = current.control
            restricted = AdaptControl(
                freeze=control.freeze,
                baseline_set_id=control.baseline_set_id,
                safe_holds=tuple(sorted({*control.safe_holds, cause})),
                pins=control.pins,
            )
            self._view = AdaptView(current.stored, restricted)

    @property
    def freeze(self) -> FreezeMode | None:
        current = self.view
        return None if current is None else current.control.effective_freeze

    def multiplier(
        self,
        cell: CellKey,
        symbol: str,
        family: ContractFamily,
        tercile: int,
        *,
        now_ns: int,
    ) -> Decimal | None:
        """Remain unavailable until recovery can snapshot the original registered rules.

        The immutable manifest alone cannot establish that a referenced rule is
        available. Retain it for recovery, but do not expose a positive multiplier.
        """
        query = MultiplierQuery(
            cell=cell, symbol=symbol, family=family, tercile=tercile, now_ns=now_ns
        )
        if query.cell.family is not query.family:
            raise ValueError("multiplier query uses the cell's actual contract family")
        return None
