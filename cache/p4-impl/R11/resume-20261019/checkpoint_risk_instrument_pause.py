"""Save the actual completed component and the user's explicit temporary pause."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
runtime_path = HERE / "risk-instrument-root-runtime-evidence.json"
assert sha(runtime_path.read_bytes()) == "113e67b3cda7dfcb1d68ebbd409049e15606ff9a25e93e915a3cd8e1c0a3143d"
runtime = json.loads(runtime_path.read_bytes())
assert runtime["legs"]["windows"]["passed"] == 291
assert runtime["legs"]["linux"]["passed"] == 296
freeze_path = Path(runtime["freeze"]["path"])
assert sha(freeze_path.read_bytes()) == runtime["freeze"]["sha256"]
freeze = json.loads(freeze_path.read_bytes())
assert all(sha((ROOT / name).read_bytes()) == digest for name, digest in freeze["canonical_hashes_before"].items())
assert len(freeze["canonical_hashes_before"]) == 941
hf = ROOT / "docs/HANDOFF.md"
answers = ROOT / "docs/spec/readme-answers.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before, answers_before, old_updater = hf.read_bytes(), answers.read_bytes(), updater.read_bytes()
memory = json.loads((HERE / "shared-memory-inplace-risk-instrument-source-implementation-wip.json").read_bytes())
assert sha(old_updater) == memory["updater_sha256"]
folder = HERE / "risk-instrument-user-pause-checkpoint-before"
folder.mkdir(exist_ok=False)
for name, raw in (("HANDOFF.md", before), ("readme-answers.md", answers_before), ("update_memory.py", old_updater)):
    (folder / name).write_bytes(raw)
now = datetime.now(UTC).isoformat()
note = f"""- USER-REQUESTED TEMPORARY PAUSE {now}; win-naji/main/Codex01a15413; SAME P4/R11 claim.
  User said "اوقف مؤقتا" after actual finite native risk-source checks completed.
  All agents interrupted; no more feature/maintenance work is authorized while
  paused. Only this handoff/decision/SAME-memory/finished-code commit and SYNC
  bookkeeping follows. No routerdeploy/newLIVE authority.
  FINISHED source4+newtest1: domainff22f47d/risked9fce77/admin5f97367a/
  clientf0ae1e86/test4f74560e. Actual FIRST Windows291PASS20.39s and Linux296PASS
  86.31s, zeroFAIL/ERROR/SKIP/DESELECT. Shared291 exact+5 declared Linuxarch;
  newmodule59 actualcases. Root raw reader113e67b3 proves all941 before/after/
  current exact BEFORE this late HF/decision edit;935 protected base inputs,
  53/55 external pins,32 actual source origins+8 actual imported AUX. Linux
  fixedb04/UID1000/ROrepo/PTH/networknone/Cmd/mount/state/PID0/noOOM/exit0 and
  exact owned-container cleanup verified. No functional reruns needed for
  these unchanged five files. Isolated statics root9cc8787a/native3786f019/
  test38db1869 GREEN; genuine first static REDs/preimages retained. Whole old
  ASTs/114 other old function bytes and original publication-lock block exact;
  all9 flat-genesis inputs unchanged. Peer6176ea6d/root0120b68e/helperse3effb14
  closed finite source/helper review. Frozen51aefd0d receipt8758960f.
  Actual packets: risk-instrument-windows-a4e4e1b2931b4585b6f956d0dac62570 and
  risk-instrument-import-recheck-linux-9a3d4d44deb148db85f7b7c8dfbd2197.
  IMPORTANT UNFINISHED CONTINUITY DEBT: scanner matches the ending sk-prefix
  INSIDE benign risk-instrument filenames/schema identifiers. Explicit bounded
  diagnosis4a8e9026 proves10 false hits/6 selected cache blobs absent at local
  origin/sync-state; SAME2 notes were exact/not missing. Do not claim complete
  publication. No filter change/allowlist/bypass was made. Code5 is committed
  with this pause; normalSYNC must publish clean main. Some ignored evidence
  remains local until the bounded scanner repair is claimed/tested after resume.
  EXACT NEXT on explicit user resume: read this pause +same existing Claude
  notes, inspect final sync/HEAD and any partial cache-only claim/publication
  helpers; do NOT execute unreviewed partial helpers. Claim necessary SAME-task
  continuity repair in existing sync workboard row (no other ACTIVE owner was
  found), commit/SYNC/rootadopt BEFORE editing scripts/sync_state.py and existing
  tests/unit/scaffold/test_sync_state.py. Proposed fixed ASCII-token left
  boundary ONLY for OpenAI prefix; keep all other patterns/assignment/encoded
  scanning, test real standalone-key positives plus benign filename/schema
  negatives and hermetic actual cache/SAME-memory continuity. After GREEN,
  normalSYNC then selective exact publication of risk source/evidence/SAME2;
  only then continue R11 original-config/guard/full-source integration.
  Current risk custody is HISTORICAL HOST_UTC_UNMAPPED, not a current InstrumentSource.
  QualityUTC/effectivefees-config/guard/lifecycle/full69incl18P/preludes/compiler/
  mandatoryENTRY/recheck/durability/fullR11gate+mutations remain unfinished.
  Earlier179-item audit113PARTIAL/57planned/9missing/0wholeaccepted is historical;
  no blanket implementation claim. Existing shared Claude files only; no new
  provider memory/checkout/branch/task lane. Remain PAUSED until user resumes.

