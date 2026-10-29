"""Independent behaviour probes for the PR #30 review findings on the fixed wizard_model.py."""

import dataclasses
import sys
from dataclasses import replace
from typing import Any

sys.path.insert(0, r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-24\src")
from trader_domain import wizard_model as w  # noqa: E402

S, P = w.WizardStep, w.ProviderTestState
print("module:", w.__file__)


def ready(step: w.WizardStep = S.HEALTH_CHECK, **kw: Any) -> w.WizardState:
    base: dict[str, Any] = dict(
        step=step, trial_ai_logins_removed=True, vault_ready=True, exchange_ready=True,
        providers_ready=True, chatgpt=P.CONNECTED, claude=P.CONNECTED, gemini=P.CONNECTED,
        local_ai=w.LocalAIState.CONFIGURED, risk_ready=True, mode_ready=True, health_ready=True,
        email_ready=True, phone_peer_recreation=w.PeerRecreationState.DONE,
        phone_root_certificate=w.RootCertificateState.TRUSTED,
        laptop_root_certificate=w.RootCertificateState.TRUSTED,
        phone_pairing=w.PhonePairingState.PAIRED,
    )
    base.update(kw)
    return w.WizardState(**base)


def adv(state: w.WizardState) -> str:
    try:
        n = state.advance()
    except w.WizardError as e:
        return f"REFUSED WizardError code={e.code.value}"
    return f"ADVANCED step={n.step.name} complete={n.is_complete}"


def build(fn: Any) -> str:
    try:
        r = fn()
    except Exception as e:  # noqa: BLE001
        return f"RAISES {type(e).__name__}: {e}"
    return f"OK {r}"


print("== F1 providers independent / acknowledged / no AI")
print("gemini UNAVAILABLE not skipped, final:", adv(ready(gemini=P.UNAVAILABLE)))
print("gemini UNAVAILABLE skipped, final:", adv(ready(gemini=P.UNAVAILABLE, gemini_skipped=True)))
print("all three not CONNECTED but skipped, local CONFIGURED, final:", adv(ready(
    chatgpt=P.UNAVAILABLE, chatgpt_skipped=True, claude=P.AUTHENTICATION_REQUIRED,
    claude_skipped=True, gemini=P.ERROR, gemini_skipped=True)))
print("at TEST_CLAUDE, chatgpt AUTH_REQUIRED+skipped, claude CONNECTED:", adv(ready(
    S.TEST_CLAUDE, chatgpt=P.AUTHENTICATION_REQUIRED, chatgpt_skipped=True, gemini=P.NOT_TESTED)))
print("at TEST_CLAUDE, chatgpt AUTH_REQUIRED not skipped:", adv(ready(
    S.TEST_CLAUDE, chatgpt=P.AUTHENTICATION_REQUIRED)))
print("NOT_TESTED + skipped (untested skip):", adv(ready(S.TEST_CHATGPT, chatgpt=P.NOT_TESTED,
                                                          chatgpt_skipped=True)))
no_ai = dict(chatgpt=P.UNAVAILABLE, chatgpt_skipped=True, claude=P.UNAVAILABLE,
             claude_skipped=True, gemini=P.UNAVAILABLE, gemini_skipped=True,
             local_ai=w.LocalAIState.SKIPPED)
print("no AI at all at LOCAL_AI:", adv(ready(S.LOCAL_AI, **no_ai)))
print("no AI at all at HEALTH_CHECK:", adv(ready(**no_ai)))
print("skip keeps honest outcome:", ready(gemini=P.UNAVAILABLE, gemini_skipped=True).advance().gemini)

print("== F2 LA-4 / safe box / RS8")
print("WizardState(vault_ready=True):", adv(w.WizardState(vault_ready=True)))
print("WizardState(vault+LA4):", adv(w.WizardState(vault_ready=True, trial_ai_logins_removed=True)))
print("RISK_LIMITS risk ready, phone NOT_PAIRED:", adv(ready(
    S.RISK_LIMITS, phone_pairing=w.PhonePairingState.NOT_PAIRED)))
print("EXCHANGE_KEY ready, roots NOT_INSTALLED:", adv(ready(
    S.EXCHANGE_KEY, phone_root_certificate=w.RootCertificateState.NOT_INSTALLED,
    laptop_root_certificate=w.RootCertificateState.NOT_INSTALLED)))
print("MODE, phone NOT_PAIRED:", adv(ready(S.MODE, phone_pairing=w.PhonePairingState.NOT_PAIRED)))
print("VAULT_KEY, safe box not ready (shell step):", adv(ready(
    S.VAULT_KEY, phone_pairing=w.PhonePairingState.NOT_PAIRED,
    phone_root_certificate=w.RootCertificateState.NOT_INSTALLED)))
print("final, RS8 PENDING:", adv(ready(phone_peer_recreation=w.PeerRecreationState.PENDING)))
print("final, RS8 DECLINED:", adv(ready(phone_peer_recreation=w.PeerRecreationState.DECLINED)))
print("safety_ready field still present:", "safety_ready" in w.WizardState.__dataclass_fields__)

print("== F3 durable completion")
done = ready().advance()
for label, kw in [("gemini RATE_LIMITED", {"gemini": P.RATE_LIMITED}),
                  ("health False", {"health_ready": False}),
                  ("phone PENDING_APPROVAL", {"phone_pairing": w.PhonePairingState.PENDING_APPROVAL}),
                  ("laptop root OLD_ROOT_PRESENT",
                   {"laptop_root_certificate": w.RootCertificateState.OLD_ROOT_PRESENT})]:
    print(f"replace(done, {label}):", build(lambda kw=kw: (lambda s: (
        s.is_complete, [m.name for m in s.missing_steps()]))(replace(done, **kw))))
print("new constructor completed + gemini RATE_LIMITED:", build(lambda: w.WizardState(
    step=S.HEALTH_CHECK, completed=True, gemini=P.RATE_LIMITED).is_complete))
print("advance() on completed:", adv(done))

print("== F4 final step: each item alone missing")
for kw in [{"health_ready": False}, {"email_ready": False},
           {"phone_peer_recreation": w.PeerRecreationState.PENDING}]:
    s = ready(**kw)
    print(kw, "can_advance=", s.can_advance(), adv(s),
          "| replace(completed=True):", build(lambda s=s: replace(s, completed=True).is_complete))

print("== F5 every flag field alone missing at final")
for f in ("trial_ai_logins_removed", "vault_ready", "exchange_ready", "providers_ready",
          "risk_ready", "mode_ready", "health_ready", "email_ready"):
    print(f, "=False:", adv(ready(**{f: False})))

print("== F6 every (stage S, missing owner P) pair")
breakers: dict[w.WizardStep, dict[str, Any]] = {
    S.VAULT_KEY: {"vault_ready": False}, S.EXCHANGE_KEY: {"exchange_ready": False},
    S.PROVIDERS: {"providers_ready": False}, S.TEST_CHATGPT: {"chatgpt": P.NOT_TESTED},
    S.TEST_CLAUDE: {"claude": P.ERROR}, S.TEST_GEMINI: {"gemini": P.UNAVAILABLE},
    S.LOCAL_AI: {"local_ai": w.LocalAIState.NOT_CONFIGURED}, S.RISK_LIMITS: {"risk_ready": False},
    S.MODE: {"mode_ready": False}, S.HEALTH_CHECK: {"health_ready": False},
}
bad = []
for stage in S:
    for owner, kw in breakers.items():
        st = ready(stage, **kw)
        r = adv(st)
        expect_refuse = owner <= stage
        if expect_refuse != r.startswith("REFUSED"):
            bad.append((stage.name, owner.name, r))
print("pairs checked:", len(S) * len(breakers), "wrong:", bad)
print("at MODE, risk_ready False:", adv(ready(S.MODE, risk_ready=False)))

print("== F7 local_ai plain string")
print(build(lambda: w.WizardState(local_ai="NOT_CONFIGURED")))  # type: ignore[arg-type]

print("== F8 every bool field with 1 and 'False'")
bools = [f.name for f in dataclasses.fields(w.WizardState) if type(f.default) is bool]
fails = [(n, v) for n in bools for v in (1, "False")
         if not build(lambda n=n, v=v: w.WizardState(**{n: v})).startswith("RAISES TypeError")]
print("bool fields:", len(bools), "not refused:", fails)

print("== F9 immutability")
print(build(lambda: setattr(w.WizardState(), "completed", True)))
print(build(lambda: setattr(w.WizardState(), "vault_ready", True)))
