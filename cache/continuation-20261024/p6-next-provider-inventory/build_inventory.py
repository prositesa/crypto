"""Read-only source/cache inventory; no imports of product code, accounts or Git mutations."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/p6-next-provider-inventory"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


source_paths = [
    "src/trader_domain/brain_catalog.py",
    "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_cli.py",
    "src/trader/config/keys.py",
    "src/trader_harness/providers/local/__init__.py",
    "tests/unit/brain/test_catalog.py",
    "tests/unit/config/test_defaults.py",
    "tests/architecture/rules/scope_brain.py",
]
source_bytes = {path: (WT / path).read_bytes() for path in source_paths}
sources = {path: digest(data) for path, data in source_bytes.items()}
saved_paths = [
    ".cache/brain-design/PLAN.md",
    ".cache/ai-tools/plan.txt",
    ".cache/brain-design/provider-status-20261024.md",
    ".cache/brain-design/captures/copilot/README.md",
    ".cache/brain-design/capture-kit/copilot/copilot_capture.sh",
    ".cache/brain-design/captures/canary-20261024-out.txt",
]
saved = {path: digest((ROOT / path).read_bytes()) for path in saved_paths}
spec_tree = ast.parse(source_bytes["src/trader_domain/brain_specs.py"].decode("utf-8"))
parser_tree = ast.parse(source_bytes["src/trader_domain/brain_cli.py"].decode("utf-8"))
spec_names = [node.name for node in spec_tree.body if isinstance(node, ast.FunctionDef)]
parser_names = [node.name for node in parser_tree.body if isinstance(node, ast.FunctionDef)]
spec_text = source_bytes["src/trader_domain/brain_specs.py"].decode("utf-8")
assert "ProviderId.COPILOT_CLI:" not in spec_text
assert "ProviderId.KIMI_CLI:" not in spec_text
assert not any(name.startswith(("parse_copilot", "parse_kimi")) for name in parser_names)
absent = [
    "src/trader_harness/providers/copilot",
    "src/trader_harness/providers/kimi",
    "src/trader_harness/providers/local/ollama.py",
    "tests/unit/brain/test_prep_copilot.py",
    "tests/unit/brain/test_prep_kimi.py",
    "tests/unit/brain/test_cli_parsers_copilot.py",
    "tests/unit/brain/test_cli_parsers_kimi.py",
    "tests/unit/brain/test_specs_copilot.py",
    "tests/unit/brain/test_specs_kimi.py",
    "tests/fixtures/brain/copilot_cli",
    "tests/fixtures/brain/kimi_cli",
]
assert not any((WT / path).exists() for path in absent)
for relative, data in source_bytes.items():
    assert (WT / relative).read_bytes() == data, f"changed during read: {relative}"

inventory = {
    "status": "READ_ONLY_NEXT_SCOPE_PROPOSAL_NO_IMPLEMENTATION_OR_ACCEPTANCE",
    "worktree": str(WT),
    "source_sha256_at_read": sources,
    "source_stable_during_read": True,
    "saved_authority_sha256": saved,
    "confirmed_absent_paths": absent,
    "copilot": {
        "implemented": [
            "ProviderId/ProviderFamily, UID1105, four plan identities and informational ALLOWED terms",
            "Free-never-FINAL explanatory contract already in catalog/tests",
            "disabled enable key with adapter-in-B13 _never_true refusal",
            "global environment forbidden-token names and generic stream/classifier infrastructure",
        ],
        "missing": ["ProviderSpec/SPECS row", "parser and captured classifier strings", "prep package", "registered fixture corpus", "B13 own mutations and final gate"],
        "authority": {"plan_lines": "1233-1250, 419", "mode": "EXTRACT", "free_final": False, "default_cadence_seconds_required": 7200},
        "saved_evidence": {
            "capture_kit": ".cache/brain-design/capture-kit/copilot/copilot_capture.sh",
            "old_capture_readme": ".cache/brain-design/captures/copilot/README.md",
            "newer_stat_and_canary_status": ".cache/brain-design/provider-status-20261024.md:16,38",
            "canary_tail": ".cache/brain-design/captures/canary-20261024-out.txt",
            "caveat": "15Oct NOT CAPTURED README predates24Oct canary PASS. Raw TOOLUSE heading is corrected by newer status report: assistant.message correct/toolRequests empty. Tail/status are not a complete S01/S02/S10 corpus or quota/argv verification.",
        },
    },
    "kimi": {
        "implemented": [
            "ProviderId/ProviderFamily, UID1106, KIMI_PLUS plan, informational NOT_ALLOWED terms chip",
            "user approval23Oct/account risk accepted, so terms are not an enable gate",
            "disabled enable key with adapter-in-B14 _never_true refusal",
            "saved installer writes exact15deny rules to .kimi-code/config.toml; prep does not yet assert them",
            "historical signed-in/canary summary exists, including later dedicated-account corrected PASS",
        ],
        "missing": ["ProviderSpec/SPECS row", "stream-json EXTRACT parser and any-tool LOCKDOWN", "15-rule actual pre-call config assertion", "prep package", "registered captured fixture corpus", "native gate"],
        "authority": {"plan_lines": "1252-1266, 420,432", "deny_source": ".cache/ai-tools/plan.txt:774-779"},
        "deny_rule_names": ["Bash", "Write", "Edit", "Read", "Grep", "Glob", "ReadMediaFile", "WebSearch", "FetchURL", "Agent", "AgentSwarm", "Skill", "CronCreate", "CronDelete", "TaskStop"],
        "caveat": "No Kimi capture-kit directory/full O2 corpus found in the named retained capture tree. Existing canary excerpt is not a full required schema/auth/quota corpus. No new capture/account action is proposed.",
    },
    "local_b14": {
        "present": "providers/local/__init__.py empty Phase8 scaffold",
        "missing": "ollama.py bridge/native supervisor composition; O3 measurement/BR6 memory proof remain separate",
        "not_next": "larger scope and explicit O3 measurement prerequisite; this inventory makes no capability/throughput claim",
    },
    "smallest_next_independent_component": {
        "name": "B13 Copilot prep and exact package scope only",
        "proposed_claim_paths": [
            "src/trader_harness/providers/copilot/__init__.py",
            "src/trader_harness/providers/copilot/prep.py",
            "tests/unit/brain/test_prep_copilot.py",
            "tests/architecture/rules/scope_brain.py",
        ],
        "architecture": "Mirror typed lstat-only prep; explicit child env must bind COPILOT_HOME to isolated account .copilot and COPILOT_AUTO_UPDATE=false. Captured sign-in filename config.json gets metadata-only checks. No process, auth-content read, parent-env import, flags or new limits.",
        "meaningful_controls": [
            "missing/wrong home or update environment refused before filesystem calls",
            "symlink, wrong kind, owner, broad/special mode and inaccessible entry refusals",
            "exact metadata-only paths; content opens/processes forbidden in tests",
            "one package row only, old ChatGPT/Grok rows and grant identities preserved, unknown provider denied",
        ],
        "reuse": "Existing ChatGPT/Grok prep pattern and saved stat/install facts; preserve frozen Grok four files. No capture/account action or speculative argv needed for this component.",
        "ordering": "Root fresh claim/sync and release first; scope_brain shared edit only after current Grok checkpoint. No branch or claim created by this audit.",
        "not_full_b13": "spec/parser/registered captured S01/S02/S10-or-S11, three provider mutation obligations, coherent GATE and deferred human activation still separate",
    },
    "repeated_work_avoided": ["no new vendor research", "no capture or account access", "no old Codex2327 replay", "no claim that catalog/CLI install equals adapter completion", "no obsolete Kimi terms blocker"],
    "runtime_or_tests_executed": 0,
}
OUT.mkdir(parents=True, exist_ok=True)
target = OUT / "receipt.json"
target.write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"status": inventory["status"], "receipt_sha256": digest(target.read_bytes()), "next": inventory["smallest_next_independent_component"]["name"]}))
