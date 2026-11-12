export const meta = {
  name: 'p5-hardening-defect-fixes',
  description: 'Fix Recon H4-D1..D7 and e-journal H2-D1 on their own branches: author, independent review, fixes',
  phases: [
    { title: 'Author', detail: 'regression tests first, then the minimal fail-closed source fix' },
    { title: 'Review', detail: 'one independent non-author review per branch, with a bite check' },
    { title: 'Fix', detail: 'apply the review issues' },
  ],
}

const VENV = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
const COMMON = `Rules for this task (from AGENTS.md; the user said «ليش تسجل الاخطاء بس بهاند اوف ليش ماتصلحها»: fix what the hardening found):
- Edit ONLY the leased files named below. Never weaken an existing assertion, never add xfail/skip, never use the reserved pytest parametrize name 'request'. Fail closed. Minimal change; follow the plan's semantics exactly; where the plan is ambiguous choose the fail-closed reading and say so in a code comment and in your summary.
- No secrets anywhere. Do not touch docs/HANDOFF.md (the orchestrator does).
- Static checks on changed files: cd <worktree> && ${VENV} -m ruff format <files> && ${VENV} -m ruff check <files> && MYPYPATH="$PWD/src;$PWD" ${VENV} -m mypy --strict <files>
- Native runs only via: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- <paths>   (from the worktree; it may wait for a free Docker slot, that is normal; run it in the background if your Bash tool would time out and wait for it). Report verbatim final lines. A failure is reported as is; fix test bugs, never the assertion intent; under heavy load a DB_WRITE_FAILED/TimeoutError in an UNRELATED test is a load flake: rerun only that test alone and report both runs.
- Do NOT run the full gate (scripts/linux_gate.py gate) or the router; the orchestrator does.
- Commit with a clear message ending with a blank line and "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", then git push origin HEAD:<branch> (never force, never rebase).`

