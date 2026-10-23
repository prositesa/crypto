# V14: Codex confinement is Landlock

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3378, 159
- Unverified item: U5
- Access date: 2026-10-23

## Question
Is Codex's command confinement on Linux Landlock, so that it is absent on kernel 5.6.3?

## Answer
Out of date. The official Codex linux-sandbox README makes bubblewrap the default filesystem sandbox (with no_new_privs and a seccomp filter); Landlock is a legacy opt-in path and is rejected for filesystem-restricted policies. Landlock first appeared in Linux 5.13, so the legacy path cannot work on 5.6.3 anyway. Whether bubblewrap can create its namespaces inside trader-workshop is unknown; Codex warns at startup when it cannot.

## Sources (official, accessed 2026-10-23)
- https://github.com/openai/codex/blob/main/codex-rs/linux-sandbox/README.md : "Bubblewrap is the default filesystem sandbox."
- https://docs.kernel.org/userspace-api/landlock.html : "Landlock was first introduced in Linux 5.13"
- https://learn.chatgpt.com/docs/agent-approvals-security : "Linux uses `bwrap` plus `seccomp` by default."
- https://learn.chatgpt.com/docs/agent-approvals-security : "starting in `0.115`, the Linux sandbox moved to `bwrap`, so WSL1 is no longer supported."
- https://learn.chatgpt.com/docs/agent-approvals-security (containers such as Docker): "the sandbox may not work if the host or container configuration blocks the namespace, setuid `bwrap`, or `seccomp` operations that Codex needs."

## Verdict
CONTRADICTED

## Corrected fact
Codex's OS sandbox on Linux is bubblewrap (legacy Landlock is absent on 5.6.3); whether bubblewrap runs inside trader-workshop on the pinned Codex is unproven until SI19.

## Task text that must change
Line 159 '(Codex without Landlock on 5.6.3)' and the U5 row (3378) 'Codex edit-only without Landlock on kernel 5.6.3' should name bubblewrap; the SI19 probe (2392) should record which sandbox the pinned Codex uses and whether its startup warns that bubblewrap cannot start. The rule's outcome (OS-sandbox-only CLI runs edit-only or review-only) is unchanged.

## What it changes in the plan
Task text of line 159, the U5 row and the SI19 probe list changes (see corrected fact).

## Review addition (2026-10-23)
Second, stronger official source: OpenAI's Codex documentation (developers.openai.com/codex/security answers 308 to learn.chatgpt.com/docs/security, so learn.chatgpt.com is the official docs host). It makes bwrap plus seccomp the Linux default since Codex 0.115 and warns that the sandbox may not work inside a container that blocks namespace, setuid bwrap or seccomp operations. That supports the plan's edit-only or review-only outcome inside trader-workshop; the SI19 probe should also record whether the pinned Codex sandbox starts there at all. Verdict unchanged. Original file: pre-review/V14-U5-codex-landlock.md.
