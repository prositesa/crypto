export const meta = {
  name: 'router-vps-image',
  description: 'Build the local mini-VPS container image for the MikroTik CCR2116 (Debian 13 + Python 3.14 + SSH, linux/arm64), test it under emulation, review it independently, fix, and export the tar for the router',
  whenToUse: 'The user decided on 2026-10-15 to run the program in a container on his MikroTik CCR2116 and approved the downloads',
  phases: [
    { title: 'Build', detail: 'Dockerfile, entrypoint, sshd config, local arm64 build and tests' },
    { title: 'Review', detail: 'security, runtime adversary, RouterOS compatibility' },
    { title: 'Fix', detail: 'fix confirmed findings, rebuild, final checks' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const DOCKER = 'C:/Program Files/Docker/Docker/resources/bin/docker.exe'

const COMMON = `
PROJECT: autonomous multi-AI crypto trading program, project root ${ROOT} (git repository, HEAD has Phase 3; another workflow, the Phase 3 hardening round, is running at the same time: never touch src/, tests/ other than tests/unit/scaffold if you must, config/ or the .cache/review* folders, and never revert, stash, reset or clean anything; no git commits).
DECISION OF THE USER (2026-10-15): the program will run on his own MikroTik router CCR2116-12G-4S+ (ARM64, 16 cores at 2 GHz, 16 GiB RAM, RouterOS 7.24.5 with the container package, device-mode container enabled), inside ONE container that works like a small private VPS: Debian 13 (trixie) with Python 3.14, an SSH server, persistent storage on the external disk usb1 (2 TB ext4 HDD, mounted at usb1), automatic start on boot. The trading program itself is NOT deployed now (its Linux port comes later); the AI brain of the program (the official Claude and ChatGPT command-line tools, Node.js based) will run inside this same container later, so Node.js and npm must be present, but the AI tools themselves are NOT installed now (the user installs and logs in himself later).
APPROVED DOWNLOADS ONLY: the official Docker Hub image python:3.14-slim-trixie for linux/arm64 (pin it by digest once pulled) and Debian packages from the official Debian mirrors needed for the image (for example openssh-server, nodejs, npm, ca-certificates, tzdata, tini or a Debian-packaged supervisor, sqlite3, git, curl, procps, less, nano, tmux). NOTHING else may be downloaded: no other images, no npm packages, no pip packages, no scripts piped from the internet, no GitHub release files.
DOCKER: ${DOCKER} (Docker Desktop is running; buildx supports linux/arm64 under emulation). Build outputs, throwaway test keys and logs go ONLY under ${ROOT}/.cache/router/ (git-ignored). Never put a private key, a .pem/.key file or anything named id_ed25519* inside the repository tree (a test forbids it). Remove your test containers and volumes when you finish; leave the built image.
FILES: the image definition lives in ${ROOT}/deploy/router/ (new folder). The project test tests/unit/scaffold/test_layout.py requires every top-level directory to be named in docs/ARCHITECTURE.md section 6 "Repository layout": add ONE line there for deploy/ (what it holds), and run that test file. Keep files small and commented like the rest of the repository; no large documents. Plain ASCII, LF line endings (.gitattributes), shell scripts POSIX sh.
SECURITY BASELINE: SSH by public key only (PasswordAuthentication no, KbdInteractiveAuthentication no, PermitRootLogin no, AllowUsers trader, no agent or TCP forwarding unless needed, modern key types only); one non-root user trader (uid 1000) with no sudo and no password; the root account locked; host keys generated on first start and kept on the persistent volume so they never change on an image update; the authorized public key is given at run time through an environment variable (a public key is not secret) and validated strictly before it is written (exactly one ssh-ed25519 or ecdsa key line, no options, no newlines, no shell metacharacters reach a shell); nothing secret is baked into the image; PID 1 is a real init (tini or equivalent) so signals and zombies are handled and a stop finishes within a few seconds; logs go to stdout and stderr; timezone UTC; PYTHONUTF8=1; persistent paths /home/trader and /data and /etc/ssh/keys (or equivalent) declared and documented.
Be honest about anything not done or not verified.
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: {
    area: { type: 'string' },
    complete: { type: 'boolean' },
    summary: { type: 'string' },
    files_changed: strArr,
    image: { type: 'object', properties: { tag: { type: 'string' }, base_digest: { type: 'string' }, tar_path: { type: 'string' }, tar_bytes: { type: 'number' }, tar_sha256: { type: 'string' } } },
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
ROLE: Engineer. Write deploy/router/ (Dockerfile with the base image pinned by digest for linux/arm64, the entrypoint script, the sshd configuration, a .dockerignore, and a SHORT README.md with: what the image is, how it is built, the run-time environment variables, the persistent paths, and the exact build and export commands). Build it for linux/arm64 with buildx, tag trader-vps:0.1.0, load it, and export it with docker save to .cache/router/trader-vps-0.1.0-arm64.tar; record its size and sha256. Test it under emulation with docker run --platform linux/arm64 and named volumes for the persistent paths: a throwaway ed25519 key made under .cache/router/test-keys logs in as trader; password login, root login and a wrong key are refused; python3 --version is 3.14.x, node and npm run, the user is uid 1000 without sudo, the timezone is UTC; the host key fingerprint is the SAME after the container is removed and created again on the same volumes; docker stop returns within 10 seconds; an invalid AUTHORIZED_KEY value (two keys, options, a newline, shell metacharacters, an rsa key) is refused without being written and the reason is logged; with no key at all the container still starts and says plainly that nobody can log in. Then add the one line to docs/ARCHITECTURE.md section 6 and run tests/unit/scaffold/test_layout.py. Report the image facts in "image" and every test with its result in "tests".`)
if (!build || !build.complete) throw new Error('build did not finish: ' + JSON.stringify(build && build.not_done))
log('build: ' + build.summary.slice(0, 300))
const facts = JSON.stringify({ files: build.files_changed, image: build.image, tests: build.tests, deviations: build.deviations })

phase('Review')
const RULES = `
REVIEW RULES: do NOT change files under deploy/ or docs/. Scratch only under .cache/router/review-<your label>/ and your own test containers (named with your label, removed at the end). Run the image the engineer built (trader-vps:0.1.0). Put each defect in findings with severity critical, major or minor, the evidence (command and output) and a proposed fix.
The engineer reported: ${facts}
`
const reviews = await parallel([
  () => run('security', 'Review', COMMON + RULES + `
ROLE: Security reviewer. Read every file of deploy/router/ and inspect the built image (docker image inspect, docker history, a shell in a test container). Attack: sshd configuration (sshd -T output: every authentication and forwarding option, ciphers, kex, MACs, LoginGraceTime, MaxAuthTries, banner), users and groups, file ownership and modes of /home/trader, .ssh, /data and the host keys, setuid binaries present, packages that are not needed, anything secret or personal in layers or history, the entrypoint (injection through AUTHORIZED_KEY or other variables, unsafe temp files, races, running as root longer than needed), the pinning of the base image, apt sources and their signatures, the default PATH, what an attacker with the trader account could do to the router through the container (devices, capabilities, mounts the image expects), and logging of secrets.`),
  () => run('runtime', 'Review', COMMON + RULES + `
ROLE: Runtime adversary. Under emulation (linux/arm64): kill sshd and check that the init restarts it or that the container exits so that the router can restart it (state which, and whether that is what RouterOS auto-restart-interval needs); send SIGTERM and SIGINT and time the stop; create zombie processes and check reaping; fill the /data volume to 100 percent and check that SSH still works; restart the container 20 times on the same volumes and check host keys, authorized_keys and file ownership stay correct; start with a read-only root file system if possible and report what breaks; measure memory (RSS) and image size; check the clock behaviour (the container uses the host clock: confirm nothing in the image tries to set the time); check that UTF-8 Arabic text prints correctly in python3 and in the shell.`),
  () => run('routeros', 'Review', COMMON + RULES + `
ROLE: RouterOS compatibility reviewer. Using the official MikroTik documentation (WebFetch https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container and the pages it links for veth, mounts and envs; manual.mikrotik.com may answer 403) check that the exported tar is in a form RouterOS 7.24 can import with /container/add file=... (docker save archive versus OCI layout, compression, single platform arm64, the manifest), that ENTRYPOINT, CMD, USER, WORKDIR and VOLUME of the image behave correctly under RouterOS (which does not honour every Dockerfile field the same way: say exactly what the documentation states and what is UNVERIFIED), how the persistent paths map to /container/mounts (src on usb1, dst in the container; what happens on first use when src is empty, which the documentation describes), how AUTHORIZED_KEY is passed with /container/envs, the stop-signal, memory-high, cpu-list, start-on-boot and auto-restart-interval properties, and the dns property. Produce in "summary" a DRAFT command list for the router with placeholders for the values that only the user's router can give (LAN subnet and interface list names, the laptop address, the existing firewall rule positions), clearly marked as a draft that must be checked against the user's router output; mark every property name you could not confirm for 7.24 as UNVERIFIED.`),
])

phase('Fix')
const findings = []
for (const c of reviews) { if (c && c.findings) for (const f of c.findings) findings.push({ from: c.area, ...f }) }
const blocking = findings.filter(f => f.severity === 'critical' || f.severity === 'major')
log('findings ' + findings.length + ', critical or major ' + blocking.length)
let fix = null
if (blocking.length > 0) {
  fix = await run('fix', 'Fix', COMMON + `
ROLE: Engineer. Fix every finding below in deploy/router/ (and the README), rebuild trader-vps as version 0.1.1 for linux/arm64, export .cache/router/trader-vps-0.1.1-arm64.tar with size and sha256, and re-run the engineer's full test list plus a regression test for each fixed finding. If you judge a finding wrong, say why in deviations. Findings: ${JSON.stringify(blocking)}`)
}
const routerDraft = reviews[2] ? reviews[2].summary : ''
return { build, reviews, fix, findings, routerDraft }
