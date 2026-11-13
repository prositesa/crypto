"""Preserve the frozen four-file private view; no product module execution."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-brain-private-view"
E = R / ".cache/p6-full-closure/early-portal-20261113/core-private-projection-author-v1/checkpoint-003"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((E / "CHECKPOINT.json").read_bytes()) == "3fd9dc60decf5ab45546f77b5cc019cb58bc3de4daa17d099581e779c0cb465f"
files = {
    "src/trader_domain/brain_portal_view.py": "7bb3742e8c32c7443bc44f388ce56158002d5d061b12943967e4ead8f8bb9ea0",
    "src/trader/sys/service/brain_portal_view.py": "56e6e70374613bd6ada250adc78d91414211b7ea4f4f2bc6cabb3c2640cc6376",
    "tests/unit/service/test_brain_portal_view.py": "8b7852782bcaee9c1a1901cec762500b70118ad7eba9ad669adacc77112153e3",
    "tests/unit/domain/test_brain_portal_view.py": "d5990ec1168596aa733087f0af5ba2ec7d0080a3897d1d3bfb27df004a8ff160",
}
for name, pin in files.items():
    assert sha((W / name).read_bytes()) == pin, name
docs = ["AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/HANDOFF.md"]
old = {name: (W / name).read_bytes() for name in docs}
texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in old.items()}
stop = "## 5. Before you stop (or when a usage limit is near)"
now_marker = "## Now (current entries only)\n"
summary = "## ملخص للمستخدم (Arabic summary for the user)\n"
assert texts["AGENTS.md"].count(stop) == 1
assert texts["docs/HANDOFF.md"].count(now_marker) == 1
assert texts["docs/HANDOFF.md"].count(summary) == 1
assert sum(line.startswith("| P6 Core private account and sign-in projection |") for line in texts["docs/HANDOFF.md"].splitlines()) == 1
rule = "- Private display constructors, reads and codecs validate original native owners and defining operations before invoking getters, and actual model fields before serialization. Expose fixed refusals for known IO or validation failures, preserve unknown primary failures, and keep missing identity observation UNKNOWN; activation generation is no identity-generation substitute.\n\n"
assert rule not in texts["AGENTS.md"]
texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
texts["docs/spec/mistakes-ledger.md"] += """

### 2026-11-13 Root / Phase6: private view owner checks and codec validation ordering

The first disjoint Core private display WIP retained source-only findings: availability getter before its operation check, missing field-producing AccountBook._at/ProviderBook.rebuild/_healthy pins, SettingsFile OSError escaping fixed private refusal, and bypass-model serialization warnings before validation. Checkpoint003 fixes original-owner/delegate checks before use, exact known failure redaction, validation before serialization with warnings=error, and preservation of unknown primary identity. All14 preflight interfaces and genuine fixtures stay exact. Staticfour-file Ruff/format/strictMypy pass;64domain+21service85cases ALLUNRUN here. Source fixes are not measured oldRED. Narrowchild service review5ab97 closes onlyits3conditions; integrated4review and actualhealthyconstructor/read/codec first2 remain open. Component UNHOOKED: no wire/HTTP/factory/actualUID/metadata/nativecapability/phase claim. Prior WIPs, static refusals and0e382 pause bytes preserved; requiredP6 scope continued alongside immediate Device repair.
"""
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: DRAFT PR186 Coreprivate4 frozen3fd9dc60/static4PASS47fc/compileAST/selectorssafe, "
    "domain7bb3/service56e6/serviceTest8b78/domainTestd599. All14preflightinterfaces/genuinefixtures byteexact. "
    "Perprovider coherent page/account/settings/model/privatechallenge overactualsameowners; identityUNKNOWN/noactivationgensubstitute/dispatchUNVERIFIED. "
    "Expiredchallenge suppressedwithoutcancel/refresh. Serializer fieldmapvalidatesBEFOREdump/warnings=error; currentgetter/delegates beforeinvoke; fixedknownOSError refusal/unknownprimary retained. "
    "85literalALLUNRUN; healthyfirst2constructor/privatebytes+actualHUMANmodels/accounts readNEXT beforebroad85. "
    "ChildnarrowserviceIR5ab97CLOSED0 onlyits3conditions; full4batchreviewOPEN. ComponentUNHOOKED: wire/settingsrev2/UID1002/pairedHTTPS/SSE/factory/metadata/default notdelivered. "
    "Rootrule/ledgerSAMEcommit; no busyfile/scopeexpansion. Device22PASS/formal6running; AUTO01d477 review/repaired3next/AUTO02queuevisibility conditionaldebt."
)
handoff = texts["docs/HANDOFF.md"].replace(now_marker, now_marker + "\n" + now + "\n", 1)
lines = handoff.splitlines()
for index, line in enumerate(lines):
    if line.startswith("| P6 Core private account and sign-in projection |"):
        cells = line.split("|")
        cells[2] = " Codex01a1d35d-6f16 / sourceauthor / win-naji; DRAFT PR186 "
        cells[3] = " Frozen4candidate3fd9/static4PASS47fc,85literalUNRUN. All14interfaces/fixtures exact; narrowserviceIR5ab97CLOSED0, integrated4review/currentPG/healthyfirst2NEXT. UNHOOKEDwire/HTTP/factory/native/metadata/default/full6OPEN. "
        lines[index] = "|".join(cells)
texts["docs/HANDOFF.md"] = ("\n".join(lines) + "\n").replace(summary, summary + "\n- حُفظ مكوّن القراءة الخاصة بأربعة ملفات وفحوصه الثابتة ناجحة؛٨٥ حالة لم تُشغّل. البداية ضابطان للإنشاء والقراءة والترميز، والربط بالواجهة والتأهيل الأصلي باقٍ.\n", 1)
for name in docs:
    assert (W / name).read_bytes() == old[name]
for name in docs:
    path = W / name
    temporary = path.with_name("." + path.name + ".coreview.tmp")
    assert not temporary.exists()
    temporary.write_text(texts[name], encoding="utf-8", newline="\n")
    assert path.read_bytes() == old[name]
    os.replace(temporary, path)
subprocess.run(["git", "add", "--", *files, *docs], cwd=W, check=True)
subprocess.run(["git", "commit", "-m", "Implement bounded private brain view over original Core owners"], cwd=W, check=True)
subprocess.run(["git", "push", "origin", "codex/p6-brain-private-view"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W, text=True).strip()
count = len(subprocess.check_output(["git", "ls-files", "-z"], cwd=W).split(b"\0")) - 1
assert count == 2496
(E / "ROOT_SOURCE_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": count, "files": files, "component_unhooked": True, "runtime_tests": "UNRUN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("CORE_VIEW_FREEZE", head, tree, count)
