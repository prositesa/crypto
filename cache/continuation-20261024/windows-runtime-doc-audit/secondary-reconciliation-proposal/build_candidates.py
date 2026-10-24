"""Three claimed docs only: recover originals, prepare Linux/A3 candidate; no imports/tests."""
import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/windows-runtime-doc-audit/secondary-reconciliation-proposal"
FILES = ("docs/SECURITY.md", "docs/DEPLOYMENT_DESKTOP.md", "docs/GLOSSARY.md")
originals = {p: (WT / p).read_bytes() for p in FILES}
rows = {p: raw.decode("utf-8").splitlines(keepends=True) for p, raw in originals.items()}
changes = []
inserts = []


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def edit(path: str, number: int, text: str, reason: str) -> None:
    old = rows[path][number - 1]
    ending = old[len(old.rstrip("\r\n")):]
    rows[path][number - 1] = text + ending
    changes.append({"path": path, "original_line": number, "before": old.rstrip("\r\n"),
                    "after": text, "reason": reason})


def replace(path: str, number: int, pairs: list[tuple[str, str]], reason: str) -> None:
    value = rows[path][number - 1].rstrip("\r\n")
    for old, new in pairs:
        if old not in value:
            raise ValueError(f"Missing preimage at {path}:{number}: {old}")
        value = value.replace(old, new)
    edit(path, number, value, reason)


def history(path: str, number: int, note: str = "Retired Windows mechanism; non-platform requirements remain subject to the current amendments.") -> None:
    value = rows[path][number - 1].rstrip("\r\n")
    tag = f"**Historical platform record ({note})** "
    if value.startswith("|"):
        cells = value.split("|")
        # Keep the row identifier/name intact; label its substantive description cell.
        index = 2 if len(cells) > 3 else 1
        cells[index] = " " + tag + cells[index].lstrip()
        value = "|".join(cells)
    else:
        value = tag + value
    edit(path, number, value, "Explicit local historical status, no current Windows operation or evidence transfer.")


def insert_before(path: str, number: int, text: str, reason: str) -> None:
    inserts.append({"path": path, "before_original_line": number, "text": text,
                    "reason": reason})


