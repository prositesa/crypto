"""Adopt or preflight the measured central-clock-only incident transport repair."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-version-01a20b61"
HEAD = "f2402b80f09f614f7b59023e8e8e858cf2ea6e44"
PATCH = C / ".cache/p7-claude-provider/continuation-20261124/native55-execution/disposition-clock-python-bf5a/CLOCK_ONLY.full-index.patch"
PATCH_SHA = "ba51020529335c0fd7be9f49c5a6c837b93583635fba4c0da1e506d8a894a02c"
OUT = C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/central-clock-v1"
PINS = {"scripts/linux_cli_incident_retire.py": "72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b",
        "scripts/linux_gate.py": "782cf76be863e3fa76eb08ad04811605edd650f3910e7dd0ec73b64ac4380ce4"}


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def native(raw):
    tree = ast.parse(raw)
    item = next(n for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "_NATIVE" for t in n.targets))
    return ast.literal_eval(item.value).encode()


def verify():
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("Require exact f240 parent")
    for path, expected in PINS.items():
        if sha((W / path).read_bytes()) != expected:
            raise RuntimeError("Actual clock repair differs from exact packet")
    if native(git("show", HEAD + ":scripts/linux_cli_incident_retire.py")) != native((W / "scripts/linux_cli_incident_retire.py").read_bytes()):
        raise RuntimeError("Preserve complete native disposer")
    allowed = set(PINS) | {"docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
    for args in (("diff", "--name-only"), ("diff", "--cached", "--name-only")):
        if not set(git(*args).decode().splitlines()) <= allowed:
            raise RuntimeError("Preserve unrelated source")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--head")
    args = parser.parse_args()
    if args.repo is not None:
        if args.repo.resolve() != W.resolve() or args.head != HEAD:
            raise RuntimeError("Unexpected checked-commit source")
        verify()
        static = json.loads((OUT / "STATIC.json").read_bytes())
        if static["status"] != "GREEN" or len(static["rows"]) != 3 or any(x["exit"] for x in static["rows"]):
            raise RuntimeError("Need actual static Green on both files")
        print(json.dumps({"status": "EXACT_CLOCK_ONLY_SOURCE_STATIC_GREEN", "files": PINS}))
        return
    if OUT.exists():
        raise RuntimeError("Preserve earlier clock adoption")
    if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml").strip():
        raise RuntimeError("Require clean current f240 source")
    if sha(PATCH.read_bytes()) != PATCH_SHA:
        raise RuntimeError("Require exact clock-only patch, never reapply Python repair")
    before = {path: sha((W / path).read_bytes()) for path in PINS}
    git("apply", "--check", str(PATCH))
    git("apply", str(PATCH))
    verify()
    git("apply", "--reverse", "--check", str(PATCH))
    OUT.mkdir(parents=True)
    proof = {"status": "ACTUAL_CLOCK_ONLY_ADOPTED_STATIC_AND_REVIEW_PENDING", "before_head": HEAD,
             "claim": "58c54b63e77f1de94b2b924220f16097471d973b", "before": before, "after": PINS,
             "patch_sha256": PATCH_SHA, "native_program_sha256": sha(native((W / "scripts/linux_cli_incident_retire.py").read_bytes())),
             "native_Gate_CLEAN_historical80573_8bcc_47cases": "UNCHANGED", "runtime": "UNRUN",
             "source_clock": "CentralClock from selectedsource, before remote and finallyafter; unchanged Stopwatch dependency extracted",
             "metadata_entry": "existing .venv/Scripts/python.exe only for this official metadata command, no Windows producttests",
             "phase_or_native_acceptance": False}
    (OUT / "SOURCE-GUARD.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    (OUT / "actual.patch").write_bytes(git("diff", "--binary", "--", *PINS))
    hf = W / "docs/HANDOFF.md"
    row = "- **P6-ACTUAL-INCIDENT-CENTRAL-CLOCK2-20261124:** Root adopts ONLY CLOCK_ONLYba510205 over f240 after complete P7 R1 B2702PASS/3FAIL/1expectedskip archive845d7f99 and A45/2 archive77d8. The remaining tool clocklaw forbids direct datetime.now; helper72f14ef8 nowusescentralClock beforeactualremote andfinallyafter, sameStopwatchclock composition extractedinGate782cf76b. Python3.14fix/native5053/old80573+8bcc/CLEAN/47tests held; metadataoperationusesexisting.venv, no Windowsproducttests. Sourceguardcentral-clock-v1; static/sameprivilegedreview thenONLY reviewed5b consumerSHA72f update+actualcontrols/review, followedP7soleofficialB/requiredA. No source0/gate/native/census/ACK/retire/default/phaseacceptance from adoption.\n\n"
    text = hf.read_text(encoding="utf-8")
    hf.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + row, 1), encoding="utf-8", newline="\n")
    with (W / "docs/spec/mistakes-ledger.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write("\n\n### A new incident metadata path bypassed the central clock (Codex01a20b61, 2026-11-24)\n\nComplete oldBF5R1 B2702PASS/3FAIL/1expectedskip archive845d7f99 and A45PASS/2FAIL archive77d8 preserve both measured causes. Python-onlyf240 fixed two directcontract failures but not the toolclock law: host helper used datetime.now. Exact clock-onlyba510205 changesonlyhelper/Gate, reusing the original centralSystemClock at actualbefore-remote and finallyafter boundaries; _Stopwatch uses the same extracted source_clock constructor. Native5053/historical80573+8bcc/CLEAN/47tests and all realdeadlines stayheld; no Pythonfixredo. Rule: metadata clocks obey the same centralClock and capture at the read; execution viaexisting.venv suppliesPydantic for thisdevelopmenttool only, neverWindowsproducttests. Actualhelper72f needs sameprivilegedsource review, exactfiniteconsumerpolicy rebind plusnegativecontrols/toolreview, thenP7officialaffectedB/requiredA beforefreshcensus/RootACK/retire; no phase/native/defaultacceptance. Sourceguard: central-clock-v1.\n")
    print(json.dumps({"status": "ACTUAL_SOURCE_ADOPTED", "proof_sha256": sha((OUT / "SOURCE-GUARD.json").read_bytes()), "files": PINS}))


if __name__ == "__main__":
    main()
