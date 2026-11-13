"""Independent source-delta review, then preserve the four-file Core candidate."""
from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-brain-private-view"
B = R / ".cache/p6-full-closure/early-portal-20261113"
E = B / "core-private-projection-author-v1/checkpoint-004"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "CHECKPOINT.json"
assert sha(checkpoint.read_bytes()) == "e6eee2ce19b5a847af85ca0d029be0cf5c8ac020bf0f510d1f5e9071a672749c"
packet = json.loads(checkpoint.read_bytes())
prior_review = B / "core-private-projection-review-v1/INDEPENDENT_SOURCE_REVIEW.json"
assert sha(prior_review.read_bytes()) == packet["integrated_open3_review_sha256"]
static = B / "core-private-projection-author-v1/integrated-review-fixes-static-001/RESULT.json"
assert sha(static.read_bytes()) == packet["static_changed2_receipt_sha256"]
files = packet["files"]
old = {}
current = {}
for name, row in files.items():
    raw = (W / name).read_bytes()
    assert sha(raw) == row["sha256"] and len(raw) == row["bytes"], name
    current[name] = raw
    old[name] = subprocess.check_output(["git", "show", "5903dc2875cde53303c5114322c3e1ebbd415ea2:" + name], cwd=W)

service = "src/trader/sys/service/brain_portal_view.py"
test = "tests/unit/service/test_brain_portal_view.py"
domain = "src/trader_domain/brain_portal_view.py"
domain_test = "tests/unit/domain/test_brain_portal_view.py"
assert current[domain] == old[domain] and current[domain_test] == old[domain_test]
before = old[service].decode("utf-8")
after = current[service].decode("utf-8")
replacements = [
    (
        "_ABSENT: Final = object()\n",
        "_ABSENT: Final = object()\n_KNOWN_SOURCE_REFUSALS: Final = (\n    OSError,\n    JournalBrokenError,\n    SettingsRefusedError,\n    RuntimeRefusedError,\n    ValueError,\n    TypeError,\n)\n",
    ),
    (
        '        (AccountBook, ("of", "accounts", "account", "current", "waiting", "_at", "digest")),\n',
        '        (\n            AccountBook,\n            ("__init__", "of", "accounts", "account", "current", "waiting", "_at", "digest"),\n        ),\n',
    ),
    (
        '            self._clock_operation = _ClockOperation.of(self._clock)\n            signin: object = runtime.signin_view\n',
        '            self._clock_operation = _ClockOperation.of(self._clock)\n            for definition in _DEFINITIONS:\n                definition.check()\n            signin: object = runtime.signin_view\n',
    ),
    (
        "        except (OSError, JournalBrokenError, SettingsRefusedError, ValueError, TypeError):\n",
        "        except _KNOWN_SOURCE_REFUSALS:\n",
    ),
    (
        "            except (PrivateProjectionRefusedError, SettingsRefusedError, JournalBrokenError):\n",
        "            except _KNOWN_SOURCE_REFUSALS:\n",
    ),
    (
        "        except (\n            OSError,\n            JournalBrokenError,\n            SettingsRefusedError,\n            RuntimeRefusedError,\n            ValueError,\n            TypeError,\n        ):\n",
        "        except _KNOWN_SOURCE_REFUSALS:\n",
    ),
]
expected = before
for original, changed in replacements:
    assert expected.count(original) == 1, original
    expected = expected.replace(original, changed, 1)
assert expected.encode("utf-8") == current[service]
assert current[test].startswith(old[test])
trees = {name: ast.parse(raw.decode("utf-8")) for name, raw in current.items()}
new_tests = trees[test].body[len(ast.parse(old[test].decode("utf-8")).body):]
assert [node.name for node in new_tests] == [
    "test_constructor_refuses_returned_boundmethod_properties_before_getter_call",
    "test_original_account_book_constructor_is_checked_before_actual_read",
    "test_original_signin_primary_survives_actual_postcheck_path_failure",
]
assert sum(row["literal_cases"] for row in packet["selectors"]) == 90
for tree in trees.values():
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "parametrize":
            arg = call.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert "request" not in {value.strip() for value in arg.value.split(",")}
