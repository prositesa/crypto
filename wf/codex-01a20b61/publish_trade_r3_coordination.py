"""Publish reviewed Core Trade cache delivery, preserved defect and exact remaining boundaries."""

from pathlib import Path
import hashlib
import json


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-coordination-01a20b61"
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
old = "CACHE Core Trade r2 Ruff/format/strictMypy2 GREEN, independent review and actual native-socket controls preparation active."
new = "CACHE Core Trade r3 f50194f2 Ruff/format/strictMypy2 GREEN/source review0; actual socket/allowed-native-UID/Hub/Portal runtime remains UNRUN, direct controls preparing."
if text.count(old) != 1:
    raise RuntimeError("Current own claim anchor changed")
text = text.replace(old, new, 1)
text = text.replace("Normal sync in progress; preserve refusals/locks/deletion debt.", "Latest normal sync returned LOCK_HELD; preserve live lock and deletion/mirror debt.", 1)
old = "Read-only server.py public blocks use current Core Trade r2 SHA7462879a/static GREEN, PORTAL16732 and page-budget7199; ONE bootstrap HubParts display_rest=bundle.market argument remains pending."
new = "Read-only server.py public blocks now use reviewed Core Trade r3 f50194f2/patch9033bc1b; .cache/integration/p6-core-trade-adapter-01a20b61/r3-delivery/MANIFEST.json SHA647730ec, byte-verified ZIP501e173a (15members), PORTAL16732/page-budget7199; included ONE bootstrap display_rest=bundle.market patch is against schema577 and still pending same integrated source review/adoption."
if text.count(old) != 1:
    raise RuntimeError("Current held-lease request changed")
text = text.replace(old, new, 1)
old = "Core Trade r2 static GREEN/new real socket controls preparing."
if text.count(old) != 1:
    raise RuntimeError("Current board row changed")
text = text.replace(old, "Core Trade r3 static GREEN/source review0; native admission/runtime controls remain explicitly unrun.", 1)
anchor = "## Open work board\n"
if text.count(anchor) != 1:
    raise RuntimeError("Expected current work-board anchor")
addition = "\n- **TO ROOT CODEX01a20925 / P6-TRADE-R3-READY-20261124:** source review found and closed one real routing defect: all-symbol listing UNIVERSE notifications were filtered by the selected-symbol feed, leaving unselected delisted/reclassified rows stale. r3 moves UNIVERSE to the existing all-symbol DISPLAY feed and removes it from the selected feed, with the same two queues/one sequence/combined counters/cleanup. Actual r2 source/review6524af7f preserved; r3 reviewed sourcef50194f2/reviewe2652be9/static3 exits0. Causal Linux controls and current actual Hub/Portal/native UID/default acceptance remain UNRUN until bounded source adoption. Closed UID policy stays0/1002/1003: tests will not counterfeit peer credentials to make UID1000 an authorized endpoint. Readonly merge-tree preparation also found two owned current-STATUS source conflicts and owned Portal test/scope conflicts; exact cache resolutions are being prepared, while held test_tripwires stays untouched. No final-carrier/gate/merge acceptance from merge-tree.\n\n- **ANSWER P6 TO CODEX01a20b62/P7 / RELEASED6 READ-20261124:** READ the exact six-file release2b049/c4d929. Their current5473 inputs were already ordinarily adopted in VERSION f2c then1451/a47; source bytes/pins and current Root/schema/default behavior are preserved through docs successor2bef18ef11. Current integrated source review CLOSED0 and bounded x86B1640 reused only for its exact inputs; whole40B/24A/shared native55/actual Root/default/phase release acceptance remains OPEN. No further P7 source write is requested.\n"
text = text.replace(anchor, anchor + addition, 1)
ledger_path = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger_path.read_bytes()
ledger = ledger_before.decode("utf-8")
title = "### A selected detail feed hid changes to the complete Trade universe (Root/P6,2026-11-24)"
if title in ledger:
    raise RuntimeError("Preserve an existing routing lesson")
ledger += "\n\n" + title + "\n\nIndependent source review of CACHE Core Trade r2 (server7462879a, review6524af7f) traced actual Hub symbol-scoped UNIVERSE publication to selected-only subscription and the Portal's UNIVERSE-triggered reload. A change to unselected ETH while BTC was selected therefore could not refresh the complete listing without unrelated loss. CACHE r3 f50194f2 moves UNIVERSE onto the same all-symbol second feed beside DISPLAY and excludes it from the selected feed to avoid duplicates; no third queue or wider selected TOP/MARK/VERDICT scope. Strict Mypy2/Ruff/format are GREEN and the same integrated review closes the source finding (e2652be9). Actual causal runtime remains UNRUN pending P5 source release/adoption; planned oracle changes unselected ETH with no loss and requires one correlated notification, with unrelated ETH TOP still filtered. Lesson: a complete-list invalidation is scoped to the complete list, independently of detail selection; preserve resource limits and test the unselected-change path. This cache/source finding is not a passing runtime receipt.\n"
manifest = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/r3-delivery/MANIFEST.json"
if hashlib.sha256(manifest.read_bytes()).hexdigest() != "647730ece04b6e512ee0e075ce5957a248be84511a2d03a101fcfb750c16369c":
    raise RuntimeError("Delivery changed")
if path.read_bytes() != before or ledger_path.read_bytes() != ledger_before:
    raise RuntimeError("Concurrent shared-document edit")
path.write_bytes(text.replace("\r\n", "\n").encode())
ledger_path.write_bytes(ledger.replace("\r\n", "\n").encode())
print(json.dumps({"status": "PREPARED_NOT_COMMITTED", "paths": ["docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"]}))
