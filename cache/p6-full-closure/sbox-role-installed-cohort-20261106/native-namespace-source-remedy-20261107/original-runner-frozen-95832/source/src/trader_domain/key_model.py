"""The exchange key model: how many API keys exist and what the key (or keys) may do.

Owner document: SECURITY.md SC-D03 (exchange key policy) and its Amendments row for the answer
    "Key model 2026-10-10"; spec/readme-answers.md, section "Binance key model, 2026-10-10".
Filled in: Phase 2 follow-up of 2026-10-10 (AR-P-02, read side only).

One enumeration, shared by the configuration registry (the key ``sec.exchange_key.model``) and by
the preflight (``trader.sys.preflight``), so it lives at L0 (single-definition rule, GL 4.1). It
authorizes nothing: the model only decides how the permission flags of the one key that the program
holds are judged. Withdrawals, internal transfer and portfolio margin are FAIL under every model
(M§56, INV-15), and the software live lock (RD-Q-03) refuses every order under every model.

Values are exact upper-case names; nothing is parsed case-insensitively.
"""

from enum import StrEnum


class ExchangeKeyModel(StrEnum):
    """How the exchange permissions are split over API keys (SECURITY.md SC-D03)."""

    SEPARATE_READ_TRADE = "SEPARATE_READ_TRADE"
    """The original design: a READ key that reads only and a TRADE key (Futures on) for orders."""
    SINGLE_KEY_FUTURES = "SINGLE_KEY_FUTURES"
    """One key that reads and may trade Futures; spot, margin and transfer stay off."""
    SINGLE_KEY_FULL_TRADING = "SINGLE_KEY_FULL_TRADING"
    """One key that keeps all its trading permissions (Futures, Spot and Margin trading, Margin,
    Universal Transfer): the user's decision of 2026-10-10. Withdrawals, internal transfer and
    portfolio margin stay off."""

    @property
    def is_single_key(self) -> bool:
        """True when one key carries trading permissions (both single-key models)."""
        return self is not ExchangeKeyModel.SEPARATE_READ_TRADE
