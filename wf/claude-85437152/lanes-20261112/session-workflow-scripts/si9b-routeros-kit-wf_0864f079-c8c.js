export const meta = {
  name: 'si9b-routeros-kit',
  description: 'Render the SI9 route B user RouterOS kit (U0-U9) with the three Recon cleanup corrections, then one adversarial review',
  phases: [
    { title: 'Render', detail: 'one renderer writes the kit files into the canonical route-b/kit folder' },
    { title: 'Review', detail: 'one adversarial reviewer against router facts, P0 kit and the corrections' },
  ],
}
const B = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const K = B + '/route-b/kit'
const REN_SCHEMA = { type: 'object', properties: {
  files: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, sha256: { type: 'string' } }, required: ['path', 'sha256'] } },
  kit_json_sha256: { type: 'string' }, verify_placeholders: { type: 'array', items: { type: 'string' } },
  corrections: { type: 'string' }, open_items: { type: 'array', items: { type: 'string' } } },
  required: ['files', 'kit_json_sha256', 'verify_placeholders', 'corrections', 'open_items'] }
const REV_SCHEMA = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
  findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, file: { type: 'string' }, claim: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'claim', 'evidence', 'fix'] } } },
  required: ['verdict', 'findings'] }
phase('Render')
const ren = await agent(`Render the SI9 route B USER RouterOS kit as files. Write NOTHING else. Do not touch the router, ssh, Docker or git, and give the user nothing; the kit goes to Root for review first.

READ IN FULL, all under ${B} unless a full path is given:
- CLAUDE_SI9_ROUTE_B_DESIGN_V2.json: routeros_kit, steps, cleanup, window_rule, readiness_rule, failure_rule, layout_on_trader_test, native_harness.
- ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json: binding.
- RECON_ROUTE_B_CLEANUP_REVIEW.json: three binding corrections. B2-CLEAN1: 10-files.rsc never deletes a whole run/layer tree merely because the si9b names are absent; census every container root-dir/layer-dir and mount source componentwise (with the leading-slash equivalent) and the original owned creation identities, recheck before the effect, and otherwise KEEP/HOLD the exact directory as explicit cleanup debt. B2-CLEAN2: the 09 rollback compares list/key/expected VALUE for the five env rows without printing the value; a changed row is retained and refused. B2-CLEAN3: all 41 mount removals compare the expected MODE as well as list/src/dst; a mode flip is retained and refused. Include finite DATA hostile controls for these.
- Root's HANDOFF line 'ANSWER 2026-11-09 22:32 UTC TO CLAUDE: ALL15 designanswers' on origin/main docs/HANDOFF.md. Read it with GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show origin/main:docs/HANDOFF.md.
- route-b/IMAGE_BUILD_RECORD.json (R8 52a28134, BYTES 168735744, tar sha256) and route-b/IMAGE_STATIC_CENSUS.json.
- The P0 kit the user already executed for trader-test2/3, under C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/router-test-containers/. It is the measured RouterOS 7.25 command style: guards, :error collision checks, identity-checked removal, restart-policy=no, the ^/?nvme1 form.
- The router facts in C:/Users/NSDAA/CRYPTO/AGENTS.md, section 'What is on the router'.
- The route B source for the exact tool texts, case names and SI9B-* line formats: C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-routeb-4e83 (frozen, read only): scripts/linux_si9_root_control.py ROUTE_B_* and tests/unit/deploy/test_si9_route_b_controls.py.

WRITE into ${K}/ with Python (utf-8, LF):
- U0..U9 as .rsc files, plus the shell-line text files the design names for U3/U6/U7/U8, in the design's numbering.
- KIT-SI9-ROUTE-B.md: an English operator text with each step, its precondition, what to paste back, and the rollback.
- KIT.json in the shape the judge expects (files map path->sha256, image_sha256, image_bytes, plus the VERIFY placeholder list).
- kit_controls.py: the finite DATA hostile controls for B2-CLEAN1/2/3. Exercise each guard on concrete RouterOS-print-shaped DATA; never assert a literal pass (AGENTS lesson 81). Run it with C:/Python314/python.exe -I and report its result.

RULES:
- U0 is read-only prints only.
- Every value that needs U0 output stays an explicit VERIFY:<name> placeholder. List all of them.
- Never touch trader-vps or its /data; never use the product names; no secrets, no KAT value printed.
- Containers trader-si9b-ws/wsx/sbox/probe on unbridged veths 172.31.8.0/24, restart-policy=no, start-on-boot=no. At most one role container runs at a time (Q13).
- U9 cleanup only after Root's acceptance disposition (Q15), with the B2-CLEAN corrections.

RETURN: the files with sha256, the KIT.json sha256, the VERIFY list, how each correction is implemented together with the controls result, and open items.`, { label: 'render:si9b-kit', phase: 'Render', schema: REN_SCHEMA })
if (!ren) return { ren: null }
phase('Review')
const rev = await agent(`Adversarial reviewer, READ ONLY. Review the rendered SI9 route B user kit in ${K} (KIT.json sha256 ${ren.kit_json_sha256}).

Check it against:
- ${B}/CLAUDE_SI9_ROUTE_B_DESIGN_V2.json;
- ${B}/ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json;
- ${B}/RECON_ROUTE_B_CLEANUP_REVIEW.json;
- the executed P0 kit under C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/router-test-containers/;
- AGENTS.md 'What is on the router'.

You may run kit_controls.py yourself with C:/Python314/python.exe -I.

Try to REFUTE the kit. Report concrete defects only, each with file:line:
- any command that could touch trader-vps, product data, the br-vps bridge, the firewall or start-trader-vps;
- a non-read-only line in U0;
- a removal that can delete a directory without the B2-CLEAN1 identity census;
- an env rollback that prints a value or does not compare it (B2-CLEAN2);
- a mount removal without the mode comparison (B2-CLEAN3);
- a missing collision or size guard;
- restart-policy or start-on-boot missing;
- more than one role container able to run;
- a value that should be a VERIFY placeholder but is hardcoded;
- RouterOS 7.25 syntax unlike the executed P0 kit;
- a KAT or secret value in clear;
- a control in kit_controls.py that cannot fail (lesson 81);
- a step whose precondition is assumed rather than measured.

Mark a finding BLOCKING only for a real defect, and give a fix for each.`, { label: 'review:si9b-kit', phase: 'Review', schema: REV_SCHEMA })
return { ren, rev }
