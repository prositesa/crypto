"""Read-only local plan/source reconciliation; no runtime, accounts or research."""
from pathlib import Path
import ast
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
paths = [
    "docs/spec/master-prompt.md", "docs/spec/RULES-PRECEDENCE.md", "docs/spec/readme-answers.md",
    "docs/HANDOFF.md", ".cache/brain-design/PLAN.md", ".cache/si-design/PLAN.md",
    "src/trader_domain/brain_catalog.py", "src/trader_domain/brain_specs.py", "src/trader/config/keys.py",
    "src/trader_harness/providers/__init__.py", "src/trader_harness/providers/claude/__init__.py",
    "src/trader_harness/providers/gemini/__init__.py", "src/trader_harness/providers/chatgpt/__init__.py",
    "src/trader_harness/providers/local/__init__.py",
]
raw = {p: (project / p).read_bytes() for p in paths}
lines = {p: value.decode("utf-8-sig").splitlines() for p, value in raw.items()}
pins = {p: {"sha256": hashlib.sha256(value).hexdigest(), "bytes": len(value)} for p, value in raw.items()}

def evidence(path, needle):
    matches = [(n, line) for n, line in enumerate(lines[path], 1) if needle in line]
    assert matches, (path, needle)
    return [{"path": path, "line": n, "text": line, "sha256": pins[path]["sha256"]} for n, line in matches]

master = "docs/spec/master-prompt.md"
readme = "docs/spec/readme-answers.md"
brain = ".cache/brain-design/PLAN.md"
si = ".cache/si-design/PLAN.md"
facts = {
    "original_M84": evidence(master, "PHASE 1 architecture"),
    "original_open_registry": evidence(master, "Provider abstraction:") + evidence(master, "future provider addable"),
    "binding_later_decisions": sum((evidence(readme, text) for text in [
        "| First AI providers", "| Connect every AI from the start", "| All providers, connected from the portal",
        "| Build everything now; after launch only improvements", "| DeepSeek free-account-only opt-in",
        "| Verified official AI tool installation",
    ]), []),
    "Gemini_old_disabled_historical": evidence(readme, "| RD-Q-24 |") + evidence(readme, "| First AI providers"),
    "brain_tasks": sum((evidence(brain, text) for text in [
        "### B5:", "### B6:", "### B13:", "### B14:", "### B15:",
        "## Official account-route recheck", "DeepSeek's blanket opt-in deferral", "FREE account allowance/bonus",
    ]), []),
    "safe_box_consumer_plan": evidence(si, "coder@claude 1201") + evidence(si, "**SI19 Coder sessions") + evidence(si, "approved bundles (B10, B13, B14)"),
    "catalog_source": sum((evidence("src/trader_domain/brain_catalog.py", text) for text in ["class ProviderId", 'GROK_CLI =', 'COPILOT_CLI =', 'KIMI_CLI =', 'DSH_CLI =']), []),
    "spec_scope": evidence("src/trader_domain/brain_specs.py", "SPECS`` holds Claude and Gemini now") + evidence("src/trader_domain/brain_specs.py", "{ProviderId.CLAUDE_CLI: CLAUDE_SPEC"),
    "actual_adapter_guards": sum((evidence("src/trader/config/keys.py", text) for text in [
        "ProviderId.GROK_CLI: _never_true", "ProviderId.COPILOT_CLI: _never_true", "ProviderId.KIMI_CLI: _never_true", "ProviderId.DSH_CLI: _never_true",
    ]), []),
    "latest_saved_status": [{"path": "docs/HANDOFF.md", "line": n, "text": line, "sha256": pins["docs/HANDOFF.md"]["sha256"]} for n, line in enumerate(lines["docs/HANDOFF.md"][:23], 1) if n >= 8],
}
inventory = []
for folder in sorted((project / "src/trader_harness/providers").iterdir()):
    if not folder.is_dir() or folder.name.startswith("__"):
        continue
    files = sorted(folder.rglob("*.py"))
    inventory.append({"provider_folder": folder.name, "python_files": [p.relative_to(project).as_posix() for p in files], "definition_count": sum(sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in ast.walk(ast.parse(p.read_bytes()))) for p in files), "method": "stdlib AST read only; no project import"})
terminal_path = here / "router-v6-terminal-peer-review-worker-01a16039.json"
terminal = json.loads(terminal_path.read_bytes())
assert terminal["canonical_terminal"]["status"] == "JOB_FAILED"
assert terminal["canonical_terminal"]["installed"] is False
terminal_summary = {"path": terminal_path.relative_to(project).as_posix(), "sha256": sha(terminal_path), "terminal": terminal["canonical_terminal"], "observations": terminal["observations"], "interpretation": "Saved v6 failed at vendor-version15.005s with zerooutput, reapedtrue; no installedruntime/account/model acceptance. Cause unknown. Reading this receipt does not relaunch/retry any process."}