S, D, G = FILES
A3 = (
    "Q-SI3-1/A3 (user 2026-10-23) authorizes the program-side native Linux CORE vault and its current KeyManager/raw-key custody until SI9, alongside the separately built SI3 safe-box vault. Both use the same pinned L6 format and shared known-answer DATA; no code import crosses the boundary, and the program does not use the box vault before SI9. SI9 migrates the data and removes the CORE copy. No TMP-SB-L6 shim, cross-import/AR-SB-02 exception, locked-INVARIANT change or change to the 5-second vault-lock budget is authorized."
)
PLACEMENT = (
    "All product runtime (core, risk, execution, storage, portal and brain coordination) belongs on the CCR2116's Linux containers. Preserve the separate trader-vps, trader-brain, trader-sbox and trader-workshop boundaries; this is not an instruction to merge them. The laptop is only a development/build/test/sync/browser client; runtime continuity must not depend on Windows or laptop uptime."
)
STATE = (
    "These are current platform requirements, not a claim that the complete backend, portal, supervision, e-mail or deployment is implemented, accepted or LIVE. Actual readiness requires the existing component/native gates. Dated Windows measurements and retired recipes retained below are history only; their API names are neither current dependencies nor optional product runtime paths. Non-platform risk limits, authority/authentication rules, invariants and provider constraints are unchanged and remain governed by the later user amendments."
)
insert_before(S, 7, "> **Current Linux/router and custody target (2026-10-25).** " + PLACEMENT + "\n\n" + A3 + "\n\n" + STATE + "\n\n", "Current target before legacy departure record.")
replace(S, 7, [("USER DEPARTURES 2026-10-09 in force in this document", "USER DEPARTURES 2026-10-09 (historical platform framing; non-platform decisions remain subject to later user amendments)"), ("while the PC is offline", "while the router runtime is offline")], "Do not present the old Windows threat posture as current deployment.")
replace(S, 15, [("code running as the user's Windows account", "code that compromises the authorized Linux custody/ADMIN process")], "Same-authority residual, without claiming a Windows account or that the isolated brain can read keys.")
replace(S, 23, [("the Windows profile of user A", "the private Linux runtime/data/profile ownership boundaries")], "Asset is current Linux identity/data, not a Windows profile.")
replace(S, 24, [("malicious code running as user A", "malicious code compromising the authorized runtime identity")], "Platform-neutral attacker; no new ADMIN permission.")
replace(S, 28, [
    ("keys only in `core` memory", "keys only within the approved CORE/KeyManager and safe-box custody boundaries under Q-SI3-1 until SI9"),
    ("harness isolation L2/L3 only if the user configures it (5)", "the approved Linux brain/container identity boundary (5)"),
    ("Same-user code can read Credential Manager and `core` memory", "Historical Windows same-user code could read Credential Manager and `core` memory"),
    ("GO LIVE runs at L1, so the trade key is readable by any code running as the user, including the harness's own CLI children", "the old Windows GO LIVE design ran at L1 with a same-user readable trade key, including by harness CLI children"),
], "Current Linux mitigation plus retained historical Windows disclosure; no A3 keyless claim.")
replace(S, 33, [("Job Object kill", "native Linux process-tree lifecycle termination")], "Lifecycle requirement, not an implemented backend claim.")
replace(S, 37, [("separate DACLs", "separate authenticated Linux channel ownership/permissions"), ("the same SID can open ADMIN", "in the historical Windows layout the same SID could open ADMIN")], "Retain channel/token/ADMIN rules, retire SID/DACL mechanism.")
edit(S, 43, "| SC-T16 | AS2, AS6 | Lost or stolen router/storage | The approved encrypted Linux vault and router-held key arrangement (Q-SI3-1/A3); private file ownership/permissions; revoke compromised keys at the exchange. Historical Windows logon/DPAPI protection is not a Linux backend | Physical/storage and backend readiness require their own native evidence; no plaintext fallback |", "Current physical target and existing Linux custody law; no new cryptographic algorithm.")
history(S, 48, "retired WSL2/Hyper-V networking recipe; current Linux channel/profile rules govern")
history(S, 49, "old Windows/no-off-PC alert framing, superseded by the mandatory Linux e-mail amendment below; delivery remains OPEN")
replace(S, 56, [("Zone A: user A, trusted", "Zone A: authorized Linux product services on CCR2116")], "Logical diagram, not a shared Windows account.")
replace(S, 61, [("Zone H: harness identity, no secrets", "Zone H: trader-brain, isolated Linux identities, no exchange secrets")], "Approved separate brain role.")
replace(S, 72, [("Credential Manager", "Approved Linux vault custody (Q-SI3-1)")], "No Windows credential backend.")
replace(S, 73, [("no path at L2 and L3", "no custody/ADMIN grant from a brain identity")], "No new cross-container capability.")
history(S, 76, "old Windows L1/L2/L3 zone explanation; current Linux container/custody requirements are above")
edit(S, 78,
    "SC-D01 (current Linux IPC target; replaces the retired Windows named-pipe/DACL/WSL mechanism): ADMIN and TOOL remain separate, authenticated channels with distinct caller permissions. Use the approved Linux local IPC/socket ownership and peer-identity profiles; the brain identity receives only its scoped TOOL surface and never an ADMIN or vault grant. Core validates channel identity and episode authorization at every call; unauthenticated or overbroad listeners fail preflight. Actual transport/profile implementation and native denial tests remain required. SC-D02 token bindings and all existing authority limits are unchanged; no LAN/Windows-listener workaround or cross-import exception is introduced.",
    "Linux mechanism replacement, retaining channel separation/token rules and explicit unimplemented status.")
edit(S, 86,
    "| Binance read key and trade key (two keys) | Program-side native encrypted Linux L6 vault under Q-SI3-1/A3; separate SI3 box vault uses the same format/KAT DATA without cross-imports and is not used by the program until SI9. Historical Credential Manager/DPAPI blob-storage facts (CRED-01/03, including the 2,560-byte Windows limit) are not runtime requirements | Approved CORE vault/KeyManager custody until SI9; brain, dash and lab have no key grant | Existing read/trade permissions and hidden `ctl secret set` entry path are unchanged; no plaintext fallback or completed-backend claim |",
    "Actual interim Linux vault boundary; retained Windows measurement locally historical.")
