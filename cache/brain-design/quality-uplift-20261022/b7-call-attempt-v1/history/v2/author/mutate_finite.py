"""Finite causal mutants of the B7 CALL_ATTEMPT candidate v2 (cache tool, Windows observation only).

Each mutant is one or more exact replacements (the N-th occurrence of an anchor, which must
exist) in the candidate brain_records.py that break one stated property. The candidate
tests/unit/brain/test_records.py runs once per mutant in a private work tree OUTSIDE the cache
folder (round-2 finding: full-tree copies are not mirrored); a mutant is KILLED when pytest exits
1 with at least one failed test, or 2 with a collection ERROR of the test module. CM* are the v1 mutants re-anchored on v2; RV* answer the round-2
review (the finding each one stands for is named). Usage:

    python mutate_finite.py <b7-call-attempt-v1 folder> <base tree> <work dir> <out.json>
        [--all-failures] [--only ID,ID]

<base tree> is a git archive of the worktree HEAD (its src, tests and pyproject.toml are copied);
<work dir> must not exist and must lie outside the folder. With the environment variable
B7_VENV_SITE set to the venv's site-packages, pytest runs on the venv's base interpreter with -S
and only that site-packages added (the venv emulation of round 2).
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

Edit = tuple[str, str, int]

_SCOPE = (
    "        if in_episode != (self.episode_id is not None) or in_episode != (self.symbol is not None):\n"
)
_EPISODE = (
    "            if self.episode_id != episode_id_of(self.cycle_id, self.symbol):\n"
    '                raise ValueError("episode_id is not the id of the cycle and symbol")\n'
)
_ROUND0 = '        elif self.round_no != 0:\n            raise ValueError("a forecast call is round 0")\n'
_BINDING_HEAD = (
    "    request_id: RequestId\n    cycle_id: CycleId\n    episode_id: EpisodeId | None\n"
    "    symbol: PackSymbol | None\n    role: Role\n    purpose: CallPurpose\n    round_no: RoundNo\n"
    "    attempt: AttemptNo\n    output_schema_id: SchemaId\n    provider_id: ProviderId\n"
)
_CONFIG = (
    "    model_config = ConfigDict(frozen=True, extra={extra!r}, strict={strict}, "
    "allow_inf_nan=False, hide_input_in_errors=True)\n\n"
)
_DUP = "        return AttemptFault.DUPLICATE_WITHOUT_USE if state is None else state\n"
_HANDOFF_PRESENT = "        if self.stage is None or self.reason is None or self.handoff is None:\n"
_HANDOFF_RULE = "        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n"
_REPLAY_HANDOFF = (
    "    if record.stage is None or HANDOFF_OF_STAGE[record.stage] is Handoff.ATTEMPTED:\n"
)


def row(name: str, mine: str, theirs: str) -> Edit:
    return (f'            "{name}": (self.{mine}, call.{theirs}),\n', "", 1)


MUTANTS: list[tuple[str, str, list[Edit]]] = [
    # --- v1 mutants, re-anchored on v2 ---------------------------------------------------------
    ("CM01", "an EXCHANGE refusal reads as not sent",
     [("        _S.EXCHANGE: Handoff.ATTEMPTED,\n", "        _S.EXCHANGE: Handoff.NOT_ATTEMPTED,\n", 1)]),
    ("CM02", "a BEGIN left open reads as not sent",
     [("        return AttemptState.OPEN_MAYBE_SENT if state is None else AttemptFault.BEGIN_AFTER_USE",
       "        return AttemptState.REFUSED_NOT_SENT if state is None else AttemptFault.BEGIN_AFTER_USE", 1)]),
    ("CM03", "an open BEGIN counts among the not-sent states",
     [("    {AttemptState.REFUSED_BEFORE_BEGIN, AttemptState.REFUSED_NOT_SENT}\n",
       "    {AttemptState.REFUSED_BEFORE_BEGIN, AttemptState.REFUSED_NOT_SENT, AttemptState.OPEN_MAYBE_SENT}\n", 1)]),
    ("CM04", "the closing AI_CALL's prompt hash is not compared",
     [row("text_pair_sha256", "text_pair_sha256", "prompt_sha256")]),
    ("CM05", "a late or second result reopens a closed attempt",
     [("    if state is not AttemptState.OPEN_MAYBE_SENT:\n        return AttemptFault.ALREADY_CLOSED\n    if begun is None or begun.mismatches(record):",
       "    if state is not AttemptState.OPEN_MAYBE_SENT:\n        return AttemptState.RESULT\n    if begun is None or begun.mismatches(record):", 1)]),
    ("CM06", "the frame hash leaves out the 4-byte header",
     [("            request_frame_sha256=hashlib.sha256(frame).hexdigest(),\n",
       "            request_frame_sha256=hashlib.sha256(frame[4:]).hexdigest(),\n", 1)]),
    ("CM07", "the full-pack hash is the market hash",
     [("            full_pack_sha256=None if whole is None else hashlib.sha256(whole).hexdigest(),\n",
       "            full_pack_sha256=None if pack is None else pack.content_sha256(),\n", 1)]),
    ("CM08", "the text pair is normalised before hashing",
     [('    return canonical_sha256({"system_text": system_text, "user_text": user_text})\n',
       '    return canonical_sha256({"system_text": system_text.replace("\\r\\n", "\\n"), "user_text": user_text})\n', 1)]),
    ("CM09", "a refusal may name a reason of another stage",
     [("        if self.reason not in ATTEMPT_REASONS[self.stage]:\n",
       "        if self.reason not in set(AttemptReason):\n", 1)]),
    ("CM10", "the first vocabulary includes CALL_ATTEMPT",
     [("    kind for kind in RecordKind if kind is not RecordKind.CALL_ATTEMPT\n",
       "    kind for kind in RecordKind\n", 1)]),
    ("CM11", "a BEGIN may carry a response hash",
     [("            if any(item is not None for item in (*refusal, self.response_frame_sha256)):\n",
       "            if any(item is not None for item in refusal):\n", 1)]),
    ("CM12", "a refusal is not checked against its BEGIN's binding",
     [("    if record.binding != begun:\n        return AttemptFault.BINDING_MISMATCH\n", "", 1)]),
    ("CM13", "any ADMISSION refusal may follow a used request id",
     [("    if state is None:\n        return AttemptState.REFUSED_BEFORE_BEGIN\n    return AttemptFault.ADMISSION_AFTER_USE\n",
       "    return AttemptState.REFUSED_BEFORE_BEGIN if state is None else state\n", 1)]),
    ("CM14", "the binding takes a frame that is not the request's",
     [("        if frame != encode_frame(LinkFrame(verb, request)):\n",
       "        if not frame.startswith(encode_frame(LinkFrame(verb, request))[:4]):\n", 1)]),
    # --- round-2 review ------------------------------------------------------------------------
    ("RV01", "F2: the full pack need not be the one the user text embeds",
     [('                or whole.decode("ascii") not in request.user_text\n', "", 1)]),
    ("RV02", "F2: a refusal hashes the response frame without its header",
     [("None if response_frame is None else hashlib.sha256(response_frame).hexdigest()",
       "None if response_frame is None else hashlib.sha256(response_frame[4:]).hexdigest()", 1)]),
    ("RV03", "F2: a refusal hashes a bytearray it is given",
     [("        if given is not None and type(given) is not bytes:\n",
       "        if given is not None and type(given) is str:\n", 1)]),
    ("RV04", "F3: the statuses carried in are ignored",
     [("    for carried in start:\n", "    for carried in ():\n", 1)]),
    ("RV05", "F3: a carried status loses the binding of its BEGIN",
     [("        if carried.binding is not None:\n            begins[carried.request_id] = carried.binding\n", "", 1)]),
    ("RV06", "F3: a DUPLICATE_REQUEST of an unused id reads as refused before BEGIN (not sent)",
     [(_DUP, "        return AttemptState.REFUSED_BEFORE_BEGIN if state is None else state\n", 1)]),
    ("RV07", "F3: start may name a request id twice",
     [("        if carried.request_id in states:\n"
       '            raise ValueError("start names each request id once")\n', "", 1)]),
    ("RV08", "F3: a status may hold no binding for a BEGIN (or one for none)",
     [("        if (self.state in _BEGUN_STATES) != (self.binding is not None):\n"
       '            raise ValueError("a status holds the binding of its BEGIN, and only a begun one does")\n',
       "", 1)]),
    ("RV09", "F4: a deadline port that failed after a response has no reason",
     [("                _A.DEADLINE_UNREADABLE,\n", "", 1)]),
    ("RV10", "F4: malformed C9 values may be named after BEGIN",
     [("        _S.PRE_HANDOFF: frozenset({_A.DEADLINE_EXHAUSTED, _A.DEADLINE_UNREADABLE}),\n",
       "        _S.PRE_HANDOFF: frozenset({_A.DEADLINE_EXHAUSTED, _A.DEADLINE_UNREADABLE, _A.TIMING_INVALID}),\n", 1)]),
    ("RV11", "F5: an AI_CALL without a BEGIN is tolerated",
     [("    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:\n        return AttemptFault.RESULT_WITHOUT_BEGIN\n",
       "    if state is None:\n        return AttemptState.RESULT\n    if state is AttemptState.REFUSED_BEFORE_BEGIN:\n        return AttemptFault.RESULT_WITHOUT_BEGIN\n", 1)]),
    ("RV12", "F6: the role card need not be in the system text",
     [("            held is not None and (not held[1] or held[1] not in request.system_text)\n",
       "            held is not None and not held[1]\n", 1)]),
    ("RV13", "F6: the card hash is taken of its version",
     [("hashlib.sha256(held[1].encode()).hexdigest()", "hashlib.sha256(held[0].encode()).hexdigest()", 1)]),
    ("RV14", "F6: a stored binding may drop or forge its role card",
     [("        if any((item is not None) != decision for item in (self.card_version, self.card_sha256)):\n"
       '            raise ValueError("a DECISION call names its role card version and hash; a PROBE none")\n',
       "", 1)]),
    ("RV15", "F9 (RM35 analogue): a LOCAL_REFUSAL may omit its handoff",
     [(_HANDOFF_PRESENT, "        if self.stage is None or self.reason is None:\n", 1),
      (_HANDOFF_RULE, "        if self.handoff is not None and self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n", 1)]),
    ("RV16", "F9: RV15 plus replay reading the stored handoff (a missing one reads NOT SENT)",
     [(_HANDOFF_PRESENT, "        if self.stage is None or self.reason is None:\n", 1),
      (_HANDOFF_RULE, "        if self.handoff is not None and self.handoff is not HANDOFF_OF_STAGE[self.stage]:\n", 1),
      (_REPLAY_HANDOFF, "    if record.handoff is Handoff.ATTEMPTED:\n", 1)]),
    ("RV17", "F8 (RM18): a DUPLICATE refusal closes an open BEGIN as not sent",
     [(_DUP, "        return AttemptFault.DUPLICATE_WITHOUT_USE if state is None else (AttemptState.REFUSED_NOT_SENT if state is AttemptState.OPEN_MAYBE_SENT else state)\n", 1)]),
    ("RV18", "F8 (RM19): a DUPLICATE refusal closes an open BEGIN as maybe sent",
     [(_DUP, "        return AttemptFault.DUPLICATE_WITHOUT_USE if state is None else (AttemptState.REFUSED_MAYBE_SENT if state is AttemptState.OPEN_MAYBE_SENT else state)\n", 1)]),
    ("RV19", "F10 (RM02): mismatches ignores output_schema_id", [row("output_schema_id", "output_schema_id", "output_schema_id")]),
    ("RV20", "F12 (RM03): mismatches ignores purpose", [row("purpose", "purpose", "purpose")]),
    ("RV21", "F12 (RM04): mismatches ignores pack_sha256", [row("pack_sha256", "pack_sha256", "pack_sha256")]),
    ("RV22", "F12 (RM05): mismatches ignores pack_ref", [row("pack_ref", "pack_ref", "pack_ref")]),
    ("RV23", "F12 (RM06): mismatches ignores provider_id", [row("provider_id", "provider_id", "result.provider_id")]),
    ("RV24", "F12 (RM07): mismatches ignores cycle_id", [row("cycle_id", "cycle_id", "cycle_id")]),
    ("RV25", "F12 (RM08): mismatches ignores role", [row("role", "role", "role")]),
    ("RV26", "F12 (RM09): mismatches ignores round_no", [row("round_no", "round_no", "round_no")]),
    ("RV27", "F12 (RM10): mismatches ignores episode_id", [row("episode_id", "episode_id", "episode_id")]),
    ("RV28", "F12 (RM11): mismatches ignores symbol", [row("symbol", "symbol", "symbol")]),
    ("RV29", "F11 (RM12): a stored binding's scope rule checks the episode only",
     [(_SCOPE, "        if in_episode != (self.episode_id is not None):\n", 2)]),
    ("RV30", "F11 (RM13): a stored binding's episode_id need not be of its cycle and symbol",
     [(_EPISODE, "", 2)]),
    ("RV31", "F11 (RM14): a PROBE binding may name a pack (one-directional pack rule)",
     [("        if any((item is not None) != decision for item in named):\n",
       "        if decision and any(item is None for item in named):\n", 1)]),
    ("RV32", "F11 (RM29): a stored forecast binding may be in round 1",
     [(_ROUND0, "", 2)]),
    ("RV33", "F13 (RM01): a BEGIN may carry a reason or a handoff",
     [("            if any(item is not None for item in (*refusal, self.response_frame_sha256)):\n",
       "            if any(item is not None for item in (self.stage, self.response_frame_sha256)):\n", 1)]),
    ("RV34", "F14 (RM20): a second ADMISSION refusal of a refused-before-begin id is accepted",
     [("    return AttemptFault.ADMISSION_AFTER_USE\n",
       "    return state if state is AttemptState.REFUSED_BEFORE_BEGIN else AttemptFault.ADMISSION_AFTER_USE\n", 1)]),
    ("RV35", "F15 (RM22): statuses come back sorted by request id",
     [("        for request, where in positions.items()\n",
       "        for request, where in sorted(positions.items())\n", 1)]),
    ("RV36", "F16 (RM23): the nested binding ignores unknown fields",
     [(_BINDING_HEAD, _CONFIG.format(extra="ignore", strict=True) + _BINDING_HEAD, 1)]),
    ("RV37", "F16 (RM24): the nested binding is lax (a float or a numeric string)",
     [(_BINDING_HEAD, _CONFIG.format(extra="forbid", strict=False) + _BINDING_HEAD, 1)]),
    ("RV38", "F17 (RM15): text_pair_sha256 type-checks only the user text",
     [("    if not all(type(text) is str for text in texts):\n", "    if type(texts[1]) is not str:\n", 1)]),
    ("RV39", "F17 (RM16): of_call does not type-check the request",
     [("        if type(offered[0]) is not BrainCallRequest or type(offered[1]) is not bytes:\n",
       "        if type(offered[1]) is not bytes:\n", 1)]),
    ("RV40", "F6: a role card of another shape is taken",
     [('        raise TypeError("card is (version, exact card text) or None")\n', "        pass\n", 1)]),
    ("RV41", "F3: start may hold something that is not a status",
     [("        if type(status) is not AttemptStatus:\n"
       '            raise TypeError("start holds AttemptStatus values")\n', "", 1)]),
]

EQUIVALENT = {
    "replay reads the stage's handoff, not the stored one": (
        "Alone, replacing the HANDOFF_OF_STAGE lookup in _after_refusal with the stored handoff is "
        "equivalent: the model holds the stored handoff equal to its stage's. It is defence in "
        "depth; RV16 shows the pair that would matter is killed by the model rule."
    )
}


def apply(original: str, ident: str, edits: list[Edit]) -> str:
    text = original
    for old, new, nth in edits:
        found = text.count(old)
        if found < nth:
            raise SystemExit(f"{ident}: anchor found {found} times, needs occurrence {nth}")
        index = -1
        for _ in range(nth):
            index = text.index(old, index + 1)
        text = text[:index] + new + text[index + len(old):]
    return text


def pytest_command(stop_first: bool) -> list[str]:
    args = ["-p", "no:cacheprovider", "-q", *(["-x"] if stop_first else []),
            "tests/unit/brain/test_records.py"]  # fmt: skip
    venv_site = os.environ.get("B7_VENV_SITE")
    if venv_site is None:
        return [sys.executable, "-m", "pytest", *args]
    boot = (
        f"import site, sys; site.addsitedir({venv_site!r}); import pytest; "
        "sys.exit(pytest.main(sys.argv[1:]))"
    )
    return [sys.executable, "-S", "-c", boot, *args]


def main() -> int:
    root, base, work, out = (Path(item) for item in sys.argv[1:5])
    rest = sys.argv[5:]
    stop_first = "--all-failures" not in rest
    only = set(rest[rest.index("--only") + 1].split(",")) if "--only" in rest else None
    if work.exists():
        raise SystemExit("the work dir exists; give a new one")
    if work.resolve().is_relative_to(root.resolve()):
        raise SystemExit("the work dir must lie outside the folder (it is mirrored)")
    work.mkdir(parents=True)
    for part in ("src", "tests"):
        shutil.copytree(base / part, work / part)
    shutil.copy2(base / "pyproject.toml", work / "pyproject.toml")
    shutil.copy2(
        root / "source" / "tests" / "unit" / "brain" / "test_records.py",
        work / "tests" / "unit" / "brain" / "test_records.py",
    )
    module = work / "src" / "trader_domain" / "brain_records.py"
    original = (root / "source" / "src" / "trader_domain" / "brain_records.py").read_text(
        encoding="utf-8"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(work / "src"), str(work)])
    results = []
    chosen = [m for m in MUTANTS if only is None or m[0] in only]
    for ident, meaning, edits in [("CM00", "unmutated candidate", []), *chosen]:
        mutated = apply(original, ident, edits)
        if edits and mutated == original:
            raise SystemExit(f"{ident}: no change")
        module.write_text(mutated, encoding="utf-8", newline="\n")
        done = subprocess.run(
            pytest_command(stop_first), cwd=work, env=env, capture_output=True, text=True,
            check=False, timeout=900,
        )  # fmt: skip
        failed = re.findall(r"^FAILED (\S+)", done.stdout, flags=re.MULTILINE)
        errors = re.findall(r"^ERROR (\S+)", done.stdout, flags=re.MULTILINE)
        summary = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr[-300:]
        # A failed test (exit 1) or a test module that no longer collects (exit 2 with an ERROR
        # line: the mutant breaks a module-level record the tests build) both turn the suite red.
        how = (
            "test failure" if done.returncode == 1 and failed
            else "collection error" if done.returncode == 2 and errors
            else None
        )  # fmt: skip
        verdict = "BASELINE" if ident == "CM00" else ("KILLED" if how else "SURVIVED")
        results.append(
            {
                "id": ident,
                "breaks": meaning,
                "exit": done.returncode,
                "summary": summary,
                "killed_by": how,
                "failed": failed[:1] if stop_first else failed,
                "errors": errors[:3],
                "verdict": verdict,
            }
        )
        print(ident, verdict, summary, flush=True)
    module.write_text(original, encoding="utf-8", newline="\n")
    baseline_ok = results[0]["exit"] == 0
    killed_count = sum(1 for item in results[1:] if item["verdict"] == "KILLED")
    report = {
        "scope": "Windows-only finite causal observation of the candidate tests; not Linux authority",
        "work_dir": str(work),
        "base_tree": str(base),
        "venv_emulation": os.environ.get("B7_VENV_SITE"),
        "pytest_x": stop_first,
        "baseline_green": baseline_ok,
        "mutants": len(chosen),
        "killed": killed_count,
        "survived": [item["id"] for item in results[1:] if item["verdict"] != "KILLED"],
        "equivalent_not_run": EQUIVALENT,
        "results": results,
    }
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(work)
    return 0 if baseline_ok and killed_count == len(chosen) else 1


if __name__ == "__main__":
    raise SystemExit(main())