rows = [
    {"brain": "Claude", "id": "claude_cli", "task": "B5 StageA spec/parser; B6 StageB runtime; B10-B12 rollout", "planned": "First wave explicitly with Gemini", "source": "SPECS contains Claude; provider/claude module is historical docstring-only placeholder (0 defs), not integrated runner proof", "tool": "One of six router executables stat-confirmed in savedHANDOFF; saved15Oct call success is historical", "remaining": "B6/brain isolation+runner/prep, shared B7-B12 lifecycle/portal/budget/canary/gates and current human sign-in/accounthealth; no current health claim"},
    {"brain": "Gemini/Antigravity", "id": "agy_cli", "task": "B5 StageA spec/parser; B6 StageB runtime; B10-B12 rollout", "planned": "First wave by later userdecision123; old RD-Q-24 disabled-v1 is superseded", "source": "SPECS contains AGY; provider/gemini __init__ still says old DISABLED-v1 and has0defs; historical wording is not effective userdecision", "tool": "One of six executables in savedHANDOFF; old O2 captures are not current signed-in validation", "remaining": "Same production/runtime/portal/gates asClaude, schema/lockdown checks and current accountcanary. Record terms restrictions separately from technical route"},
    {"brain": "ChatGPT/Codex", "id": "codex_cli", "task": "B13 StageB+ wave2 after shared B6-B12", "planned": "Same build before GO LIVE per readme163; already a named B13 task", "source": "Catalog ID/config exists, but SPECS currently only Claude/AGY; provider/chatgpt module0defs; enableflag availability alone is not adapter completion", "tool": "One of six saved stat-confirmed executables; no fresh accounthealth assertion", "remaining": "B13 spec/classifier/prep/CAPTURED fixtures/lockedlaunch+scope row, portal sign-in and full gates; no new phase or duplicate provider"},
    {"brain": "Grok", "id": "grok_cli", "task": "B13 StageB+ wave2", "planned": "Named already, later21Oct recheck preserves existing official1.0.52 tool/account rather than duplicateinstall", "source": "Catalog ID+UID/terms rows exist; config _never_true(_ADAPTER_IN_B13) explicitly blocks enable until adapter; no grok runtime prep module", "tool": "One of six saved stat-confirmed executables; saved15Oct call success is historical, not currenthealth", "remaining": "B13 spec/parser/prep/fixtures/lockdown+quota/cancel/resource/gate and user sign-in/current entitled modelcatalog"},
    {"brain": "GitHub Copilot", "id": "copilot_cli", "task": "B13 StageB+ wave2", "planned": "Named beforeGO LIVE samebuild; alsoSI19 workshop slot", "source": "Catalog+UID/config row exists; _never_true B13; no runtime prep module", "tool": "One of six saved stat-confirmed executables; installation is not enabledbrain or known underlaymodel", "remaining": "B13 EXTRACT parser/prep/capturedclassifier/lockdown+budgets/portal and modelidentity. Existingplan CopilotFree neverFINAL preserved"},
    {"brain": "Kimi", "id": "kimi_cli", "task": "B14 StageB+ wave3", "planned": "Named B14 plusSI19 workshop slot;21Oct accountOAuth recheck does not introduce it anew", "source": "Catalog+UID/config row exists; _never_true B14; no runtime prep module", "tool": "One of six saved stat-confirmed executables; officialOAuth/client keylessness and use-scope restrictions are separately documented", "remaining": "B14 EXTRACT/prep15deny rules/capturedfixtures/tool-eventlockdown/quotas/cancel/gates and human sign-in/current accountentitlement"},
    {"brain": "DeepSeek", "id": "dsh_cli", "task": "B15 conditional provider, amended21Oct to FREE-account-only", "planned": "Already named B15; older blanketpaid/opt-in text is conditionally superseded by readme186 and brain1593+", "source": "Catalog+UID/config reserved; older DEEPSEEK_PREPAID/pendingB15 strings remain actual source debt to reconcile at B15, not evidence it is supported/enabled", "tool": "v6 JOB_FAILED at vendor-version15s, installedfalse/installnull; unlike six existing tools, no installation acceptance", "remaining": "Resolve exact official runtime feasibility first; prove eligible freegrant/free-onlybilling and user-device login, no APIkey/paidspend/topup; isolate perUID and finish B15 fixtures/lockdown/cancel/quota/resource/portal checks. No retry or root SSH change authorized by this review"},
    {"brain": "Local/Ollama", "id": "ollama", "task": "B14 StageB+ wave3 plus O3/BR6 resource proof", "planned": "Master lists optional local models; named B14 samebuild by laterdecision", "source": "Catalog row exists; provider/local module0defs, server/provider integration not shown by a binary alone", "tool": "SavedHANDOFF lists ollama0.40.3 optdirectory separately; six cloudexecutables are not an Ollama throughput/memory approval", "remaining": "O3 actualtokens/sec and BR6 memory proof; B14 localHTTP/supervisor/role/weight/budget/gates. No feasibility/quality claim from oldslow340s trial"},
]
draft_lines = [
    "### تقدم دمج العقول — توضيح للخطة الحالية (مسودة؛ لا تغيير للمواصفة)",
    "M§84 الأصلي يسمي مراحل ChatGPT/Claude/Gemini؛ قرارات15و16أكتوبر والخطة المفصلة تشمل بقية العقول داخل البناء نفسه قبل GO LIVE. ظهورأداة تنفيذية أو معرّفProvider لايعني اكتمالadapter أوصحةالحساب الآن.",
    "| العقل | المهمة الموجودة | ما ثبت الآن | المتبقي |",
    "|---|---|---|---|",
    "| Claude وGemini/agy | B5/B6 ثمB10-B12 | specs/parsers L0 موجودة؛ أداتان ضمن الست المثبتةحفظًا، لاhealthحالي | runtime/isolation/portal/canary/gates |",
    "| ChatGPT/Codex | B13 | معرّف وأداة ضمن الست؛ SPECS الحالية لاتضمّه | spec/parser/prep/fixtures/lockdown/account/gate |",
    "| Grok | B13 | معرّف وأداة؛ enableمقفولحتىadapter | إتمامB13 ثمفحوصالحسابوالنموذج |",
    "| Copilot | B13 | معرّف وأداة؛ enableمقفولحتىadapter | EXTRACT/lockdown/budgets/modelidentity/portal/gate |",
    "| Kimi | B14 | معرّف وأداة؛ OAuthموثق، enableمقفولحتىadapter | deny rules/EXTRACT/lockdown/account/gate |",
    "| DeepSeek | B15 مع تعديلFREE-only21أكتوبر | v6فشلVERSION15s؛ installedfalse، لاحسابأونموذجمثبت | feasibility ثمfreegrant/free-onlylogin/isolatedadapter/gate |",
    "| Local/Ollama | B14 وO3/BR6 | موجودبالخطة؛ binaryلايثبتالقدرة | throughput/memory/localHTTP/supervisor/gates |",
    "لااستبعادمنالخطة، ولاادعاءأنالتثبيتأنجزدمجالمزوّد. أحدثالمراجع: brainPLAN B5:810/B6:855/B13:1233/B14:1252/B15:1268/addendum:1580؛ readmeanswers123/125/130/163/186/187. لاقرارمنتججديدمنسؤالالمستخدم، فلاصفجديدفيreadmeلهذاالتوضيح.",
]
report = {
    "status": "READ_ONLY_LOCAL_EFFECTIVE_PLAN_RECONCILIATION_WITH_EXISTING_HANDOFF_DRAFT_NO_TRACKED_EDIT",
    "conclusion": "The inference that Grok/Copilot/Kimi/DeepSeek/Gemini are absent from the effective official plan is false. Original M84 literally numbers ChatGPT6/Claude7/Gemini8 (not a numbered Local phase); later binding userdecisions and existing brain B13/B14/B15 already include the others before GO LIVE in the samebuild. Their recent route/install audits did not add them for the first time.",
    "source_priority": "Master original text plus later readmeanswers/RULESPRECEDENCE; older disabled/unavailable/paidroute paragraphs remain historical where expressly superseded. Existing detailed brainplan, then actual source/runtime receipts determine progress. No original text is rewritten by this report.",
    "facts": facts, "progress": rows, "provider_package_inventory": inventory, "deepseek_saved_terminal": terminal_summary,
    "formal_amendment_needed": False,
    "smallest_documentation_action_after_freeze": "Root may insert the progress table into existing HANDOFF and a short crossreference near its currentprovider summary. No new phase/provider lane/project/memory, no new productdecision or readmeanswer merely because user asked why. Optionally add a supersessionpointer near oldB15 paid/opt-in paragraph to its already-existing21OctFREE-only addendum; do not create another provider or alter gates. Current source staleGemini docstring/DeepSeekPREPAID notes are future claimed adapter/source cleanup debt, not proof of planabsence.",
    "handoff_draft_markdown": "\n\n".join(draft_lines[:2]) + "\n\n" + "\n".join(draft_lines[2:-1]) + "\n\n" + draft_lines[-1] + "\n",
    "no_action": "Only JSONreport/builder in existing projectcache. No externalresearch, account/token/model/CLI/router/network action; no source/docs/memory/git/sync/contracts/grants/MANIFEST edits; no oldtest reruns. Saved statuses are dated observations, not live accounthealth assertions. Composition1452 packet unchanged and pending rootreview.",
    "evidence_pins": pins,
}
for relative, value in raw.items():
    assert (project / relative).read_bytes() == value
out = here / "provider-plan-reconciliation-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