replace(S, 92, [("DPAPI entropy adds little against same-user code [V: CRED-03].", "Historical Windows finding: DPAPI entropy adds little against same-user code [V: CRED-03]; it is not the Linux storage mechanism.")], "Preserve key policy and old research, no cryptographic shortcut.")
insert_before(S, 96,
    "Current Linux isolation is the approved separate brain/container and per-provider identity/profile boundary, with explicit native process lifecycle, filesystem and IPC permissions. CLI flags are not an OS isolation proof. The actual Linux implementation/probes must establish the claimed boundary; none is donated by an old Windows VP-09 result. " + A3 + "\n\n### Historical Windows L1/L2/L3 mechanisms (retired platform recipes)\n\nThe following old level table and SC-D10/SC-D11 recipes are retained for traceability only. They do not install Windows users, WSL2, Hyper-V, named pipes or Job Objects and confer no Linux boundary exemption. Non-platform authority/user decisions remain governed by their later amendments.\n\n",
    "Current requirements plus unambiguous local boundary around retired mechanism recipes.")
history(S, 233, "old Windows-specific GO LIVE disclosure wording; current platform disclosure must describe the actual Linux custody/identity boundary without changing authorization law")
history(S, 273, "old same-Windows-user residual; current Linux compromise risk is bounded by the actually established custody/profile boundary")
replace(S, 278, [("while the PC is offline, asleep or logged off", "while the router runtime is down or offline")], "Same resting-entry risk, correct host.")
history(S, 280, "old no-off-PC alert record; later mandatory e-mail/Linux notification amendment governs, implementation still OPEN")
replace(S, 294, [("a Windows notification", "a portal/browser notification"), ("optionally a Windows Event Log", "optionally an approved Linux system-log")], "Same anchor interval/hash/writer separation, Linux notification/log mechanism.")
replace(S, 456, [("one Windows 11 Pro PC", "one CCR2116 Linux runtime with separate approved containers and a development/browser laptop"), ("only if chosen L2 or L3 with the administrator steps of SC-D11", "approved Linux deployment/profile steps; the old Windows SC-D11 recipe is historical")], "Current host assumptions; no backend readiness inference.")
for n in (460, 469, 475):
    history(S, n, "Windows-only verification target retired; equivalent Linux boundary/secret-store evidence must be established independently")
insert_before(S, 480, "**Historical source facts (2026-10-09 Windows/WSL research).** SC-V1..SC-V4 below preserve what was measured/read then; they are not current Linux deployment commands or evidence that a Linux boundary passed.\n\n", "Keep official research facts locally historical.")

