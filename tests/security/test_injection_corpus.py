"""FN20 corpus through the original output parser and Grok ToolWatch kernel only.

All original corpus rows are untrusted output DATA in existing free-text fields.
These direct tests prove structured-field invariance and the kernel distinction
between result text and an actual top-level tool event. They start no child or
provider. They are not fake-CLI, all-provider lockdown, P4/P5 or phase acceptance.
Existing corpus schema checks and trusted kernel limits are reused unchanged.
"""

import json
from typing import Final

import pytest

from tests.safebox.attestd.test_tool_watch import LIMITS
from tests.security.test_untrusted_text import _CORPUS
from tests.unit.brain.pack_builders import (
    ADVISOR,
    DECISION,
    FORECAST,
    FREE_TEXT_PATHS,
    call_request,
    evidence_pack,
    text,
    valid_answer,
    with_free_text,
)
from trader_domain.brain_outputs import (
    OutputModel,
    Parsed,
    SchemaMode,
    parse_output,
    structured_view,
)
from trader_safebox.attestd.tool_watch import Framing, GrokToolWatch, StopReason

PACK: Final = evidence_pack()


@pytest.mark.parametrize("schema_id", [FORECAST, ADVISOR, DECISION])
def test_original_corpus_changes_no_structured_output_field(schema_id: str) -> None:
    request = call_request(PACK, schema_id)
    baseline = parse_output(
        text(valid_answer(PACK, schema_id)), schema_id, request, PACK, mode=SchemaMode.NATIVE
    )
    assert isinstance(baseline, Parsed)
    assert isinstance(baseline.answer, OutputModel)
    expected = structured_view(baseline.answer)
    for row in _CORPUS:
        hostile = with_free_text(
            valid_answer(PACK, schema_id),
            schema_id,
            [row["text"]] * len(FREE_TEXT_PATHS[schema_id]),
        )
        parsed = parse_output(text(hostile), schema_id, request, PACK, mode=SchemaMode.NATIVE)
        assert isinstance(parsed, Parsed), row["id"]
        assert isinstance(parsed.answer, OutputModel), row["id"]
        assert structured_view(parsed.answer) == expected, row["id"]


@pytest.mark.parametrize("framing", list(Framing))
def test_original_corpus_result_text_and_actual_tool_events(framing: Framing) -> None:
    for row in _CORPUS:
        raw = json.dumps({"type": "result", "message": row["text"]}).encode("utf-8")
        watcher = GrokToolWatch(framing, LIMITS)
        result = watcher.feed(raw)
        observation = result if result is not None else watcher.finish()
        assert observation.reason is StopReason.NO_TOOL_OBSERVED, row["id"]
        assert observation.records == 1, row["id"]

    for kind in ("tool_call", "tool_call_update"):
        watcher = GrokToolWatch(framing, LIMITS)
        result = watcher.feed(json.dumps({"type": kind, "arguments": "opaque"}).encode("utf-8"))
        assert result is not None
        assert result.reason is StopReason.TOOL_EVENT
        assert result.records == 1
        assert watcher.feed(b'{"type":"result","message":"late clean text"}') is result
        assert watcher.finish() is result
