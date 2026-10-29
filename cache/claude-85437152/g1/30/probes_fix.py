"""Re-run the PR #30 review probes against the fixed wizard_model.py (no I/O beyond stdout)."""

import dataclasses
from dataclasses import replace
from typing import Any

from trader_domain import wizard_model as w

S = w.WizardStep
P = w.ProviderTestState


def ready(step: w.WizardStep = S.HEALTH_CHECK) -> w.WizardState:
    return w.WizardState(
        step=step,
        trial_ai_logins_removed=True,
        vault_ready=True,
        exchange_ready=True,
        providers_ready=True,
        chatgpt=P.CONNECTED,
        claude=P.CONNECTED,
        gemini=P.CONNECTED,
        local_ai=w.LocalAIState.CONFIGURED,
        risk_ready=True,
        mode_ready=True,
        health_ready=True,
        email_ready=True,
        phone_peer_recreation=w.PeerRecreationState.DONE,
        phone_root_certificate=w.RootCertificateState.TRUSTED,
        laptop_root_certificate=w.RootCertificateState.TRUSTED,
        phone_pairing=w.PhonePairingState.PAIRED,
    )


def outcome(state: w.WizardState) -> str:
    try:
        nxt = state.advance()
    except w.WizardError as exc:
        return f"refused WizardError code={exc.code.value}"
    return f"advanced step={nxt.step.name} complete={nxt.is_complete}"


def build(**kwargs: Any) -> str:
    try:
        w.WizardState(**kwargs)
    except (TypeError, ValueError) as exc:
        return f"refused {type(exc).__name__}: {exc}"
    return "accepted"


print("F1 gemini UNAVAILABLE, not skipped:", outcome(replace(ready(), gemini=P.UNAVAILABLE)))
print(
    "F1 gemini UNAVAILABLE, skipped:",
    outcome(replace(ready(), gemini=P.UNAVAILABLE, gemini_skipped=True)),
)
print(
    "F1 Claude step while ChatGPT AUTHENTICATION_REQUIRED+skipped:",
    outcome(replace(ready(S.TEST_CLAUDE), chatgpt=P.AUTHENTICATION_REQUIRED, chatgpt_skipped=True)),
)
no_ai = replace(
    ready(S.LOCAL_AI),
    chatgpt=P.UNAVAILABLE,
    chatgpt_skipped=True,
    claude=P.UNAVAILABLE,
    claude_skipped=True,
    gemini=P.UNAVAILABLE,
    gemini_skipped=True,
    local_ai=w.LocalAIState.SKIPPED,
)
print("F1 no AI at all at LOCAL_AI:", outcome(no_ai))
print("F2 WizardState(vault_ready=True):", outcome(w.WizardState(vault_ready=True)))
print(
    "F2 RISK_LIMITS risk_ready=True, phone NOT_PAIRED:",
    outcome(replace(ready(S.RISK_LIMITS), phone_pairing=w.PhonePairingState.NOT_PAIRED)),
)
print(
    "F2 EXCHANGE_KEY exchange_ready=True, roots NOT_INSTALLED:",
    outcome(
        replace(
            ready(S.EXCHANGE_KEY),
            phone_root_certificate=w.RootCertificateState.NOT_INSTALLED,
            laptop_root_certificate=w.RootCertificateState.NOT_INSTALLED,
        )
    ),
)
done = ready().advance()
later = replace(done, gemini=P.RATE_LIMITED)
print(
    "F3 replace(done, gemini=RATE_LIMITED):",
    f"is_complete={later.is_complete} missing={[s.name for s in later.missing_steps()]}",
)
for field in ("health_ready", "email_ready"):
    print(f"F4 {field}=False alone:", outcome(replace(ready(), **{field: False})))
print(
    "F4 RS8 PENDING alone:",
    outcome(replace(ready(), phone_peer_recreation=w.PeerRecreationState.PENDING)),
)
print("F5 exchange_ready=False alone:", outcome(replace(ready(), exchange_ready=False)))
print("F5 mode_ready=False alone:", outcome(replace(ready(), mode_ready=False)))
print("F6 at MODE with risk_ready=False:", outcome(replace(ready(S.MODE), risk_ready=False)))
print("F7 local_ai='NOT_CONFIGURED':", build(local_ai="NOT_CONFIGURED"))
print("F8 email_ready='False':", build(email_ready="False"))
try:
    w.WizardState().completed = True  # type: ignore[misc]
    print("F9 WizardState().completed = True: accepted")
except dataclasses.FrozenInstanceError as exc:
    print("F9 WizardState().completed = True: refused FrozenInstanceError:", exc)