const ITEMS = [
  {
    key: 'recon',
    branch: 'claude/p5-recon-h4-fixes',
    wt: 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-recon',
    author: `Fix the Phase 5 Recon product defects H4-D1..H4-D7 found by the non-author H4 drift adversary.
Worktree: C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-recon, branch claude/p5-recon-h4-fixes (from main 912084e4a).
Evidence: C:/Users/NSDAA/CRYPTO/.cache/hardening/h4/REPORT.md (section "Product defects found") and one reproducer per defect in C:/Users/NSDAA/CRYPTO/.cache/hardening/h4/defects/d1..d7*.py (+ _rig.py; each exits 1 while the defect is present, 0 once fixed). The reproducers import the H4 rig tests/hardening/h4/drift.py, which is NOT on main: it is on branch claude/p5-h4-drift in worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_00fd4d25-c0e-3 (read-only for you; read _rig.py to see how it picks the repo root and point it so the rig comes from that worktree while trader/* comes from YOUR worktree's src; if they cannot run on Windows, run them in the gate image through linux_gate.py pytest by a temporary uncommitted probe test that runs each reproducer as a subprocess and asserts exit 0, then delete the probe).
Plan (the authority): C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md: the Recon sections (7.x: 7.2 L-A/L-B, 7.3 UNKNOWN "a read failed: never 'missing', never 'flat'", 7.4), the D1-D16 rule table (D3 foreign positions: record only; D15 delivery settlement: no alarm), M66, M5-46 and AMENDMENT 5 section 5 E3 (a gfl or gfd order is adopted as a reduce-only close and its fills explain D2; NTC.GUARD_BACKSTOP; no DURABILITY_VIOLATION, no EXCHANGE_FAULT input, no HALTED, no N13 sweep).
Defects: D1 failed allOrders/allAlgoOrders/forceOrders/income read judged CONSISTENT (must be UNKNOWN, fail closed). D2 history cursors move past failed reads: (a) algos/liquidations, (b) one shared _income_since_ms across segments loses a funding fee: cursors must advance per read and per segment only on success. D3 HIGH: Recon._sent_bindings (src/trader/recon/recon.py ~2001) asks sbox write.status only about guard ids in the OPEN stores, so a filled gfl/gfd close is never asked, never explains D2 -> UNKNOWN_POSITION_STATE/EXCHANGE_FAULT/HALTED; guard-role ids seen in fills/allOrders/history must be asked too. D4 delivery settlement fill (settlement_autoclose-) raises an alarm and HALTS (D15: no alarm). D5 a foreign position on a symbol we neither trade nor hold HALTS the venue (D3: record only). D6 a raising VenueReads/sbox call leaves the last consistent pass: entries stay open (must fail closed: entries refused until two agreeing reads). D7 a failed userTrades read over our own stop fill gives EXCHANGE_FAULT instead of UNKNOWN. D8 is OUT of scope (an E17 integration requirement).
Leased files: src/trader/recon/recon.py, src/trader/recon/account.py, src/trader/recon/recovery.py, src/trader/recon/repairs.py and src/trader_domain/recon_model.py ONLY where a defect needs them; NEW tests/unit/recon/test_h4_defects.py; an existing test under tests/unit/recon may change only if it pinned the defective behaviour (justify each such change in the commit message). Reuse tests/unit/recon/e13_support.py and the existing recon test fixtures; the new tests must NOT import tests/hardening (not on main).
Method: (1) write the regression tests first, at least one per defect, and run them natively on leg A BEFORE any source change: each must FAIL for the defect's reason (record the verbatim failures). (2) Make the minimal source fixes. (3) Run tests/unit/recon tests/architecture on leg A and leg B, all GREEN. (4) Run each reproducer d1..d7 against the fixed source: each must exit 0 (report). (5) Static. (6) Commit "recon: fix H4-D1..D7 fail-closed reads, per-read cursors, guard close adoption, D3/D15 classes" and push.
Return: commit sha; per defect: root cause (file:line), fix, test names, the pre-fix failure line, reproducer exit after; leg A/B verbatim lines; static results; any plan ambiguity and the reading chosen.`,
  },
  {
    key: 'ejournal',
    branch: 'claude/p5-ejournal-tail',
    wt: 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-ej',
    author: `Fix the Phase 5 e-journal product defect H2-D1 found by the non-author H2 recovery adversary.
Worktree: C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-ej, branch claude/p5-ejournal-tail (from main 912084e4a).
Evidence: C:/Users/NSDAA/CRYPTO/.cache/hardening/h2/REPORT.md and the reproducer C:/Users/NSDAA/CRYPTO/.cache/hardening/h2/defects/ej_unterminated_row_append.py (+ .output.txt; Linux only, exits 1 while present, 0 once fixed; run it in the gate image through a temporary uncommitted probe test under linux_gate.py pytest that runs it as a subprocess and asserts exit 0, then delete the probe).
Defect: in src/trader/execution/ejournal.py (EmergencyJournal._reload/_append and the chain verify/replay it uses), a final EJ row whose JSON is complete but whose terminating newline is missing (the byte is 0x00, the preallocated filler; _write_all can leave exactly this after a partial pwrite one byte short, then a same-boot reopen) is judged verified=True, torn_tail=False, so the same boot's journal reopens; the next append lands on the SAME line -> EJ_INVALID_ROW + EJ_CHAIN_BREAK and the replay halts; the durable DISPATCH then reads marked_sent=False, so a possibly-sent exit looks NOT_SENT. Required: an unterminated final row is a torn tail (never a verified row), handled exactly like the existing torn-tail path (the plan's E5 rules: read C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md task E5 and the clarification around lines 2351-2373, and the existing torn-tail tests); a possibly-sent DISPATCH must never read as NOT_SENT; never silently truncate evidence beyond what the existing torn-tail rule allows.
Coordination: Codex's open PR48 (branch origin/claude/p6-attestd-runkinds) also edits ejournal.py (lock-owner handoff). Read that diff first: git -C <worktree> fetch -q origin && git -C <worktree> diff origin/main...origin/claude/p6-attestd-runkinds -- src/trader/execution/ejournal.py. Keep your change confined to the tail-judgement lines and avoid the lines PR48 changes, so the later merge is trivial; say in your summary whether the two diffs overlap.
Leased files: src/trader/execution/ejournal.py (tail judgement in _reload/_append/verify only) and NEW tests/unit/execution/test_ejournal_unterminated_tail.py.
Method: (1) write the regression tests first (the physical journal, Linux; the cut == end boundary: complete JSON, missing newline; also: missing newline on a non-final row is still invalid; a well-terminated journal still reopens unchanged) and run them natively on leg A BEFORE the fix: they must FAIL for the defect's reason. (2) Minimal fix. (3) Run tests/unit/execution -k "ejournal or e5 or emergency" plus the new file, and tests/architecture, on leg A and leg B, all GREEN (use pytest -k via the paths if needed: pass the exact test files that cover the e-journal; find them with grep for EmergencyJournal under tests/). (4) The reproducer exits 0. (5) Static. (6) Commit "ejournal: an unterminated final row is a torn tail, never a verified row (H2-D1)" and push.
Return: commit sha; root cause file:line; fix; tests and their pre-fix failure lines; reproducer exit; leg A/B verbatim lines; static; overlap with PR48's diff.`,
  },
]

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    bite: { type: 'string', description: 'verbatim result of running the new tests against main\'s unfixed source' },
    issues: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
      file: { type: 'string' }, line: { type: 'integer' }, problem: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'file', 'line', 'problem', 'fix'] } },
  },
  required: ['verdict', 'bite', 'issues'],
}

