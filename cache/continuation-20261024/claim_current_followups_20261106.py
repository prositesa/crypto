from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
def head(tree):
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, encoding="utf-8").strip()
pr = json.loads(subprocess.check_output(["C:/Program Files/GitHub CLI/gh.exe", "pr", "view", "136",
    "--repo", "prositesa/crypto", "--json", "number,url,isDraft,headRefOid,autoMergeRequest,state"], encoding="utf-8"))
assert pr["isDraft"] and pr["autoMergeRequest"] is None and pr["headRefOid"] == "60be41a2c52dd2f870e8d8156704864404a3acb3"
CACHE = ROOT / ".cache/p6-full-closure"
extra = [
    "src/trader_safebox/data/MANIFEST.toml",
    "src/trader_safebox/gate/web.py",
    "tests/architecture/rules/scope_sb.py",
    "tests/architecture/test_tripwires.py",
    "tests/unit/architecture/boundary/test_scope_kr_rule.py",
]
# The path of the last conflict is confirmed from the saved stages, rather than guessed.
stages = CACHE / "sbox-role-installed-cohort-20261106/official-arm-proposal-v1/source-v1/current-main-integration"
pins = json.loads((stages / "PINS.json").read_text(encoding="utf-8"))
conflicts = json.loads((stages / "CONFLICT_STAGES.json").read_text(encoding="utf-8"))
serialized = json.dumps(conflicts)
if extra[-1] not in serialized:
    import re
    candidates = set(re.findall(r'[^" ]*test_scope_kr_rule\.py', serialized))
    assert len(candidates) == 1, candidates
    extra[-1] = candidates.pop()