assert "class PrivateProjectionRefusedError(ValueError)" in current[domain].decode("utf-8")
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {
    "status": "CLOSED0_SOURCE_DELTA_REVIEW_ONLY",
    "reviewer": "Root01a1d35d-6f16, source author is /root/p6_transport_continuation",
    "reviewed_utc": utc,
    "checkpoint_sha256": sha(checkpoint.read_bytes()),
    "prior_integrated_source_review_sha256": sha(prior_review.read_bytes()),
    "source": files,
    "whole_old5903_service_byte_inverse_exact": True,
    "domain2_bytes_exact": True,
    "old21_service_test_byte_prefix_and_AST_exact": True,
    "dispositions": [
        {"id": "COREVIEW-01", "result": "CLOSED_SOURCE_ONLY", "reason": "One explicit known refusal tuple includes real OSError during postcheck; fixed note added to retained actual primary and bare raise preserves it. Unexpected RuntimeError remains outside outer redaction tuple. New real-path-rename and unchanged-path controls restore profile/path then read healthy before identity/note oracles."},
        {"id": "COREVIEW-02", "result": "CLOSED_SOURCE_ONLY", "reason": "Exact retained definition loop precedes dynamic signin_view/files.check resolution; two returned-original-boundmethod property controls assert no getter call and restored same-owner healthy construction."},
        {"id": "COREVIEW-03", "result": "CLOSED_SOURCE_ONLY", "reason": "Direct AccountBook.__init__ is retained in original definition table before AccountBook.of use. New forwarding-original-ctor control requires refusal before substituted call and restored same-owner healthy read."},
    ],
    "runtime": "ALL90_UNRUN; no measured failure or cure",
    "remaining": [
        "Current pregate then first healthy2, causal5 and actual affected qualification",
        "Unhooked Admin/private wire/portal UID1002/HTTP/metadata/current capability/default integration",
        "Actual native acceptance, final train, whole gates, integrated runtime review, verified merges and release",
    ],
}
review_path = E / "ROOT_INDEPENDENT_DELTA_REVIEW.json"
assert not review_path.exists()
review_path.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8", newline="\n")
review_sha = sha(review_path.read_bytes())
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: Coreprivate PR186 same4 batchrepair frozene6eee2ce; "
    f"Root nonauthor delta source review{review_sha} CLOSED0_SOURCE_ONLY against integrated675eOPEN3. "
    "Exactwhole5903service inverse/domain2bytes/old21testprefix+AST retained. Shared expectedsource refusal includesOSError preserving actualunexpectedprimary+fixednote, exactdefinitions beforeconstructor delegates, directAccountBook.__init__ pinned. "
    "New5 genuine returned-boundmethod/no-call/forwardingBookctor/realrenameprimary controls added; changed2staticPASS e4700759/domain2static47fcreused. All90UNRUN, componentUNHOOKED. "
    "Root currentPG then healthyconstructor/read/codec FIRST2 before causal5/broadscope; no native/wholephase acceptance. "
    "AUTO02tests-onlyed005/7ba6 PG GREEN4/2495, new1 actualrunning23815 beforeproductrepair; productd477/old24held. "
    "Devicecc5 formalFULL6running52260; Pair4sourceauthorRUNNING/release9a61. OriginalR2handover284e remainsP5-owned/windowheld. "
    "Current sync41231 LOCK_HELD exit1; savedROOT_SYNC_LOCK_HELD_CURRENT_20261113, no lockmutation, completeignoredcachemirrorUNCONFIRMED."
)
summary = "- حُفظ إصلاح ملاحظات القراءة الخاصة الثلاث بعد مراجعة مصدرية مستقلة ناجحة؛ يبدأ التحقق بضابطي الإنشاء والقراءة والترميز. تشغيل بقية الحالات والربط والقبول الكامل باقٍ؛ متطلبات٦ الأخرى مستمرة."
rule = (
    "- Check retained direct constructor and delegate definitions before resolving native getters. "
    "Use one explicit known-source-refusal set at constructor, read and failure postcheck boundaries; "
    "a secondary expected IO refusal must preserve the original unexpected primary and add only a fixed note.\n\n"
)
for root, branch in [(W, "codex/p6-brain-private-view"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    names = ["docs/HANDOFF.md"]
    originals = {name: (root / name).read_bytes() for name in names}
    text = originals[names[0]].decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    parts = [
        part for part in text.split("\n\n")
        if not (part.startswith("ANSWER 2026-11-13") and "DRAFT PR186 Coreprivate4 frozen3fd9dc60" in part)
    ]
    text = "\n\n".join(parts).replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    matches = [i for i, line in enumerate(lines) if line.startswith("| P6 Core private account and sign-in projection |")]
    assert len(matches) == 1
    cells = lines[matches[0]].split("|")
    cells[3] = f" Batchrepaire6ee/static2PASS e470; exactold85/new5=90UNRUN. RootdeltaIR{review_sha[:8]}CLOSED0 sourceonly/675e preserved. CurrentPG thenhealthy2/causal5/affectedNEXT. UNHOOKEDwire/native/metadata/default/full6OPEN. "
    lines[matches[0]] = "|".join(cells)
    texts = {names[0]: ("\n".join(lines) + "\n").replace(arabic, arabic + "\n" + summary + "\n", 1)}
    if root == W:
        for name in ["AGENTS.md", "docs/spec/mistakes-ledger.md"]:
            names.append(name)
            originals[name] = (root / name).read_bytes()
            texts[name] = originals[name].decode("utf-8").replace("\r\n", "\n")
        stop = "## 5. Before you stop (or when a usage limit is near)"
        assert texts["AGENTS.md"].count(stop) == 1 and rule not in texts["AGENTS.md"]
        texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
        texts["docs/spec/mistakes-ledger.md"] += (
            "\n\n### 2026-11-13 Root / Phase6: private read construction and dual source errors\n\n"
            "Integrated source review675e found three real source conditions before any of85 cases ran: dynamic native delegates resolved before retained definition checks, omitted direct AccountBook constructor, and actual primary RuntimeError masked by expected OSError in postcheck. Frozen e6eee2ce makes only the bounded corrections and appends five genuine controls while old85 stay exact. Changed2 static e470 pass and Root nonauthor delta review closes the exact3 source findings; all90 runtime UNRUN here. No invented RED-to-GREEN cure. Firsthealthy2 precede broad qualification; Admin/wire/native/HTTP/default/current identity collection remain unhooked and Phase6 OPEN.\n"
        )
    for name in names:
        path = root / name
        temporary = path.with_name("." + path.name + ".corebatch.tmp")
        assert not temporary.exists()
        temporary.write_text(texts[name], encoding="utf-8", newline="\n")
        assert path.read_bytes() == originals[name]
        os.replace(temporary, path)
    staged = [service, test, *names] if root == W else names
    subprocess.run(["git", "add", "--", *staged], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Preserve original private-read failures and validate native constructors before use"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    if root == W:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        freeze = {"head": head, "tree": tree, "count": 2496, "files": files, "runtime": "ALL90_UNRUN", "independent_delta_review_sha256": review_sha}
        (E / "ROOT_SOURCE_FREEZE.json").write_text(json.dumps(freeze, indent=2) + "\n", encoding="utf-8", newline="\n")
        (E / "FIRST_HEALTHY2_SELECTORS.json").write_text(json.dumps(packet["first_healthy2_selectors_unchanged"], indent=2) + "\n", encoding="utf-8", newline="\n")
        print("CORE_BATCH_SOURCE_FREEZE", head, tree, review_sha, flush=True)
print("CORE_BATCH_REVIEW_AND_FIX_RECORDED")
