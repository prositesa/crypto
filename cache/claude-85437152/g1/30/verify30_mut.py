"""Independent verification mutants for the PR #30 review fix (25fca779c), one per finding.

Scratch copy: <worktree>/.tmp-v30/src/trader_domain/{__init__,wizard_model}.py (removed at the end).
The worktree's own src/ is never written. The log goes to argv[1].
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-24")
ORIG = WT / "src" / "trader_domain" / "wizard_model.py"
SCR_ROOT = WT / ".tmp-v30"
SCR_SRC = SCR_ROOT / "src"
SCR = SCR_SRC / "trader_domain" / "wizard_model.py"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TEST = "tests/unit/domain/test_wizard_model.py"

_LOCAL_SKIP = (
    "    return state.local_ai is LocalAIState.SKIPPED and any(\n"
    "        outcome is ProviderTestState.CONNECTED\n"
    "        for outcome in (state.chatgpt, state.claude, state.gemini)\n"
    "    )\n"
)
_SAFE = "frozenset({WizardStep.EXCHANGE_KEY, WizardStep.RISK_LIMITS})"
_CAN = "if step <= self.step)"
_VAULT = '        WizardStep.VAULT_KEY: ("trial_ai_logins_removed", "vault_ready"),\n'
_HEALTH = '        WizardStep.HEALTH_CHECK: ("health_ready", "email_ready"),\n'
_RS8 = "        return state.phone_peer_recreation is not PeerRecreationState.PENDING\n"
_SKIP = "    return skipped and outcome is not ProviderTestState.NOT_TESTED\n"
_ENUMS = (
    ("step", "WizardStep"),
    ("chatgpt", "ProviderTestState"),
    ("claude", "ProviderTestState"),
    ("gemini", "ProviderTestState"),
    ("local_ai", "LocalAIState"),
    ("phone_peer_recreation", "PeerRecreationState"),
    ("phone_root_certificate", "RootCertificateState"),
    ("laptop_root_certificate", "RootCertificateState"),
    ("phone_pairing", "PhonePairingState"),
)
_BOOLS = (
    "trial_ai_logins_removed",
    "vault_ready",
    "exchange_ready",
    "providers_ready",
    "chatgpt_skipped",
    "claude_skipped",
    "gemini_skipped",
    "risk_ready",
    "mode_ready",
    "health_ready",
    "email_ready",
    "completed",
)

M: list[tuple[str, str, object, str]] = [
    ("S0", "SANITY advance always refuses", "        if not self.can_advance():\n",
     "        if True:\n"),
    # F1 provider chain / acknowledged outcome / no AI at all
    ("F1a", "old strict chain: only CONNECTED satisfies a provider step (skip ignored)", _SKIP,
     "    return False\n"),
    ("F1b", "a tested outcome satisfies without his skip", _SKIP,
     "    return outcome is not ProviderTestState.NOT_TESTED\n"),
    ("F1c", "skip satisfies an untested provider", _SKIP, "    return skipped\n"),
    ("F1d", "local SKIPPED accepted with no provider CONNECTED (no AI at all)", _LOCAL_SKIP,
     "    return state.local_ai is LocalAIState.SKIPPED\n"),
    ("F1e", "local CONFIGURED alone no longer enough",
     "    if state.local_ai is LocalAIState.CONFIGURED:\n        return True\n", ""),
    ("F1f", "TEST_GEMINI reads chatgpt's fields",
     '        WizardStep.TEST_GEMINI: ("gemini", "gemini_skipped"),\n',
     '        WizardStep.TEST_GEMINI: ("chatgpt", "chatgpt_skipped"),\n'),
    # F2 LA-4 / safe box / RS8
    ("F2a", "LA-4 dropped from VAULT_KEY", _VAULT, '        WizardStep.VAULT_KEY: ("vault_ready",),\n'),
    ("F2b", "LA-4 moved back to the final step", [
        (_VAULT, '        WizardStep.VAULT_KEY: ("vault_ready",),\n'),
        (_HEALTH, '        WizardStep.HEALTH_CHECK: ("health_ready", "email_ready", "trial_ai_logins_removed"),\n'),
    ], ""),
    ("F2c", "ceilings Save (RISK_LIMITS) no longer needs the safe box", _SAFE,
     "frozenset({WizardStep.EXCHANGE_KEY})"),
    ("F2d", "key wizard (EXCHANGE_KEY) no longer needs the safe box", _SAFE,
     "frozenset({WizardStep.RISK_LIMITS})"),
    ("F2e", "old behaviour: safe box checked only at the final step (constant kept)",
     "    if step in SAFE_BOX_PAGE_STEPS and not _safe_box_ready(state):\n",
     "    if step is WizardStep.HEALTH_CHECK and not _safe_box_ready(state):\n"),
    ("F2f", "phone root not required",
     "        state.phone_root_certificate is RootCertificateState.TRUSTED\n        and ", "        "),
    ("F2g", "laptop root not required",
     "        and state.laptop_root_certificate is RootCertificateState.TRUSTED\n", ""),
    ("F2h", "pairing not required", "        and state.phone_pairing is PhonePairingState.PAIRED\n", ""),
    ("F2i", "OLD_ROOT_PRESENT accepted on the phone",
     "        state.phone_root_certificate is RootCertificateState.TRUSTED\n",
     "        state.phone_root_certificate in (RootCertificateState.TRUSTED,"
     " RootCertificateState.OLD_ROOT_PRESENT)\n"),
    ("F2j", "PAIRED_PHRASE_MISSING accepted",
     "        and state.phone_pairing is PhonePairingState.PAIRED\n",
     "        and state.phone_pairing in (PhonePairingState.PAIRED,"
     " PhonePairingState.PAIRED_PHRASE_MISSING)\n"),
    ("F2k", "RS8 not required", _RS8, "        return True\n"),
    ("F2l", "RS8 DECLINED refused", _RS8,
     "        return state.phone_peer_recreation is PeerRecreationState.DONE\n"),
    # F3 durable completion
    ("F3a", "old behaviour: completed re-checks live readiness",
     "        if self.completed and self.step is not WizardStep.HEALTH_CHECK:\n",
     "        if self.completed and (self.step is not WizardStep.HEALTH_CHECK"
     " or not all(_ready(self, s) for s in WizardStep)):\n"),
    ("F3b", "missing_steps hides regressions after completion",
     "        return tuple(step for step in WizardStep if not _ready(self, step))\n",
     "        return () if self.completed else tuple("
     "step for step in WizardStep if not _ready(self, step))\n"),
    ("F3c", "is_complete drops after a live regression",
     "        return self.completed\n",
     "        return self.completed and not self.missing_steps()\n"),
    ("F3d", "advance at the last step does not record completion",
     "            return replace(self, completed=True)\n", "            return self\n"),
    # F4 final-step items
    ("F4a", "final step ignores health_ready", _HEALTH, '        WizardStep.HEALTH_CHECK: ("email_ready",),\n'),
    ("F4b", "final step ignores email_ready", _HEALTH, '        WizardStep.HEALTH_CHECK: ("health_ready",),\n'),
    ("F4c", "final step ignores both flags", _HEALTH, "        WizardStep.HEALTH_CHECK: (),\n"),
    # F5 flag mapping
    ("F5a", "EXCHANGE_KEY reads vault_ready", '        WizardStep.EXCHANGE_KEY: ("exchange_ready",),\n',
     '        WizardStep.EXCHANGE_KEY: ("vault_ready",),\n'),
    ("F5b", "MODE reads risk_ready", '        WizardStep.MODE: ("mode_ready",),\n',
     '        WizardStep.MODE: ("risk_ready",),\n'),
    ("F5c", "PROVIDERS reads exchange_ready", '        WizardStep.PROVIDERS: ("providers_ready",),\n',
     '        WizardStep.PROVIDERS: ("exchange_ready",),\n'),
    ("F5d", "RISK_LIMITS reads mode_ready", '        WizardStep.RISK_LIMITS: ("risk_ready",),\n',
     '        WizardStep.RISK_LIMITS: ("mode_ready",),\n'),
    ("F5e", "VAULT_KEY drops vault_ready", _VAULT,
     '        WizardStep.VAULT_KEY: ("trial_ai_logins_removed",),\n'),
    # F6 earlier-step re-check
    ("F6a", "skip the immediately preceding step (review M09)", _CAN,
     "if step <= self.step and step != self.step - 1)"),
    ("F6b", "check the current step only", _CAN, "if step == self.step)"),
    ("F6c", "never re-check step 1", _CAN, "if WizardStep.VAULT_KEY < step <= self.step)"),
    ("F6d", "skip the current step", _CAN, "if step < self.step)"),
    ("F6e", "also require the next step", _CAN, "if step <= self.step + 1)"),
    # F7 enum guards (local_ai is the review's M03)
    *[
        (f"F7-{name}", f"drop '{name}' from the enum guard", f'        "{name}": {kind},\n', "")
        for name, kind in _ENUMS
    ],
    # F8 bool guards (email_ready is the review's M05)
    *[
        (f"F8-{name}", f"drop '{name}' from the native-bool guard", f'    "{name}",\n', "")
        for name in _BOOLS
    ],
    ("F8x", "bool guard accepts any int",
     "            if type(getattr(self, name)) is not bool:\n",
     "            if not isinstance(getattr(self, name), int):\n"),
    # F9 immutability (review M19)
    ("F9a", "frozen=False", "@dataclass(frozen=True, slots=True)", "@dataclass(frozen=False, slots=True)"),
    ("F9b", "frozen removed", "@dataclass(frozen=True, slots=True)", "@dataclass(slots=True)"),
]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run(env: dict[str, str]) -> tuple[int, str]:
    p = subprocess.run(
        [PY, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider", "--no-header", "-rf"],
        cwd=WT, env=env, capture_output=True, text=True, timeout=600, check=False,
    )
    lines = [ln for ln in p.stdout.splitlines() if ln.strip()]
    failed = [ln for ln in lines if ln.startswith("FAILED ")]
    tail = lines[-1] if lines else p.stderr[-300:]
    return p.returncode, tail + "".join(f"\n      {f[:160]}" for f in failed[:2])


def main() -> int:
    log = Path(sys.argv[1])
    orig = ORIG.read_bytes()
    h = sha(orig)
    if SCR_ROOT.exists():
        shutil.rmtree(SCR_ROOT)
    (SCR_SRC / "trader_domain").mkdir(parents=True)
    shutil.copyfile(WT / "src" / "trader_domain" / "__init__.py", SCR_SRC / "trader_domain" / "__init__.py")
    shutil.copyfile(ORIG, SCR)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCR_SRC)
    env.pop("PYTHONHOME", None)
    head = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=False).stdout.strip()
    where = subprocess.run([PY, "-c", "import trader_domain.wizard_model as m; print(m.__file__)"],
                           cwd=WT, env=env, capture_output=True, text=True, check=False).stdout.strip()
    out = [
        "PR #30 independent verification mutants (Claude 85437152 verifier subagent, 2026-10-29)",
        f"worktree HEAD {head}",
        f"wizard_model.py sha256 {h}",
        f"module resolves to {where}",
    ]
    rc, s = run(env)
    out.append(f"BASELINE rc={rc} {s}")
    if rc != 0:
        log.write_text("\n".join(out) + "\n", encoding="utf-8")
        return 1
    text = orig.decode("utf-8")
    for mid, desc, old, new in M:
        pairs = old if isinstance(old, list) else [(old, new)]
        if any(text.count(o) != 1 for o, _ in pairs):
            out.append(f"{mid} SETUP-ERROR (match count != 1) {desc}")
            continue
        mutated = text
        for o, nw in pairs:
            mutated = mutated.replace(o, nw)
        SCR.write_bytes(mutated.encode("utf-8"))
        rc, s = run(env)
        out.append(f"{mid} {'KILLED' if rc != 0 else 'SURVIVED'} rc={rc} | {desc}\n    {s}")
        shutil.copyfile(ORIG, SCR)
    rc, s = run(env)
    out.append(f"FINAL restored rc={rc} {s}")
    out.append(f"worktree src unchanged: {sha(ORIG.read_bytes()) == h}")
    shutil.rmtree(SCR_ROOT)
    log.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
