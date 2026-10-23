"""Independent reviewer mutants of the B7 CALL_ATTEMPT candidate (test-strength review).

Each mutant replaces the N-th (1-based) occurrence of an exact anchor in the candidate
brain_records.py; the test file(s) given run once per mutant (no -x) in review-scratch/work.
Usage (venv python):  python review_mutants.py <review-scratch> <out.json> <test path> [...]
Env ONLY=RM01,RM02 limits the run.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

_BINDING_HEAD = (
    "    request_id: RequestId\n    cycle_id: CycleId\n    episode_id: EpisodeId | None\n"
    "    symbol: PackSymbol | None\n    role: Role\n    purpose: CallPurpose\n    round_no: RoundNo\n"
    "    attempt: AttemptNo\n    output_schema_id: SchemaId\n    provider_id: ProviderId\n"
)
_PACK_CHECK = (
    "            and (pack.content_sha256() != request.pack_sha256 or pack.pack_ref != request.pack_ref)\n"
)
_DUP = "    if record.reason is AttemptReason.DUPLICATE_REQUEST:\n        return state\n"
_ADM = "    if state is None:\n        return AttemptState.REFUSED_BEFORE_BEGIN\n"

MUTANTS: list[tuple[str, str, str, str, int]] = [
    ("RM01", "a BEGIN may carry a reason or a handoff",
     "            if any(item is not None for item in (*refusal, self.response_frame_sha256)):\n",
     "            if any(item is not None for item in (self.stage, self.response_frame_sha256)):\n", 1),
    ("RM02", "mismatches ignores output_schema_id",
     '            "output_schema_id": (self.output_schema_id, call.output_schema_id),\n', "", 1),
    ("RM03", "mismatches ignores purpose",
     '            "purpose": (self.purpose, call.purpose),\n', "", 1),
    ("RM04", "mismatches ignores pack_sha256",
     '            "pack_sha256": (self.pack_sha256, call.pack_sha256),\n', "", 1),
    ("RM05", "mismatches ignores pack_ref",
     '            "pack_ref": (self.pack_ref, call.pack_ref),\n', "", 1),
    ("RM06", "mismatches ignores provider_id",
     '            "provider_id": (self.provider_id, call.result.provider_id),\n', "", 1),
    ("RM07", "mismatches ignores cycle_id",
     '            "cycle_id": (self.cycle_id, call.cycle_id),\n', "", 1),
    ("RM08", "mismatches ignores role",
     '            "role": (self.role, call.role),\n', "", 1),
    ("RM09", "mismatches ignores round_no",
     '            "round_no": (self.round_no, call.round_no),\n', "", 1),
    ("RM10", "mismatches ignores episode_id",
     '            "episode_id": (self.episode_id, call.episode_id),\n', "", 1),
    ("RM11", "mismatches ignores symbol",
     '            "symbol": (self.symbol, call.symbol),\n', "", 1),
    ("RM12", "AttemptBinding: a forecast may name a symbol (scope rule checks the episode only)",
     "    def _consistent(self) -> Self:\n        in_episode = self.role in _DISCUSSION_ROLES\n"
     "        if in_episode != (self.episode_id is not None) or in_episode != (self.symbol is not None):\n",
     "    def _consistent(self) -> Self:\n        in_episode = self.role in _DISCUSSION_ROLES\n"
     "        if in_episode != (self.episode_id is not None):\n", 1),
    ("RM13", "AttemptBinding: episode_id need not be the episode of cycle and symbol",
     '            if self.episode_id != episode_id_of(self.cycle_id, self.symbol):\n'
     '                raise ValueError("episode_id is not the id of the cycle and symbol")\n',
     "", 2),
    ("RM14", "AttemptBinding: a PROBE may name a full pack (one-directional pack rule)",
     "        if any((item is not None) != decision for item in named):\n",
     "        if decision and any(item is None for item in named):\n", 1),
    ("RM15", "text_pair_sha256 type-checks only the user text",
     "    if not all(type(text) is str for text in texts):\n",
     "    if type(texts[1]) is not str:\n", 1),
    ("RM16", "of_call does not type-check the request",
     "        if type(offered[0]) is not BrainCallRequest or type(offered[1]) is not bytes:\n",
     "        if type(offered[1]) is not bytes:\n", 1),
    ("RM17", "of_call compares only the frame length",
     "        if frame != encode_frame(LinkFrame(verb, request)):\n",
     "        if len(frame) != len(encode_frame(LinkFrame(verb, request))):\n", 1),
    ("RM18", "a DUPLICATE_REQUEST refusal closes an open BEGIN as NOT SENT",
     _DUP,
     "    if record.reason is AttemptReason.DUPLICATE_REQUEST:\n"
     "        return AttemptState.REFUSED_NOT_SENT if state is AttemptState.OPEN_MAYBE_SENT else state\n", 1),
    ("RM19", "a DUPLICATE_REQUEST refusal closes an open BEGIN (as maybe sent)",
     _DUP,
     "    if record.reason is AttemptReason.DUPLICATE_REQUEST:\n"
     "        return AttemptState.REFUSED_MAYBE_SENT if state is AttemptState.OPEN_MAYBE_SENT else state\n", 1),
    ("RM20", "a second non-DUPLICATE ADMISSION refusal of a refused-before-begin id is accepted",
     _ADM,
     "    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:\n"
     "        return AttemptState.REFUSED_BEFORE_BEGIN\n", 1),
    ("RM21", "a DUPLICATE_REQUEST refusal of an unused id is a fault",
     _ADM,
     "    if state is None:\n        if record.reason is AttemptReason.DUPLICATE_REQUEST:\n"
     "            return AttemptFault.REFUSAL_WITHOUT_BEGIN\n"
     "        return AttemptState.REFUSED_BEFORE_BEGIN\n", 1),
    ("RM22", "attempt_states orders ids by value, not by first record",
     "        for request, where in positions.items()\n",
     "        for request, where in sorted(positions.items())\n", 1),
    ("RM23", "the nested AttemptBinding ignores unknown fields",
     _BINDING_HEAD,
     "    model_config = ConfigDict(frozen=True, extra=\"ignore\", strict=True, allow_inf_nan=False,"
     " hide_input_in_errors=True)\n" + _BINDING_HEAD, 1),
    ("RM24", "the nested AttemptBinding is lax (coerces a float or a numeric string)",
     _BINDING_HEAD,
     "    model_config = ConfigDict(frozen=True, extra=\"forbid\", strict=False, allow_inf_nan=False,"
     " hide_input_in_errors=True)\n" + _BINDING_HEAD, 1),
    ("RM25", "a LOCAL_REFUSAL presence check ignores the handoff",
     "        if self.stage is None or self.reason is None or self.handoff is None:\n",
     "        if self.stage is None or self.reason is None:\n", 1),
    ("RM26", "a LOCAL_REFUSAL with no handoff passes the handoff rule",
     "        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n",
     "        if self.handoff is not None and self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n", 1),
    ("RM27", "of_call checks the pack by pack_ref only",
     _PACK_CHECK, "            and (pack.pack_ref != request.pack_ref)\n", 1),
    ("RM28", "of_call checks the pack by content hash only",
     _PACK_CHECK, "            and (pack.content_sha256() != request.pack_sha256)\n", 1),
    ("RM29", "AttemptBinding: forecast round rule dropped",
     "        elif self.round_no != 0:\n            raise ValueError(\"a forecast call is round 0\")\n"
     "        scope = self.episode_id if self.episode_id is not None else self.cycle_id\n"
     "        expected = request_id_of(\n            scope, self.role, self.provider_id,",
     "        scope = self.episode_id if self.episode_id is not None else self.cycle_id\n"
     "        expected = request_id_of(\n            scope, self.role, self.provider_id,", 1),
    ("RM30", "a refusal after an ADMISSION-only id reads ALREADY_CLOSED",
     "    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:\n"
     "        return AttemptFault.REFUSAL_WITHOUT_BEGIN\n",
     "    if state is None:\n        return AttemptFault.REFUSAL_WITHOUT_BEGIN\n", 1),
    ("RM31", "a refused BEGIN still overwrites the stored binding",
     "            if record.event is AttemptEvent.BEGIN and isinstance(step, AttemptState):\n",
     "            if record.event is AttemptEvent.BEGIN:\n", 1),
    ("RM32", "text pair hashed with the two texts swapped",
     '    return canonical_sha256({"system_text": system_text, "user_text": user_text})\n',
     '    return canonical_sha256({"system_text": user_text, "user_text": system_text})\n', 1),
    ("RM33", "the binding's deadline is not part of the refusal/BEGIN equality (deadline dropped)",
     "            deadline_utc_ns=request.deadline_utc_ns,\n            pack_sha256=request.pack_sha256,\n",
     "            deadline_utc_ns=0,\n            pack_sha256=request.pack_sha256,\n", 1),
    ("RM35", "double mutant RM25+RM26: a LOCAL_REFUSAL may omit its handoff (then reads NOT SENT)",
     "        if self.stage is None or self.reason is None or self.handoff is None:\n"
     "            raise ValueError(\"a LOCAL_REFUSAL names its stage, reason and handoff\")\n"
     "        if self.reason not in ATTEMPT_REASONS[self.stage]:\n"
     "            raise ValueError(\"the reason is not one of its stage\")\n"
     "        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n",
     "        if self.stage is None or self.reason is None:\n"
     "            raise ValueError(\"a LOCAL_REFUSAL names its stage, reason and handoff\")\n"
     "        if self.reason not in ATTEMPT_REASONS[self.stage]:\n"
     "            raise ValueError(\"the reason is not one of its stage\")\n"
     "        if self.handoff is not None and self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n", 1),
    ("RM34","a BEGIN may be refused at ADMISSION after a RESULT_WITHOUT_BEGIN with DEADLINE (no use check)",
     "    return AttemptFault.ADMISSION_AFTER_USE\n",
     "    return state\n", 1),
]


def nth_replace(text: str, old: str, new: str, nth: int) -> str:
    start = -1
    for _ in range(nth):
        start = text.find(old, start + 1)
        if start < 0:
            raise SystemExit(f"anchor occurrence {nth} not found: {old[:60]!r}")
    return text[:start] + new + text[start + len(old):]


def main() -> int:
    root, out, tests = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
    work = root / "work"
    module = work / "src" / "trader_domain" / "brain_records.py"
    original = (root.parent / "source" / "src" / "trader_domain" / "brain_records.py").read_text(
        encoding="utf-8"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(work / "src"), str(work)])
    only = os.environ.get("ONLY", "")
    results = []
    for ident, meaning, old, new, nth in [("RM00", "unmutated candidate", "", "", 0), *MUTANTS]:
        if only and ident != "RM00" and ident not in only.split(","):
            continue
        module.write_text(nth_replace(original, old, new, nth) if old else original,
                          encoding="utf-8", newline="\n")
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", *tests],
            cwd=work, env=env, capture_output=True, text=True, check=False, timeout=900,
        )
        failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", done.stdout, flags=re.MULTILINE)
        summary = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr[-300:]
        killed = done.returncode != 0
        verdict = "BASELINE" if ident == "RM00" else ("KILLED" if killed else "SURVIVED")
        results.append({"id": ident, "breaks": meaning, "exit": done.returncode,
                        "summary": summary, "failed": failed, "verdict": verdict})
        print(ident, verdict, summary, [f.split("::")[-1] for f in failed][:4], flush=True)
    module.write_text(original, encoding="utf-8", newline="\n")
    report = {
        "scope": "independent reviewer mutants; Windows venv; candidate brain_records.py",
        "tests": tests,
        "baseline_exit": results[0]["exit"],
        "survived": [r["id"] for r in results[1:] if r["verdict"] == "SURVIVED"],
        "killed": [r["id"] for r in results[1:] if r["verdict"] == "KILLED"],
        "results": results,
    }
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
