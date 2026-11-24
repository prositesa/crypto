"""Reconcile current component evidence into the existing Phase6 report, preserving all exits/history."""

from pathlib import Path


REPO = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-closure-01a20b61")
report_path = REPO / "docs/evidence/phase-6/report.md"
report_before = report_path.read_bytes()
report = report_before.decode("utf-8")
title = "## Current source and runtime boundaries — 2026-11-24"
if title in report:
    raise RuntimeError("Preserve an already reconciled current report")
anchor = "## Effective exit scope"
if report.count(anchor) != 1:
    raise RuntimeError("Expected the existing effective exit section")
section = """## Current source and runtime boundaries — 2026-11-24

Phase6 remains OPEN. Later current results below supersede earlier pending-work wording only for their exact stated inputs; they do not promote a component to phase acceptance. Final dedicated router targets are P5=test3, P6=test, P7=test2; maximum two native jobs globally and the P5 first-ready reservation remain. Historical P6 profile runs on test2 retain their real target.

| Slice | Exact current evidence | Remaining boundary |
|---|---|---|
| Core/market schema metadata | Released isolated P5-6b join through cbc015c4; actual product/source registrations eb84, inverse preserves core0005_order_machine. Source review0; static15 GREEN. First actual readers67PASS/2FAIL exposed two wrong-scope tests, archive49be111a. Corrected metadata/cancel plus genuine financial controls7GREEN, archive7f685958; owned freezes removed. | Actual native Root/Core facts, default lifetime and whole joined acceptance remain open. The earlier proposed order-effect tamper proof for release.schemas is withdrawn: metadata reads do not claim financial-effect verification; existing financial guards/tests remain. Review483809fb and raw sidecar9bfb1a8d preserve the correction. |
| Real display producer | All15 source bytes match reviewed delivery-v2 manifest943ff761/DTO0e7f. Original unchanged ingress test RED4 to GREEN4 (efacb8f5); canonical direct8 GREEN589 (197b12c8); actual MarketHub UM/CM lifecycle2GREEN (2e3e6506), plus semantic live-ticker callback mutant. Same integrated source-review provenance894455cf; actual43 base-callee checks retained. | Official exact joined source f1302c75 versus6b full pre-gate GREEN42; B129 running and A62 required, no qualifying runtime result yet. Public Core/Portal/default UI still unrun. |
| Early Portal and Trade UI | Actual default TLS/paired SSE mechanisms retain prior bounded40/13/96 diagnostics. Source5284 changes only one ASCII-to-UTF8 read and exact test contexts; source review9a8dc23e CLOSED0. Its broad architecture/hardening/server run2903PASS/1 stale expected-count failure is preserved (19e7377a). Test-only eab88240 fixes14 to15 with entire src tree byte-identical; changed-test B and original required A are running/planned. | Current Core public adapter still lacks the two pending read/stream blocks and display bootstrap argument. Actual allowed UID/TLS/pairing/Hub/HTTP/SSE/default/browser acceptance and light-theme Trade palette reconciliation remain open. Theme cache is not adopted or accepted. |
| VERSION/native installation | Actual Root install channel/default-role source and schema caller preserve their existing reviews/bounded controls; current native55 courier adds real required IMAGE library brain_cli_install.py0644. Sourceb915 reviewb616ea5e; P7-owned exact changed-input B2552 GREEN, A NOT_REQUIRED, archivesab5abf57/e942f38f, owned freezes removed. | Native preparation stopped locally before freeze/SSH because its own read moved wheel atime. Actual source6680ffb9 now reuses the two-file stable-nine-field repair, static2 GREEN/reviewba182f89; new Linux controls and component-native55 are UNRUN under P7 execution. Component installer proof does not prove actual Root channel/default/image acceptance. |
| Verified journal consumers | Same-source review3f085b33, focused4GREEN and genuine per-row abort mutant killed2. Exact before/after97-record/32-row profiled observations and unequal loads remain in reconciliation7485e7a7. Current carrier9e7ddb2/SOURCE7-DELIVERY634c2e71. | Second qualifying B3355PASS/1 genuine ControlFallback stop.note500ms I/O failure remains OPEN debt (0512c4b6/a51d180d); no whole GREEN, third full replay or deadline waiver. Production src7 is unchanged since15021. |

The producer's tool-selected B129/A62 contains every selected SchemaCBC B98/A58 path, and all15 schema Python input files are byte-identical in that joined producer source. Mechanical proof87b44600 avoids a duplicate schema-heavy job; it grants no runtime/qualification result by itself. The current Core public Trade r3 sourcef50194f2, measured page-budget helper7199 and native-socket control packet remain separately reviewed CACHE inputs until bounded owner adoption. No private Brain/financial/health/risk byte replacement is authorized by a UI component result.

The remaining work includes the P5 actual PAPER/durability/restart path, actual complete Core→Hub→Portal default integration, whole source-selected Linux/native checks, all exit/project dispositions, one ordinary final train with exact reviewed source, image/release/deploy and observed startup. Real provider sign-ins/captures/account canaries retain the user's Phase7/8 timing and are named deferred duties, never early sign-in requests or passing evidence. RouterOS/LIVE/credentials remain user-only at their concrete authorized step.

"""
report = report.replace(anchor, section + anchor, 1)
handoff_path = REPO / "docs/HANDOFF.md"
handoff_before = handoff_path.read_bytes()
handoff = handoff_before.decode("utf-8")
note = "\n- **P6-CURRENT-REPORT-RECONCILIATION-20261124:** Root Codex01a20b61 / win-naji consolidates the actual current schema/producer/Portal/VERSION/Source7 evidence in the existing phase6 report, preserving all11 exits and applicable17-project duties. Producer joined qualification B129/A62 also covers byte-identical schema inputs (87b44600), so no duplicate schema-heavy job. Source7 retains real3355PASS/1 ControlFallback I/O failure; P7 owns exact native55 source6680 follow-up, Portal broad run retains2903PASS/1 stale test count with unchanged-source delta repair, and no component grants default/native/phase/deployment acceptance. Current source-public2 owner dependency is explicit. Final router map P5test3/P6test/P7test2 supersedes initial concurrent maps; no job move or RouterOS mutation. Earlier raw evidence and false schema-audit causal assumption remain preserved/corrected, not erased.\n"
if "P6-CURRENT-REPORT-RECONCILIATION" in handoff:
    raise RuntimeError("Preserve existing reconciliation claim")
handoff = handoff.replace("# HANDOFF: current work\n", "# HANDOFF: current work\n" + note, 1)
if report_path.read_bytes() != report_before or handoff_path.read_bytes() != handoff_before:
    raise RuntimeError("Concurrent returned-canary documentation write")
report_path.write_bytes(report.replace("\r\n", "\n").encode())
handoff_path.write_bytes(handoff.replace("\r\n", "\n").encode())
