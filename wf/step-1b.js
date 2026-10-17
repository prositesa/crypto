export const meta = {
  name: 'step-1b-skeleton',
  description: 'Step 1b only: project skeleton, hash-pinned lock, configuration schema, Store opener with single-writer guard, boundary tests, plus alignment of the architecture documents with the user answers',
  whenToUse: 'Implement exactly Step 1b after the user approved it on 2026-10-09',
  phases: [
    { title: 'Scaffold', detail: 'environment, packaging, tooling + document alignment in parallel' },
    { title: 'Build', detail: 'configuration schema, Store opener, boundary tests' },
    { title: 'Verify', detail: 'full toolchain run and evidence' },
    { title: 'Review', detail: '3 independent lenses' },
    { title: 'Fix', detail: 'apply confirmed findings per area' },
    { title: 'Report', detail: 'step report with honest gate statuses' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const D = ROOT + '/docs/'
const PYX = ROOT + '/.venv/Scripts/python.exe'
const ANS = D + 'spec/readme-answers.md'

const COMMON = `
PROJECT: an autonomous multi-AI crypto trading desktop application for Windows 11 on the user's own PC (entry point ${D}README.md). The user approved STEP 1b ONLY on 2026-10-09. Project root ${ROOT} (Windows 11 native, NTFS; PowerShell and Git Bash exist; use forward slashes). Interpreter once created: ${PYX} (CPython 3.14.6 installed system-wide at C:/Python314). Today is 2026-10-09.

BINDING INPUTS (read what your task needs, completely): ${ANS} (the user's answers and the list of departures; it wins over README defaults wherever they differ), ${D}spec/user-decisions.md, ${D}README.md (index, roadmap row for Phase 1, RD-S-01), ${D}GLOSSARY.md (vocabulary), ${D}ARCHITECTURE.md (repository layout, technology stack, AR-P-01, AR-D-06, AR-D-07, AR-VP-01..03), ${D}DEPLOYMENT_DESKTOP.md (stack pins, directory layout), ${D}SECURITY.md (supply-chain policy), research notes in ${D}research/. The documents are very large: Grep by id (for example AR-P-01, AR-D-07, VP-07, VP-08) and read the relevant sections fully.

SCOPE LAW (Step 1b): packages, hash-pinned lock file, configuration schema and loader, the Store opener with the single-writer guard, tooling, tests. FORBIDDEN in this step: any network code toward Binance or AI providers, any credential or secret handling, any trading or order logic, any invocation of a provider CLI, installer, dashboard, learning or strategy code. The ONLY network use allowed is installing Python packages from PyPI (wheels only, hash-pinned) into a project-local virtual environment. Anything else to download (a SQLite DLL, installers, Docker images, models, pip-audit queries) is NOT allowed: record it as NOT RUN with the reason.

CODE RULES: Python 3.13+ compatible, src layout, full type hints, mypy --strict and ruff clean, Pydantic v2 for validation. Money and quantities are Decimal, never float. Time is timezone-aware UTC; no datetime.now() or time.time() outside one clock module. Every open() passes encoding="utf-8" explicitly (the Windows default is cp1256 and PYTHONUTF8 is unset: code and tests must work either way). No import-time side effects, no mutable global state, no magic numbers (named constants with a cited document id, or configuration keys). No secrets anywhere, no .env files. Tests under tests/, with the exact ids/names the documents give where they give them; tests must be able to FAIL; no sleeps for synchronisation. Fail closed on safety paths.

COLLABORATION: agents edit different parts of the tree concurrently. Edit ONLY the files in your scope. Do not edit pyproject.toml or the lock file unless you are the scaffold agent or the verify agent; request dependencies in needs_dependencies. Isolated caches: python -m pytest <paths> -p no:cacheprovider -q ; python -m mypy --strict --cache-dir .cache/mypy-<area> <paths> ; python -m ruff check <paths> then ruff format <paths>; always use ${PYX}. No git commits. Throwaway experiments go under .cache/ with their own virtual environment (PyPI wheels only) and are reported. Be honest: list what is NOT done, what could not run and every deviation; never report something as passed that was not executed.
`

const strArr = { type: 'array', items: { type: 'string' } }
const IMPL_OUT = {
  type: 'object',
  properties: {
    area: { type: 'string' }, summary: { type: 'string' }, files_created: strArr,
    tests: { type: 'object', properties: { written: { type: 'number' }, passed: { type: 'number' }, failed: { type: 'number' }, skipped: { type: 'number' }, not_run_reasons: strArr, command: { type: 'string' } }, required: ['written', 'passed', 'failed', 'skipped'] },
    static_checks: { type: 'object', properties: { ruff: { type: 'string' }, mypy: { type: 'string' } } },
    facts: strArr, deviations: strArr, needs_dependencies: strArr, not_done: strArr,
  },
  required: ['area', 'summary', 'files_created', 'tests', 'not_done'],
}
const DOCS_OUT = {
  type: 'object',
  properties: { area: { type: 'string' }, docs_edited: strArr, amendments: strArr, remaining_conflicts: strArr, summary: { type: 'string' } },
  required: ['area', 'docs_edited', 'summary'],
}
const REVIEW_OUT = {
  type: 'object',
  properties: {
    lens: { type: 'string' }, overall_assessment: { type: 'string' },
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string', enum: ['critical', 'major', 'minor'] }, area: { type: 'string', enum: ['scaffold', 'config', 'store', 'boundary', 'docs'] }, files: strArr, problem: { type: 'string' }, failure_scenario: { type: 'string' }, proposed_fix: { type: 'string' } }, required: ['id', 'severity', 'area', 'problem', 'proposed_fix'] } },
  },
  required: ['lens', 'findings', 'overall_assessment'],
}
const REPORT_OUT = {
  type: 'object',
  properties: {
    report_file: { type: 'string' }, test_totals: { type: 'string' },
    gates: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, status: { type: 'string', enum: ['PASSED', 'PARTIAL', 'NOT_RUN', 'FAILED'] }, note: { type: 'string' } }, required: ['id', 'status'] } },
    user_actions: strArr, summary: { type: 'string' },
  },
  required: ['report_file', 'gates', 'summary'],
}

