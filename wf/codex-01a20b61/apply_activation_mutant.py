"""Apply one genuine never-merge OS/resource/deadline mutation on its claimed source."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
ROOT = C / ".cache/integration/p6-activation-pipeline-01a20b61/mutants-v1"
BASE = "3a1850653ae8427754d727727fb45229eefcfbbb"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def replace_once(raw, before, after):
    if raw.count(before) != 1:
        raise RuntimeError("Exact intended semantic site is not unique")
    return raw.replace(before, after, 1)


def mutate(kind, raw):
    if kind == "census":
        return replace_once(raw, b'                self._prior_group_absent(cast("int", old_pid))\n', b'                # Mutation: omit actual prior group/session retirement proof.\n')
    if kind == "retain":
        return replace_once(raw, b'            retain(owner)  # The original Activation holds this resource before a partial fork.\n', b'            # Mutation: caller loses the resource when a partial fork cannot retire.\n')
    if kind == "tls":
        return replace_once(raw, b'            daemon = self.state._peer(channel, role)\n            channel.settimeout(remaining())\n            count = channel.sendmsg(', b'            daemon = self.state._peer(channel, role)\n            count = channel.sendmsg(')
    if kind == "web":
        start = raw.index(b'            retain(owner)  #')
        first = raw.index(b'\n', start) + 1
        end = raw.index(b'            owner.child = k._fork_exec(', first)
        segment = raw[first:end]
        if b'if cancelled()' not in segment or b'k.NativeClock.mono_ns() >= deadline_ns' not in segment:
            raise RuntimeError("Expected actual post-bind birth guard")
        return raw[:first] + b'            # Mutation: omit fresh budget/stop observation at the real birth.\n' + raw[end:]
    if kind == "foreign":
        start = raw.index(b'    def stop(self) -> None:\n')
        end = raw.index(b'\n\ndef serve_gate(', start)
        section = raw[start:end]
        marker = b'        if not self._address.startswith("\\0"):\n'
        pos = section.index(marker)
        expected = section[pos:]
        if b'local listener path replacement retained' not in expected:
            raise RuntimeError("Expected current native pathname guard")
        bad = marker + b'            path = Path(self._address)\n            if path.is_socket():\n                path.unlink()\n'
        return raw[:start] + section[:pos] + bad + raw[end:]
    if kind == "fd":
        start = raw.index(b'def _close_descriptors(')
        end = raw.index(b'\n\ndef ', start + 1)
        section = raw[start:end]
        section = replace_once(section, b'            if primary is not None:\n                primary.add_note(note)\n', b'            if primary is not None:\n                raise\n')
        return raw[:start] + section + raw[end:]
    raise RuntimeError("Unexpected closed mutation kind")


def selectors(kind):
    prefix = "tests/unit/deploy/test_sbox_release.py::"
    values = {
        "census": [prefix + "test_data_remaining_group_session_or_unknown_proc_view_cannot_be_ignored", prefix + "test_data_prior_leader_absence_needs_an_empty_complete_group_and_session_view"],
        "retain": [prefix + "test_data_partial_web_fork_remains_reachable_from_activation_after_uncertain_cleanup", prefix + "test_unqualified_production_timing_cannot_start_or_modify_state"],
        "tls": ["tests/unit/deploy/test_sbox_tls_control.py::test_data_tls_peer_authentication_cannot_spend_the_descriptor_send_budget"],
        "web": [prefix + "test_data_web_birth_rechecks_stop_and_deadline_after_its_real_bind", prefix + "test_data_partial_web_fork_remains_reachable_from_activation_after_uncertain_cleanup"],
        "foreign": [prefix + "test_actual_stop_preserves_a_live_same_uid_replacement_socket", prefix + "test_actual_same_uid_socket_path_replacement_cannot_report_local_listener_health"],
        "fd": [prefix + "test_data_eligibility_metadata_cleanup_preserves_primary_and_all_real_fds", prefix + "test_data_export_cleanup_preserves_primary_and_attempts_all_real_fds", prefix + "test_data_connected_peer_never_sends_after_absolute_deadline_or_cancel[connect-plain-normal]"],
    }
    return values[kind]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("census", "retain", "tls", "web", "foreign", "fd"))
    args = parser.parse_args()
    kind = args.kind
    out = ROOT / kind
    data = json.loads((out / "claim.json").read_bytes())
    if not (ROOT / "normal-sync-attempt.json").exists():
        raise RuntimeError("Normal post-claim sync attempt must be recorded before source mutation")
    work = Path(data["worktree"])
    if work.resolve() != (C / ".claude/worktrees" / ("p6-mut-act-" + kind + "-01a20b61")).resolve():
        raise RuntimeError("Unexpected owned mutant source")
    def git(*args):
        return subprocess.run(["git", "-C", str(work), *args], check=True, capture_output=True, env=ENV).stdout
    if git("rev-parse", "HEAD").decode().strip() != data["claim_head"] or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Mutant claim source changed")
    path = {"census": "deploy/router/sbox_release.py", "retain": "deploy/router/safebox_web.py", "tls": "deploy/router/sbox_tls_control.py", "web": "deploy/router/safebox_web.py", "foreign": "src/trader_safebox/gate/server.py", "fd": "deploy/router/sbox_release.py"}[kind]
    original = git("show", BASE + ":" + path)
    if (work / path).read_bytes() != original:
        raise RuntimeError("Actual source differs from the pinned causal input")
    changed = mutate(kind, original)
    (work / path).write_bytes(changed)
    files = [path]
    if kind == "foreign":
        manifest = work / "src/trader_safebox/data/MANIFEST.toml"
        raw = manifest.read_bytes()
        pattern = rb'(path = "' + re.escape(path.encode()) + rb'"\nkind = "FILE"\nsha256 = ")([0-9a-f]{64})(")'
        if len(list(re.finditer(pattern, raw))) != 1:
            raise RuntimeError("Manifest row not unique")
        manifest.write_bytes(re.sub(pattern, lambda m: m[1] + sha(changed).encode() + m[3], raw))
        files.append("src/trader_safebox/data/MANIFEST.toml")
    proof = {"kind": kind, "base": BASE, "claim_head": data["claim_head"], "worktree": str(work),
             "branch": data["branch"], "subject": path, "original_sha256": sha(original),
             "mutant_sha256": sha(changed), "changed_files": files, "selectors": selectors(kind),
             "never_merge": True, "runtime": "UNRUN", "grade": "GENUINE_SAFETY_MUTANT_X86_ONLY"}
    (out / "mutation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    for label, command in (("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", path]),
                           ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", path]),
                           ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", path])):
        result = subprocess.run(command, cwd=work, capture_output=True, env=ENV)
        (out / (label + ".stdout.txt")).write_bytes(result.stdout)
        (out / (label + ".stderr.txt")).write_bytes(result.stderr)
        if result.returncode:
            print(result.stdout.decode(errors="replace")[-5000:])
            print(result.stderr.decode(errors="replace")[-2000:])
            raise RuntimeError("Mutant static refusal; preserve source and do not commit/run")
    hf = work / "docs/HANDOFF.md"
    text = hf.read_text(encoding="utf-8")
    row = f"- **P6-ACT-MUTANT-{kind.upper()}-APPLIED-20261124:** genuine one-purpose mutation on exact3a185; mutation metadata and exact intended causal selectors at mutants-v1/{kind}. RuntimeUNRUN, staticRuff/format/Mypy subjectGREEN; every original test/real safety input held except the declared disabled guard and its necessary MFrow. NEVER MERGE/DEPLOY, x86 only; a terminal matching causal kill plus positive controls and archived ownedcleanup is required.\n\n"
    hf.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + row, 1), encoding="utf-8", newline="\n")
    subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(work), "--expected-head", data["claim_head"], "--message", "test: never-merge genuine activation " + kind + " safety mutant", "--push", data["branch"], *files, "docs/HANDOFF.md"], cwd=C, check=True, env=ENV)
    proof["mutant_head"] = git("rev-parse", "HEAD").decode().strip()
    (out / "committed.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    print(json.dumps({"kind": kind, "mutant_head": proof["mutant_head"], "selectors": proof["selectors"]}))


if __name__ == "__main__":
    main()
