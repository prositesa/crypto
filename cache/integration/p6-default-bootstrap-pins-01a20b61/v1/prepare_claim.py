"""Host metadata and durable claim only; no product import or test."""

import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"
A = Path(__file__).resolve().parent
HEAD = "f810e5d87ca8e3f14d69872876eb8dbadb3a2df3"
P = "scripts/linux_default_ca_control.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert git("rev-parse", "HEAD").decode().strip() == HEAD
assert not git("status", "--porcelain")
build = C / ".cache/integration/p6-sbox-build-5f05-01a20b61"
delivery = build / "DELIVERY.json"
assert digest(delivery) == "41c63dee39491165956f2dc5857470211396dd2d156ef1f2ef8ff8c015461f77"
receipt = json.loads(delivery.read_bytes())
assert receipt["build_source_head"] == "5f0516f2bd49c1e775f061e79847f0d28a5b5899"
refs = receipt["artifacts"]
assert refs["trader_safebox_bootstrap-0-py3-none-any.whl"]["sha256"] == "67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647"
assert refs["source.json"]["sha256"] == "04581cec17006a2312624c2390ec5c0de6e958c9f9c5e28e5455f4da3bc02dbb"
assert refs["safebox.lock"]["sha256"] == "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d"
for name in ("trader_safebox_bootstrap-0-py3-none-any.whl", "source.json", "safebox.lock"):
    assert (build / name).is_file()
    assert (build / name).stat().st_size == refs[name]["size"]
app = build / "applicability-f810/APPLICABILITY.json"
assert digest(app) == "b4f1c399c0c19cd56c8db192497d947557ba6deda541aad87e9aeaedcdbf208f"
assert json.loads(app.read_bytes())["matched_previously_SHA256_verified_git_objects"] == 174
before = (W / P).read_bytes()
assert before == git("show", f"{HEAD}:{P}")
(A / "before.py").write_bytes(before)
proof = {
    "head": HEAD,
    "path": P,
    "before_sha256": hashlib.sha256(before).hexdigest(),
    "build_delivery_sha256": digest(delivery),
    "applicability174_reference": str(app),
    "applicability174_sha256": digest(app),
    "build_payload_not_reread_or_rehashed": True,
    "tracked_source_edits_before_claim": 0,
    "scope": "Three ASCII literals only: wheel pin, source.json pin, fixed build directory",
    "old_refusal_SOURCE_DIFFERS_preserved": True,
}
(A / "CLAIM-INPUT-PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
hf = W / "docs/HANDOFF.md"
row = ("- **P6 DEFAULT BOOTSTRAP THREE-LITERAL CLAIM, 2026-11-25 / Codex p6_native_courier, session01a20b61, win-naji:** Exclusive bounded writer ONLY scripts/linux_default_ca_control.py on NEW codex/p6-default-bootstrap-pins-01a20b61 from clean f810. Parent delegated wheel/source pins and fixed cache directory to existing public build5f05; lock pin, every other AST/guard/default180/profile/productionNone held. Existing helper still names old2861 artifacts, so its real source-census guard would reject four changed package files; fix references rather than bypass validation or rebuild. Metadata receipt41c63/applicabilityb4f1 and CLAIM-INPUT-PROOF in p6-default-bootstrap-pins-01a20b61/v1 prove inputs without payload reread. Commit/push/terminal normal sync BEFORE source; actual static1 and SAME review follow. No Gate/other source lease, runtime/native/phase/deploy acceptance.\n\n").encode()
hf.write_bytes(row + hf.read_bytes())
print(json.dumps(proof))
