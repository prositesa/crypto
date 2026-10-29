"""Mutation run for the PR #30 review fix (wizard_model.py) on a scratch copy inside the worktree.

The scratch copy holds only trader_domain/__init__.py and wizard_model.py under the worktree's
git-ignored .cache/mut30 (never under the canonical CRYPTO/.cache, never a repository copy).
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-16")
ORIG = WT / "src" / "trader_domain" / "wizard_model.py"
SCRATCH_SRC = WT / ".cache" / "mut30" / "src"
SCRATCH = SCRATCH_SRC / "trader_domain" / "wizard_model.py"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TEST = "tests/unit/domain/test_wizard_model.py"
LOG = Path(sys.argv[1]) if len(sys.argv) > 1 else None

_GUARD_LOOP = (
    "        for name, kind in _ENUM_FIELDS.items():\n"
    "            if type(getattr(self, name)) is not kind:\n"
    '                raise TypeError(f"{name} must be a {kind.__name__}")\n'
)
_SAFE_SET = "frozenset({WizardStep.EXCHANGE_KEY, WizardStep.RISK_LIMITS})"
_SKIP_RULE = "    return skipped and outcome is not ProviderTestState.NOT_TESTED\n"
_RS8_RULE = "        return state.phone_peer_recreation is not PeerRecreationState.PENDING\n"
_HEALTH_FLAGS = '        WizardStep.HEALTH_CHECK: ("health_ready", "email_ready"),\n'
MUTANTS: list[tuple[str, str, str, str]] = [
    ("M01", "drop the whole enum type-guard loop", _GUARD_LOOP, ""),
    ("M02", "drop 'chatgpt' from the enum guard", '        "chatgpt": ProviderTestState,\n', ""),
    ("M03", "drop 'local_ai' from the enum guard", '        "local_ai": LocalAIState,\n', ""),
    ("M04", "drop 'completed' from the native-bool guard", '    "completed",\n)', ")"),
    (
        "M05",
        "drop 'email_ready' from the native-bool guard",
        '    "email_ready",\n    "completed"',
        '    "completed"',
    ),
    (
        "M06",
        "completed no longer has to sit at HEALTH_CHECK",
        "        if self.completed and self.step is not WizardStep.HEALTH_CHECK:\n"
        '            raise ValueError("a completed wizard stays at the health-check step")\n',
        "",
    ),
    (
        "M07",
        "old behaviour: completed re-checks live readiness (finding 3)",
        "        if self.completed and self.step is not WizardStep.HEALTH_CHECK:\n",
        "        if self.completed and (\n"
        "            self.step is not WizardStep.HEALTH_CHECK\n"
        "            or not all(_ready(self, s) for s in WizardStep)\n"
        "        ):\n",
    ),
    (
        "M08",
        "can_advance no longer refuses a completed state",
        "        if self.completed:\n            return False\n",
        "",
    ),
    (
        "M09",
        "can_advance skips the immediately preceding step",
        "if step <= self.step)",
        "if step < self.step - 1 or step == self.step)",
    ),
    ("M09b", "can_advance skips the current step", "if step <= self.step)", "if step < self.step)"),
    (
        "M10",
        "advance drops the COMPLETE refusal",
        "        if self.completed:\n            raise WizardError(WizardBlock.COMPLETE)\n",
        "",
    ),
    (
        "M11",
        "EXCHANGE_KEY readiness reads vault_ready",
        '        WizardStep.EXCHANGE_KEY: ("exchange_ready",),\n',
        '        WizardStep.EXCHANGE_KEY: ("vault_ready",),\n',
    ),
    (
        "M12",
        "MODE readiness reads risk_ready",
        '        WizardStep.MODE: ("mode_ready",),\n',
        '        WizardStep.MODE: ("risk_ready",),\n',
    ),
    (
        "M13",
        "provider ready when merely tested, no skip needed",
        _SKIP_RULE,
        "    return outcome is not ProviderTestState.NOT_TESTED\n",
    ),
    (
        "M14",
        "local AI SKIPPED accepted with no provider CONNECTED (no AI at all)",
        "    return state.local_ai is LocalAIState.SKIPPED and any(\n",
        "    return state.local_ai is LocalAIState.SKIPPED or any(\n",
    ),
    (
        "M15",
        "final step ignores health_ready",
        _HEALTH_FLAGS,
        '        WizardStep.HEALTH_CHECK: ("email_ready",),\n',
    ),
    (
        "M16",
        "final step ignores email_ready",
        _HEALTH_FLAGS,
        '        WizardStep.HEALTH_CHECK: ("health_ready",),\n',
    ),
    ("M17", "final step ignores RS8", _RS8_RULE, "        return True\n"),
    (
        "M17b",
        "RS8 DECLINED no longer accepted",
        _RS8_RULE,
        "        return state.phone_peer_recreation is PeerRecreationState.DONE\n",
    ),
    (
        "M18",
        "safe box ignores the laptop root certificate",
        "        and state.laptop_root_certificate is RootCertificateState.TRUSTED\n",
        "",
    ),
    (
        "M18b",
        "safe box ignores the phone root certificate",
        "        state.phone_root_certificate is RootCertificateState.TRUSTED\n        and ",
        "        ",
    ),
    (
        "M18c",
        "safe box ignores the phone pairing",
        "        and state.phone_pairing is PhonePairingState.PAIRED\n",
        "",
    ),
    (
        "M19",
        "WizardState no longer frozen",
        "@dataclass(frozen=True, slots=True)",
        "@dataclass(frozen=False, slots=True)",
    ),
    ("M20", "WizardError drops the .code attribute", "        self.code = code\n", ""),
    (
        "M21",
        "LA-4 no longer gates the vault key step",
        '        WizardStep.VAULT_KEY: ("trial_ai_logins_removed", "vault_ready"),\n',
        '        WizardStep.VAULT_KEY: ("vault_ready",),\n',
    ),
    (
        "M22",
        "ceilings Save (RISK_LIMITS) no longer needs the safe box",
        _SAFE_SET,
        "frozenset({WizardStep.EXCHANGE_KEY})",
    ),
    (
        "M23",
        "exchange-key wizard (EXCHANGE_KEY) no longer needs the safe box",
        _SAFE_SET,
        "frozenset({WizardStep.RISK_LIMITS})",
    ),
    ("M24", "skip accepted for an untested provider", _SKIP_RULE, "    return skipped\n"),
    (
        "M25",
        "CONNECTED alone no longer satisfies a provider step",
        "    if outcome is ProviderTestState.CONNECTED:\n        return True\n",
        "",
    ),
    (
        "M26",
        "TEST_CLAUDE reads the gemini fields",
        '        WizardStep.TEST_CLAUDE: ("claude", "claude_skipped"),\n',
        '        WizardStep.TEST_CLAUDE: ("gemini", "gemini_skipped"),\n',
    ),
    (
        "M27",
        "TEST_CHATGPT reads claude_skipped",
        '        WizardStep.TEST_CHATGPT: ("chatgpt", "chatgpt_skipped"),\n',
        '        WizardStep.TEST_CHATGPT: ("chatgpt", "claude_skipped"),\n',
    ),
    (
        "M28",
        "'any provider connected' ignores gemini",
        "        for outcome in (state.chatgpt, state.claude, state.gemini)\n",
        "        for outcome in (state.chatgpt, state.claude)\n",
    ),
    (
        "M29",
        "fail-closed default returns True (EXPECTED EQUIVALENT: every step is in a table)",
        "    return step in _FLAG_FIELDS\n",
        "    return True\n",
    ),
    (
        "M30",
        "missing_steps hides regressions after completion",
        "        return tuple(step for step in WizardStep if not _ready(self, step))\n",
        "        return () if self.completed else tuple(\n"
        "            step for step in WizardStep if not _ready(self, step)\n"
        "        )\n",
    ),
    (
        "M31",
        "VAULT_KEY (a shell act) also needs the safe box",
        _SAFE_SET,
        "frozenset({WizardStep.VAULT_KEY, WizardStep.EXCHANGE_KEY, WizardStep.RISK_LIMITS})",
    ),
    (
        "M32",
        "advance completes from MODE",
        "        if self.step is WizardStep.HEALTH_CHECK:\n"
        "            return replace(self, completed=True)\n",
        "        if self.step >= WizardStep.MODE:\n            return replace(self, completed=True)\n",
    ),
    (
        "M33",
        "safe-box gate skipped for every step",
        "    if step in SAFE_BOX_PAGE_STEPS and not _safe_box_ready(state):\n        return False\n",
        "",
    ),
    (
        "M34",
        "flag requirements skipped for every step",
        "    if not all(getattr(state, name) is True for name in _FLAG_FIELDS.get(step, ())):\n"
        "        return False\n",
        "",
    ),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_tests(env: dict[str, str]) -> tuple[int, str]:
    proc = subprocess.run(
        [PY, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider", "--no-header"],
        cwd=WT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    tail = [line for line in proc.stdout.splitlines() if line.strip()]
    failed = [line for line in proc.stdout.splitlines() if line.startswith("FAILED ")]
    summary = tail[-1] if tail else proc.stderr[-400:]
    return proc.returncode, summary + ("\n    " + "\n    ".join(failed[:3]) if failed else "")


def main() -> int:
    orig_bytes = ORIG.read_bytes()
    orig_hash = sha(orig_bytes)
    if SCRATCH_SRC.exists():
        shutil.rmtree(SCRATCH_SRC)
    (SCRATCH_SRC / "trader_domain").mkdir(parents=True)
    init = WT / "src" / "trader_domain" / "__init__.py"
    shutil.copyfile(init, SCRATCH_SRC / "trader_domain" / "__init__.py")
    shutil.copyfile(ORIG, SCRATCH)
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{SCRATCH_SRC}{os.pathsep}{WT}"
    env.pop("PYTHONHOME", None)
    probe = subprocess.run(
        [PY, "-c", "import trader_domain.wizard_model as m; print(m.__file__)"],
        cwd=WT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    lines = [
        "PR #30 review-fix mutation run (wizard_model.py)",
        f"original sha256 {orig_hash}",
        f"module resolved to: {probe.stdout.strip()}",
    ]
    rc, summary = run_tests(env)
    lines.append(f"BASELINE rc={rc} {summary}")
    if rc != 0:
        print("\n".join(lines))
        return 1
    text = orig_bytes.decode("utf-8")
    for mid, desc, old, new in MUTANTS:
        count = text.count(old)
        if count != 1:
            lines.append(f"{mid} SETUP-ERROR old string occurs {count} times: {desc}")
            continue
        SCRATCH.write_bytes(text.replace(old, new).encode("utf-8"))
        rc, summary = run_tests(env)
        verdict = "KILLED" if rc != 0 else "SURVIVED"
        lines.append(f"{mid} {verdict} rc={rc} | {desc}\n    {summary}")
        shutil.copyfile(ORIG, SCRATCH)
        if sha(SCRATCH.read_bytes()) != orig_hash:
            lines.append(f"{mid} RESTORE-FAILED")
            break
    rc, summary = run_tests(env)
    lines.append(f"FINAL (restored copy) rc={rc} {summary}")
    unchanged = sha(ORIG.read_bytes()) == orig_hash
    lines.append(f"worktree original unchanged: {unchanged}")
    shutil.rmtree(SCRATCH_SRC.parent)
    out = "\n".join(lines) + "\n"
    if LOG is not None:
        LOG.write_text(out, encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
