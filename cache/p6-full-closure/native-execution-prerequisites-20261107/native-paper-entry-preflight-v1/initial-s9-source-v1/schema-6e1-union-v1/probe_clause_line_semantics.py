"""Pure stdlib short-circuit monitoring metadata; no product/test imports."""

import hashlib
import json
import sys
from pathlib import Path


def guarded(flags):
    if (
        flags[0]
        or flags[1]
        or flags[2]
        or flags[3]
        or flags[4]
        or flags[5]
        or flags[6]
        or flags[7]
        or flags[8]
        or flags[9]
    ):
        raise ValueError("original guard")
    return None


tool = next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
sys.monitoring.use_tool_id(tool, "s9-clause-metadata")
lines = []


def line_event(code, lineno):
    assert code is guarded.__code__
    lines.append(lineno)


sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, line_event)
sys.monitoring.set_local_events(tool, guarded.__code__, sys.monitoring.events.LINE)
results = []
try:
    for index in range(11):
        flags = [False] * 10
        if index < 10:
            flags[index] = True
        lines.clear()
        error = False
        try:
            guarded(flags)
        except ValueError:
            error = True
        clause_first = guarded.__code__.co_firstlineno + 2
        clause_lines = tuple(range(clause_first, clause_first + 10))
        observed = [line for line in lines if line in clause_lines]
        results.append(
            {
                "true_clause": index if index < 10 else None,
                "raised": error,
                "line_events": list(lines),
                "clause_lines": list(clause_lines),
                "last_evaluated_clause": (
                    clause_lines.index(observed[-1]) if observed else None
                ),
            }
        )
finally:
    sys.monitoring.set_local_events(tool, guarded.__code__, 0)
    sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, None)
    sys.monitoring.free_tool_id(tool)

qualification = all(
    result["raised"] and result["last_evaluated_clause"] == index
    for index, result in enumerate(results[:10])
) and not results[10]["raised"]
script = Path(__file__)
out = script.with_name("STDLIB_CLAUSE_LINE_PROBE.json")
out.write_text(
    json.dumps(
        {
            "grade": "HOST_STDLIB_METADATA_ONLY",
            "python": sys.version,
            "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
            "original_product_imports_or_execution": False,
            "short_circuit_clause_mapping_qualified": qualification,
            "limits": "native Python3.14.8 original guard LINE still requires actual events; ambiguous/missing => UNKNOWN",
            "results": results,
        },
        indent=2,
    ) + "\n",
    encoding="utf-8",
)
print(json.dumps({"qualified": qualification, "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "results": results}))
