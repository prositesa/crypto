"""List each open PR head's changed files against origin/main and flag P10-relevant paths."""

import json
import re
import subprocess
import sys

WT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-11"
HEADS = sys.argv[1:]
PATTERN = re.compile(
    r"trader_domain/(plan_vocab|plan_eval|arming|regime_v1|scan_|btc_state|surge|brain_outputs|"
    r"brain_pack|risk_intent|risk_evaluate|risk_sizing|risk_inputs|risk_verify)"
    r"|tests/unit/(trigger|scanner|risk)/|docs/GLOSSARY|p10-design|src/trader/config/keys.py"
)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=WT, check=True, capture_output=True, text=True
    ).stdout


out = {"main": git("rev-parse", "origin/main").strip(), "heads": {}}
for head in HEADS:
    sha = git("rev-parse", f"origin/{head}").strip()
    files = git("diff", "--name-only", f"origin/main...origin/{head}").split()
    out["heads"][head] = {
        "sha": sha,
        "files": len(files),
        "hits": [f for f in files if PATTERN.search(f)],
    }
print(json.dumps(out, indent=1))
