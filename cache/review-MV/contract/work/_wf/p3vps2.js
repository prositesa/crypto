export const meta = {
  name: 'router-vps-image-0-1-2',
  description: 'Fix the two problems the first real start on the MikroTik showed (RouterOS kills PID 1 at once because SIGTERM is not caught; sshd refuses keys because of bad ownership or modes of /etc/ssh), rebuild trader-vps 0.1.2 for linux/arm64, test, review, export',
  whenToUse: 'After the first start of trader-vps 0.1.1 on RouterOS 7.24.5 on 2026-10-15',
  phases: [
    { title: 'Build', detail: 'fix, rebuild, test under arm64 emulation' },
    { title: 'Review', detail: 'runtime and security adversaries' },
    { title: 'Fix', detail: 'confirmed findings, final export' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const DOCKER = 'C:/Program Files/Docker/Docker/resources/bin/docker.exe'

const COMMON = `
PROJECT ROOT ${ROOT}. The image definition is ${ROOT}/deploy/router/ (Dockerfile, entrypoint.sh, sshd_config, profile.sh, README.md, to_docker_archive.py); version 0.1.1 was built, reviewed and then started for real on the user's MikroTik CCR2116 (RouterOS 7.24.5, container package). Another workflow may run at the same time: never touch src/, tests/ (except tests/unit/scaffold if needed), config/, .cache/review*; never revert, stash, reset or clean; no git commits. Docker: ${DOCKER} (buildx, linux/arm64 under emulation). Only these downloads are approved: the pinned python:3.14-slim-trixie base (already cached) and Debian packages from deb.debian.org (for example dumb-init if you choose it). Nothing else: no npm, no pip, no GitHub files, no scripts from the internet. Outputs under ${ROOT}/.cache/router/ only. No private key or *.pem/*.key/id_ed25519* file in the repository tree.
WHAT THE ROUTER LOG SHOWED (verbatim facts, 2026-10-15):
1. First line of the entrypoint: "root powers: CapEff 0000003fffffffff; uid map (inside outside count) 0 32768 1878523903; unprivileged ports start at 1024". So RouterOS gives every capability, a user namespace (inside 0 = outside 32768), and devpts was not complained about.
2. The host key was created, the authorized key was accepted (fingerprint logged), sshd listened on port 22. Then the first login: "Authentication refused: bad ownership or modes for directory /etc/ssh" followed by "Failed publickey for trader". sshd StrictModes rejected the path of /etc/ssh/authorized_keys/trader because /etc/ssh had a wrong owner or mode on the router (RouterOS extracted the root file system itself, under its user namespace, and created the mount point /etc/ssh/keys from usb1/vps/sshkeys inside /etc/ssh; the exact owner and mode on the router are not known yet).
3. "srclimit_penalise: ipv4: new 192.168.0.100/32 deferred penalty of 5 seconds for penalty: failed authentication".
4. On a stop (05:01:02): "*** stop", then "*** signal 15 (Terminated) not caught, kill immediately", then "exited with signal 9 (Killed)", then "*** restart". RouterOS evidently checks whether PID 1 CATCHES the stop signal (as reported in /proc/1/status SigCgt) and sends SIGKILL at once when it does not. tini blocks signals and waits for them with sigtimedwait, so its SigCgt does not show SIGTERM, and the graceful 8-second stop of the entrypoint never ran.
5. sshd lines in the RouterOS log end with a stray "r" (a carriage return from sshd -e output), for example "Server listening on 0.0.0.0 port 22.r".
6. From "*** started" to the first entrypoint line took about 50 seconds on the first start (HDD on USB); this is probably RouterOS preparing the mounts; just note it.
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: {
    area: { type: 'string' },
    complete: { type: 'boolean' },
    summary: { type: 'string' },
    files_changed: strArr,
    image: { type: 'object', properties: { tag: { type: 'string' }, tar_path: { type: 'string' }, tar_bytes: { type: 'number' }, tar_sha256: { type: 'string' } } },
    tests: strArr,
    deviations: strArr,
    not_done: strArr,
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string' }, problem: { type: 'string' }, proposed_fix: { type: 'string' } }, required: ['id', 'severity', 'problem'] } },
  },
  required: ['area', 'complete', 'summary', 'not_done'],
}
async function run(label, phaseName, prompt) {
  let r = await agent(prompt, { label, phase: phaseName, schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: OUT }) }
  return r
}

phase('Build')
const build = await run('build', 'Build', COMMON + `
ROLE: Engineer. Make trader-vps 0.1.2:
(A) PID 1 must CATCH SIGTERM, SIGINT and SIGQUIT with real signal handlers (visible as set bits in SigCgt of /proc/1/status) AND still reap every orphaned zombie AND keep the graceful stop of 0.1.1 (SIGTERM to every process, wait up to 8 s, SIGKILL the rest, exit 0 on a requested stop, exit 1 when sshd dies by itself). Measure SigCgt of PID 1 under docker for each candidate you consider (tini, tini with other flags, Debian dumb-init, the POSIX sh entrypoint itself as PID 1 with trap and a reaping loop) and choose one that satisfies all of this; report the measured SigCgt values. Test zombie reaping with an orphan, the graceful stop with programs in tmux, nohup and an SSH session, and that docker stop still finishes in about 1 s when everything obeys.
(B) On EVERY start, before sshd runs, the entrypoint must make the whole StrictModes path correct and log each change: / and /etc and /etc/ssh and /etc/ssh/authorized_keys owned by root:root and not group- or world-writable (755), /etc/ssh/authorized_keys/trader root:root 644, /etc/ssh/keys root 700 and the host key root 600, /home/trader trader 700 (not 750: the AI tool logins live there), /data trader 750. Reproduce the router failure under docker (start a container whose /etc/ssh is owned by another uid or is mode 777 or 775, for example with chown 65534 and chmod in a derived throwaway layer or a bind mount of /etc/ssh/keys from a directory with odd modes) and prove that 0.1.1 refuses the key and 0.1.2 logs the fix and accepts it.
(C) Strip the carriage return from sshd log lines before they reach stdout, set DebianBanner no, keep everything else of 0.1.1.
Rebuild for linux/arm64, export .cache/router/trader-vps-0.1.2-arm64.tar (docker save) with size and sha256, also the docker-archive fallback with to_docker_archive.py, update README.md (the version, the hashes, the new PID 1, the self-healing of modes, a short "on RouterOS" section with what the router log showed), and re-run the full 0.1.1 test list plus the new tests. Report every test with its result.`)
if (!build || !build.complete) throw new Error('build did not finish: ' + JSON.stringify(build && build.not_done))
const facts = JSON.stringify({ files: build.files_changed, image: build.image, tests: build.tests, deviations: build.deviations })

phase('Review')
const RULES = `
REVIEW RULES: do not change deploy/ or docs/. Scratch under .cache/router/review2-<label>/, your own containers named with your label and removed at the end. Findings with severity critical, major or minor, evidence and a proposed fix. The engineer reported: ${facts}
`
const reviews = await parallel([
  () => run('runtime', 'Review', COMMON + RULES + `
ROLE: Runtime adversary for 0.1.2. Verify under arm64 emulation: SigCgt of PID 1 shows TERM, INT and QUIT; docker stop and docker kill -s INT and -s QUIT stop gracefully; a program ignoring SIGTERM is killed after the grace; zombies of orphans are reaped (create 50); sshd death makes the container exit 1; 20 restarts on the same volumes keep host key and modes; the StrictModes self-healing works when /etc/ssh, /etc/ssh/authorized_keys, / or /etc have bad owner or mode, and when the /etc/ssh/keys mount point has odd modes; a stray carriage return no longer appears in the log. Also simulate a user namespace if Docker Desktop allows it (userns-remap is not required; say what you could and could not reproduce of the RouterOS uid map 0 -> 32768).`),
  () => run('security', 'Review', COMMON + RULES + `
ROLE: Security reviewer for the 0.1.2 diff. Check that the new PID 1 and the mode fixing cannot be abused by the trader account (symlink or hard-link attacks on paths that root chowns or chmods at start, races, following links out of the volumes, TOCTOU), that nothing runs as root longer than needed, that the logging change cannot be used to inject fake log lines into the RouterOS log, and that sshd -T still shows the 0.1.1 hardening plus DebianBanner no.`),
])

phase('Fix')
const findings = []
for (const c of reviews) { if (c && c.findings) for (const f of c.findings) findings.push({ from: c.area, ...f }) }
const blocking = findings.filter(f => f.severity === 'critical' || f.severity === 'major')
log('findings ' + findings.length + ', critical or major ' + blocking.length)
let fix = null
if (blocking.length > 0) {
  fix = await run('fix', 'Fix', COMMON + `
ROLE: Engineer. Fix every finding below in deploy/router/, rebuild as 0.1.3 for linux/arm64, export .cache/router/trader-vps-0.1.3-arm64.tar and its docker-archive fallback with sizes and sha256, update the README, re-run all tests plus a regression test per finding. Findings: ${JSON.stringify(blocking)}`)
}
return { build, reviews, fix, findings }
