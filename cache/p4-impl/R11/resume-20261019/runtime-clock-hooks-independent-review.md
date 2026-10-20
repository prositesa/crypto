# R11 clock-hook independent review

Bounded source/test/raw-evidence read closed. Original full legs retain RED results; fullR11 and ENTRY/source authority remain incomplete.

| Packet | Actual result |
| --- | --- |
| Original Linux | 3460 cases:3459 PASS,1 FAIL;0 errors/skips; exit1/completeFalse |
| Targeted Linux packaging recheck | Exact unchanged failed import node:1 PASS; exit0/completeTrue |
| Original Windows | 2862 cases:2779 PASS,83 FAIL;0 errors/skips; exit1/passedFalse |

The disjoint Linux3459+1 successful rows cover3460 unique IDs without repeating3459 cases. All83 Windows failures match the pinned system-CA message/traceback signatures and pass as the same IDs in originalLinux; this grants no WindowsPASS credit. The Linux failure was a fresh isolated child missing the installed project path, before its no-ctl assertion. Its recheck adds only an actual read-only site-packages `.pth` containing `/repo/src` plus newline; original test/source/image/dependencies are unchanged. Neither original RED packet is relabeled.

Independent raw XML/collection reconciliation verifies originalLinux3460 equals the first actual collection and Windows2862 equals the restricted48-module set. Actual origins/pins are17prod+5aux/91,15prod+5aux/68, and17prod+2aux/20 targeted. Linux uses CPython3.14.8/UID1000, Windows3.14.6, Hypothesis500. Both Linux raw owned inspect/cleanup packets prove actual image, owner, command, networknone, repoRO, expected tmpfs, stopped/noOOM/PID0 and exactID cleanup0; originalExit1 and targetExit0 stay separate. Target has only the expected repo/evidence/site mounts and unchanged exact site bytes.

All11 source/16 test files still match frozen candidates. All926 canonical CURRENT files matched freeze74aace at **2026-10-20T01:46:50.073670+00:00**, before rootHF release; observation520ea510. This is not an ongoing identity claim after root documentation edits. Source/test27 were separately rehashed at final review write. Root evidence90a191 and every referenced raw proof hash were independently read.

Wholeold `test_market_entry.py` and the WindowsVault node remain explicit unverified platform debt. Initial failed precollection/collection attempts receive zero PASS credit. TLS verification and store/platform code were not patched or stubbed. Complete source publication/ENTRY authority,69+P compiler, durable/dispatch and aggregate lifetimes are outside acceptance.

Exact prior review is retained at `runtime-clock-hooks-review-history/preruntime-91d56ef2/` JSON91d56ef2/MDdcf4eba9. Root executed reviewed reader a917 once; reviewer executed no product/test/Docker/proof reader. Earlier design/source/test findings and raw static history remain in the living JSON.
