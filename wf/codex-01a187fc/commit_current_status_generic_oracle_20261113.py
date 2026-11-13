from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-companion-generic-oracle-v1"
name = "tests/safebox/attestd/test_current_account_status_protocol.py"
raw = (W / name).read_bytes()
assert hashlib.sha256(raw).hexdigest() == "1d29c5823ce759c78d2bdc795e79c6a2d2af085ed2ea1f34894db517e58345aa"
proof = json.loads((E / "SOURCE_PROOF.json").read_bytes())
assert proof["whole_byte_inverse_exact"] and all(r["exit"] == 0 for r in proof["static"])
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
text = old.decode("utf-8")
start = text.index("ROOT CLAIM BEFORE EDIT precise companionoldtest1 ")
end = text.index("SerializedMF319 needs ", start)
text = text[:start] + (
    "ROOTcompanionoldtest1 APPLIED: test_current_account_status_protocol.py source1d29c582 "
    "nowchecks exact AccountStatusRequestV2 dispatch/value, samefirstprefix V1refusal/allgoldens/other43cases "
    "byteASTfixed, wholeinverse restores34006c66. Exact44case literalAST preflight andRuff/format1PASS; "
    "Mypy/runtimeUNRUN beforefullpairedfreeze, no fabricatedoldRED/nativeauthority. Claim2986 beforeedit retained; "
) + text[end:]
before_row = "Root claims precisecompanionoldtest1 beforeedit: firstgenericV2oracle+description/name/unusedimportonly, V1/allgoldens/other43fixed."
assert text.count(before_row) == 1
text = text.replace(before_row, "Rootcompanionoldtest1source1d29 applied/Ruff-formatPASS/44literalcases/wholeinverse34006, V1/goldens/other43fixed, Mypy-runtimeUNRUN.", 1)
before_summary = "مع تصحيح ضابط قديم كان يفترض أن المسار غير مربوط."
assert text.count(before_summary) == 1
text = text.replace(before_summary, "وحُفظ تصحيح الضابط القديم ليطابق الربط الجديد مع إبقاء ضوابط الرفض السابقة؛ تشغيله الفعلي باقٍ.", 1)
assert hf.read_bytes() == old
tmp = hf.with_name(hf.name + ".root-cas-tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert hf.read_bytes() == old
os.replace(tmp, hf)
ledger = W / "docs/spec/mistakes-ledger.md"
ledger_text = ledger.read_text(encoding="utf-8")
title = "### 2026-11-13 Codex / Phase6: intentional routing invalidates an old UNHOOKED oracle"
assert title not in ledger_text
ledger.write_text(ledger_text.rstrip() + "\n\n" + title + "\n\n"
    "The old DATA-only first case required generic decode_request(V2) to refuse while its dedicated V2 codec "
    "round-tripped. The paired c70 implementation now intentionally connects that exact generic family. "
    "Root claimed the necessary one-case companion in2986 before editing: exact typed V2 return and value "
    "replace only that terminal UNHOOKED expectation; module description/name and the now-unused exception "
    "import follow the same change. Original V1 refusal, first-case prefix, all goldens and the other43 cases "
    "remain exact. Whole-byte inverse restores34006c66; source1d29 has Ruff/format PASS and44 literal cases. "
    "No old runtime failure was manufactured or required; Mypy, actual paired execution and acceptance remain "
    "UNRUN. MF FILE hash update is serialized with final source/newtests; old DATA8907 evidence stays tied to "
    "its original unhooked source. Evidence root-companion-generic-oracle-v1.\n", encoding="utf-8", newline="\n")
assert (W / name).read_bytes() == raw
names = [name, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"]
subprocess.run(["git", "add", "--", *names], cwd=W, check=True)
assert set(subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).decode().splitlines()) == set(names)
subprocess.run(["git", "commit", "-m", "test: align current STATUS dispatch oracle with its paired route"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"], cwd=W, check=True)
assert subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/codex/p6-current-status-startup"], cwd=W).decode().split()[0] == head
(E / "SOURCE_COMMIT.json").write_text(json.dumps({"head": head, "path": name, "sha256": hashlib.sha256(raw).hexdigest(),
    "remote_verified": True, "scope": "COMPANION_SOURCE_ONLY_NO_ACCEPTANCE"}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(head)