async function run(label, phaseName, prompt, schema) {
  let r = await agent(prompt, { label, phase: phaseName, schema })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema }) }
  return r
}
const P = (role, scope) => COMMON + '\nROLE: ' + role + '\n\n' + scope + '\n\nReturn the structured result.'

// ================================================================ SCAFFOLD + DOCS ALIGNMENT
phase('Scaffold')
const AMEND_RULES = `
Apply the user's recorded answers (${ANS}) to the architecture documents you own, so they stop contradicting the user's decisions. This is ALIGNMENT, not redesign: make targeted edits (Grep for the ids and phrases), label each changed passage "USER DEPARTURE 2026-10-09" with the answer row id, keep every non-negotiable that the user did NOT change, and state the new residual risk plainly where a safeguard was removed. Add a short section "Amendments 2026-10-09" at the end of each edited document listing every change (answer id -> section changed). Do not invent facts. If an edit would require a design decision the answers do not settle, do not decide: list it in remaining_conflicts.
The answers that matter: provider terms gate accepted by the user from the start (RD-Q-22, no second factor); GO LIVE at isolation level L1 and NO second factor anywhere (RD-Q-17/18/19 resolution) so TOTP, passkey, L2/L3 attestation and the second Windows user are no longer required for GO LIVE; real money from the first run with no staged allocation and no Binance demo account anywhere (RD-Q-29): demo-based gates (BX probes on demo, armed-stop proof on demo) must be re-expressed as simulator-based gates or marked NOT_APPLICABLE, while the software live lock until the build's own phase gates 1 to 19 (RD-Q-03) still stands; resting limit entries allowed from the start (RD-Q-33); no off-PC alerts, the user accepts (RD-Q-44); local web UI with English now and Arabic later (RD-Q-40); Gemini disabled in v1 (RD-Q-24); universe = every eligible USD-M crypto perpetual under fixed code-owned gates (RD-Q-37); all external data sources allowed incl. keyed ones the user enters locally (RD-Q-36); plans Claude Max and ChatGPT Plus (RD-Q-25); money data to providers only as fractions/R-multiples (RD-Q-21); same Claude account (RD-Q-23); Ed25519 trade key (RD-Q-28); AC power for real entries (RD-Q-42); HOLD_PROTECTED with no AI (RD-Q-14); procedural guardrails on AI-owned limits (RD-Q-06/10); every other README question takes its recommended default.
`
const scaffoldJob = () => run('scaffold', 'Scaffold', P('Environment and scaffold engineer (Step 1b: environment, packaging, tooling, repository skeleton).', `
Your files: everything at the project root level that is not under docs/, plus src/<package>/ stubs, tests/ skeleton, scripts/, config/, deps/ (lock evidence), docs/evidence/step-1b/environment.md. Do:
1. Record environment facts (interpreters, OS, disk, tools, locale encoding, PYTHONUTF8, Windows Time service state) into docs/evidence/step-1b/environment.md using read-only commands. Do NOT change any system setting and do NOT install system software.
2. git init in the project root (NO commit). .gitignore (virtual environment, .cache, data and database files, secrets, key files, caches), .gitattributes (LF), .editorconfig.
3. Create the virtual environment with C:/Python314/python.exe -m venv .venv. Choose the installer per the documents (uv if the documents say so; read ARCHITECTURE technology stack and SECURITY supply-chain policy): install it from PyPI as a wheel into the venv, create a HASH-PINNED lock file, apply the documents' release-age cooldown if specified, wheels only (no source builds). Install only what Step 1b needs plus whatever gate VP-08 ("install and import of the pinned stack on 3.14.6") requires according to ARCHITECTURE; verify each package version against PyPI metadata rather than memory; packages that do not install on 3.14.6 are reported, not worked around by building from source.
4. pyproject.toml (src layout, requires-python per the documents, optional dependency groups per process as the documents specify), tool configuration: ruff (including the datetime and explicit-encoding rules), mypy strict, pytest (strict markers), coverage, import-linter skeleton (the boundary agent owns the contracts later).
5. The package skeleton from the repository layout in ARCHITECTURE: every package a stub __init__.py with only a docstring that names the owner document and the phase that fills it; tests/ tree; config/settings skeleton directory. The packages config and store are filled by other agents in this step.
6. Verify: import of the package, pytest collects without error, ruff and mypy run clean on the stubs.
Facts to return: interpreter, installer and versions, the exact commands to run pytest, mypy, ruff, import-linter on Windows, and every installed package with version.`))
const amendJobs = [
  () => run('docs-A-security', 'Scaffold', COMMON + '\nROLE: Documentation engineer for SECURITY.md and GLOSSARY.md.\n' + AMEND_RULES + '\nYour documents: ' + D + 'SECURITY.md and ' + D + 'GLOSSARY.md (these carry the GO LIVE gate, second factor, isolation levels, authority and invariants).\nReturn the structured result.', DOCS_OUT),
  () => run('docs-B-execution', 'Scaffold', COMMON + '\nROLE: Documentation engineer for EXECUTION.md, RECONCILIATION.md and RISK_PORTFOLIO.md.\n' + AMEND_RULES + '\nYour documents: ' + D + 'EXECUTION.md, ' + D + 'RECONCILIATION.md, ' + D + 'RISK_PORTFOLIO.md (resting entries, demo-based probes, armed-stop proof, staged allocation, no-AI behaviour).\nReturn the structured result.', DOCS_OUT),
  () => run('docs-C-arch', 'Scaffold', COMMON + '\nROLE: Documentation engineer for ARCHITECTURE.md, DEPLOYMENT_DESKTOP.md and AI_PROVIDERS.md.\n' + AMEND_RULES + '\nYour documents: ' + D + 'ARCHITECTURE.md (phase gates that need a demo account, mode ladder and promotion), ' + D + 'DEPLOYMENT_DESKTOP.md (wizard steps that create a second user or TOTP, alerts, UI), ' + D + 'AI_PROVIDERS.md (terms gate, plans, Gemini).\nReturn the structured result.', DOCS_OUT),
  () => run('docs-D-rest', 'Scaffold', COMMON + '\nROLE: Documentation engineer for README.md, LEARNING_RESEARCH.md, MARKET_INTELLIGENCE.md, AI_AGENT.md and TOOLS.md.\n' + AMEND_RULES + '\nYour documents: ' + D + 'README.md (status table, remove or mark answered the open-questions section by pointing to spec/readme-answers.md, add a Step 1b status row, update the Arabic summary only where an answer changes it), ' + D + 'LEARNING_RESEARCH.md (staged allocation and promotion), ' + D + 'MARKET_INTELLIGENCE.md (universe, data sources), ' + D + 'AI_AGENT.md and ' + D + 'TOOLS.md (anything touching the changed answers).\nReturn the structured result.', DOCS_OUT),
]
const first = await parallel([scaffoldJob, ...amendJobs])
const scaffold = first[0]
if (!scaffold) throw new Error('Scaffold failed: cannot continue')
log('Scaffold done; docs alignment: ' + first.slice(1).map(r => (r ? 'ok' : 'FAILED')).join(' '))
const sbrief = JSON.stringify({ summary: scaffold.summary, facts: scaffold.facts, files: scaffold.files_created, not_done: scaffold.not_done })

