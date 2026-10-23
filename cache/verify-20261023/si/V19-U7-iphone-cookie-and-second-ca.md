# V19: iOS HttpOnly cookie 180 days on an IP origin; second private-CA origin

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3380, 831, 818
- Unverified item: U7
- Access date: 2026-10-23

## Question
Does iOS Safari keep an HttpOnly cookie for an IP-literal origin for 180 days, and trust a second name-constrained private-CA origin?

## Answer
Official sources put WebKit's 7-day cookie cap on cookies created through document.cookie, so a server-set HttpOnly cookie is outside that cap. Nothing official covers IP-literal origins over 180 days or iOS handling of nameConstraints. A manually installed root works for TLS only after full trust is turned on in Certificate Trust Settings.

## Sources (official, accessed 2026-10-23)
- https://webkit.org/blog/8613/intelligent-tracking-prevention-2-1/ : "persistent cookies created through document.cookie, are capped to a seven day expiry"
- https://support.apple.com/en-us/102390 : "go to Settings > General > About > Certificate Trust Settings."

## Verdict
NOT WEB-VERIFIABLE (needs SI8 on his phone and SI28)

## What it changes in the plan
No correction. The SI8 phone steps should include turning on full trust for the new CA in Certificate Trust Settings (the plan does not mention it).