"""
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "ACTIVE SAME R11 nativeRiskInstrument4source/1newtest implemented/unverified; root2staticsGREEN, native2/test1 review+statics repairs active, no functionalrunyet; sameRoot/noENTRY/fullR11acceptance."
new = "NativeRiskInstrument4source/1newtest finiteGREEN291Win/296Linux/root113e; USER-PAUSED2026-10-20, cachepublication pending scannerfalsepositive repair4a8e; sameRoot/noENTRY/fullR11acceptance."
assert text.count(old) == text.count("ACTIVE R11:") == 1
text = text.replace(old, new, 1).replace("ACTIVE R11:", "PAUSED by user 2026-10-20; SAME R11:", 1)
decision = """
## 2026-10-20 — Temporarily pause the same work

User: "اوقف مؤقتا". Pause the SAME unfinished project and current P4/R11
claim now; this supersedes the earlier continue-until-usage-limit instruction
until an explicit resume. Stop delegated work. Save completed code and actual
results, unfinished work, exact next step, blockers and existing shared memory;
commit and run the existing synchronizer before yielding. No further feature
or maintenance implementation while paused. Native risk-source focused checks
had already completed (Windows291/Linux296); pending scanner false-positive
repair and incomplete evidence publication are recorded honestly in HANDOFF.
This pause changes no product risk limit, phase gate, router deployment or LIVE
authorization and creates no alternate project, memory or task lane.
"""
answer_text = answers_before.decode("utf-8").replace("\r\n", "\n")
assert "## 2026-10-20 — Temporarily pause the same work" not in answer_text
answer_text = answer_text.rstrip() + "\n" + decision
updated = old_updater.decode("utf-8")
point = updated.index("CURRENT ")
updated = updated[:point] + "CURRENT " + now + " USER-REQUESTED TEMPORARY PAUSE; finite291/296 GREEN, publication debt explicit.\n" + note + updated[point:]
assert hf.read_bytes() == before and answers.read_bytes() == answers_before and updater.read_bytes() == old_updater
hf.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
answers.write_bytes(answer_text.replace("\n", "\r\n" if b"\r\n" in answers_before else "\n").encode("utf-8"))
updater.write_bytes(updated.encode("utf-8"))
receipt = {"utc": now, "user_requested_pause": True, "functional_runs_complete_before_pause": True,
           "windows_passed": 291, "linux_passed": 296, "source5_pins": freeze["source_pins"] | freeze["test_pins"],
           "runtime_proof_sha256": sha(runtime_path.read_bytes()), "late_document_changes_only": ["docs/HANDOFF.md", "docs/spec/readme-answers.md"],
           "next": "claim and test bounded synchronizer token-boundary repair, then exact selective publication; no implementation while paused",
           "requires": "same-existing-memory update, finished-code+docs commit, normal sync; report any incomplete publication honestly"}
with (HERE / "risk-instrument-user-pause-checkpoint.json").open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps({"paused": True, "finished_source_paths": 5, "windows": 291, "linux": 296, "publication_debt": True}))
