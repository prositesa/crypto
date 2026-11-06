import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p6-image-input-identity"
CACHE = ROOT / ".cache/p6-full-closure/image-input-identity-20261106"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
native = json.loads((CACHE / "v2-native-first/RESULT.json").read_text(encoding="utf-8"))
assert native["exit"] == 0 and native["source_worktree_Git_archive_identity_before_and_after"]
assert native["summary"]["steps"]["pytest-A"]["report"]["outcomes"] == {"passed": 44}
assert native["log_sha256"] == sha(CACHE / "v2-native-first/run.log") == "eb6e03bd2fd97f1c521fa1ca7d43399d994c49367958ae38bd94b25e2dc30bf3"
assert native["summary"]["steps"]["snapshot"]["files"] == 2354
assert native["summary"]["steps"]["snapshot"]["skipped"] == 0
host = json.loads((CACHE / "v2-context-first/RESULT.json").read_text(encoding="utf-8"))
assert host["source"] == native["source"] and host["context_files"] == 28
assert host["native_COPY_expected_files"] == 27 and len(host["negative_cases"]) == 6
review = CACHE / "INDEPENDENT_INTEGRATED_SOURCE_REVIEW_UID.json"
assert sha(review) == "cb5f837b8d19074879fdad8d187644ff476b6fe405109e00fa429c79f4c49c5d"
scope = ["scripts/container_checks.py", "tests/unit/deploy/test_container_checks.py"]
pins = json.loads(review.read_text(encoding="utf-8"))["followup_pins"]
assert all(sha(WORK / name) == pins[name] for name in scope)
terminal = {
    "status": "BOUNDED_SOURCE_AND_INPUT_CHECKS_PASSED_FULL_FINDING31_OPEN",
    "source": native["source"], "files": pins,
    "native_result_sha256": sha(CACHE / "v2-native-first/RESULT.json"),
    "native_log_sha256": native["log_sha256"],
    "actual_context_result_sha256": sha(CACHE / "v2-context-first/RESULT.json"),
    "integrated_source_review_sha256": sha(review),
    "actual": "44 new/affected x86 tests passed, no skips or deselections; original source/archive identity held before and after, own containers absent afterward. Host used actual full2354 Git archive and retained locked ARM4 wheels:28 context files,27 COPY census entries; six forged/changed/link inputs refused.",
    "correction_to_pre_native_note": "The new COPY fixture correctly uses actual Dockerfile and public file DATA. The earlier assertion that the ordinary official pytest snapshot omits deploy/router/bootstrap.toml was mistaken. This actual snapshot copied all2354 files with zero skipped; the2353 omission belonged to an older custom Role payload. No native test failed or was replayed for the fixture adjustment. Preserve COPY_FIXTURE_PRE_NATIVE.json as the original record.",
    "limits": "Native tests parse the updated Root probe but do not execute its new native census. Native ARM IMAGE/full controls remain required. PR135 adds safebox_state.py and later dependency qualification is open. Current-main integration, affected architecture/gates, verified merge/release/deployment and full Phases5/6 remain open.",
}
(CACHE / "V2_TERMINAL_QUALIFICATION.json").write_text(json.dumps(terminal, indent=2) + "\n", encoding="utf-8")
text = (
    "Source 9b4325a67 passes the first 44 new/affected Linux x86 tests (log eb6e03bd); no skip or deselection. "
    "All 2354 Git/archive/worktree files remained exact before and after. Own containers are absent afterward. "
    "An actual host context check used the retained four locked ARM wheels and full Git source: 28 context files and 27 COPY entries. "
    "Six forged, changed, extra or hardlinked inputs were refused. The independent integrated source review is closed with no blocking findings (cb5f837b). "
    "The V2 source/input component is delivered, but Finding31 stays OPEN for native ARM IMAGE and current dependency qualification. "
    "The new Root census has not executed on target hardware. PR135 adds safebox_state.py and changes the context to 21 router inputs. "
    "Current-main integration, affected architecture/full gates, merge and deployment remain open. "
    "Correction: ordinary pytest copied all 2354 files with zero skips; an older custom Role payload omitted bootstrap.toml. "
    "The new COPY unit fixture remains explicit public DATA and no native failure/retry occurred for it. "
    "Evidence: .cache/p6-full-closure/image-input-identity-20261106/V2_TERMINAL_QUALIFICATION.json."
)
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
def current(tree):
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, encoding="utf-8").strip()
branch = helper["update"](
    WORK, "9b4325a6747f5cbc7864d879230ec82f219fc55d",
    "docs: record IMAGE V2 focused checks and actual input verification",
    [
        ("- **P6 full image input identity CURRENT", "- **P6 full image input identity CURRENT (Root01a187fc / win-naji; Finding31):** " + text),
        ("| P6 full image input identity |", "| P6 full image input identity | Root01a187fc / UID integrated reviewer / win-naji | Source/input component checked: first x8644 and actual context28/COPY27 with six refusals pass; integrated source review closed. Full Finding31 remains open for current dependencies and native ARM IMAGE. See current Now. |"),
    ],
    "- ROOT فحص الصورة اجتاز ٤٤ اختبارًا، وتجربة ملفات البناء الفعلية رفضت ست حالات تبديل أو نقص. مراجعة الكود أُغلقت؛ فحص صورة ARM على الراوتر وربط التهيئة والنشر والقبول النهائي باقي.",
    cleanup_root_summaries=True,
)
gh = "C:/Program Files/GitHub CLI/gh.exe"
merged = []
for number in (126, 112, 123, 120):
    row = json.loads(subprocess.check_output([gh, "pr", "view", str(number), "--repo", "prositesa/crypto",
        "--json", "number,state,mergedAt,mergeCommit,headRefOid"], encoding="utf-8"))
    assert row["state"] == "MERGED"
    merged.append(row)
