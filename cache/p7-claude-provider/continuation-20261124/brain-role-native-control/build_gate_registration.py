from pathlib import Path
import ast, hashlib, json, re, subprocess
BASE='81dd5fdb01092ad4d593bc51253680e5f6a1044a'
REPO=Path('C:/Users/NSDAA/CRYPTO')
AREA=REPO/'.cache/p7-claude-provider/continuation-20261124/brain-role-native-control'
FILES=['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_gate_retire.py']
for name in FILES:
    data=subprocess.check_output(['git','show',BASE+':'+name],cwd=REPO)
    prior=AREA/'before'/name; prior.parent.mkdir(parents=True,exist_ok=True)
    if prior.exists(): assert prior.read_bytes()==data, name
    else: prior.write_bytes(data)
    target=AREA/'candidate'/name; target.parent.mkdir(parents=True,exist_ok=True)
    assert not target.exists(), name
    target.write_bytes(data)
p=AREA/'candidate/scripts/linux_gate.py'; s=p.read_text(encoding='utf-8')
def one(old,new):
    global s
    assert s.count(old)==1,(old[:100],s.count(old)); s=s.replace(old,new)
one('RELEASE_NATIVE_CASE: Final = "release-native-observe-hold"','''RELEASE_NATIVE_CASE: Final = "release-native-observe-hold"
BRAIN_CLI_NATIVE_CASE: Final = "brain-cli-installed"
_PUBLIC_NATIVE_CASES: Final = frozenset({RELEASE_NATIVE_CASE, BRAIN_CLI_NATIVE_CASE})
_BRAIN_CLI_REQUIRED_SOURCE: Final = frozenset(
    {
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "scripts/deploy/build_claude_bundle.py",
        "scripts/deploy/verify_claude_bundle.py",
        "deps/locks/safebox.lock",
        *("deploy/router/" + name for name in (
            "supervisor.py", "supervisor_image.py", "trader_release.py", "release_manifest.py",
            "brain_cli_install.py", "brain_root_policy.py", "brain_spawn_helper.py",
            "brain_account_homes.py",
        )),
    }
)''')
one('if self.root_control == "cli-installed" and self.leg != "B":','if self.root_control in {"cli-installed", BRAIN_CLI_NATIVE_CASE} and self.leg != "B":')
# Add the new literal purpose next to old native release at all finite dispatch lists.
s=s.replace('                RELEASE_NATIVE_CASE,\n','                RELEASE_NATIVE_CASE,\n                BRAIN_CLI_NATIVE_CASE,\n')
s=s.replace('            RELEASE_NATIVE_CASE,\n','            RELEASE_NATIVE_CASE,\n            BRAIN_CLI_NATIVE_CASE,\n')
s=s.replace('        RELEASE_NATIVE_CASE,\n','        RELEASE_NATIVE_CASE,\n        BRAIN_CLI_NATIVE_CASE,\n')
# The sequential replacements can repeat inserted names; normalize only adjacent duplicate lines.
s=re.sub(r'(\n[ ]*BRAIN_CLI_NATIVE_CASE,)+', '\n        BRAIN_CLI_NATIVE_CASE,',s)
# Explicit case additions for literal role set and protocol.
one('{"sbox-installed-role", "sbox-installed-metadata", "sbox-installed-adv12", "cli-installed"}', '{"sbox-installed-role", "sbox-installed-metadata", "sbox-installed-adv12", "cli-installed", BRAIN_CLI_NATIVE_CASE}')
one('    def run_cli_install(self) -> dict[str, Any]: ...','    def run_cli_install(self) -> dict[str, Any]: ...\n\n    def run_brain_cli_install(self) -> dict[str, Any]: ...')
one('    source = _public_source_bytes(sealed)\n    with tempfile.TemporaryDirectory(prefix="release-public-", dir=staging) as temporary:', '''    if job.root_control == BRAIN_CLI_NATIVE_CASE and not _BRAIN_CLI_REQUIRED_SOURCE <= {
        row[0] for row in sealed.public
    }:
        raise InfraError("brain CLI required public source closure unavailable")
    source = _public_source_bytes(sealed)
    with tempfile.TemporaryDirectory(prefix="release-public-", dir=staging) as temporary:''')
