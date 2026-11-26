"""P7 OpenMausBot comparison control on our pinned Claude stream, not vendor evidence.

The retained S01 capture supplies the successful init/answer shape. Changing its
rate-limit event below is explicitly SYNTHETIC. A rejected quota event cannot
erase a later valid answer or authorize another request/spending. The failed-call
half (rejected quota plus an error result is QUOTA_EXHAUSTED until its reset) is
tests/unit/brain/test_cli_parsers.py::test_a_rejected_rate_limit_is_a_quota_until_its_reset.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Final

from tests.unit.brain.cli_fixtures import FIXTURES, load
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import classify, parse_claude_stream

_NOW: Final = datetime(2026, 10, 15, 19, 0, tzinfo=UTC)
_RESET: Final = int((_NOW + timedelta(hours=2)).timestamp())


def test_rejected_quota_preserves_a_valid_answer() -> None:
    """Mutant: classify structured quota before its successful-answer branch."""
    captured = load(FIXTURES / "claude_cli" / "s01-schema-valid.json")
    assert captured.provenance == "CAPTURED"
    events: list[dict[str, object]] = [json.loads(line) for line in captured.stdout.splitlines()]
    limits = [event for event in events if event.get("type") == "rate_limit_event"]
    finals = [event for event in events if event.get("type") == "result"]
    assert len(limits) == len(finals) == 1
    limits[0]["rate_limit_info"] = {"status": "rejected", "resetsAt": _RESET}
    parsed = parse_claude_stream(json.dumps(event) for event in events)
    assert parsed.rate_limit_status == "rejected"
    assert parsed.structured_output_json is not None
    found = classify(ProviderId.CLAUDE_CLI, 0, None, "", "", parsed, now_utc=_NOW)
    assert found == (None, None, None)
