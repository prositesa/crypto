export const meta = {
  name: 'step-1b-close',
  description: 'Close out Step 1b: apply the 3-day release-age cooldown, try the official sqlite3.dll (AR-VP-02), align documents with the closing answers, re-verify and update the step report',
  whenToUse: 'After the user answered D1, D2, AR-VP-02 and RD-Q-53 on 2026-10-09',
  phases: [
    { title: 'Cooldown', detail: 'regenerate the hash-pinned locks with a 3-day cutoff and record pin moves' },
    { title: 'SQLite', detail: 'AR-VP-02 with the one allowed download' },
    { title: 'Docs', detail: 'close-out edits and stale evidence' },
    { title: 'Verify', detail: 'fresh full verification and updated report' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const D = ROOT + '/docs/'
const PYX = ROOT + '/.venv/Scripts/python.exe'
const ANS = D + 'spec/readme-answers.md'
const REP = D + 'evidence/step-1b/report.md'

const COMMON = `
PROJECT: autonomous multi-AI crypto trading desktop application for Windows 11 (entry ${D}README.md). We are CLOSING OUT Step 1b (project skeleton) on 2026-10-09. Project root ${ROOT}; interpreter ${PYX} (CPython 3.14.6). Read first: ${REP} (the step report: verdict, deviations D1..D15, gates, section 11), ${ANS} (the user's answers; the last table "Step 1b closing answers" is your authority), ${D}evidence/step-1b/gates.md, ${D}ARCHITECTURE.md (AR-P-01, AR-D-07, AR-VP-02, AR-DEMO-01/02), ${D}SECURITY.md (supply-chain policy).
SCOPE LAW remains: Step 1b only (skeleton, locks, configuration schema, Store opener, tooling, tests). No Binance or AI-provider network code, no credentials, no trading logic. Network use ALLOWED now: (1) installing Python packages from PyPI as wheels with hashes into project-local virtual environments; (2) reading PyPI index metadata, ratified by the user (D1); (3) exactly ONE additional download, the official SQLite Windows DLL from https://www.sqlite.org over HTTPS (AR-VP-02). Everything else to download is NOT allowed: record NOT RUN.
CODE RULES: unchanged (type hints, mypy --strict, ruff, Decimal for money, UTC time only through the clock module, explicit utf-8 in every open(), no secrets, no magic numbers, tests that can fail). No git commits. Always use ${PYX}. Be honest: never report as passed what was not executed; list what is NOT done and every deviation.
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: { area: { type: 'string' }, summary: { type: 'string' }, files_changed: strArr, facts: strArr, deviations: strArr, not_done: strArr, tests: { type: 'object', properties: { passed: { type: 'number' }, failed: { type: 'number' }, skipped: { type: 'number' }, command: { type: 'string' } } } },
  required: ['area', 'summary', 'files_changed', 'not_done'],
}
async function run(label, phaseName, prompt) {
  let r = await agent(prompt, { label, phase: phaseName, schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: OUT }) }
  return r
}

phase('Cooldown')
const cool = await run('cooldown', 'Cooldown', COMMON + `
ROLE: Supply-chain engineer. Apply the user's decision D2: a release-age cooldown of 3 days on every hash-pinned lock (dev, runtime, the six process groups and the optional ui-shell group). Read report section 8 (D1, D2) and the files deps/release-ages.json, deps/release-policy.json, scripts/lock.py and its tests. Steps: (1) record in deps/release-ages.json that the one-off index read is RATIFIED by the user on 2026-10-09 (replace the NOT RATIFIED wording); set deps/release-policy.json to cutoff 3 days with accepted_by_user true; (2) regenerate the locks with the tool the tree already has (lock.py generate with the uploaded-prior-to cutoff; it may query PyPI) so no pin is younger than 3 days; (3) list every pin that moved (name, old version, new version, release dates) in docs/evidence/step-1b/pin-moves.md and flag each one that a document names (pydantic, FastAPI, SQLAlchemy, PySide6 and others) so the documents can be amended; where the document-named version is younger than 3 days, take the newest release at least 3 days old and say so; (4) rebuild the project venv from the new locks (wheels only, --require-hashes), then run the full toolchain: ruff check and format check, mypy --strict, pytest with PYTHONUTF8 unset and =1, import-linter, and the clean-venv install and import check (VP-08); fix only what the pin moves broke, at the root cause, never by weakening a test. If a moved pin does not install or import on Python 3.14.6, report it and stop short of changing the design. Return exact counts.`)
if (!cool) throw new Error('Cooldown failed')
log('Cooldown: ' + cool.summary)

phase('SQLite')
const sq = await run('sqlite-vp02', 'SQLite', COMMON + `
ROLE: Storage engineer. Previous agent summary (cooldown): ${JSON.stringify({ summary: cool.summary, facts: cool.facts, not_done: cool.not_done })}.
Task: AR-VP-02 with the ONE allowed download. Read AR-D-07, AR-VP-01..03, VP-07 in ARCHITECTURE, docs/evidence/step-1b/vp07-sqlite.md and ar-vp-experiments.md (the apsw route reached SQLite 3.53.4 earlier and is not adopted). (1) Read https://www.sqlite.org/download.html; choose the Windows x64 DLL archive of a release at or above the patched series (fixed in 3.51.3, 3.50.7, 3.44.6); note the SHA3-256 hash the page publishes; download that single archive over HTTPS into .cache/sqlite-dll/ (never into the system or the Python installation); verify the hash; record URL, size, version, hash in the evidence. (2) Build a PRIVATE runtime inside the project WITHOUT any further download: copy the installed interpreter's runtime files that are needed (for example the DLLs folder and python314 files from C:/Python314) into a project-local directory, replace the copied sqlite3.dll with the verified one, and test that the private interpreter imports sqlite3 and reports the new sqlite3.sqlite_version and that the Store opener grades it PASS. If the approach needs another download or cannot work without modifying the system Python, STOP and record NOT RUN with the exact reason. (3) Run the existing Store/VP-07 and single-writer tests under the private runtime if feasible. (4) Document the outcome in docs/evidence/step-1b/ar-vp02-result.md including whether the project can adopt the private runtime (what it would change in the install story and the lock files) without adopting it yet. Do not change product code unless a test proves a defect. Never touch the system Python or any system setting.`)
log('SQLite: ' + (sq ? sq.summary : 'FAILED'))

phase('Docs')
const docs = await run('docs-close', 'Docs', COMMON + `
ROLE: Documentation engineer closing Step 1b. Inputs: cooldown result ${JSON.stringify(cool && { summary: cool.summary, files: cool.files_changed })}; sqlite result ${JSON.stringify(sq && { summary: sq.summary, files: sq.files_changed, not_done: sq.not_done })}.
Do: (1) amend the documents that name pinned versions (ARCHITECTURE technology stack, DEPLOYMENT_DESKTOP section 2 and wherever else Grep finds the old pins) to the moved pins listed in docs/evidence/step-1b/pin-moves.md, labelled "PIN MOVED 2026-10-09 per D2"; (2) record RD-Q-53 as accepted: ARCHITECTURE AR-DEMO-01/AR-DEMO-02 become DECIDED (demo-based gates are no longer gates; the facts they would prove stay UNPROVEN and are printed in the GO LIVE package); make the Phase 2 and Phase 5 rows of the README roadmap and ARCHITECTURE AR-P-02/AR-P-05 consistent with that (gates expressed with the simulator, or NOT_APPLICABLE), without removing the software live lock of RD-Q-03; (3) update README rows RD-S-01 and RD-S-09 and the Phase 1 roadmap row to the true state (Step 1b built, verification passed as reported, awaiting the user's approval), and record D1 ratified, D2 3 days, AR-VP-02 outcome; (4) retire the stale parts of docs/evidence/step-1b/gates.md sections 1 to 10 by replacing them with a pointer to the fresh numbers in the report (so one set of numbers exists), and fix the two malformed Markdown table rows (gates.md around line 129 and docs/research/runtime.md around line 386: a pipe inside a code span); (5) keep every non-negotiable the user did not change; do not decide the open later-phase questions RD-Q-48..57. Label changes and add them to each document's "Amendments" section. Return the list of edits.`)
log('Docs: ' + (docs ? docs.summary : 'FAILED'))

phase('Verify')
const fin = await run('final-verify', 'Verify', COMMON + `
ROLE: Step reporter. Run the COMPLETE verification fresh (ruff, mypy --strict, pytest with PYTHONUTF8 unset and =1, import-linter, clean-venv hash-pinned install and import on 3.14.6) and then APPEND to ${REP} a new section "14. Closing update 2026-10-09": fresh counts; the cooldown outcome (pins moved, none younger than 3 days, evidence file); the AR-VP-02 outcome (grade reached, or NOT RUN with reason); D1 ratified; RD-Q-53 accepted; documents amended; the gate table of section 5 updated where facts changed; remaining open items; verdict (if every condition except the user's approval and the open later-phase questions holds, say Step 1b is COMPLETE PENDING USER APPROVAL; never claim more). Use the Write/Edit tools only if permitted; if a tool refuses to write the file, do NOT use another route: return the text in your summary. Inputs: ${JSON.stringify({ cool: cool && cool.summary, sqlite: sq && sq.summary, docs: docs && docs.summary })}.`)
return { cool, sqlite: sq, docs, final: fin }