// ================================================================ BUILD
phase('Build')
const built = await parallel([
  () => run('config-schema', 'Build', P('Configuration engineer (Step 1b: configuration schema and loader).', '\nSCAFFOLD RESULT: ' + sbrief + `
Your files: src/<package>/config/** and tests/unit/config/**, plus the settings skeleton under config/ (only if the scaffold left a place for it).
Read in the documents: the configuration sections of GLOSSARY (namespaces, key classes, which keys the AI can never reach), AR-P-01 and the Step 1b deliverables in ARCHITECTURE, the settings structure in DEPLOYMENT_DESKTOP (M§81 settings.yaml / database-backed configuration), the answers file. Implement the schema MECHANISM plus the keys Step 1b needs: Pydantic v2 models with extra=forbid and strict types; a fail-closed loader (unknown key, wrong type, unset REQUIRED_NO_DEFAULT key, contradictory mode all refuse to start); key classes as the documents define them (including which keys are not writable by the AI); defaults that match the user's decisions (default mode OBSERVE, live_authorized false, withdrawal permission never enabled, no session window, Web UI, Gemini disabled, no second factor, GO LIVE isolation level L1, universe rules, plans, data minimisation toward providers, HOLD_PROTECTED); the phase_gate keys of AR-P-01; no secret values ever in the config (secret references only); a YAML parser decision taken from the documents (safe load only, no implicit type coercion of values such as 13:00 or NO). Write tests for every fail-closed path and for each default. Anything the documents define that is not needed in Step 1b goes to not_done with the owning phase; do not extract the whole registry unless the documents call for it in Step 1b.`)),
  () => run('store-opener', 'Build', P('Storage engineer (Step 1b: the Store opener, SQLite grading and the single-writer guard).', '\nSCAFFOLD RESULT: ' + sbrief + `
Your files: src/<package>/store/** (or the package the documents name for it) and tests/unit/store/**, docs/evidence/step-1b/vp07-sqlite.md and docs/evidence/step-1b/ar-vp-experiments.md.
Read AR-D-07, AR-VP-01, AR-VP-02, AR-VP-03, VP-07 and the database registry in ARCHITECTURE. Implement the Store opener: opens SQLite with the documented pragmas (WAL, synchronous, busy timeout and so on as documented), grades the SQLite release (VP-07: this interpreter bundles SQLite 3.50.4, a release affected by the WAL-reset bug fixed in 3.51.3, 3.50.7 and 3.44.6, graded WARN) and records the grade, and enforces the single-writer invariants (one writer process via an OS-level lock; read-only connections that cannot checkpoint as the documents describe). Write the tests named in the documents (single_writer_test and the grade tests) and property/fault tests where useful (second writer refused, stale lock after a killed writer, read-only open, WAL files survive a kill). Run the AR-VP-01 experiment as far as it needs no download. AR-VP-02 (a private runtime with a fixed sqlite3.dll) needs a download of a binary: do NOT download it; record NOT RUN with the reason. AR-VP-03 (the apsw route) may be tried ONLY with a PyPI wheel inside a throwaway venv under .cache/; do not add it to the project dependencies; report what you measured.`)),
  () => run('boundary-tests', 'Build', P('Architecture-test engineer (Step 1b: boundary test).', '\nSCAFFOLD RESULT: ' + sbrief + `
Your files: the import-linter contracts (.importlinter or the pyproject section the scaffold prepared; coordinate by editing ONLY the contracts block), tests/architecture/**, and tests/unit/boundary/**.
Read the Step 1b gate list in ARCHITECTURE (boundary_test) and the trust-boundary and process-model sections (which packages hold credentials, which may not import which). Implement contracts and tests that currently hold on the skeleton: layering and process-boundary rules as far as the packages exist, a violating fixture per contract that must fail, and static tripwire tests for Step 1b's scope law (no network client libraries imported by core packages, no use of the host clock outside the one clock module, no float annotations in money fields, every open() has an explicit encoding). Do not build anything beyond what exists; contracts for packages that do not exist yet go to not_done with the owning phase.`)),
])
const cfg = built[0]
const store = built[1]
const bnd = built[2]
log('Build: config ' + (cfg ? 'ok' : 'FAILED') + ', store ' + (store ? 'ok' : 'FAILED') + ', boundary ' + (bnd ? 'ok' : 'FAILED'))
const bbrief = JSON.stringify(built.map(r => r && { area: r.area, summary: r.summary, files: r.files_created, not_done: r.not_done, deviations: r.deviations, needs_dependencies: r.needs_dependencies }))

