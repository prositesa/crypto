# V08: no hardware key store on the CCR2116

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 410
- Unverified item: -
- Access date: 2026-10-23

## Question
Is a hardware key store (TPM, secure element, HSM) reachable on the CCR2116?

## Answer
No hardware key store is listed. MikroTik's official product page lists CPU AL73400 (16 cores, ARM 64bit), 16 GB RAM and 128 MB NAND, and no TPM, secure element or HSM in any specification section. This is a finding by absence on the official specification.

## Sources (official, accessed 2026-10-23)
- https://mikrotik.com/product/ccr2116_12g_4splus : "CPU AL73400 ... CPU core count 16 ... Architecture ARM 64bit ... Size of RAM 16 GB"

## Verdict
VERIFIED

## What it changes in the plan
None. The sentence at line 410 holds; its '(UNVERIFIED)' tag can be dropped when the plan is next revised.
