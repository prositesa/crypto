"""Record exactly the two released registrations and actual joined static proof."""

import hashlib
import json
from pathlib import Path


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
result_path = CANON / ".cache/integration/p6-schema-export-01a20b61/registered-static-v1/result.json"
result = json.loads(result_path.read_text(encoding="utf-8"))
if not result["inverse_exact_original"] or not result["core0005_preserved"] or any(row["exit"] for row in result["reports"]):
    raise RuntimeError("Actual joined static did not pass")
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
anchor = "## P6 bounded schema join — Codex01a20b61 / win-naji (2026-11-24)\n"
if text.count(anchor) != 1 or "P6-MARKET-REGISTRY-ADOPTED" in text:
    raise RuntimeError("Preserve the current schema result")
text = text.replace(anchor, anchor + "\n- **P6-MARKET-REGISTRY-ADOPTED-20261124:** ACK143dccebcb's exact two additive registrations are now present; inverse deletion is byte-identical to actual predecessor09a9429803 and core0005_order_machine/all other registry bytes are retained. Actual joined Ruff/format15 +strict Mypy15 GREEN; canonical registered-static-v1/result.json SHA" + hashlib.sha256(result_path.read_bytes()).hexdigest() + ". Original missing-dependency RED4 retained. Claim09a942 committed/pushed and normal sync invoked before source; sync returned LOCK_HELD, no bypass. Released metadata r3 source review0 reused; this new two-line registration delta joins the same final integrated review. Runtime causal schema/integrity controls/full qualifying B+A/native/default/phase remain UNRUN. This clean carrier may base the separately released display-producer adaptation; no server/bootstrap display permission is inferred.\n", 1)
ledger_path = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger_path.read_bytes()
ledger = ledger_before.decode("utf-8")
title = "### Reusing a per-file market schema must retain current Core migrations (P6,2026-11-24)"
if title in ledger:
    raise RuntimeError("Preserve existing schema lesson")
ledger += "\n\n" + title + "\n\nThe first joined strict-static preparation correctly failed4 when the isolated P5 context lacked the market module and SchemaKind.MARKET. The original qualified market owner/SQL/direct tests were adopted exactly, then the owner released only two registry additions on main143dccebcb. Added market.db0005_market and MARKET without copying the old canary registry: deleting just those two lines reproduces predecessor09a942 bytes and retains P5 core.db0005_order_machine. Actual joined Ruff/format/strict Mypy15 now GREEN, result at .cache/integration/p6-schema-export-01a20b61/registered-static-v1. Lesson: per-file version numbers do not authorize replacing another file's current migration chain; join the exact additive registry entries and verify an inverse byte comparison. Runtime/causal/full Linux/native/default evidence remains unrun and is not inferred from statics.\n"
if path.read_bytes() != before or ledger_path.read_bytes() != ledger_before:
    raise RuntimeError("Concurrent source-result document write")
path.write_bytes(text.replace("\r\n", "\n").encode())
ledger_path.write_bytes(ledger.replace("\r\n", "\n").encode())
