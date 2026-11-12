export const meta = {
  name: 'si9-route-b-design',
  description: 'Design SI9 route B (real ARM image, user RouterOS kit, native mount/workshop/sbox/Root-init controls), then one adversarial review',
  phases: [
    { title: 'Design', detail: 'one designer: build, kit, native control harness, sequence' },
    { title: 'Critique', detail: 'one adversarial reviewer' },
  ],
}
const W = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const B = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const OUT = B + '/CLAUDE_SI9_ROUTE_B_DESIGN.json'
const DESIGN_SCHEMA = { type: 'object', properties: {
  written_path: { type: 'string' }, sha256: { type: 'string' },
  summary: { type: 'string' },
  steps: { type: 'array', items: { type: 'object', properties: {
    step: { type: 'string' }, actor: { type: 'string', enum: ['CLAUDE', 'ROOT', 'USER'] }, what: { type: 'string' }, preconditions_measured: { type: 'string' }, evidence: { type: 'string' } },
    required: ['step', 'actor', 'what', 'preconditions_measured', 'evidence'] } },
  user_routeros_kit: { type: 'string' }, source_delta: { type: 'string' },
  open_questions_for_root: { type: 'array', items: { type: 'string' } } },
  required: ['written_path', 'sha256', 'summary', 'steps', 'user_routeros_kit', 'source_delta', 'open_questions_for_root'] }
const CRIT_SCHEMA = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['SOUND', 'NEEDS_CHANGES'] },
  findings: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, claim: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } },
    required: ['severity', 'claim', 'evidence', 'fix'] } } },
  required: ['verdict', 'findings'] }
phase('Design')
const design = await agent(`DESIGN ONLY: no source edits, commits, Docker builds, ssh, router or pytest. Repository: ${W} at claude/p6-si9-init 8e96edfe4. Read it with cat/grep/sed or GIT_OPTIONAL_LOCKS=0 git show (origin/main for docs/HANDOFF.md).

CONTEXT. Route A of SI9 ADV-12 is now natively GREEN on trader-test (.3). It was a controlled layout without real mounts: Root's line 'ANSWER 2026-11-09 20:14 UTC TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL ROOT-SI9-ADV12-8E96-ARM-A terminalGREEN'. Root asks Claude to continue Route B and not repeat Route A.

Route B was defined in docs/HANDOFF.md. Read the line starting '- **TO ROOT FROM CLAUDE 85437152 (2026-11-09 09:45 UTC)' and its sub-bullets, and Root's answer 'ANSWER 2026-11-09 09:17 UTC TO CLAUDE: FULL09:45SI9route'. In short:
- C-WS-ADV12-1: positive workshop first start and restart.
- C-WS-ADV12-2: mount-shape refusals on a real RouterOS mount table.
- C-WS-ADV12-4: sbox step 0 reading the ro export.
- C-WS-ADV12-6: fresh 0777 roots HOLD.
- End-to-end Root init over root.sock with the 3-FD exchange.
All of this needs a real arm64 image and real test containers (workshop + sbox, with sources on nvme1/test) created by the user.

Root's binding terms:
- B is the actual IMAGE/release-stage control.
- No x86 IMAGE route and no waiver.
- Prepare the exact user RouterOS act kit only after a validated current ARM context, source, deps, census and rollback; never execute a user act yourself.
- The ARM image build may use the existing build procedure.
- All acceptance and runtime controls are native only; there are no emulated ARM tests.
- Route B still BLOCKS full 5/6.

Read also:
- AGENTS.md: the router facts, the 'Testing on the router' bullets, lessons 70-78, and 'TEST CAPACITY'.
- docs/spec/master-prompt.md and docs/spec/readme-answers.md, wherever SI9, the safe box (sbox), the workshop, /data/sb, /data/si, si-out or Root init are specified. Grep for them.
- The SI9 design and ACK files in ${B}: list them and read the init/route ones.
- The Route A source: tests/unit/deploy/test_si9_native_controls.py and scripts/linux_si9_root_control.py (the harness and its case pattern).
- scripts/deploy/build_image_context.py and the Dockerfile(s) it uses.
- deploy/router/supervisor.py (sbox/workshop mount observations, workshop start/restart, step 0).
- src/trader_safebox (Root init, root.sock, the 3-FD exchange).
- scripts/router_test_image.py, and the existing user kit for trader-test2/3 under C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/router-test-containers/ (KIT files: the exact RouterOS command style and preconditions the user already executed).
- scripts/linux_gate.py (router targets ROUTER_TEST_TARGETS / RouterTarget, router-role, root-control).

PRODUCE a concrete, minimal Route B design:
(1) The ARM image. Which image (product IMAGE vs test image); the exact build from frozen source by the existing procedure; output tar path and name on nvme1; the sha256/size record; locked deps; static census; what is NOT run on the laptop.
(2) The user RouterOS kit. Container names, interfaces/IPs on br-vps, firewall rules needed (today forward accepts laptop -> .2-.3 tcp/22 only), mounts from nvme1/test/* to /data/sb (rw) and /data/si, si-out (ro for sbox), envs, memory, start-on-boot=no, root-dir/layers, and exact rollback commands. Measure first against the facts in AGENTS and the KIT; state every assumption as a precondition to measure.
(3) The native control harness for each Route B control: where it runs (inside the new containers? through trader-test? over ssh?), how it is source-pinned like Route A, which identities/mounts each needs, and its oracle literals and refusal words. Measure preconditions before effects (lesson 75). Use no emulated ARM.
(4) The ordered steps with the actor (CLAUDE / ROOT / USER), the evidence of each step, the rollback, and the cleanup.
(5) The source delta: files and functions, the owner/lease each falls under, and which ones need Root's release.
(6) Open questions for Root.
Keep it minimal. Reuse existing tools and patterns. Invent no framework, no LIVE, no credentials or private keys, no product data and nothing in trader-vps.

WRITE the design as one JSON file to ${OUT}, with Python, encoding utf-8, newline \\n. Report its sha256 and return the structured summary.`, { label: 'design:si9-route-b', phase: 'Design', schema: DESIGN_SCHEMA })
if (!design) return { design: null }
phase('Critique')
const critique = await agent(`Adversarial reviewer. READ ONLY in ${W} (cat/grep/git show; no edits, Docker, ssh, router or pytest). Read the Route B design ${OUT} (sha256 ${design.sha256}) and the sources it cites. Try to REFUTE it. Report concrete defects only, each with file:line or document evidence:
- a step that runs emulated ARM or tests on the laptop as acceptance;
- a user RouterOS command that conflicts with the measured router facts (bridge, IPs, firewall, mounts, nvme1 paths, container names in AGENTS.md and the trader-test2/3 KIT under C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/router-test-containers/), or that could touch trader-vps/product data;
- a missing or wrong rollback;
- a control whose preconditions are assumed rather than measured;
- a mount shape that differs from what the supervisor actually checks;
- a Root init path that does not match src/trader_safebox;
- source pinning or identity weaker than Route A;
- a step that Claude assigns to itself but that belongs to the user or to Root;
- anything the spec (master-prompt/readme-answers) requires for SI9 Route B that the design omits.
Mark a finding blocking only if it is a real defect, and give a concrete fix for each.`, { label: 'critique:si9-route-b', phase: 'Critique', schema: CRIT_SCHEMA })
return { design, critique }
