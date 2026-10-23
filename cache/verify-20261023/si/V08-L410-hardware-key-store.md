# V08: no hardware key store on the CCR2116

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 410
- Unverified item: -
- Access date: 2026-10-23

## Question
Is a hardware key store (TPM, secure element, HSM) reachable on the CCR2116?

## Answer
Not settled by an official source. MikroTik's official product page lists CPU AL73400 (16 cores, ARM 64bit), 16 GB RAM and 128 MB NAND, and no TPM, secure element, HSM, secure boot or crypto engine in any specification section. That is evidence by absence only: a specification page that names no key store does not prove the router has none. Reachability from a container is also a property of the router: RouterOS can pass physical devices into a container through the container `devices` property, so whether a key-store device exists and reaches a container is settled only on his router.

## Sources (official, accessed 2026-10-23)
- https://mikrotik.com/product/ccr2116_12g_4splus : "CPU AL73400 ... CPU core count 16 ... Architecture ARM 64bit ... Size of RAM 16 GB" (no TPM, secure element or HSM listed)
- https://manual.mikrotik.com/docs/7.25/containers/ : `devices` "passes through a physical device to the container"

## Verdict
STILL UNVERIFIED (consistent with the official spec page)

## What it changes in the plan
None. Line 410 and its '(UNVERIFIED)' tag stay as written; the plan's conservative assumption (no hardware key store) does not change either way. The tag can be dropped only after the SI9/SI10 kits confirm that no key-store device (TPM, secure element) is listed on the router or appears in a container's /dev.

## Review correction (2026-10-23)
Downgraded from VERIFIED: the first pass rested only on the spec page's silence and advised dropping the tag, which goes beyond that evidence. Original file: pre-review/V08-L410-hardware-key-store.md.