claim = {
    "owner": "Root01a187fc / p6_parent dependency resolver / win-naji",
    "status": "EXACT_DEPENDENCY_MERGE_EXTENSION_BEFORE_EDITS_NOT_NEW_FEATURE_SCOPE",
    "branch": "codex/p6-arm-installed-role-control", "source_checkpoint": "8adee5254",
    "current_main": "3d74467b00e0108fb2bd8d2fd55db9895998f5d0",
    "original_feature_paths": ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py",
        "tests/unit/scaffold/test_linux_gate_router.py", "tests/unit/scaffold/test_linux_si9_root_control.py"],
    "additional_dependency_conflict_paths": extra,
    "coordination": "PR135 source is frozen. Claude train3 source is already merged. No concurrent writer owns these target-branch resolution files. HANDOFF is coordination-only.",
    "rules": "Ordinary merge only; preserve all three stages. Preserve both genuine current features and all architecture oracles/grants. Recompute native source hashes for the actual union; never choose stale full files, add grants unrelated to existing features, waive limits or relabel old wheel payload current. Stop if semantic product changes beyond these conflicts are needed. Independent integrated review/affected architecture and exact native acceptance remain pending.",
    "next": "Resolver preserves current source, merges current main and Role3ea with explicit conflict proof. Root supplies fresh pure bootstrap/census once final package source is frozen; reuse unchanged locked ARM4 only.",
}
(stages / "ROOT_DEPENDENCY_RESOLUTION_CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
import_claim = {
    "owner": "Root01a187fc / E11 nonauthor integrated reviewer / win-naji",
    "source": "d33b1098d5d18a409e8f5f1acfbaaade187c4a2e", "docs": "ab5c13aaaa132b5c71928feaccb9ee3a93669afb",
    "source_ready_sha256": "c8d5f92e6e933f34c728d9a9848d82e081f5492f42efeb0d5eb32181c778d0a6",
    "scope": "ONE integrated source review of all21 PR135 paths, actual SI7298 amendments and frozen Role parent. No code edits/tests/real keys/user data/GitHub posts; record reachable findings with exact source pins. Root native/init/source binding and crashed/lost ACK outcomes must remain genuine.",
    "status": "CLAIMED_BEFORE_REVIEW_DISPATCH",
}
(CACHE / "p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106/ROOT_IMPORT_INTEGRATED_REVIEW_CLAIM.json").write_text(json.dumps(import_claim, indent=2) + "\n", encoding="utf-8")
arm = (
    "Source WIP8adee5254 is preserved and pushed; no new native purpose is ready or running. "
    "P6 agent owns the four runner/control source/test files. Root now grants only the five saved current-main conflict paths for ordinary dependency resolution: MANIFEST.toml, gate/web.py, scope_sb.py, test_tripwires.py and test_scope_kr_rule.py. "
    "All18 original conflict stages are preserved under official-arm-proposal-v1/source-v1/current-main-integration. "
    "Keep both current features and architecture oracles; recompute hashes for the real union without stale whole-file selection or grant expansion. "
    "The original one shared lock, 180s lifetime and separate shared2s failure containment stay fixed. "
    "The new-purpose-only native uncertainty marker must precede effects and remain until actual ECHILD and owned-prefix retirement; unconfirmed cleanup keeps later runs BUSY. "
    "After current-main and Role3ea integration, Root supplies one fresh pure bootstrap/census for the final source. Reuse unchanged locked ARM4 only. "
    "Source completion, independent review, actual ARM purpose, native IMAGE/full gates and phase acceptance remain open. "
    "Exact extension: ROOT_DEPENDENCY_RESOLUTION_CLAIM.json in the saved integration directory."
)
init = (
    "PR135 is frozen draft: source d33b1098d5, docs ab5c13aaaa, source packet c8d5f92e. "
    "E11 is now the nonauthor for ONE integrated source review of all21 paths, claimed before dispatch; no native import tests yet. "
    "Import alone creates no DB, binding, pins, STATE or normal startup. "
    "UID completed the next-producer preflight (0a82ffb2) and now reviews E2 V2 first. "
    "Native Root0400 key pins, immutable initialization identity, first ledger event and genuine initial SBox slot authority remain concrete engineering contracts for Root to settle before new code. "
    "Signed export and Brain receivers cannot provide missing SBox slot authority. No version0, caller flag or unused permanently unavailable factory is accepted. "
    "No new initializer source lease exists yet. Actual import/init/AEAD binding, pins/slot/restore, normal startup, gates, merge/release/deployment and final P6 acceptance remain open."
)
doc = ROOT / "docs/HANDOFF.md"
original = doc.read_text(encoding="utf-8")
goal = next(line for line in original.splitlines() if line.startswith("- **P6 full image input identity CURRENT"))
goal = goal.replace("; Finding31):", "; Finding31; PR136 DRAFT):")
goal += " PR136 is verified draft at60be41a2c with no auto-merge; inherited unmerged parent stack is explicit in its body."
main = helper["update"](
    ROOT, head(ROOT), "docs: claim import review and bounded current-main conflict resolution",
    [
        ("- **P6 full image input identity CURRENT", goal),
        ("| P6 full image input identity |", "| P6 full image input identity | Root01a187fc / UID integrated reviewer / win-naji; PR136 DRAFT | First x8644 and actual context28/COPY27 with six refusals pass. Source review closed. Inherited parent stack, current dependencies, native ARM IMAGE, gates and deployment remain open; no auto-merge. |"),
        ("- **P6 native ARM installed role control CURRENT", "- **P6 native ARM installed role control CURRENT (Root01a187fc / p6_parent / win-naji):** " + arm),
        ("| P6 native ARM installed role control |", "| P6 native ARM installed role control | Root01a187fc / p6_parent / win-naji | WIP8adee5254 saved. Bounded five-conflict dependency merge now claimed in addition to original four feature files. Source, review and native acceptance remain open. See current Now and exact claim. |"),
        ("- **P6 SI9 authenticated initialization and recovery CURRENT", "- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 reviewer / UID preflight / win-naji):** " + init),
        ("| P6 SI9 authenticated initialization and recovery |", "| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 integrated reviewer / UID preflight / win-naji | PR135 frozen; E11 now owns its nonauthor review. Native tests pending. Next initializer preflight complete; Root must settle actual pins/initial-slot contracts before new code. Whole acceptance remains open. |"),
    ],
    "- ROOT إصلاح حفظ الأوامر محفوظ للمراجعة النهائية، والاستيراد عند مراجع غير كاتبه. فحص الصورة محفوظ في PR136 كمسودة بعد نجاح ٤٤ اختبارًا وتجربة الملفات الفعلية. نجمع آخر تغييرات كلاودي قبل فحص الخزنة على الراوتر؛ لا إغلاق نهائي أو نشر بعد.",
    cleanup_root_summaries=True,
)
(CACHE / "image-input-identity-20261106/PR136_AND_FOLLOWUP_CLAIMS.json").write_text(json.dumps({"main": main, "pr": pr, "dependency_paths": extra}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"main": main, "dependency_paths": extra}), flush=True)
