# V18: WebKit 7-day cap on script-writable storage

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 529
- Unverified item: U7
- Access date: 2026-10-23

## Question
Does WebKit wipe script-writable storage (IndexedDB etc.) after 7 days without interaction?

## Answer
Yes. WebKit deletes all of a site's script-writable storage (IndexedDB, LocalStorage, SessionStorage, media keys, service workers) after seven days of Safari use without user interaction on the site. Home Screen web apps keep their own day counter.

## Sources (official, accessed 2026-10-23)
- https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/ : "deleting all of a website's script-writable storage after seven days of Safari use without user interaction on the site"

## Verdict
VERIFIED

## What it changes in the plan
None. Confirms the reason at line 529 for using no WebCrypto or IndexedDB keys.