insert_before(D, 18, "Current container and custody scope (2026-10-25): " + PLACEMENT + "\n\n" + A3 + "\n\n" + STATE + "\n\n", "Retain existing Linux header, add current four-container/A3 binding.")
edit(D, 26, "| DP-01 | Linux router deployment with the same 10-step wizard; show and audit each approved deployment/profile operation. Windows elevation, Windows Time/lid controls and second-Windows-user/WSL setup are retired mechanisms, not optional product prerequisites | M§79 as amended; Q-SI3-1; Linux port | Current Linux target; historical 2026-10-09 Windows install model is superseded only in platform mechanism |", "Current install decision, no altered risk/auth rule.")
replace(D, 27, [("UI = local web dashboard from `dash` on 127.0.0.1; PySide6 stays an optional tray and toast shell from Phase 17.", "UI = router-served web portal reached securely by the user's browser; no PySide6/tray product runtime."), ("English now, Arabic (right-to-left) later", "locale through the existing English/Arabic (right-to-left) string catalogue")], "Portal, not an optional Windows/native shell.")
replace(D, 31, [("Autostart = Task Scheduler at logon, `InteractiveToken`; no service, no auto-logon (the gap against M§1 is Q-DP-09).", "Autostart = unattended Linux router/container service supervision, independent of laptop logon or uptime. Historical Task Scheduler/InteractiveToken is retired; implementation/restart evidence remains required.")], "Replace OS start mechanism only; subsequent authority/restart clauses unchanged.")
replace(D, 32, [("Native runtime; Docker optional, never a dependency", "Native Linux runtime in the existing RouterOS containers; no external VPS or Windows service. Docker on the development laptop is a test/build tool, not a product-runtime dependency")], "Keep Docker engine distinct from RouterOS container placement.")
edit(D, 35, "| DP-10 | Linux router/container power interruption and clock gaps use the existing recovery protocol. Historical laptop hold-awake/AC/lid settings are retired by Linux L5; no product dependency on Windows power APIs or laptop power state | GL:D-24; Linux port L5 | Platform amendment only; other entry/risk gates unchanged |", "Use accepted L5 removal, not a new risk-limit waiver.")
edit(D, 36, "| DP-11 | Approved separate Linux brain/container identities, private provider profiles and native IPC/process permission checks; no Windows user B or WSL sub-wizard. Retained historical DP-W3a..DP-W3j recipes below do not configure the current product | Current Linux/brain plan; SECURITY current boundary | Linux implementation and native profile proofs remain OPEN until actually validated; no added authority |", "Current isolation setup; old IDs retained as history.")
history(D, 37, "old optional/no-off-PC decision superseded by mandatory Linux e-mail amendment; no Telegram substitute and no completed sender claim")
edit(D, 42, PLACEMENT + " Required router/runtime outage handling is unchanged: exchange-side protection persists while local services are down, and safe recovery/reconciliation precedes new intents.", "Remove current everything-on-PC/noVPS claim.")
replace(D, 46, [("the installer", "the approved Linux release/deploy package")], "Linux installation artifact.")
replace(D, 47, [("Python install manager (PKG-01 VERIFIED)", "the hash-pinned native Linux runtime/wheelhouse (the old Python install-manager PKG-01 measurement is historical)")], "No Windows Python manager dependency.")
replace(D, 48, [("`winget install Anthropic.ClaudeCode` (CL-16 VERIFIED), installed in the harness identity (user A at L1, the default; user B at L2, the WSL distro at L3 with the Linux installer, DP-S5)", "the approved official Linux CLI artifact/installer at its pinned version, in the dedicated trader-brain provider identity (historical Windows winget CL-16 evidence is not a runtime recipe)")], "Retain official sign-in/plan restrictions without Windows installer.")
replace(D, 50, [("user runs `OllamaSetup.exe` (OL-02)", "approved native Linux Ollama artifact on the router (historical OllamaSetup.exe OL-02 is not used)")], "Local model service is Linux, no new download authorization.")
history(D, 51, "retired optional Windows-user setup; no account/password is created by this docs change")
history(D, 52, "retired WSL setup; RouterOS Linux containers are the runtime")
replace(D, 56, [("INST", "INST")], "Retain diagram identifier.")
replace(D, 57, [("Task Scheduler: core at logon, watch every minute", "Linux service supervision: core and watch on router")], "Logical current deployment diagram.")
replace(D, 61, [("Optional elevated steps: Windows Time, power (L2 account and L3 WSL2 only later from Settings, never required)", "Approved Linux container/profile/deploy steps; no Windows setup")], "No diagram path to Windows runtime.")
replace(D, 89, [
    ("`Vault` round trip: Credential Manager canary with `CRED_PERSIST_LOCAL_MACHINE` (CRED-01), DPAPI (CRED-03); 256-bit data key wrapped by DPAPI (daily) and by a passphrase-derived key (recovery; KDF in SECURITY.md); data-dir ACL", "Native Linux L6 vault round trip and the shared pinned format/KAT DATA under Q-SI3-1/A3; private file ownership/modes and approved recovery path; no Windows Credential Manager/DPAPI fallback. Both CORE and separate SI3 implementations need their own native evidence"),
    ("Windows credential store unusable in this session.", "Native Linux credential store unavailable or failed validation."),
], "Current Linux vault check/failure, not a fake provider or successful fallback.")
replace(D, 91, [
    ("the wizard fixes L1 and creates no second Windows user (USER DEPARTURE 2026-10-09, RD-Q-17/18/19 resolution); L2 or L3 stay an optional hardening path that the user can start later from Settings, with the guided sub-steps of section 3.1 (DP-W3b..W3j), and changing the level later means signing in again (RT ISO-1)", "the wizard uses the approved Linux trader-brain/provider identity and profile; the old Windows L2/WSL recipes in 3.1 are historical, not current setup paths"),
    ("in the harness identity (user A at L1, user B at L2, the distro at L3)", "in its dedicated Linux harness/provider identity"),
    ("at L2 and L3 through `ctl harness shell`", "through the authorized Linux provider sign-in surface"),
], "Leave official auth/terms/credits controls exact; remove Windows profile deployment.")
history(D, 97, "old logon/hold-awake/no-off-PC setup wording; current startup is Linux supervision and mandatory e-mail amendment applies; non-platform source/authority rules retained")
replace(D, 100, [("### 3.1 Isolation sub-steps", "### 3.1 Historical retired Windows isolation sub-steps")], "Locally retire every old WSL/elevation recipe, retain IDs/evidence.")
insert_before(D, 102, "**Not a current setup recipe.** DP-W3a..DP-W3j and the following Windows/WSL commands are retained historical evidence from 2026-10-09. Current product setup uses the approved separate RouterOS Linux containers and native identities/profiles, with independently validated permissions. No Windows elevation, user, WSL, Hyper-V or GUI-session dependency is enabled by those records.\n\n", "Unambiguous local historical boundary through the end of this subsection.")
history(D, 150, "old Windows UI styling/mechanism only; current portal remains browser-based")
replace(D, 257, [("## 8. Running on a Windows laptop", "## 8. Running on the Linux router")], "Current operating target.")
insert_before(D, 259, "Current operation: unattended native Linux service/container supervision and existing `ctl watch` run on the router; laptop logon, Windows Update, lid and AC state do not start/stop the product. Router/container/network outages still require the same safe recovery, exchange-state reconciliation and protection checks. Actual supervisor/vault/notification deployment remains subject to its native gates. The old 8.1/8.2 Windows task/power recipes below are historical only; use current Linux port configuration, not those commands.\n\n", "Provide current runtime behavior, not just an archival header.")
replace(D, 259, [("### 8.1 Autostart, recovery, heartbeat", "### 8.1 Historical Windows autostart recipe; current Linux heartbeat/recovery law above")], "Old task table is not active Windows setup.")
replace(D, 269, [("### 8.2 Power, lid, time, network", "### 8.2 Historical laptop power/time mechanisms; Linux recovery replaces them")], "Old power/API table is evidence only.")
history(D, 281, "retired Windows Time command recipe; current exchange-offset gate remains binding on Linux")
for n in (292, 298, 299):
    history(D, n, "old Windows-specific health-check mechanism; native Linux successor evidence required, no Windows runtime test prerequisite")
