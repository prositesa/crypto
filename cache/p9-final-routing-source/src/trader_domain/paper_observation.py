"""PAPER state observation refusal contracts shared by Risk and its service source.

These exceptions convey a held observation, not a state, approval, or financial authority.
"""


class PaperObservationHeldError(RuntimeError):
    """The current physical PAPER census has outstanding obligations."""


class PaperFinancialUnavailableError(ValueError):
    """PAPER financial observation is unavailable; the original reason remains authoritative."""