one('    staging: Path, pack: Path, sealed: _PublicSource, source: Mapping[str, bytes]\n) -> dict[str, Any]:\n    """Dedicated public provenance; never a v2 full archive or retained native readiness."""','''    staging: Path, pack: Path, sealed: _PublicSource, source: Mapping[str, bytes],
    *, case: str = RELEASE_NATIVE_CASE,
) -> dict[str, Any]:
    """Dedicated public provenance for one closed purpose; no native readiness declaration."""
    if case not in _PUBLIC_NATIVE_CASES:
        raise InfraError("native public courier case refused")
    if case == BRAIN_CLI_NATIVE_CASE and not _BRAIN_CLI_REQUIRED_SOURCE <= source.keys():
        raise InfraError("brain CLI required public source closure unavailable")''')
# Replace case only inside the original public-courier function.
a=s.index('def _release_prepare_courier('); b=s.index('\ndef _release_source_epoch(',a)
part=s[a:b].replace('"case": RELEASE_NATIVE_CASE','"case": case')
part=part.replace('        "sidecar_files": 1,','''        "sidecar_files": 1,
        **({"original_installer_sha256": pins["deploy/router/brain_cli_install.py"]}
           if case == BRAIN_CLI_NATIVE_CASE else {}),''')
s=s[:a]+part+s[b:]
one('    if job.root_control == RELEASE_NATIVE_CASE:\n        return _release_prepare_courier(staging, pack, sealed, captured)','''    if job.root_control in _PUBLIC_NATIVE_CASES:
        return _release_prepare_courier(staging, pack, sealed, captured, case=job.root_control)''')
one('    release = job.root_control == RELEASE_NATIVE_CASE','    release = job.root_control in _PUBLIC_NATIVE_CASES')
one('        cli: bool = False,\n    ) -> None:','        cli: bool = False,\n        brain_cli: bool = False,\n    ) -> None:')
one('        if release:\n            _release_prefix_absence(self.run)','        if release or brain_cli:\n            _release_prefix_absence(self.run, brain_cli=brain_cli)')
one('def _release_prefix_absence(run: str) -> None:','def _release_prefix_absence(run: str, *, brain_cli: bool = False) -> None:')
one('        "/scratch/release-native-observe-hold-" + run[-32:],','''        "/scratch/" + (BRAIN_CLI_NATIVE_CASE if brain_cli else RELEASE_NATIVE_CASE) + "-" + run[-32:],
        *(("/data/bin",) if brain_cli else ()) ,''')
one('    if case == RELEASE_NATIVE_CASE:\n        report = module.run_native_release()','''    if case == BRAIN_CLI_NATIVE_CASE:
        report = module.run_brain_cli_install()
        fence.retire(scope, brain_cli=True)
    elif case == RELEASE_NATIVE_CASE:
        report = module.run_native_release()''')
one('        if job.root_control == "cli-installed"\n        else release_native_findings','''        if job.root_control == "cli-installed"
        else brain_cli_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_CLI_NATIVE_CASE
        else release_native_findings''')
one('                "NATIVE_RELEASE_PARTIAL_HOLD_COMPONENT_ONLY"','                "NATIVE_RELEASE_PARTIAL_HOLD_COMPONENT_ONLY"') if False else None
one('                else "NATIVE_RELEASE_PARTIAL_HOLD_COMPONENT_ONLY"\n                if job.root_control == RELEASE_NATIVE_CASE','''                else "NATIVE_BRAIN_CLI_COMPONENT_ONLY"
                if job.root_control == BRAIN_CLI_NATIVE_CASE
                else "NATIVE_RELEASE_PARTIAL_HOLD_COMPONENT_ONLY"
                if job.root_control == RELEASE_NATIVE_CASE''')