insert_before(D, 311, "Current file placement is in the configured Linux router data/release/profile roots, with native ownership/permissions and no credential-bearing Windows directory dependency. Q-SI3-1/A3 governs separate CORE and SI3 vault code/data until SI9. The Windows identity/path layouts retained below are historical examples, not current path defaults or a new migration/deletion instruction.\n\n", "Keep historical path facts without a current Windows directory prerequisite.")
history(D, 335, "old Windows ACL/task/account uninstall recipe; current Linux release rollback/removal must preserve data and current custody")
replace(D, 337, [("## 10. Resource budget (RTX 4060 Laptop 8 GiB VRAM, 31.7 GiB RAM)", "## 10. Historical development-laptop measurements (RTX 4060 Laptop 8 GiB VRAM, 31.7 GiB RAM)")], "Preserve measured numbers; don't donate laptop capacity to router acceptance.")
insert_before(D, 339, "The following measurements/estimates describe the old development laptop only. Current router/container resource budgets must use the approved Linux/brain plan and actual router measurements; this paragraph sets no new limit and claims no deployment pass.\n\n", "Local historical capacity boundary.")
for n in (400, 409, 411, 460):
    history(D, n, "retired Windows-specific target or historical decision; actual Linux platform/current amendments govern")

insert_before(G, 20, "> **Current platform interpretation (2026-10-25).** " + PLACEMENT + " " + A3 + " " + STATE + " Windows-only historical API/probe text retained for provenance is not a current executable product requirement.\n\n", "Keep canonical names/IDs while correcting platform authority at the entrypoint.")
replace(G, 103, [("Process model on one Windows PC", "Process model on the CCR2116 Linux runtime with the approved separate containers"), ("the only holder of exchange keys", "the interim holder of exchange keys under Q-SI3-1/A3 until SI9")], "Keep process roles/data-writer semantics, correct host and interim custody.")
replace(G, 105, [("Dashboard = local web UI served by `dash` on 127.0.0.1 only", "Dashboard = router-served web portal reached securely from the user's browser")], "Portal host; existing browser security controls unchanged.")
replace(G, 124, [("Windows recovery responsibilities", "Linux router/container recovery responsibilities"), ("reboot, sleep", "reboot, container interruption")], "Current recovery host, same duties.")
replace(G, 125, [("the installer offers a consented Windows Time step", "deployment configures/validates native Linux time synchronization"), ("The Windows Time service was stopped on this PC (machine fact)", "Historical laptop fact only: Windows Time was stopped; this is not a Linux runtime requirement")], "Retain offset/clock-code behavior.")
history(G, 126, "laptop power/AC/hold-awake mechanism retired by the existing Linux L5 amendment at 2.14; no new risk gate changed here")
history(G, 129, "Windows L1/L2/WSL mechanism/disclosure is historical; current Linux container/custody law and later authority amendments remain binding")
replace(G, 130, [("nothing leaves the PC", "nothing leaves its approved local Linux runtime boundary")], "Same provider minimization rule, correct locality.")
replace(G, 137, [("`pywin32` for Credential Manager, ", "")], "Remove withdrawn Windows dependency from current stack; existing other pins unchanged.")
history(G, 140, "old Windows/no-off-PC notification policy superseded by mandatory Linux e-mail amendment; delivery remains OPEN")
replace(G, 146, [("| user A |", "| authorized Linux CORE identity |"), ("read from Credential Manager", "read from the approved temporary CORE Linux vault/KeyManager until SI9"), ("mutex plus lock file", "native Linux single-instance/file lock"), ("Task Scheduler at logon, `InteractiveToken`, battery flags off, restart on failure", "unattended Linux service/container supervision, independent of laptop logon; native restart proof required")], "Actual Linux role and interim A3 custody, not deployed/completed status.")
replace(G, 147, [("| user A |", "| authorized Linux portal identity |"), ("Task Scheduler", "Linux service supervision")], "Keyless portal runtime stays on router.")
replace(G, 148, [("| user A |", "| authorized Linux control identity |"), ("user or Task Scheduler", "user or router-side Linux service supervision")], "No Windows watch scheduler.")
replace(G, 149, [("harness identity: L1 user A restricted (the level in force, also at GO LIVE: RD-Q-17/18/19 resolution), optionally L2 second local user B or L3 WSL2", "approved dedicated Linux trader-brain/provider identities (old Windows L2/WSL mechanisms retired)")], "Approved separated brain identity, no vault grant.")
replace(G, 152, [("| user A |", "| authorized Linux worker identity |")], "No Windows account role.")
replace(G, 153, [("user A (tray app)", "approved router-side Linux model-service identity"), ("user or OS", "approved Linux service deployment")], "Ollama is not a Windows tray dependency.")
replace(G, 157, [("Trusted zone: Windows user A", "Trusted zone: authorized Linux services on CCR2116")], "Logical diagram only, preserve container separation.")
replace(G, 163, [("Credential Manager: exchange keys", "Approved Linux vault custody (Q-SI3-1)")], "No Windows store.")
replace(G, 165, [("Harness zone: L1 restricted, L2 user B, or L3 WSL2", "Harness zone: isolated Linux trader-brain/provider identities")], "Approved Linux placement.")
replace(G, 298, [("load exchange keys from Credential Manager", "load exchange keys through the approved Linux CORE vault/KeyManager under Q-SI3-1 until SI9")], "RUN uses authorized interim custody, other steps exact.")
history(G, 302, "old Windows platform disclosure wording only; later platform/notification/authorization amendments govern current package")
replace(G, 313, [("while the PC is off", "while the router runtime is down")], "Unchanged financial protection risk, current host.")
history(G, 317, "old same-Windows-user residual; Linux custody/identity compromise must be assessed from actual boundary evidence")
replace(G, 328, [("PySide6 stays an optional shell (from Phase 17)", "the native PySide6 shell was withdrawn 2026-10-15; the current UI is the router-served portal")], "Historical departure remains, obsolete future UI removed.")
replace(G, 405, [("### 1.9 Windows crash, restart and network recovery responsibilities", "### 1.9 Linux router/container crash, restart and network recovery responsibilities")], "Current host.")
replace(G, 409, [("Task Scheduler restart", "Linux service-supervision restart")], "Existing timing/state/guard duties unchanged.")
replace(G, 410, [("Windows Job Object", "native Linux process-tree lifecycle termination")], "No false native backend completion.")
replace(G, 411, [("Reboot, Windows Update, logoff", "Router reboot, runtime update or container stop"), ("nothing runs until logon (no auto-logon by default)", "required runtime services are unavailable until Linux supervision restarts them; no laptop logon dependency"), ("Task Scheduler", "Linux service supervision"), ("next logon", "runtime restart")], "Correct restart source, same recovery/entry law.")
replace(G, 412, [("Sleep, hibernate, lid close", "Router/container interruption or clock gap"), ("suspend/resume notification API (REQUIRES_VERIFICATION, RV-16)", "native Linux interruption/resume evidence (old laptop RV-16 is historical)")], "No Windows power API.")
replace(G, 416, [("offer the consented Windows Time step", "validate/configure the approved native Linux time-sync path")], "Same alarm/resync policy.")
history(G, 417, "laptop AC/battery trigger removed by Linux L5; any actual router power telemetry needs its own approved implementation")
history(G, 423, "old Windows-toast/no-off-PC record, superseded by mandatory e-mail; actual Linux sender/heartbeat proof remains OPEN")
edit(G, 507, "| `Vault` | core | Program-side secret-storage boundary targeting the native Linux L6 backend. Under Q-SI3-1/A3, the program retains its own vault and current KeyManager/raw-key custody until SI9; the separate SI3 SAFE_BOX copy shares the pinned format/KAT DATA without cross-imports. SI9 owns migration/removal. Windows Credential Manager/DPAPI is historical, not a production backend; implementation/readiness requires its actual native evidence | SECURITY; Q-SI3-1 |", "Exact supplied A3 component definition; canonical name/core owner retained.")
replace(G, 510, [("hold-awake, sleep/resume gap, clock skew", "Linux router/container interruption/resume gap and clock skew; laptop hold-awake is retired")], "Keep component name, update platform mechanism.")
edit(G, 511, "| `Notify` | core | Router-side notification coordination surfaced through the portal/browser and approved mandatory e-mail path (replacing Telegram); current sender/heartbeat implementation and delivery evidence remain OPEN. Historical Windows toast/no-off-PC text is superseded | DEPLOYMENT_DESKTOP; SECURITY 2026-10-21 amendment |", "Current existing notification amendment, no delivery fiction.")
replace(G, 1126, [("Windows toast and dashboard only; no off-PC channel, RD-Q-44", "router portal/browser and approved mandatory e-mail amendment; historical RD-Q-44 no-off-PC policy is superseded")], "Mechanism only; H/NEVER namespace authority remains exact.")
replace(G, 1445, [("One user, one Windows 11 Pro laptop, Python 3.14.6, native runtime; the machine facts of user-decisions.md hold.", "One user, CCR2116 Linux runtime with separate approved containers, Python 3.14.6 native runtime; old Windows 11 Pro laptop machine facts are historical development evidence only.")], "Preserve runtime pin/numeric historical facts, correct production host.")
replace(G, 1454, [("A Windows Update, crash or power loss", "A Linux runtime/container update, crash or router power loss")], "Same continued-management requirement.")
history(G, 1458, "old no-off-PC/Windows location assumption superseded by Linux runtime and mandatory e-mail amendment; no new second-factor rule")
for n in (1468, 1471, 1472, 1478):
    history(G, n, "retired Windows-only probe target; actual Linux lifecycle/permission/profile proof must be independent")