// ================================================================ VERIFY
phase('Verify')
const verify = await run('verify-all', 'Verify', P('Integration and verification engineer. You may edit any file to make the whole fit together (including pyproject and the lock file), record every change, and never weaken a test, lint or rule to make it pass.', '\nBRIEFS: ' + sbrief + ' ' + bbrief + `
Do: (1) vet each needs_dependencies request (necessary? PyPI wheel? release age per the documents) and add or reject with reasons; (2) run the whole toolchain from the project root: ruff check and format check, mypy --strict on src and tests, pytest (both with PYTHONUTF8 unset and PYTHONUTF8=1), import-linter; fix every failure at its root cause; (3) VP-08: in a CLEAN throwaway venv install from the hash-pinned lock (--require-hashes, wheels only) and import the pinned stack on 3.14.6; (4) check the Step 1b gate list in ARCHITECTURE AR-P-01 one by one and write docs/evidence/step-1b/gates.md with PASSED / PARTIAL / NOT RUN and the evidence (exact commands and counts) for each; (5) confirm by scanning that no source file contains network client code, secrets, or a host-clock call outside the clock module. Return honest counts.`), IMPL_OUT)
log('Verify: ' + (verify ? verify.summary : 'FAILED'))

// ================================================================ REVIEW
phase('Review')
const RC = COMMON + '\nROLE: Adversarial reviewer. You must NOT modify the project tree except scratch files under .cache/. Verify by running things, not by trusting reports. Report only findings you would defend: area, files, problem, failure scenario, concrete fix; rank most severe first; at most about 20 findings. Severity critical = scope-law breach, a secret, a fail-open path, a result reported as passed that was not executed, or a contradiction with a user answer; major = significant defect or gap; minor = polish.\nBRIEFS: ' + sbrief + ' ' + bbrief + ' ' + JSON.stringify(verify && { summary: verify.summary, not_done: verify.not_done }) + '\n'
const REVIEWERS = [
  { lens: 'step-1b-conformance', brief: 'Check each Step 1b deliverable and gate of ARCHITECTURE AR-P-01 against the tree and the evidence files; run the tests yourself in both encoding modes; check names and ids the documents require exist; check the configuration defaults equal the user answers (default mode OBSERVE, live_authorized false, no session window, Gemini disabled, no second factor, GO LIVE at L1, withdrawal never enabled, universe rules); check scope creep beyond Step 1b.' },
  { lens: 'safety-windows-supply-chain', brief: 'Attack the skeleton: any fail-open config path (unknown key, missing key, bad type, contradictory mode), any way an environment variable or file can select LIVE or loosen a limit, secrets in tracked files, dependency pins and hashes (is the lock really hash-pinned, wheels only, versions match PyPI metadata), Windows realism (cp1256 default encoding, path separators, file locking, killed-writer behaviour of the Store, long paths), the single-writer guard under concurrent starts, whether the SQLite grading logic is correct for the versions named in the documents, and whether anything reported as run was actually run.' },
  { lens: 'docs-alignment', brief: 'Compare the architecture documents with ' + ANS + ' : find every remaining passage that still requires or assumes what the user changed (second factor or TOTP, L2/L3 for GO LIVE, a demo account or demo-based gates, staged allocation as mandatory, required off-PC alerts, PySide6 as the main UI, Gemini as enabled, a limited universe, resting limits forbidden) and every changed passage that lacks the USER DEPARTURE label or a plainly stated residual risk; check the README status table and Amendments sections; check no non-negotiable that the user did NOT change was weakened by the edits (software live lock, withdrawals disabled, exchange-side protection, STOP LIVE, emergency kill, exchange as source of truth, idempotency).' },
]
const reviews = await parallel(REVIEWERS.map(rv => () => run('review:' + rv.lens, 'Review', RC + 'LENS: ' + rv.lens + '\n' + rv.brief, REVIEW_OUT)))
const goodReviews = reviews.filter(Boolean)
const findings = goodReviews.flatMap(r => (r.findings || []).map(f => ({ ...f, lens: r.lens })))
const sev = { critical: 0, major: 0, minor: 0 }
findings.forEach(f => { sev[f.severity] = (sev[f.severity] || 0) + 1 })
log('Review findings: ' + JSON.stringify(sev))

