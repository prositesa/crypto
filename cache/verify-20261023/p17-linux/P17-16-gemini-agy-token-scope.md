# P17-16 The token scope of a Gemini CLI / agy login

- Plan line(s): .cache/p17-design/PLAN.md :1840 (Q22)
- Plan text: :1840 "a separate Google account for Gemini/agy, because its token scope is UNVERIFIED"
- Question: What OAuth scopes does the Google sign-in of the Gemini CLI (and agy) request?
- Answer: The Gemini CLI source (google-gemini/gemini-cli, code_assist/oauth2.ts) requests cloud-platform, userinfo.email and userinfo.profile. Google describes cloud-platform as full access to the account's Google Cloud data. Antigravity's official docs list no scopes; an open user bug report in the google-antigravity/antigravity-cli issue tracker (unofficial, not documentation) shows agy 1.1.12 requesting the same cloud-platform scope plus a cclo scope.
- Sources (official; accessed 2026-10-23):
  - https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/code_assist/oauth2.ts
    Quote: "'https://www.googleapis.com/auth/cloud-platform',"
  - https://developers.google.com/identity/protocols/oauth2/scopes
    Quote: "See, edit, configure, and delete your Google Cloud data"
- Unofficial context (not documentation; not used for the verdict since the review of 2026-10-23):
  - https://github.com/google-antigravity/antigravity-cli/issues/776 (a user bug report, open, author association NONE; its body lists cloud-platform, userinfo.email, userinfo.profile and cclo)
    Quote (title): "Google OAuth fails with invalid_scope for https://www.googleapis.com/auth/cclo on remote SSH"
- Date: 2026-10-23
- Verdict: VERIFIED (Gemini CLI scopes); agy scopes STILL UNVERIFIED (no official documentation; settled when he logs in to agy with the dedicated Google account)
- What it changes in the plan: Q22's reason is confirmed for the Gemini CLI: its token is broad (all Google Cloud data of the account). For agy no official source lists the scopes; at his first agy login with the dedicated account, read the permissions the Google consent screen lists. A dedicated Google account stays the recommendation (Q22 unchanged).
- Review 2026-10-23 (reviewer finding REAL): the agy part rested on an issue-tracker bug report, not documentation, so the verdict is split as above. Gemini CLI part re-read 2026-10-23: oauth2.ts OAUTH_SCOPE lists cloud-platform, userinfo.email and userinfo.profile. A web search on 2026-10-23 found no official Antigravity page that lists the agy scopes.