(CACHE / "TRAIN3_GITHUB_MERGES_VERIFIED.json").write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
subprocess.run(["git", "diff", "--exit-code", "4bdc6ba4b", "HEAD", "--", ".", ":(exclude)docs/**"], cwd=ROOT, check=True)
coord = (
    "Claude's train3 is verified merged on GitHub: PR126, PR112, PR123 and PR120. "
    "Main's non-doc source still equals the gated 4bdc6ba4b tree. Full R4 passed A/B49043 with the one approved skip each; router3564 passed. "
    "These are bounded component merges. Earlier RED runs remain preserved. "
    "Claude owns the separate DB_WRITE_FAILED whole-process diagnosis and repair under the user's recorded transfer; Root is not running another diagnosis. "
    "He plans train4 with H5 and PR132 after that repair. H5's corrected row metadata is adopted; its ARM752 receipt has an unresolved source/ZIP qualification limit (head unknown). "
    "Root owns the held-sign-cell fix/review in PR134, PR135 import review, official installed-role ARM control and Finding31 image identity. "
    "The old peer839c59ca has open cleanup/liveness findings; the author is correcting them before any native Root run. "
    "Full Phases5/6 remain open. No product deployment, RouterOS command or laptop power action occurred. "
    "Manual sync completed on an older main checkpoint with no conflict, but refused18444 deletions and skipped filtered state; newer cache/memory is not all confirmed mirrored."
)
init = (
    "PR135 is a frozen draft: source d33b1098d5, docs ab5c13aaaa. Its21-path source packet c8d5f92e is ready for independent review; native import tests have not started. "
    "Import preserves the exact ciphertext/format and does not create the DB, pins, STATE or normal startup. "
    "Root's native installed maintenance Role passed separately on x86; ARM installed-role source is still WIP. "
    "UID now takes read-only preflight for the next actual initialization/pins/genesis/state_id/slot producer under this existing SI9 claim. "
    "Revalidate the current plan amendments and current main/import inputs, then propose one concrete source goal and exact disjoint paths. No new source lease or implementation is approved by this preflight claim. "
    "Use the existing NEXT_INITIALIZATION_PRODUCER_PREFLIGHT_E11_20261106.json and ROOT_UID1010_INIT_TECHNICAL_CONTRACT_E11_20261106.json as historical proposals, not implemented authority. "
    "E2's final V2 integrated review has priority when its author freezes. PR135 independent review remains for a nonauthor. "
    "Native import/init/AEAD binding, pins/slot/restore, normal service startup, current gates, merge, release/deployment and final P6 acceptance remain open."
)
main = helper["update"](
    ROOT, current(ROOT), "docs: record current verified merges and IMAGE input checks",
    [
        ("- **P6 full image input identity CURRENT", "- **P6 full image input identity CURRENT (Root01a187fc / win-naji; Finding31):** " + text + " Branch record " + branch + "."),
        ("| P6 full image input identity |", "| P6 full image input identity | Root01a187fc / UID integrated reviewer / win-naji | First x8644 and actual context28/COPY27 with six refusals pass. Integrated source review closed. Current dependencies, native ARM IMAGE, full gates and deployment remain open. |"),
        ("- **ROOT to Claude85437152 coordination CURRENT", "- **ROOT to Claude85437152 coordination CURRENT (Root01a187fc / win-naji):** " + coord),
        ("- **P6 SI9 authenticated initialization and recovery CURRENT", "- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / UID successor / win-naji):** " + init),
        ("| P6 SI9 authenticated initialization and recovery |", "| P6 SI9 authenticated initialization and recovery | Root01a187fc / UID preflight / win-naji | PR135 source frozen, independent review and native checks pending. UID claims next initialization producer preflight only; exact new source scope is not yet approved. Actual pins/genesis/state_id/slot/startup and full acceptance remain open. |"),
    ],
    "- ROOT دفعة كلاودي اندمجت بعد نجاح الفحص الكامل: ٤٩٬٠٤٣ اختبارًا في كل ساق، وفحص الراوتر ٣٥٦٤. فحص الصورة عند كوديكس اجتاز ٤٤ اختبارًا وتجربة الملفات الفعلية. باقي حفظ الأوامر، ومراجعة الاستيراد، والتهيئة وبدء التشغيل، وصورة ARM والنشر والقبول النهائي.",
    cleanup_root_summaries=True,
)
(CACHE / "V2_TERMINAL_RECORD.json").write_text(json.dumps({"branch": branch, "main": main,
    "terminal_sha256": sha(CACHE / "V2_TERMINAL_QUALIFICATION.json")}, indent=2) + "\n", encoding="utf-8")