judge='''
def _brain_cli_image_refused(child: object) -> bool:
    if type(child) is not dict or any(
        type(child.get(key)) is not int or child[key] <= 0 for key in ("pid", "start_ticks")
    ):
        return True
    return _role_canonical(child) != _role_canonical({
        "pid": child["pid"], "start_ticks": child["start_ticks"], "uid": [0] * 4,
        "wait_status": 0, "eof": True, "reaped": True,
    })


def _brain_cli_reply_refused(reply: object, request_id: str, status: str, tree: str) -> bool:
    if type(reply) is not dict or type(reply.get("observation")) is not dict:
        return True
    observed = reply["observation"]
    digest = observed.get("tar_sha256")
    if type(digest) is not str or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        return True
    expected = {
        "format": "trader.native-release.v1", "request_id": request_id,
        "operation": "cli-install", "provider": "claude_cli", "version": "2.1.292",
        "state": "PASS", "reason": status,
        "observation": {
            "status": status, "provider": "claude_cli", "version": "2.1.292",
            "target_root": "/data/bin/claude_cli/2.1.292", "tar_sha256": digest,
            "installed_tree_format": "brain.cli.tree.v1", "installed_tree_sha256": tree,
            "installed_tree_measured": True, "activated": False, "executed": False,
        },
    }
    return _role_canonical(reply) != _role_canonical(expected)


def brain_cli_native_findings(
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Exact synthetic-approval channel/install/restart component, never provider readiness."""
    failure = ["the closed brain CLI component did not provide exact native evidence"]
    report = result.get("root_control")
    if type(report) is not dict or result.get("complete") is not True or _release_inputs_refused(inputs):
        return failure
    pid = report.get("root_pid")
    if type(pid) is not int or pid <= 0:
        return failure
    for name in ("original_installer_sha256", "derived_installer_sha256", "artifact_sha256", "installed_tree_sha256"):
        if type(report.get(name)) is not str or re.fullmatch(r"[0-9a-f]{64}", report[name]) is None:
            return failure
    if (report["original_installer_sha256"] != inputs.get("original_installer_sha256")
        or report["derived_installer_sha256"] == report["original_installer_sha256"]):
        return failure
    consumers, images, replies = (report.get(name) for name in ("consumer_children", "image_children", "root_replies"))
    if any(type(rows) is not list or len(rows) != 2 for rows in (consumers, images, replies)):
        return failure
    if (_release_child_findings(report.get("baseline_consumer"), 1003, 1004)
        or any(_release_child_findings(child, 1003, 1004) for child in consumers)
        or any(_brain_cli_image_refused(child) for child in images)):
        return failure
    if (images[0]["pid"], images[0]["start_ticks"]) == (images[1]["pid"], images[1]["start_ticks"]):
        return failure
    if (_brain_cli_reply_refused(replies[0], "a" * 32, "CLI_TREE_INSTALLED", report["installed_tree_sha256"])
        or _brain_cli_reply_refused(replies[1], "b" * 32, "CLI_TREE_ALREADY_INSTALLED", report["installed_tree_sha256"])
        or replies[0]["observation"]["tar_sha256"] != replies[1]["observation"]["tar_sha256"]):
        return failure
    expected = {
        "format": "linux-gate.root-control.brain-cli-installed.v1", "case": BRAIN_CLI_NATIVE_CASE,
        "root_uid": [0, 0, 0], "root_gid": [0, 0, 0], "root_pid": pid,
        "machine": "aarch64", "python_version": "3.14.8",
        "source_head": inputs.get("head"), "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"), "source_before_after_held": True,
        "fixture_approval_only": True, "fixture_artifact_bytes": 128,
        **{name: report[name] for name in ("original_installer_sha256", "derived_installer_sha256", "artifact_sha256", "installed_tree_sha256")},
        "root_replies": replies, "consumer_children": consumers, "image_children": images,
        "baseline_unbound": {"stage": "unbound", "first": {"accepted": False}},
        "baseline_consumer": report["baseline_consumer"],
        "duplicate_same_job": True, "restart_without_install": True, "physical_tree_unchanged": True,
        "foreign_operations_refused": True, "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/scratch/brain-cli-installed-" + validate_root_role_run(run)[-32:], "/data/bin",
            "/data/releases", "/run/trader-vps", "/opt/trader",
            "/usr/local/lib/python3.14/site-packages/deploy", "/usr/local/lib/trader-vps",
        ],
        "production_release_accepted": False, "tree_pin_published": False,
        "activated": False, "executed": False, "phase_accepted": False,
    }
    # Resource availability is diagnostic; a missing/failed sample never changes qualification.
    if "resource_observations" in report:
        expected["resource_observations"] = report["resource_observations"]
    steps = {name: {"exit": 0, **({"files": inputs.get("source_files")} if name != "root-control" else {})}
             for name in ("snapshot", "root-control", "snapshot-after")}
    if (_role_canonical(report) != _role_canonical(expected)
        or _role_canonical(result.get("steps", {})) != _role_canonical(steps)
        or result.get("root_control_source") != inputs.get("root_control_source")
        or result.get("machine") != ROUTER_MACHINE):
        return failure
    return []

'''
one('\ndef release_native_findings(',judge+'\ndef release_native_findings(')
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')
# Save builders' current hash provenance; test edits and final formatting occur next.
(AREA/'gate-registration-preparation.json').write_text(json.dumps({'base':BASE,'owned_files':FILES,'state':'SOURCE_PREPARATION'},indent=2)+'\n',encoding='utf-8')
print('prepared gate source',hashlib.sha256(p.read_bytes()).hexdigest())