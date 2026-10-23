# D18 agy: file credential store, file name, survival across restart

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 66, 1478
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (needs the router persistence step: sign in, restart the container, run a call, list file names under ~/.gemini without reading contents)**

## Question

Does agy store its login in a file without D-Bus, what is the file, and does it survive a container restart?

## Answer

The v1.1.3 changelog confirms the CLI bypasses the OS keyring when no D-Bus session bus is present (headless hosts and containers); the pinned agy 1.3.5 is newer. The docs name no credential file and say nothing about restarts; the troubleshooting page still describes keyring storage via D-Bus.

## Sources (accessed 2026-10-23)

- https://antigravity.google/docs/changelog
  - quote: "the CLI now bypasses the keyring when no D-Bus session bus is present (headless hosts and containers)"
- https://antigravity.google/docs/cli/troubleshooting
  - quote: "secure keychain libraries (Apple Keychain, Linux secret-service through D-Bus, or Windows Credential Manager)"

## Plan impact

None; the persistence step stays. Do not add D-Bus (line 66 stands).
