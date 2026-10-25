"""Append exactly the one claimed synthetic S09; never rewrite the old corpus."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    if len(sys.argv) != 2:
        raise ValueError("explicit owned PR13 tree required")
    tree = Path(sys.argv[1]).resolve(strict=True)
    claim = json.loads((HERE / "claim.json").read_text(encoding="utf-8"))
    for name, wanted in claim["old110pins"].items():
        if hashlib.sha256((tree / name).read_bytes()).hexdigest() != wanted:
            raise ValueError("old fixture bytes changed")
    target = tree / "tests/fixtures/brain/grok_cli/s09-documented-tool-event.json"
    if target.exists():
        raise FileExistsError("claimed S09 path is not absent")
    row = {
        "scenario": "S09", "provider": "grok_cli",
        "title": "documented-tool-event-on-controlled-owned-pipe",
        "provenance": "SYNTHETIC",
        "source": "brain PLAN B13/AMENDMENT 6; documented Grok top-level tool_call event; no vendor capture",
        "derivation": "Controlled owned stdout contains a documented tool_call discriminator and a later clean result. Actual pipe observation produces the negative CallFault; independent DATA decoding and the existing normalizer classify it. Unit-only: exact fixture bytes also require the genuine UID1120/1134 route before acceptance; no authenticated receipt or CLI output is invented.",
        "redactions": "No capture or account data. Entire controlled payload is synthetic: no email, token, identifiers, tool arguments, costs or credentials.",
        "input": {"kind": "owned_tool_fault", "now_utc": "2026-10-24T15:30:00Z",
                  "exit_code": None, "signal": None, "stop": None, "model": "grok-4.7",
                  "stdout_lines": ['{"text":"\u20ac","type":"tool_call"}', '{"type":"result","answer":"late clean"}'],
                  "stderr_lines": []},
        "expect": {"reason": "PROV.LOCKDOWN_VIOLATION", "detail_code": "tool_use:attestd_tool_event",
                   "quota_until_utc": None, "output_json": None},
    }
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(row, ensure_ascii=False, indent=1) + "\n")
    for name, wanted in claim["old110pins"].items():
        if hashlib.sha256((tree / name).read_bytes()).hexdigest() != wanted:
            raise ValueError("old fixture bytes changed after append")
    print(json.dumps({"created": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                      "old110_unchanged": True, "native": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