const results = await pipeline(
  ITEMS,
  (it) => agent(`${it.author}\n\n${COMMON}`, { label: `author:${it.key}`, phase: 'Author' }),
  (authored, it) => agent(`You are an INDEPENDENT, NON-AUTHOR reviewer (read-only: do not edit the branch, do not commit or push) of branch ${it.branch} in worktree ${it.wt}. Review the diff against main: git -C ${it.wt} fetch -q origin && git -C ${it.wt} diff origin/main...HEAD.
The author's account: ${JSON.stringify(authored).slice(0, 6000)}
The task the author was given:
${it.author}

Check, with evidence from the code and the plan (C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md):
1. Correctness against the plan's semantics for each defect; no new failure mode; fail closed everywhere; nothing that could let an entry through or hide a possibly-sent order; no evidence destroyed.
2. No regression: callers of changed functions (grep), other tests that rely on the old behaviour, the architecture/tripwire rules.
3. BITE: create a temporary detached worktree at origin/main (git -C ${it.wt} worktree add --detach <scratch path under C:/Users/NSDAA/CRYPTO/.claude/worktrees/ named review-${it.key}-bite> origin/main), copy ONLY the new/changed test files from the branch into it, and run them there natively: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <those test files> (may wait for a Docker slot; run in background and wait if needed). Each defect's test must FAIL on main for the defect's reason. Report verbatim. Then remove that scratch worktree (git worktree remove --force <path>).
4. Test quality: not vacuous, assertions name the defect, no xfail/skip, no reserved 'request' parametrize name.
Return the structured verdict; issues only for real problems (blocker/major/minor).`, { label: `review:${it.key}`, phase: 'Review', schema: REVIEW }),
  async (review, it) => {
    if (!review) return { key: it.key, review: null, fix: null }
    if (review.issues.length === 0) return { key: it.key, review, fix: null }
    const fix = await agent(`Apply the independent review issues to branch ${it.branch} in worktree ${it.wt} (you may edit only the files leased in the original task below). For each issue: APPLY, or DECLINE with a concrete reason.
Issues: ${JSON.stringify(review.issues, null, 1)}
Original task (for the lease and context):
${it.author}

${COMMON}
After the fixes: run the changed tests and their neighbours on leg A and leg B, static checks, commit "<area>: apply the independent review fixes" and push.
Return: commit sha, per-issue APPLIED/DECLINED + one line, verbatim leg lines, static results.`, { label: `fix:${it.key}`, phase: 'Fix' })
    return { key: it.key, review, fix }
  },
)
return results
