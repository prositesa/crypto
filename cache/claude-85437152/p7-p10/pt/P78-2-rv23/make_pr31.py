"""PR #31 mutants for the design's section 8 (repair rule) and T4 premise (core canary check)."""

import json
import sys

T = [
    "tests/unit/brain/test_cycle_repair.py",
    "tests/unit/brain/test_cycle.py",
    "tests/unit/brain/test_runtime.py",
    "tests/unit/brain/test_admin.py",
    "tests/unit/brain/test_pool_runtime.py",
    "tests/unit/config/test_brain_keys.py",
]
CY = "src/trader/agent/brain/cycle.py"
RT = "src/trader/agent/brain/runtime.py"
BK = "src/trader/config/brain_keys.py"
M = [
    {"id": "P1-repair-of-repair", "file": CY,
     "old": "        if (\n            attempt\n            or type(parsed) is not Abstain",
     "new": "        if (\n            type(parsed) is not Abstain",
     "desc": "a repair attempt may itself earn a repair message (attempt guard removed)"},
    {"id": "P2-max-repair-ignored", "file": CY,
     "old": "        return policy.enabled and policy.max_repair == MAX_ATTEMPT",
     "new": "        return policy.enabled", "desc": "episode.max_repair ignored"},
    {"id": "P3-message-binding", "file": CY, "old": "            or row.check_message != parsed.message\n",
     "new": "", "desc": "recorded check message need not equal the parser message"},
    {"id": "P4-deadline", "file": CY,
     "old": "            if self._remaining_ns(deadline) == 0:\n                return False",
     "new": "            if False:\n                return False", "desc": "repair allowed with no time left"},
    {"id": "P5-outcome-ok", "file": CY, "old": "            or row.result.outcome is not CallOutcome.OK\n",
     "new": "", "desc": "provider-side ABSTAIN result no longer excluded by the outcome guard"},
    {"id": "P6-key-range", "file": BK, "old": '_integer("episode.max_repair", 1, 0, 1)',
     "new": '_integer("episode.max_repair", 1, 0, 2)', "desc": "episode.max_repair range widened to 2"},
    {"id": "C1-canary-extra", "file": RT, "old": 'and set(answer) == {"ok", "echo"}',
     "new": 'and {"ok", "echo"} <= set(answer)', "desc": "core canary accepts extra fields"},
    {"id": "C2-canary-ok1", "file": RT, "old": 'and answer["ok"] is True',
     "new": 'and bool(answer["ok"])', "desc": "core canary accepts ok: 1"},
    {"id": "C3-canary-echo", "file": RT, "old": 'and answer["echo"] == pending.queued.job.probe_echo',
     "new": 'and type(answer["echo"]) is str', "desc": "core canary accepts a different echo"},
]
for m in M:
    m["tests"] = T
json.dump(M, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
print(len(M))
