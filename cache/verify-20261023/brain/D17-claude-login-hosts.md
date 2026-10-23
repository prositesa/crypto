# D17 Claude: login URL hosts

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 838, 1475
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Which hosts does the Claude subscription sign-in use?

## Answer

claude.ai sign-in opens a claude.com page that redirects to claude.ai; platform.claude.com carries the OAuth token exchange, refresh and revocation also for claude.ai accounts; sso.claude.com is used for SSO organisations; api.anthropic.com carries the API requests. The exact printed login URL is taken from the capture.

## Sources (accessed 2026-10-23)

- https://code.claude.com/docs/en/network-config
  - quote: "sign-in opens a `claude.com` page in the browser, which redirects to `claude.ai` ... OAuth token exchange, refresh, and revocation also go to this host"

## Plan impact

Line 838 ("claude.ai and claude.com family expected") holds. trader-brain egress must allow api.anthropic.com, claude.ai, claude.com and platform.claude.com; LOGIN_URL_HOSTS = claude.com and claude.ai.
