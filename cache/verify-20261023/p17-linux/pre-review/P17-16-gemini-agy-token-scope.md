# P17-16 The token scope of a Gemini CLI / agy login

- Plan line(s): .cache/p17-design/PLAN.md :1840 (Q22)
- Plan text: :1840 "a separate Google account for Gemini/agy, because its token scope is UNVERIFIED"
- Question: What OAuth scopes does the Google sign-in of the Gemini CLI (and agy) request?
- Answer: The Gemini CLI source (google-gemini/gemini-cli, code_assist/oauth2.ts) requests cloud-platform, userinfo.email and userinfo.profile. Google describes cloud-platform as full access to the account's Google Cloud data. Antigravity's official docs list no scopes; an open issue in google-antigravity/antigravity-cli shows agy 1.1.12 requesting the same cloud-platform scope plus a cclo scope.
- Sources (official; accessed 2026-10-23):
  - https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/code_assist/oauth2.ts
    Quote: "'https://www.googleapis.com/auth/cloud-platform',"
  - https://developers.google.com/identity/protocols/oauth2/scopes
    Quote: "See, edit, configure, and delete your Google Cloud data"
  - https://github.com/google-antigravity/antigravity-cli/issues/776
    Quote: "https://www.googleapis.com/auth/cloud-platform"
- Date: 2026-10-23
- Verdict: VERIFIED (Gemini CLI; agy from an open issue, not from documentation)
- What it changes in the plan: Q22's reason is confirmed: the token is broad (all Google Cloud data of the account), so a dedicated Google account stays the recommendation.
