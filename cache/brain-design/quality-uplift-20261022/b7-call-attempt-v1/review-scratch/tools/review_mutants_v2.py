"""Independent test-strength reviewer: mutants of the v2 B7 CALL_ATTEMPT candidate.

Each mutant replaces the N-th (1-based) occurrence of an exact anchor in the candidate
brain_records.py of <work>; the given test file(s) run once per mutant (no -x).
Usage (venv python): python review_mutants_v2.py <work> <original module> <out.json> <test> [...]
Env ONLY=TM01,TM02 limits the run. The module is restored to <original module> at the end.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

_CLOSED_REFUSAL = (
    "    if state is not AttemptState.OPEN_MAYBE_SENT:\n        return AttemptFault.ALREADY_CLOSED\n"
    "    if record.binding != begun:\n"
)
_CLOSED_RESULT = (
    "    if state is not AttemptState.OPEN_MAYBE_SENT:\n        return AttemptFault.ALREADY_CLOSED\n"
    "    if begun is None or begun.mismatches(record):\n"
)
_BEGIN = "        return AttemptState.OPEN_MAYBE_SENT if state is None else AttemptFault.BEGIN_AFTER_USE\n"
_PACK = (
    "                pack.content_sha256() != request.pack_sha256\n"
    "                or pack.pack_ref != request.pack_ref\n"
)

MUTANTS: list[tuple[str, str, str, str, int]] = [
    ("TM01", "a refusal after a REFUSED_MAYBE_SENT attempt is accepted (a later PRE_HANDOFF refusal"
     " downgrades it to NOT SENT)",
     _CLOSED_REFUSAL,
     _CLOSED_REFUSAL.replace("if state is not AttemptState.OPEN_MAYBE_SENT:",
                             "if state in (AttemptState.RESULT, AttemptState.REFUSED_NOT_SENT):"), 1),
    ("TM02", "an AI_CALL after a REFUSED_NOT_SENT attempt closes it as RESULT",
     _CLOSED_RESULT,
     _CLOSED_RESULT.replace("if state is not AttemptState.OPEN_MAYBE_SENT:",
                            "if state in (AttemptState.RESULT, AttemptState.REFUSED_MAYBE_SENT):"), 1),
    ("TM03", "a BEGIN after a REFUSED_NOT_SENT attempt reopens the request id",
     _BEGIN, _BEGIN.replace("if state is None", "if state in (None, AttemptState.REFUSED_NOT_SENT)"), 1),
    ("TM04", "a BEGIN after a REFUSED_MAYBE_SENT attempt reopens the request id",
     _BEGIN, _BEGIN.replace("if state is None", "if state in (None, AttemptState.REFUSED_MAYBE_SENT)"), 1),
    ("TM05", "a refusal is matched to its BEGIN by the request frame hash only (card not compared)",
     "    if record.binding != begun:\n",
     "    if begun is None or record.binding.request_frame_sha256 != begun.request_frame_sha256:\n", 1),
    ("TM06", "a PROBE binding may name a pack_ref alone (pack rule ignores pack_ref)",
     "        named = (self.pack_sha256, self.pack_ref, self.full_pack_sha256)\n",
     "        named = (self.pack_sha256, self.full_pack_sha256)\n", 1),
    ("TM07", "handoff rule one-directional: an ADMISSION/PRE_HANDOFF refusal may store ATTEMPTED",
     "        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n",
     "        if self.handoff is Handoff.NOT_ATTEMPTED and HANDOFF_OF_STAGE[self.stage] is"
     " Handoff.ATTEMPTED:\n", 1),
    ("TM08", "a PRE_HANDOFF refusal may hash a response frame",
     "_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP})\n",
     "_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP, _S.PRE_HANDOFF})\n", 1),
    ("TM09", "an ADMISSION refusal may hash a response frame",
     "_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP})\n",
     "_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP, _S.ADMISSION})\n", 1),
    ("TM10", "a role card tuple longer than (version, text) is taken",
     "        or len(card) != _CARD_PARTS\n", "        or len(card) < _CARD_PARTS\n", 1),
    ("TM11", "AttemptStatus positions need not be ints",
     "            or not all(type(item) is int for item in self.positions)\n", "", 1),
    ("TM12", "AttemptStatus request id need not be a str",
     "            type(held[0]) is not str\n", "            False\n", 1),
    ("TM13", "AttemptStatus binding need not be an AttemptBinding",
     "            or (held[3] is not None and type(held[3]) is not AttemptBinding)\n", "", 1),
    ("TM14", "the nested AttemptBinding overrides its config to lax (RM24/RV37)",
     "class AttemptBinding(RecordModel):\n",
     "class AttemptBinding(RecordModel):\n    model_config = ConfigDict(frozen=True, extra=\"forbid\","
     " strict=False, allow_inf_nan=False, hide_input_in_errors=True)\n", 1),
    ("TM15", "of_call checks the pack by pack_ref only (RM27)",
     _PACK, "                pack.pack_ref != request.pack_ref\n", 1),
    ("TM16", "of_call checks the pack by content hash only (RM28)",
     _PACK, "                pack.content_sha256() != request.pack_sha256\n", 1),
    ("TM17", "a refused BEGIN still overwrites the stored binding (RM31)",
     "            if record.event is AttemptEvent.BEGIN and isinstance(step, AttemptState):\n",
     "            if record.event is AttemptEvent.BEGIN:\n", 1),
    ("TM18", "an ADMISSION refusal after a REFUSED_MAYBE_SENT attempt resets it to REFUSED_BEFORE_BEGIN",
     "    if state is None:\n        return AttemptState.REFUSED_BEFORE_BEGIN\n",
     "    if state is None or state is AttemptState.REFUSED_MAYBE_SENT:\n"
     "        return AttemptState.REFUSED_BEFORE_BEGIN\n", 1),
    ("TM19", "of_call ignores the 4-byte frame header (payload compared only)",
     "        if frame != encode_frame(LinkFrame(verb, request)):\n",
     "        if frame[4:] != encode_frame(LinkFrame(verb, request))[4:]:\n", 1),
    ("TM20", "control: a refusal at EXCHANGE may hash a response frame",
     "_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP})\n",
     "_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP, _S.EXCHANGE})\n", 1),
    ("TM21", "control: a PROBE binding may name a role card (card rule one-directional)",
     "        if any((item is not None) != decision for item in (self.card_version, self.card_sha256)):\n",
     "        if decision and any(item is None for item in (self.card_version, self.card_sha256)):\n", 1),
    ("TM22", "control: carried statuses keep no slot when the window has no record of them",
     "        positions[carried.request_id] = []\n", "", 1),
    ("TM23", "control: a DUPLICATE refusal of a refused-before-begin id is a fault",
     "        return AttemptFault.DUPLICATE_WITHOUT_USE if state is None else state\n",
     "        return AttemptFault.DUPLICATE_WITHOUT_USE if state in (None,"
     " AttemptState.REFUSED_BEFORE_BEGIN) else state\n", 1),
    ("TM24", "a refusal of an attempt already closed as RESULT is accepted (RESULT then refusal)",
     _CLOSED_REFUSAL,
     _CLOSED_REFUSAL.replace("if state is not AttemptState.OPEN_MAYBE_SENT:",
                             "if state is not AttemptState.OPEN_MAYBE_SENT and state is not"
                             " AttemptState.RESULT:"), 1),
]


def nth_replace(text: str, old: str, new: str, nth: int) -> str | None:
    start = -1
    for _ in range(nth):
        start = text.find(old, start + 1)
        if start < 0:
            return None
    return text[:start] + new + text[start + len(old):]


def main() -> int:
    work, original_path, out, tests = (
        Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:]
    )
    module = work / "src" / "trader_domain" / "brain_records.py"
    original = original_path.read_text(encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(work / "src"), str(work)])
    only = os.environ.get("ONLY", "")
    results = []
    try:
        for ident, meaning, old, new, nth in [("TM00", "unmutated candidate", "", "", 0), *MUTANTS]:
            if only and ident != "TM00" and ident not in only.split(","):
                continue
            text = nth_replace(original, old, new, nth) if old else original
            if text is None:
                results.append({"id": ident, "breaks": meaning, "verdict": "ANCHOR_MISSING"})
                print(ident, "ANCHOR_MISSING", flush=True)
                continue
            module.write_text(text, encoding="utf-8", newline="\n")
            done = subprocess.run(
                [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", *tests],
                cwd=work, env=env, capture_output=True, text=True, check=False, timeout=900,
            )
            failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", done.stdout, flags=re.MULTILINE)
            lines = done.stdout.strip().splitlines()
            summary = lines[-1] if lines else done.stderr[-300:]
            verdict = "BASELINE" if ident == "TM00" else (
                "SURVIVED" if done.returncode == 0 else
                ("KILLED" if done.returncode == 1 else f"KILLED_EXIT_{done.returncode}")
            )
            results.append({"id": ident, "breaks": meaning, "exit": done.returncode,
                            "summary": summary, "failed": failed, "verdict": verdict})
            print(ident, verdict, summary, [f.split("::")[-1] for f in failed][:4], flush=True)
    finally:
        module.write_text(original, encoding="utf-8", newline="\n")
    report = {
        "scope": "independent test-strength reviewer mutants of the v2 candidate; Windows venv",
        "work": str(work),
        "tests": tests,
        "survived": [r["id"] for r in results if r["verdict"] == "SURVIVED"],
        "killed": [r["id"] for r in results if r["verdict"].startswith("KILLED")],
        "anchor_missing": [r["id"] for r in results if r["verdict"] == "ANCHOR_MISSING"],
        "results": results,
    }
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