// ================================================================ FIX
phase('Fix')
const byArea = {}
findings.forEach(f => { (byArea[f.area] = byArea[f.area] || []).push(f) })
const fixResults = await parallel(Object.entries(byArea).map(([area, fs]) => () => run('fix:' + area, 'Fix', COMMON + '\nROLE: Owner of area "' + area + '" applying review findings. Edit only the files named in the findings and their tests (other fix agents work on other areas at the same time). FINDINGS: ' + JSON.stringify(fs, null, 1) + '\nFor each finding verify it (reproduce with a test or by reading), then ACCEPT and fix at the root cause with a regression test (for code) or a precise edit (for documents), or REJECT with a specific reason. Never relax a test, lint or rule to get green. Run the area checks afterwards. Report accepted and rejected ids in facts ("ACCEPTED id: ..." / "REJECTED id: reason") and anything unfixed in not_done.', IMPL_OUT)))
log('Fixes: ' + fixResults.filter(Boolean).length + '/' + Object.keys(byArea).length)

// ================================================================ REPORT
phase('Report')
const report = await run('step-report', 'Report', COMMON + '\nROLE: Step reporter. Run the COMPLETE verification fresh now (ruff, mypy --strict, pytest with PYTHONUTF8 unset and =1, import-linter, clean-venv hash-pinned install and import) and write ' + D + 'evidence/step-1b/report.md : scope, manifest of deliverables with status against the tree, test counts by area (passed / failed / skipped / NOT RUN with reasons), static analysis results, the Step 1b gates of AR-P-01 each as PASSED, PARTIAL, NOT_RUN or FAILED with evidence, deviations and technical debt, security observations, what was NOT done and why (for example AR-VP-02 needs a download that was not allowed), review summary (' + JSON.stringify(sev) + '; fix results: ' + JSON.stringify(fixResults.filter(Boolean).map(f => ({ area: f.area, facts: f.facts }))) + '), the user actions needed before Phase 2, and the recommended next step. NEVER report PASSED for something not executed; if any critical item is open, say Step 1b is NOT complete.', REPORT_OUT)

return {
  scaffold: scaffold && { summary: scaffold.summary, facts: scaffold.facts },
  docs: first.slice(1).map(r => r && { area: r.area, edited: r.docs_edited, remaining_conflicts: r.remaining_conflicts }),
  build: built.map(r => r && { area: r.area, summary: r.summary, tests: r.tests, not_done: r.not_done }),
  verify: verify && { summary: verify.summary, tests: verify.tests, not_done: verify.not_done },
  review: { severity: sev, perLens: goodReviews.map(r => ({ lens: r.lens, n: (r.findings || []).length, assessment: r.overall_assessment })) },
  fixes: fixResults.filter(Boolean).map(f => ({ area: f.area, summary: f.summary })),
  report,
}