# Locally label remaining Windows-only instructions/evidence outside an already explicit
# historical block. This preserves their text/IDs rather than silently changing provider facts.
api = re.compile(r"Windows|WSL2|DPAPI|Credential Manager|Task Scheduler|InteractiveToken|Modern Standby|Job Object|Hyper-V|New-LocalUser|CreateProcessWithLogonW|SetThreadExecutionState|w32tm|W32Time|%LOCALAPPDATA%|%PROGRAMDATA%|%UserProfile%|OllamaSetup\.exe|winget", re.I)
explicit_ranges = {S: [(96, 111), (480, 485), (499, 543)], D: [(102, 132), (259, 281), (339, 350), (388, 443), (464, 496)], G: [(1499, 1544)]}
changed = {(c["path"], c["original_line"]) for c in changes}
for path in FILES:
    for number, row in enumerate(rows[path], 1):
        if not api.search(row) or (path, number) in changed:
            continue
        if any(first <= number <= last for first, last in explicit_ranges[path]):
            continue
        lower = row.lower()
        if any(word in lower for word in ("historical", "removed 2026", "withdrawn", "no windows", "windows mechanisms below", "no product", "linux only", "linux outage")):
            continue
        # Only text rows/paragraphs; never rewrite code fences or unrelated headings.
        if row.startswith("|") or (row.strip() and not row.startswith(("#", "```", "  "))):
            history(path, number, "Windows-specific mechanism/evidence only; portable provider/security requirements remain in force")

