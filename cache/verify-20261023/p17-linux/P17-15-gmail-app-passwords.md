# P17-15 Gmail app-password availability

- Plan line(s): .cache/p17-design/PLAN.md :1900; :116, :1787 (the two app passwords)
- Plan text: section 10 :1900 "Gmail app-password availability and the consumer sending limit"
- Question: When can a Google account create app passwords, and when are they revoked?
- Answer: App passwords need 2-Step Verification. The option is missing when 2-Step Verification uses only security keys, for work, school or other organisation accounts, and with Advanced Protection. Google revokes all app passwords when the account password changes. MikroTik's manual also says Gmail needs an app password for /tool/e-mail.
- Sources (official; accessed 2026-10-23):
  - https://support.google.com/accounts/answer/185833?hl=en
    Quote: "we revoke your app passwords when you change your Google Account password"
  - https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/e-mail/
    Quote: "An App password must be generated and used instead."
- Date: 2026-10-23
- Verdict: VERIFIED (the rules; whether HIS sender account qualifies is NOT WEB-VERIFIABLE, needs FN34 with his account)
- What it changes in the plan: FN34 states the preconditions (2-Step Verification on, not security-key-only, no Advanced Protection, a personal account). Runbook: changing the sender mailbox password revokes BOTH app passwords at once (the program's and the router's, Q8), so FN34 says to re-enter both after any password change; until then the healthchecks.io heartbeat (Q9) is the only independent alert path.
