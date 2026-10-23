# V31: vendor host lists

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3392
- Unverified item: U19
- Access date: 2026-10-23

## Question
Vendor API host lists for the workshop egress, auth and refresh hosts included.

## Answer
For Claude Code the official list exists: api.anthropic.com, claude.ai, claude.com, platform.claude.com (OAuth exchange, refresh and revocation for claude.ai accounts too), downloads.claude.ai and others. The other vendors' lists and the pinned versions' real traffic need the SI19 capture.

## Sources (official, accessed 2026-10-23)
- https://code.claude.com/docs/en/network-config : "OAuth token exchange, refresh, and revocation also go to this host for claude.ai accounts"

## Verdict
NOT WEB-VERIFIABLE (needs the SI19 capture with the pinned CLIs)

## What it changes in the plan
No correction. SI19's capture for Claude must include platform.claude.com (OAuth exchange and refresh for claude.ai accounts), per code.claude.com/docs/en/network-config. Line 327 already requires the auth and token-refresh hosts in vendor-api; the plan names no Claude host itself.

## Review correction (2026-10-23)
Effect reworded: the first wording ('not only api.anthropic.com and claude.ai') implied the plan lists those two hosts; it lists none (no hit for platform.claude.com or api.anthropic.com in the original plan). Verdict unchanged. Original file: pre-review/V31-U19-vendor-host-lists.md.