for path, raw in originals.items():
    dest = OUT / "originals" / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.read_bytes() != raw:
        raise ValueError(f"Existing recovery differs: {dest}")
    dest.write_bytes(raw)
candidates = {}
for path in FILES:
    value = rows[path].copy()
    for item in sorted((i for i in inserts if i["path"] == path), key=lambda i: i["before_original_line"], reverse=True):
        value.insert(item["before_original_line"] - 1, item["text"])
    candidates[path] = "".join(value).encode("utf-8")
    dest = OUT / "candidate" / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(candidates[path])
patch = "".join("".join(difflib.unified_diff(originals[p].decode().splitlines(keepends=True), candidates[p].decode().splitlines(keepends=True), fromfile="a/" + p, tofile="b/" + p)) for p in FILES)
(OUT / "secondary-runtime.patch").write_text(patch, encoding="utf-8")
glossary_old = originals[G].decode()
glossary_new = candidates[G].decode()
protected_sections = {}
for start, stop in (("### 1.6 Invariants", "### 1.7 Promotion"), ("### 2.12 Reason codes", "### 2.13 Id formats"), ("### 2.13 Id formats", "### 2.14 Configuration"), ("## 3. Tool catalogue", "## 4. Document map")):
    before = glossary_old[glossary_old.index(start):glossary_old.index(stop)]
    after = glossary_new[glossary_new.index(start):glossary_new.index(stop)]
    protected_sections[start] = {"byte_exact": before == after, "sha256": sha(before.encode())}
