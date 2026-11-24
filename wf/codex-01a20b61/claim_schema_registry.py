"""Record the now-released two-line migration scope before source work."""

from pathlib import Path


path = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-core-schema-01a20b61/docs/HANDOFF.md")
before = path.read_bytes()
text = before.decode("utf-8")
anchor = "## P6 bounded schema join — Codex01a20b61 / win-naji (2026-11-24)\n"
if text.count(anchor) != 1 or "P6-MARKET-REGISTRY-LEASE-CLAIM" in text:
    raise RuntimeError("Preserve current schema coordination")
text = text.replace(anchor, anchor + "\n- **P6-MARKET-REGISTRY-LEASE-CLAIM-20261124:** Codex01a20b61 / session01a20b61-2815-7c51-a5d5-1665b95fbec3 / win-naji READ ACK ROOT P6-ADDITIVE-SHARED-LEASES on main143dccebcb. Claim ONLY the two additive store/migrate.py registrations MARKET=market.db and market.db=((5,0005_market.sql),) on this already released isolated6b/schema577 carrier, preserving core0005_order_machine/all other registry bytes. Exact qualified market owner/SQL/tests already adopted. Commit this claim and invoke normal sync before source writes. Full joined static/real schema/integrity causal Linux then official affected B/A follow; no runtime/native/default/phase acceptance inferred from the ACK. Display producer/native55/Portal integration has separate disjoint owners; server/bootstrap display argument remains a separately requested slice.\n", 1)
if path.read_bytes() != before:
    raise RuntimeError("Concurrent handoff edit")
path.write_bytes(text.replace("\r\n", "\n").encode())
