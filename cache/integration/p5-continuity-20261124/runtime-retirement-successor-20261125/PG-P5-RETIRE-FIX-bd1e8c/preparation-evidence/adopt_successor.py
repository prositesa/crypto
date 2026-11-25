"""Adopt only the two byte-exact Root-ACKed repairs after terminal claim sync."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Successor adoption cwd differs")
CLAIM = "22faa91c284a73290fdd08cf667de04310f7af9e"
BASE = "83db567c7114f0ddf8d658543e190df3e8c0b139"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)
if git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain").strip():
    raise RuntimeError("Preserve moved/dirty successor claim")
sync = json.loads((HERE / "start-sync/result.json").read_text())
if "finished" not in sync:
    raise RuntimeError("Normal claim sync is not terminal")
ack = json.loads(Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/runtime-retirement-successor-20261125/root-source-ack.json").read_text())
if ack["root_claim"] != "ef32a68b3dfe222123538398b5a972ba009008a2" or ack["patch_sha256"] != "0df0158e917a75082d8b4c61d2b33d97fc318bd828e21ac5b17ca906a6b86919":
    raise RuntimeError("Expanded Source ACK differs")
pairs = (
    ("src/trader/sys/service/paper_runtime.py", "paper_runtime.py", "2d2c37d41ace3da860ac3caf9cd3f4373e7e3684d9e24349cec5ba92110f6227"),
    ("tests/unit/service/test_native_paper_initial_state.py", "test_native_paper_initial_state.py", "2171ac3931b26bf797424fcc6b2c7660cdb2bf5c7eea1878ab86594eff466362"),
)
bodies = []
for path, candidate, digest in pairs:
    if (ROOT / path).read_bytes() != git("show", BASE + ":" + path):
        raise RuntimeError("Original source differs from actual old-product pin")
    body = (HERE / candidate).read_bytes()
    if hashlib.sha256(body).hexdigest() != digest:
        raise RuntimeError("Approved successor bytes changed")
    bodies.append((path, body))
regression = ROOT / "tests/unit/service/test_native_paper_protection.py"
if hashlib.sha256(regression.read_bytes()).hexdigest() != "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9":
    raise RuntimeError("Actual old-product causal regression changed")
for path, body in bodies:
    (ROOT / path).write_bytes(body)
handoff = ROOT / "docs/HANDOFF.md"
text = handoff.read_text(encoding="utf-8")
marker = "# HANDOFF: current work\n"
if text.count(marker) != 1:
    raise RuntimeError("Expected current board")
row = ("\n- **P5-RUNTIME-PHYSICAL-JOIN-SUCCESSOR-SOURCE-20261125:** Core adopted exact Rootef32 successor0df0158e after authorclaim22faa91c+normal sync terminal: Runtime2d2c37d4 terminal original error awaits existing sole RetainedJob.reap physical join, then propagates on original Task so protection finally can return; unchanged outer full retirement still joins Protection/Source/loans before full retired state. Only initial_state2171ac39 cleanup match chooses BaseExceptionGroup.message for actual locked pytest9.1.1 stringify_exception(include_subexception_msg=False); ordinary str/type/caught.value identity and all teardown held. Actual old328696 RED1/44.27s archiveb713b173 proves error stored/Writer1/physical reaped/full close entered/child1/error not delivered/retirement pending before separate regex mask. Original d9 regression/all8 controls/Store/SystemJournal/observer/5s6s held. Actual current strict static/full officialPG pending; Root alone runs changed causal case and integrated review/native/final gates; no old replay or author runtime, all18 OPEN.\n")
handoff.write_text(text.replace(marker, marker + row, 1), encoding="utf-8", newline="\n")
with (ROOT / "docs/spec/mistakes-ledger.md").open("a", encoding="utf-8", newline="\n") as stream:
    stream.write("\n\n### 2026-11-25 — Join the physical publisher before delivering an error; join children after they can unwind\n\nActual OLD328696 control RED1/44.27s (archiveb713b173) stored its original Writer error and reaped publisher but reached full Protection.close with one pending child/error not delivered/retirement not done. The terminal error observer waited for full Runtime retirement, while that retirement joined its own protection caller. Reuse the single existing RetainedJob.reap owner for physical join before raising the original error; keep full child/loan/Source lifetime and actual retired/debt accounting in original outer retirement. No new owner/flag, cancellation-to-pass or deadline lift. The test is the causal guard; Store/performance changes remain separate.\n\n### 2026-11-25 — Match an exception group using the locked pytest message contract\n\nThe same old RED's real cleanup exposed a second mask: str(BaseExceptionGroup) appends the subexception count, while locked pytest9.1.1 _check_match uses stringify_exception(include_subexception_msg=False), which selects group.message. Expected cleanup regex now chooses only group.message for BaseExceptionGroup, retaining ordinary str(error), pytest.raises(type(error)), caught.value is error and original teardown. Wheel37a86b45 source and original mask are retained, not suppressed; no repeat of the already-proved old cycle is needed.\n")
proof = {"base_old_product": BASE, "claim": CLAIM, "root_ack": ack, "normal_sync_terminal": sync, "paths": {path: hashlib.sha256(body).hexdigest() for path, body in bodies}, "regression_sha256": hashlib.sha256(regression.read_bytes()).hexdigest(), "old_actual_red_archive": "b713b173f02ee20dc39afff7a375edf69a71ccbbd36c2d55f56c604f99af586d", "author_runtime": "UNRUN"}
(HERE / "adoption-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
