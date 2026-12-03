"""P5 E15 read-only account/GR-1 consumer of actual durable PAPER cuts.

This returns the committed non-LIVE PaperAccount financial graph. It deliberately
does not fabricate AccountState, a native GuardOrigin, RiskState RESTORED or a
PreparedEntry. Their exact derived-input/native-owner bridge is separate work.
"""

from collections.abc import Mapping

from trader_domain.guard_wire import CanaryFacts
from trader_domain.paper_financial import (
    FinancialError,
    PaperFinancialCut,
    PaperFinancialPolicy,
    PaperFinancialStore,
    PaperNativeProjection,
    decode_financial,
    encode_financial,
    financial_guard,
    native_paper_projection,
    policy_hash,
)
from trader_domain.risk_ceilings import GuardFacts, PaperAccount
from trader_domain.risk_inputs import NativePaperSource
from trader_domain.venues import VenueId


class PaperFinancialAccount:
    """Read audited persisted facts without re-stamping them as fresh."""

    def __init__(self, store: PaperFinancialStore, policy: PaperFinancialPolicy) -> None:
        self.store = store
        self.policy = PaperFinancialPolicy.model_validate_json(
            encode_financial(policy), strict=True
        )

    def capture(self) -> PaperFinancialCut:
        current = self.store.financial_cut()
        if current is None:
            raise FinancialError("PAPER_FINANCIAL_GENESIS_NOT_COMMITTED")
        cut = decode_financial(encode_financial(current))
        if cut.policy_sha256 != policy_hash(self.policy):
            raise FinancialError("PAPER_FINANCIAL_ORIGINAL_POLICY_CHANGED")
        if cut.unpublished_scopes:
            raise FinancialError("PAPER_FINANCIAL_NATIVE_SCOPES_NOT_COMMITTED")
        return cut

    def account(self) -> PaperAccount:
        return self.capture().account_graph

    def guard(self, canary: Mapping[VenueId, CanaryFacts] | None) -> GuardFacts:
        return financial_guard(self.capture(), self.policy, canary)


class PaperNativeAccountReader:
    """Capture one financial owner's actual committed cut for pure native consumers."""

    def __init__(self, account: PaperFinancialAccount) -> None:
        if type(account) is not PaperFinancialAccount:
            raise TypeError("native PAPER reader requires the existing exact financial owner")
        self._account = account

    def capture(self) -> PaperNativeProjection:
        cut = self._account.capture()
        return native_paper_projection(
            NativePaperSource(
                version=1,
                cut_json=encode_financial(cut).decode("utf-8"),
                policy_json=encode_financial(self._account.policy).decode("utf-8"),
            )
        )

    def capture_source(self) -> NativePaperSource:
        """Read the actual financial owner once for the collector's one evaluation."""
        source = self.capture().source
        if type(source) is not NativePaperSource:
            raise FinancialError("PAPER_FINANCIAL_READER_REQUIRES_SOURCE_V1")
        return source
