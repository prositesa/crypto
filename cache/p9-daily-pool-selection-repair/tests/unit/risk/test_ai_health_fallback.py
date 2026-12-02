"""Unknown operating facts still carry the AI-health producer's two facts (AI-HEALTH-PRODUCER).

When the operating reader answers None, the collector builds unknown database/audit facts; the
AI facts come from the injected producer when one exists, else they stay unknown too.
"""

import pytest

from tests.unit.risk.engine_support import entry_case
from trader.risk.inputs import _inputs, _Read
from trader_domain.ai_health import AiHealthFacts


@pytest.mark.parametrize(
    "ai",
    [
        None,
        AiHealthFacts(ai_available=True, malformed_ai_response=False),
        AiHealthFacts(ai_available=False, malformed_ai_response=True),
    ],
    ids=["no-producer", "healthy", "malformed"],
)
def test_unknown_operating_facts_take_exactly_the_producers_ai_facts(
    ai: AiHealthFacts | None,
) -> None:
    _intent, inputs, *_ = entry_case()
    built = _inputs(inputs.book, inputs.now_utc_ns, inputs.accounts, (), _Read(ai=ai), ())
    operating = built.operating
    assert operating.as_of_utc_ns == inputs.now_utc_ns
    assert (operating.ai_available, operating.malformed_ai_response) == (
        (None, None) if ai is None else (ai.ai_available, ai.malformed_ai_response)
    )
    assert operating.db_ok is None
    assert operating.audit_ok is None
