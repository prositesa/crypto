# D20 agy: quota and auth texts

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 1480
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **NOT WEB-VERIFIABLE (quota text needs a capture when a quota is exhausted; auth text already captured by O2 s10)**

## Question

Which texts does agy print when signed out or out of quota?

## Answer

Auth: the docs give an `authentication required` error for non-interactive runs and "Error: failed to retrieve token: secret keyring is locked". The O2 capture s10 shows the real signed-out stderr ("Authentication required. Please visit the URL to log in:", then a paste-code prompt that blocks until agy's own 60 s wait) - it did not exit at once as the docs suggest. Quota: no text is documented.

## Sources (accessed 2026-10-23)

- https://antigravity.google/docs/cli/troubleshooting
  - quote: "Error: failed to retrieve token: secret keyring is locked"
- https://antigravity.google/docs/cli/headless
  - quote: "Headless mode uses your cached credentials. Authenticate once with an interactive `agy` session first."

## Plan impact

None; the classifier anchors the captured auth text and kills the call early; unknown quota text stays CLI_ERROR until observed.
