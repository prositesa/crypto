export const meta = {
  name: 'si9b-image-static-census',
  description: 'Write and run the static census of the built route B arm64 image (no image code run), then one independent review',
  phases: [
    { title: 'Census', detail: 'write the cache producer, run it on the saved tar' },
    { title: 'Review', detail: 'one independent reviewer recomputes key facts' },
  ],
}
const R = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
const D = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109/CLAUDE_SI9_ROUTE_B_DESIGN_V2.json'
const W = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-si9b-image-8e96edfe'
const TAR = 'C:/Users/NSDAA/CRYPTO/.cache/router/trader-vps-0.2.1-si9b-8e96edfe-arm64.tar'
const CTX = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/si9b-image-8e96edfe/context'
const CEN_SCHEMA = { type: 'object', properties: {
  producer: { type: 'string' }, producer_sha256: { type: 'string' }, output: { type: 'string' }, output_sha256: { type: 'string' },
  verdict: { type: 'string', enum: ['CENSUS_GREEN', 'CENSUS_RED', 'INCOMPLETE'] },
  checks: { type: 'array', items: { type: 'object', properties: { name: { type: 'string' }, result: { type: 'string' }, detail: { type: 'string' } }, required: ['name', 'result', 'detail'] } },
  deviations: { type: 'array', items: { type: 'string' } } },
  required: ['producer', 'producer_sha256', 'output', 'output_sha256', 'verdict', 'checks', 'deviations'] }
const REV_SCHEMA = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
  findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, claim: { type: 'string' }, evidence: { type: 'string' } }, required: ['severity', 'claim', 'evidence'] } } },
  required: ['verdict', 'findings'] }
phase('Census')
const cen = await agent(`Write and run the STATIC census of the built SI9 route B image.

Read the design's image.static_census section in ${D} first and implement exactly that. The image is the saved docker archive ${TAR} (sha256 52a281349ff27fb80caa898f0ed18d1ca39f741785a111951dfa341e3ddea2e6, 168735744 bytes). Its build record is ${R}/IMAGE_BUILD_RECORD.json, the build context is ${CTX}, and the source is the frozen worktree ${W} at 8e96edfe4. Read that worktree only; never edit, commit or switch it (AGENTS lessons 73 and 78).

STRICTLY STATIC: read the tar with Python tarfile/json only. Never run, load, import or emulate any image code. No docker run, no qemu, no pip install from the image.

Reuse the existing static readers where they apply: scripts/router_test_image.py and any container_checks module in the repo. Grep for them in ${W}.

Checks, per the design:
- tar sha256 and size equal the record;
- manifest and config: architecture arm64, os linux, Entrypoint, the Env NAMES (no TRADER_* name), the 5 Volumes, Healthcheck, StopSignal, labels;
- diff_ids: the config rootfs.diff_ids equal the sha256 of each layer tar, and layer[4] is the reviewed 606321e1;
- merged filesystem view (apply the layers in order, honouring whiteouts): every path the context bakes into the image has bytes equal to the context file sha256;
- /opt/sbox-bootstrap: directories 0555, files 0444, the venv python 0555;
- the installed site-packages bytes equal the RECORD hashes of the 4 wheels in ${CTX}/safe-box-wheels;
- no /etc/ssh/ssh_host_* file;
- no setuid or setgid file anywhere;
- no occurrence of the public KAT tvk1 key text in any file (take the KAT value from the repo fixture the design names);
- /etc/passwd and /etc/group rows: the reviewed package layer's rows appear byte-equal and in order, followed by exactly the Dockerfile's later account rows in command order, as the design states.

Write the producer to ${R}/si9b_image_census.py (Python 3.14 stdlib only, utf-8, LF). Run it with C:/Python314/python.exe -I. Write its output to ${R}/IMAGE_STATIC_CENSUS.json: canonical JSON with every check, its result (PASS/FAIL/UNMEASURED) and a short detail.

A FAIL stays FAIL. Never tune a check to pass. If a design rule is ambiguous, record it as UNMEASURED with the reason, never as PASS.

Return the producer and output sha256, the verdict (CENSUS_GREEN only if every check is PASS), the per-check list, and any deviations from the design.`, { label: 'census:si9b-image', phase: 'Census', schema: CEN_SCHEMA })
if (!cen) return { cen: null }
phase('Review')
const rev = await agent(`Independent reviewer of the SI9 route B image static census. READ ONLY: do not edit ${R} files. You may run your own separate stdlib Python reads of the tar.

Inputs:
- the producer ${R}/si9b_image_census.py (sha256 ${cen.producer_sha256});
- its output ${R}/IMAGE_STATIC_CENSUS.json (sha256 ${cen.output_sha256});
- the design's image.static_census in ${D};
- the tar ${TAR}.

Verify:
- Recompute independently at least these facts from the tar: tar sha256, config arch/os/entrypoint/volumes/env names, diff_id of layer[4], absence of /etc/ssh/ssh_host_*, absence of setuid/setgid files, and the site-packages RECORD equality for one wheel.
- Check that the producer is strictly static: it never runs image code.
- Check that every design check is present, and that no FAIL or UNMEASURED was turned into a PASS.
- Check that the whiteout handling is correct in the merged view.

Report BLOCKING only for a concrete defect, with evidence.`, { label: 'review:si9b-census', phase: 'Review', schema: REV_SCHEMA })
return { cen, rev }
