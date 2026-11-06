from pathlib import Path
import hashlib
import json

ROOT = Path("C:/Users/NSDAA/CRYPTO")
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
before = MEMORY.read_bytes()
old = before.decode("utf-8")
marker = "Historical checkpoint follows; newer HANDOFF/source wins."
assert old.count(marker) == 1
tail = old[old.index(marker):]
pin = hashlib.sha256(before).hexdigest()
backup = ROOT / ".cache/continuation-20261024/shared-memory-current-20261106"
backup.mkdir(exist_ok=True)
saved = backup / ("project_pr-workflow-before-" + pin + ".md")
if saved.exists():
    assert saved.read_bytes() == before
else:
    saved.write_bytes(before)
front = """# PR workflow and current claims

CURRENT 2026-11-06 — Root Codex01a187fc / win-naji.

Continue until Phases 5 and 6 are fully accepted, then later phases in order. Both phases remain OPEN. Current Now and work-board rows in docs/HANDOFF.md override historical notes. Reuse passed checks; preserve RED and unknown results. Never shut down, restart or sleep the laptop.

- The canonical project, cache and this shared memory stay in C:/Users/NSDAA/CRYPTO and the existing Claude memory mapping. Claimed disjoint task branches are allowed; no new provider memory or active project copy.
- Read the other assistant's last three messages with the safe existing cross-memory recipe. Never copy transcripts or open credential files. Root writes readable English HANDOFF and plain colloquial Arabic to the user (117100d68).
- New user decisions5f4fbc4ed/7e713941e: Claude owns DB_WRITE_FAILED diagnosis/repair, then integration trains of scope-complete Codex PRs after Root's per-PR exact-head ACK. Claude never pushes to Codex branches. Root supplies readiness/dependency order and keeps active E17/SI9/order-machine/P6 source work. Do not replay whole gates that failed only on the known database class.
- Claude also owns B2 then B3 on claude/p5-bybit-b2. Root does not edit Bybit recon_reads.py, user_stream.py or key_reads.py. MV23 remains with Root.
- Root59698a8f7 claims UID's read-only PR readiness audit before dispatch. No blanket merge ACK exists. Actual scope, integrated review, current input qualification, whole train gates and verified merge identity remain mandatory.
- Claude train3 is verified MERGED on GitHub: PR126/112/123/120. Main non-doc source equals gated4bdc6ba4b. FullR4 A/B49043 plus one approved skip each; router3564. Earlier RED runs remain preserved. These are component merges, not full Phase5 acceptance.
- H5 PR133 current catalogue407: RUN220, IN_SUITE78, UNKNOWN108, EQUIVALENT1. M5-34 is UNKNOWN; NEW-E12-CF-01 is separate. The metadata-only remedy is adopted. ARM receipt records752 passes/removal, but exact source/ZIP qualification remains limited (head unknown/no retained manifest or ZIP). Do not replay or upgrade it.
- P0 was formally accepted in8638579d7 and cleaned once inb4b170161. PA-1 is selected. Retained image/receipts are evidence; no final product image was deployed. Measured cross-container peerPID0 does not waive local Root positivePID/start/ns checks. Never repeat P0 without a concrete changed concern.
- PR134 source20fae264a is frozen and author E11 stopped. Same integrated V1+V2 reviewe5ccc84b and Root's peer579fb38f purpose/cleanup review are closed with no blocking findings. SIGN-CELL-01 is source-remedied pending native: keep the same sign cell occupied until actual audited postcommit retirement. Clean known-busy refusal cannot poison same-order reconciliation. Old bounded passes are not V2 passes.
- PR134 next: current-main input qualification, first changed/affected V2 controls and a reviewed closed five-case native Root peer driver. Real Guard/Core1001/Clock/factory/whole gates remain open. Root active source continuation is separate from Claude's integration trains.
- PR135 is frozen DRAFT: sourced33b1098d5, docsab5c13aaaa, readyc8d5f92e. E11 owns ONE nonauthor integrated review under88a4159f4. Native import tests are unrun. It copies/authenticates exact ciphertext; it does not create DB, binding, pins, STATE or normal startup.
- UID's next-init preflight0a82ffb2 confirms genuine gaps: native Root0400 pins/key provenance, immutable state_id, literal first ledger event and genuine initial SBox slot authority. Signed export/Brain receivers cannot bootstrap that authority. Root must settle a concrete contract before new source; no version0/caller flag/permanently unavailable unused factory.
- PR131 actual installed maintenance Role x86 passed af418182 on source3ea896b7/full2354ZIP78864aba. Actual Root0→1010, caps0, NNP1, empty groups, valid init refusal and physical stop/reap/endpoint retirement were observed. No init/slot/ARM IMAGE or phase acceptance follows. FD3 CLOEXEC and strict Groups whitespace fixture corrections preserve original failures/oracles.
- Official installed-role ARM control is still NOT READY. P6 agent's four feature paths plus five specifically claimed current-main conflict paths are owned under88a4159f4. All18 conflict stages are preserved. Keep original shared lock,180s lifetime and separate2s cleanup containment. A new-purpose-only Root uncertainty marker remains until actual ECHILD and owned-prefix retirement; unknown cleanup stays BUSY.
- After final current-main/Role source integration, Root produces one fresh pure SafeBox wheel/census packet for actual new inputs. Never relabel oldfda22/633d current after sbx/MF changes. Reuse unchanged locked ARM4; no download/native4 repetition.
- PR136 DRAFT/no-auto-merge holds Finding31 source/input work. Source9b4325a67: first44 new/affected x86 tests passed with source/archive identity held and own containers gone. Actual full2354 Git source and retained ARM4 produce28 context files/27 COPY entries; six tamper/extra/link inputs refused. One source reviewcb5f837b is closed.
- Finding31 remains OPEN for current dependency qualification and native ARM IMAGE. PR135 adds safebox_state.py, making21 router inputs/29 context files; old20/28 evidence is not acceptance of that future input. The new Root census was parsed, not executed, by ordinary unit tests. Its native acceptance is still required.
- Evidence lives under existing .cache/p6-full-closure paths. Current key packets: image-input-identity-20261106/V2_TERMINAL_QUALIFICATION.json; p5-native-order-machine-20261106/source-ready-v2; authenticated-init-producer-audit-20261106; official-arm-proposal-v1/source-v1/current-main-integration.
- Existing PR48, PR106, PR127, PR129, PR130 and older E17 source/results remain in HANDOFF. Preserve their exact failure and verification debt; old memory is not a new cause or a request to replay accepted checks. Real production Clock/factory/Root/slot wiring, whole acceptance, verified merges and release/deployment remain open.
- Router tests use only the official native trader-test runner and one shared lock. No product-container tests or laptop ARM emulation. Router files deploy only through sync_state.py deploy; manual RouterOS acts, credentials/signins, paid requests and GO LIVE stay with the user.
- User delegated deployment and final phase approval in e3cb08c3c only after all source/gates/review/release requirements close. This is no gate or LIVE waiver. Original Docker hostwide maximum6 remains.
- Last completed manual sync60421 exited0 on an older main checkpoint: no conflicts,4860 up/0 down, but18444 deletions refused and filtered state skipped. Do not allow deletions/break locks or claim all newer cache/memory is mirrored. Direct Git pushes are verified; current sync status may be pending.

Previous detailed current notes were preserved byte for byte in the canonical cache before this readable update. HANDOFF remains the active work board.

"""
assert MEMORY.read_bytes() == before, "Shared memory changed during preparation"
MEMORY.write_bytes((front + tail).encode("utf-8"))
record = {
    "before_sha256": pin, "after_sha256": hashlib.sha256(MEMORY.read_bytes()).hexdigest(),
    "backup": str(saved), "historical_tail_unchanged": MEMORY.read_text(encoding="utf-8").split(marker, 1)[1] == old.split(marker, 1)[1],
    "no_transcript_or_credentials_read": True,
}
(backup / "READABLE_CURRENT_RECORD.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record), flush=True)