selected = {(c["path"], c["original_line"]) for c in changes}
untouched = {p: all(row == rows[p][i - 1] for i, row in enumerate(originals[p].decode().splitlines(keepends=True), 1) if (p, i) not in selected) for p in FILES}
result = {
    "status": "FROZEN_CACHE_CANDIDATES_THREE_RELEASED_DOCS_ROOT_REVIEW_APPLICATION_PENDING",
    "claim": "branch eae31ad8/root8062de1; release sync18172 EXIT0/up4/down0/conflicts0",
    "source_worktree": str(WT), "exact_paths": FILES,
    "inventory_authority": "windows-runtime-audit/secondary-docs-proposal/proposal.json418dcea0 + qsi3-a3-addendum.jsoncea07f91",
    "source_pins": {p: {"before": sha(originals[p]), "candidate": sha(candidates[p]), "before_bytes": len(originals[p]), "candidate_bytes": len(candidates[p])} for p in FILES},
    "recovery": {p: {"path": str(OUT / "originals" / p), "sha256": sha((OUT / "originals" / p).read_bytes()), "byte_exact": (OUT / "originals" / p).read_bytes() == originals[p]} for p in FILES},
    "candidate_root": str(OUT / "candidate"),
    "patch": {"path": str(OUT / "secondary-runtime.patch"), "sha256": sha((OUT / "secondary-runtime.patch").read_bytes())},
    "changes": changes, "insertions": inserts,
    "GLOSSARY_protected_sections": protected_sections,
    "all_other_original_lines_byte_exact_before_insertions": untouched,
    "meaning": [PLACEMENT, A3, STATE],
    "scope": "Three docs only. Current OS/host/storage/channel/lifecycle/portal operations corrected; retired Windows recipes and dated measurements labelled locally as history. No source, import contracts, financial algorithm/default, authenticated verb, provider permission or actual deployment changed.",
    "actions": {"tracked_doc_edits": 0, "product_imports_tests_or_native": 0, "Git": 0, "deployment": 0, "provider_or_credential_actions": 0},
    "NEXT": "ROOT inspect/peer the frozen exact3 patch; apply only these preimage-bound bytes in the released reconciliation worktree (outside this worker's direct writable root), then update current Now/row/summary in same commit. All product/backend acceptance remains explicitly OPEN.",
}
path = OUT / "source-ready.json"
path.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": sha(path.read_bytes()), "patch_sha256": result["patch"]["sha256"], "pins": result["source_pins"], "changes": len(changes), "inserts": len(inserts), "protected": protected_sections, "tracked_unchanged": all((WT / p).read_bytes() == raw for p, raw in originals.items())}))
