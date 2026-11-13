from pathlib import Path
import datetime
import hashlib
import json
import os
import re

R = Path("C:/Users/NSDAA/CRYPTO")
p = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_errors-become-rules.md")
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/shared-memory-update-v1"
old = p.read_bytes()
t = old.decode("utf-8")
assert p.name == "feedback_errors-become-rules.md" and not E.exists()
heading = "**2026-11-13 native ownership and continuity lessons:**"
assert heading not in t
addition = (
    "\n\n" + heading + " A retained public entrypoint also needs its replaceable native selector/helper "
    "definitions captured. Cleanup must preserve the first original error with secondary causes and still "
    "attempt every owned row and original owner cleanup. Explicit authenticated denial grants no work and "
    "proves no cleanup: genuine terminal, pipe EOF and original session close are separate facts; generic "
    "EOF or malformed transport is never evidence of revocation. Verify recovery through the actual "
    "production factory/restart call path, not only a direct recovery unit call. Closed-family bool guards "
    "do not narrow legacy callers statically; use exact native class checks before old-only fields, never a fake SID.\n\n"
    "**2026-11-13 source and artifact preflight:** Compare current canonical amendments with the actual "
    "inherited task-branch bytes before sealing a pin. Preserve both and the exact Git delta; reconcile "
    "the same filename only after qualification, never strip text or repin to satisfy a check. Cache/evidence "
    "belong to the canonical CRYPTO owner: use resolved absolute canonical paths when reading them from "
    "temporary worktrees, and inspect actual JSON keys/producer paths before selecting fields. "
    "The detailed source findings, original failures and qualification limits stay in existing AGENTS, "
    "mistakes-ledger and HANDOFF; this shared note is durable guidance, not another current work board.\n"
)
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
t, n = re.subn(r"(?m)^  modified: .*$", "  modified: " + stamp, t, count=1)
assert n == 1
new = t.rstrip() + addition
E.mkdir()
(E / p.name).write_bytes(old)
assert p.read_bytes() == old
tmp = p.with_name(p.name + ".root-cas-tmp")
assert not tmp.exists()
tmp.write_text(new, encoding="utf-8", newline="\n")
assert p.read_bytes() == old
os.replace(tmp, p)
result = {"existing_note": str(p), "before_sha256": hashlib.sha256(old).hexdigest(),
    "after_sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "same_path_updated_in_place": True,
    "no_new_provider_memory": True, "sync_mirror": "UNCONFIRMED while original synchronizer lock held"}
(E / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
