"""Adopt two bounded, already measured P7 findings into owned P6 source branches."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
PACK = C / ".cache/p7-claude-provider/continuation-20261124"
CASES = {
    "entry": {
        "repo": C / ".claude/worktrees/p6-version-01a20b61",
        "head": "bf5a53f5c4c49368203296eec7c5d4f1e86b4d9d",
        "path": "scripts/linux_cli_incident_retire.py",
        "patch": PACK / "native55-execution/disposition-python-entry-bf5a/CLI_INCIDENT_PYTHON_ENTRY.full-index.patch",
        "patch_sha": "7b1c31e617a244dc97efb52f780d8c8fac0d6fce8d0d36b5b65586804e2460fb",
        "before": "eab404e238b4a3d0db66ac2b388b177f5f1eec970aff5095914bc76fff5d878e",
        "after": "9d66cd9080058bdaad971532f7891b4c36a3938662c49f04125f1b3045bd89c1",
        "output": C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/python-entry-v1",
    },
    "observer": {
        "repo": C / ".claude/worktrees/p6-image-mode-observer-01a20b61",
        "head": "adf1d79d57c4456325b4d75fc44669e63951fe5f",
        "path": "tests/unit/ctl/risk_gate_observer.py",
        "patch": PACK / "image-mode-qualification-adf1/observer-simplification-adf1/RISK_OBSERVER_SIMPLIFICATION.full-index.patch",
        "patch_sha": "58494e285aa65f27f5bfc2eae345955675abc9049fd32ed83cae2ac4be533549",
        "before": "fb5549181b1f21e3576a35df38f58338cbb1e46ddf67e022705e4e456ba6efb8",
        "after": "41b3dacdf8e6cdc45a636e91f53864e2557f1ea6c0ecdaea496fd990e16149ba",
        "output": C / ".cache/integration/p6-version-simplify-01a20b61/risk-observer-repair-v1",
    },
}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def native_literal(raw):
    tree = ast.parse(raw)
    node = next(n for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "_NATIVE" for t in n.targets))
    return ast.literal_eval(node.value).encode()


def nodes(raw):
    text = raw.decode()
    lines = text.splitlines(keepends=True)
    return {n.name: "".join(lines[min([n.lineno, *[d.lineno for d in n.decorator_list]]) - 1:n.end_lineno])
            for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=CASES)
    args = parser.parse_args()
    item = CASES[args.kind]
    repo, output = item["repo"], item["output"]
    if output.exists():
        raise RuntimeError("Preserve prior actual adoption")
    if git(repo, "rev-parse", "HEAD").decode().strip() != item["head"]:
        raise RuntimeError("Unexpected source head")
    if git(repo, "status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml").strip():
        raise RuntimeError("Require exact clean owned source")
    before = (repo / item["path"]).read_bytes()
    if digest(before) != item["before"] or digest(item["patch"].read_bytes()) != item["patch_sha"]:
        raise RuntimeError("Require exact measured packet and current preimage")
    git(repo, "apply", "--check", str(item["patch"]))
    git(repo, "apply", str(item["patch"]))
    after = (repo / item["path"]).read_bytes()
    if digest(after) != item["after"]:
        raise RuntimeError("Actual source differs from bounded packet")
    git(repo, "apply", "--reverse", "--check", str(item["patch"]))
    if git(repo, "diff", "--name-only").decode().splitlines() != [item["path"]]:
        raise RuntimeError("Unexpected source mutation")
    proof = {"claim_main": "ca2e408c818610af95f49dc588c4399b3992f4e5", "before_head": item["head"],
             "path": item["path"], "before_sha256": item["before"], "after_sha256": item["after"],
             "patch_sha256": item["patch_sha"], "inverse_check": "PASS", "runtime": "UNRUN",
             "native_census_ACK_retire_or_phase_acceptance": False}
    if args.kind == "entry":
        old = b'            "/usr/local/bin/python3",\n'
        new = b'            "/usr/local/bin/python3.14",\n'
        if before.count(old) != 1 or before.replace(old, new, 1) != after:
            raise RuntimeError("Expected one exact outer interpreter replacement")
        if native_literal(before) != native_literal(after):
            raise RuntimeError("Preserve complete historical native disposer")
        gate = ast.parse((repo / "scripts/linux_gate.py").read_bytes())
        interpreter = next(ast.literal_eval(n.value) for n in gate.body if isinstance(n, ast.AnnAssign)
                           and isinstance(n.target, ast.Name) and n.target.id == "ROUTER_PYTHON")
        if interpreter != "/usr/local/bin/python3.14":
            raise RuntimeError("Unexpected official interpreter contract")
        proof.update(native_program_sha256=digest(native_literal(after)), official_interpreter=interpreter,
                     held="All other source bytes, historical80573/8bcc/Gate/CLEAN and47directcases")
        row = "- **P6-CLI-INCIDENT-ENTRY-REPAIR-20261124:** Root adopts exact1line7b1c31e6 after actual P7 A45PASS/2FAIL archive77d8f516: outerexec now matches original ROUTER_PYTHON=/usr/local/bin/python3.14. Actualhelper9d66cd90, complete_NATIVE5053bb04/old80573+8bcc/all47tests/Gate/CLEAN byteheld, sourceguard python-entry-v1. Shared5b consumer policy must move explicitly fromreviewedeab toreviewed9d after same privilegedreview; both originalhistoricalobjects remainfixed. Static/runtime qualification and actualcensus/RootACK/retire remainOPEN, P7soleofficialexecutionowner; no remoteeffects orphaseacceptance.\n\n"
        lesson = "\n\n### Closed incident entry named a different interpreter from the official router (Codex01a20b61, 2026-11-24)\n\nActual P7-CLI-DISPOSITION-BF5A-R1-A ended45PASS/2FAIL0.29s, clean archive77d8f516/freeze removed: new outer command used /usr/local/bin/python3 while original ROUTER_PYTHON and both retained direct contracts require /usr/local/bin/python3.14. One-line packet7b1c31e6 changes only that outer executable; actualhelper9d66, complete_NATIVE5053bb04/historical80573+8bcc/47tests/Gate/CLEAN unchanged. Rule: a new closed transport consumes the official interpreter ABI; inspect annotated declarations as well as Assign before fixtures. A changed reviewed consumer must explicitly rebind the finite historical-pin policy and its actual negative controls/review, never weaken generic pin checks. Sourceguard python-entry-v1 records the actual change; source review/official affected B/requiredA and actual fresh census/RootACK/governedretire remain required.\n"
    else:
        old_nodes, new_nodes = nodes(before), nodes(after)
        held = sorted(set(old_nodes) - {"_nested", "_original_codes", "observe_risk_gates"})
        if any(old_nodes[n] != new_nodes[n] for n in held):
            raise RuntimeError("Changed real tracing/monitoring behavior")
        old_report = old_nodes["observe_risk_gates"].replace('        "source_sha256": _SOURCE_SHA256,\n', "", 1)
        if old_report != new_nodes["observe_risk_gates"] or "_nested" in new_nodes:
            raise RuntimeError("Expected only cancelled source authentication/report removal")
        proof.update(byte_held_functions=held, product_src_tree=git(repo, "rev-parse", "HEAD:src").decode().strip(),
                     held="Real loadedCodeType monitoring, registration/frame/thread/correlation/counts/bounds/cleanup/valid and completecold no-secret assertion")
        row = "- **P6-COLD-RISK-OBSERVER-REPAIR-20261124:** Root adopts exact helper-only58494e28 after actual IMAGEadf cold architecture refusal on oldfd694 pin vs actualfbe20 risk. Observer41b3dacd removes cancelledwhole-source hash/read/recompile/globals/function-equivalence/_nested/obsoleteSHAreport; loadedrequire/fresh/run CodeType tracing and all realmonitor/frame/thread/correlation/counts/bounds/cleanup/valid behavior held. Productsrc and actualfullcold no-secret assertion unchanged; sourceguard risk-observer-repair-v1. P7 owns repaired IMAGE qualification vs original7d1 with architecture+dynamiccoldimporter and requiredA; do not narrow/waive oldfailedscope. No P5financial edit, newtest ornative/phaseacceptance.\n\n"
        lesson = "\n\n### Cold risk observer retained cancelled own-source authentication (Codex01a20b61, 2026-11-24)\n\nActual IMAGEadf Linux cold architecture path refused before the original risk command: the P6 monitoring helper pinned oldfd694 source while the genuine integrated risk module isfbe20; current P5 lacks this added observer, so downgrading financialsource or repinning its identity is not a repair. Exact58494e28 helper-only patch removes source read/hash/recompile, globals/function-equivalence and obsoleteSHAreport, keeping loadedrequire/fresh/run CodeType handles solely for real tracing. Every other monitoring function, thread/frame/correlation/count/bounds/cleanup/valid logic and the full cold no-secret assertion remain unchanged. Rule: cancelled source-authentication fences retire with their helper consumers; retain actual observation and behavior, never a donor test or new financial grant. Actualsource41b3/sourceguard risk-observer-repair-v1; repaired IMAGE qualification must retain original7d1 effective scope, architecture and dynamiccold importer plus requiredA, not a narrowed helper-only pass. Runtime/native/default/phase remainsOPEN.\n"
    output.mkdir(parents=True)
    (output / "SOURCE-GUARD.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    (output / "actual.patch").write_bytes(git(repo, "diff", "--binary", "--", item["path"]))
    hf = repo / "docs/HANDOFF.md"
    text = hf.read_text(encoding="utf-8")
    hf.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + row, 1), encoding="utf-8", newline="\n")
    with (repo / "docs/spec/mistakes-ledger.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write(lesson)
    print(json.dumps({"status": "ACTUAL_ADOPTED_NOT_YET_COMMITTED", "kind": args.kind,
                      "artifact": str(output / "SOURCE-GUARD.json"), "sha256": digest((output / "SOURCE-GUARD.json").read_bytes())}))


if __name__ == "__main__":
    main()
