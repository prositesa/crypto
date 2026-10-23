"""Finite causal mutants of the B7 CALL_ATTEMPT candidate (cache tool, Windows observation only).

Each mutant is one exact, assert-once replacement in the candidate brain_records.py that breaks
one stated property. The candidate tests/unit/brain/test_records.py runs once per mutant in a
private work tree; a mutant is KILLED when pytest exits 1 with at least one failed test, and the
first failing test ids are kept. Usage:

    python mutate_finite.py <b7-call-attempt-v1 folder> <out.json> [--all-failures]

(run with the venv python). --all-failures runs without -x and keeps every failing test id.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

MUTANTS: list[tuple[str, str, str, str]] = [
    (
        "CM01",
        "an EXCHANGE refusal reads as not sent",
        "        _S.EXCHANGE: Handoff.ATTEMPTED,\n",
        "        _S.EXCHANGE: Handoff.NOT_ATTEMPTED,\n",
    ),
    (
        "CM02",
        "a BEGIN left open reads as not sent",
        "        return AttemptState.OPEN_MAYBE_SENT if state is None else AttemptFault.BEGIN_AFTER_USE",
        "        return AttemptState.REFUSED_NOT_SENT if state is None else AttemptFault.BEGIN_AFTER_USE",
    ),
    (
        "CM03",
        "an open BEGIN counts among the not-sent states",
        "    {AttemptState.REFUSED_BEFORE_BEGIN, AttemptState.REFUSED_NOT_SENT}\n",
        "    {AttemptState.REFUSED_BEFORE_BEGIN, AttemptState.REFUSED_NOT_SENT, AttemptState.OPEN_MAYBE_SENT}\n",
    ),
    (
        "CM04",
        "the closing AI_CALL's prompt hash is not compared",
        '            "text_pair_sha256": (self.text_pair_sha256, call.prompt_sha256),\n',
        "",
    ),
    (
        "CM05",
        "a late or second result reopens a closed attempt",
        "    if state is not AttemptState.OPEN_MAYBE_SENT:\n        return AttemptFault.ALREADY_CLOSED\n    if begun is None or begun.mismatches(record):",
        "    if state is not AttemptState.OPEN_MAYBE_SENT:\n        return AttemptState.RESULT\n    if begun is None or begun.mismatches(record):",
    ),
    (
        "CM06",
        "the frame hash leaves out the 4-byte header",
        "            request_frame_sha256=hashlib.sha256(frame).hexdigest(),\n",
        "            request_frame_sha256=hashlib.sha256(frame[4:]).hexdigest(),\n",
    ),
    (
        "CM07",
        "the full-pack hash is the market hash",
        "            full_pack_sha256=None if pack is None else hashlib.sha256(pack_bytes(pack)).hexdigest(),\n",
        "            full_pack_sha256=None if pack is None else pack.content_sha256(),\n",
    ),
    (
        "CM08",
        "the text pair is normalised before hashing",
        '    return canonical_sha256({"system_text": system_text, "user_text": user_text})\n',
        '    return canonical_sha256({"system_text": system_text.replace("\\r\\n", "\\n"), "user_text": user_text})\n',
    ),
    (
        "CM09",
        "a refusal may name a reason of another stage",
        "        if self.reason not in ATTEMPT_REASONS[self.stage]:\n",
        "        if self.reason not in set(AttemptReason):\n",
    ),
    (
        "CM10",
        "the first vocabulary includes CALL_ATTEMPT",
        "    kind for kind in RecordKind if kind is not RecordKind.CALL_ATTEMPT\n",
        "    kind for kind in RecordKind\n",
    ),
    (
        "CM11",
        "a BEGIN may carry a response hash",
        "            if any(item is not None for item in (*refusal, self.response_frame_sha256)):\n",
        "            if any(item is not None for item in refusal):\n",
    ),
    (
        "CM12",
        "a refusal is not checked against its BEGIN's binding",
        "    if record.binding != begun:\n        return AttemptFault.BINDING_MISMATCH\n",
        "",
    ),
    (
        "CM13",
        "any ADMISSION refusal may follow a used request id",
        "    if record.reason is AttemptReason.DUPLICATE_REQUEST:\n        return state\n    return AttemptFault.ADMISSION_AFTER_USE\n",
        "    return state\n",
    ),
    (
        "CM14",
        "the binding takes a frame that is not the request's",
        "        if frame != encode_frame(LinkFrame(verb, request)):\n",
        "        if not frame.startswith(encode_frame(LinkFrame(verb, request))[:4]):\n",
    ),
]


def main() -> int:
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    stop_first = sys.argv[3:] != ["--all-failures"]
    work = root / "mutwork"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    for part in ("src", "tests"):
        shutil.copytree(root / "scratch" / part, work / part)
    shutil.copy2(root / "scratch" / "pyproject.toml", work / "pyproject.toml")
    module = work / "src" / "trader_domain" / "brain_records.py"
    original = (root / "source" / "src" / "trader_domain" / "brain_records.py").read_text(
        encoding="utf-8"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(work / "src"), str(work)])
    results = []
    for ident, meaning, old, new in [("CM00", "unmutated candidate", "", ""), *MUTANTS]:
        if ident != "CM00" and original.count(old) != 1:
            raise SystemExit(f"{ident}: anchor found {original.count(old)} times")
        module.write_text(original.replace(old, new) if old else original, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q",
             *(["-x"] if stop_first else []), "tests/unit/brain/test_records.py"],
            cwd=work, env=env, capture_output=True, text=True, check=False, timeout=900,
        )  # fmt: skip
        failed = re.findall(r"^FAILED (\S+)", done.stdout, flags=re.MULTILINE)
        summary = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""
        killed = done.returncode == 1 and bool(failed)
        results.append(
            {
                "id": ident,
                "breaks": meaning,
                "exit": done.returncode,
                "summary": summary,
                "failed": failed[:1] if stop_first else failed,
                "verdict": "BASELINE" if ident == "CM00" else ("KILLED" if killed else "SURVIVED"),
            }
        )
        print(ident, results[-1]["verdict"], summary)
    module.write_text(original, encoding="utf-8")
    baseline_ok = results[0]["exit"] == 0
    killed = sum(1 for item in results[1:] if item["verdict"] == "KILLED")
    report = {
        "scope": "Windows-only finite causal observation of the candidate tests; not Linux authority",
        "pytest_x": stop_first,
        "baseline_green": baseline_ok,
        "mutants": len(MUTANTS),
        "killed": killed,
        "survived": [item["id"] for item in results[1:] if item["verdict"] != "KILLED"],
        "results": results,
    }
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(work)
    return 0 if baseline_ok and killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
