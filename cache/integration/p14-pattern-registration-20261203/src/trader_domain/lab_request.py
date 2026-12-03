"""The BT15 structured draft names an existing Core experiment by content only.

This is not a tool server or a strategy/configuration grammar. In particular an
AI response cannot carry metrics, labels, costs, gate inputs or filesystem paths.
"""

from trader_domain.lab_vocab import LabModel
from trader_domain.risk_records import Sha256Hex


class ExperimentDraft(LabModel):
    spec_sha256: Sha256Hex
