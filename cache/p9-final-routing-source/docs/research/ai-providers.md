<!-- Research note of 2026-10-15, written by the lead from the providers research workflow (_wf/providers.js, run wf_95b807f0-8f6): eight vendor investigators and one synthesiser. Facts are as of that date; re-verify before acting. -->

# AI providers for the router trader: decision matrix (facts as of 2026-10-15)

## Current account/headless recheck (2026-10-21)

The user supplied three subscription/headless claims and asked to install the routes
that meet his existing **no AI API keys** decision, leaving account sign-in to him later.
The user then asked to recheck Qwen versus Kimi and every listed provider. This dated
recheck supersedes conflicting older factual statements about the reviewed routes
below; current product decisions remain in `readme-answers.md` and `RULES-PRECEDENCE.md`.

| Provider | Verified official route | Result under the user's rule |
|---|---|---|
| Claude Code | Official subscription/account OAuth and `claude -p` with JSON are documented. Pro/Max/Team/Enterprise are distinct entitlements; an API key, if configured, is a separate billing route. | Matches the technical keyless condition; existing executable retained. Direct official CLI scripting is documented, but general unattended application/trading permission is not certified by this audit. |
| Codex | Official ChatGPT subscription sign-in, remote `codex login --device-auth`, and `codex exec --json` reusing saved CLI authentication are documented. | Matches the technical condition; existing executable retained. Account entitlement and actual configured sandbox/tool isolation remain untested here. |
| Gemini via Antigravity `agy` | Official Google-account OAuth and `agy -p`/JSON are documented. This is distinct from the old Gemini CLI. | Matches technically; existing executable retained. The current official FAQ explicitly excludes wrapping `agy` in third-party agents or applications under consumer plans, while supporting direct scripts/CI. |
| Grok Build | Official account sign-in, including `grok login --device-auth`; `grok -p` supports JSON and ACP. The launch announcement names SuperGrok and X Premium Plus; the current FAQ includes Build in a shared weekly plan allowance. Exact model entitlement is discovered from the account, not inferred from the label "Grok 3/4". | Matches. Already in the existing provider plan; executable files are present on the router. Preserve the existing approved install and defer human sign-in. |
| GitHub Copilot CLI | Official browser/device OAuth and `copilot -p` scripting are documented; CLI access is included across Copilot plans subject to organization policy and quota. | Matches technically; existing executable retained. No personal access token or provider API key is substituted. Current user entitlement/health is not queried. |
| Kimi Code | Official managed account/device OAuth uses access and refresh tokens; reviewed source does not mint or exchange an API key. `kimi -p --output-format stream-json` and Linux ARM64 distribution exist. The installed 2.1.1 release's auth source has the same reviewed credential protocol as current 2.3.0. | Matches the technical no-key condition; the claim that Kimi cannot sign in this way is incorrect. Existing executable retained. Its published subscription guidelines explicitly restrict personal interactive use and exclude scripted noninteractive automation, so this does not certify an unrestricted unattended brain. |
| Qwen Code | Headless/JSON and Linux ARM64 exist, but new account OAuth sign-in was discontinued on 2026-04-15. QwenCloud's monthly Token Plan uses its own API key; Alibaba Model Studio Coding Plan also requires a key and prohibits noninteractive scripts. | Does not match. Do not install or enable a key-based route. |
| Mistral Vibe | Pro/Team browser sign-in and headless/JSON exist. Both reviewed Python and current Rust sign-in paths require the exchange response's `api_key`, then persist it to the credential backend. Not typing a key manually does not remove that key. | Does not match the existing refusal of automatically generated keys. Do not install or enable it. |
| DeepSeek Harness | Official account OAuth and pinned Linux ARM64 runtime are verified. Signed-out offline account-profile execution reaches `ACCOUNT_SIGN_IN_REQUIRED`. | Install only without sign-in now. Existing free-account allowance/bonus and a free-only billing guard are UNVERIFIED; no model consumption until that separate user condition can be met. |
| Local models | Do not require a cloud account or AI API key. | Router has an Ollama version directory but this audit did not find the ordinary launcher or verify a loaded model/server. Local runtime/model readiness remains unproved. |

Primary sources: [Claude authentication](https://code.claude.com/docs/en/authentication),
[Claude headless](https://code.claude.com/docs/en/headless),
[Claude use boundaries](https://code.claude.com/docs/en/legal-and-compliance),
[Codex authentication](https://learn.chatgpt.com/docs/auth),
[Codex automation](https://learn.chatgpt.com/docs/non-interactive-mode),
[Antigravity sign-in](https://www.antigravity.google/docs/install?tab=cli),
[Antigravity headless](https://www.antigravity.google/docs/cli/headless/),
[Antigravity FAQ](https://www.antigravity.google/docs/faq/),
[Copilot authentication](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli),
[Copilot automation](https://docs.github.com/en/copilot/how-tos/copilot-cli/automate-copilot-cli/run-cli-programmatically),
[Kimi login/headless](https://www.kimi.com/code/docs/en/kimi-code-cli/reference/kimi-command.html),
[Kimi guidelines](https://www.kimi.com/code/docs/en/kimi-code/community-guidelines.html),
[Grok announcement](https://x.ai/news/grok-build-cli),
[Grok CLI](https://docs.x.ai/build/cli/reference),
[headless/ACP](https://docs.x.ai/build/cli/headless-scripting),
[Grok plan allowance](https://docs.x.ai/grok/faq),
[Qwen authentication](https://qwenlm.github.io/qwen-code-docs/en/users/configuration/auth/),
[QwenCloud Token Plan](https://docs.qwencloud.com/token-plan/overview),
[Token Plan still requires an API key](https://docs.qwencloud.com/token-plan/personal/token-plan-personal-quickstart),
[Model Studio Coding Plan](https://www.alibabacloud.com/help/en/model-studio/coding-plan),
[Mistral sign-in exchange, pinned 3.0.1](https://github.com/mistralai/mistral-vibe/blob/dd2c04ce717c417731ab89c333cd0a72541e33ba/vibe/cli-rust/src/setup/auth/sign_in_gateway.rs).
Evidence and installer checks: `.cache/ai-tools/provider-subscription-audit-20261021/`.

Router file-presence inspection found six executable clients: Claude, agy, Codex, Grok,
Copilot and Kimi. Presence is not current sign-in, working-model, schema/tool-isolation or
quota acceptance. No existing client was removed or upgraded. Provider terms/scope are
reported separately from technical feasibility; the user's existing terms-responsibility
decision is unchanged. The regional Anthropic consumer agreement fetched in this recheck
explicitly applies to EEA/Switzerland; it is not established as this Saudi user's agreement.

DeepSeek's separate 2026-10-21 decision allows ONLY an official account's existing free
allowance/bonus, with no key, paid-balance spending or top-up. Its official ARM64 runtime
passed isolated offline checks; authenticated router/account/free-quota acceptance remains
separate from installing the tool. No account purchase, sign-in or model call is authorized
by this installation checkpoint. Existing brain integration/validation tasks remain open.

## Historical research as of 2026-10-15

The remainder is the preserved older report. Its dated assertions are not current proof;
the 2026-10-21 recheck above and current product decisions take precedence where different.

**Where this comes from:** eight research reports were merged here:
- Anthropic
- OpenAI
- Google
- xAI
- Moonshot (Kimi)
- Alibaba (Qwen)
- DeepSeek plus local models
- a scout of other official command-line tools

I did no new research. Where two reports disagree, the conflict is named.

**Labels:**
- OFFICIAL: the vendor's own page or repository.
- THIRD-PARTY: any other source.
- UNVERIFIED: not confirmed, with the reason given.

Wherever the user's required sentence applies, it is quoted exactly: "Subscription integration unavailable through an officially supported mechanism."

## Short answer to "some of them need no subscription"

**Three can start at $0 on day one:**
- local open-weight models (Ollama or llama.cpp, no account at all);
- GitHub Copilot CLI on the Copilot Free plan;
- xAI Grok Build on the free plan.

Only the local models have no quota. The two cloud free tiers are small, and their size is not published. They are enough to test the wiring, but not to run 5 roles on several symbols every few minutes, 24/7. The local models are slow and weak on this CPU, so they fit screening and fallback only.

**The free options most people expect do not work here:**
- **Google Gemini.** A free Google account can run Antigravity CLI technically. However, Google's FAQ says wrapping `agy` inside applications "is not supported under consumer plans". Gemini CLI sign-in for personal accounts ended on 2026-06-18.
- **DeepSeek free chat.** There is no official route for programs, and its terms forbid "robots, spiders, or other automatic setups".
- **Qwen free sign-in.** It closed on 2026-04-15.

**Claude on Free, Pro or Max is NOT ALLOWED for this use** (Consumer Terms §3). Claude works only on a Claude Team plan.

## Decision matrix

| Provider | Official tool | Free option | Cheapest paid plan that works | Sign-in on a headless server | Headless mode (command) | Linux arm64 | Terms for this use | Data use | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Anthropic Claude | Claude Code `claude`. Active (v2.1.300, 2026-10-14) | No: "The free claude.ai plan does not include Claude Code access" | Claude Team, minimum 2 Standard seats: about $50/month billed monthly or $40/month billed annually ($25 or $20 per seat). Pro ($20) and Max ($100/$200) work technically but are not allowed | Run `claude setup-token` once: open the URL on a phone or PC, then paste the code back. It prints a one-year token for `CLAUDE_CODE_OAUTH_TOKEN`. There is no device-code flow | `claude -p --output-format json --json-schema '<schema>' --model sonnet --tools "" --no-session-persistence < market.json`, inside an outer `timeout`. Never use `--bare`. This flag combination is UNVERIFIED | Yes: signed apt repository (amd64, arm64), native script, or npm | **Free/Pro/Max: NOT ALLOWED.** Consumer Terms §3 bar using Claude "to buy or sell securities or to provide or receive advice about securities, commodities, derivatives". **Team: ALLOWED today** (Commercial Terms). From 2026-11-12 the Usage Policy says "A qualified person must meaningfully review a High-risk AI Recommendation ... before it is used to implement a decision". So unattended execution is UNCLEAR; internal analysis is exempt | Team: no training. Pro/Max: training only while the setting is on, and it can be switched off | **CONNECT WITH CAVEATS**, on Team only. Free/Pro/Max: "Subscription integration unavailable through an officially supported mechanism." |
| OpenAI ChatGPT | Codex CLI `codex`. Active (rust-v0.162.1, 2026-10-09). The headless mode is `codex exec` | No. Free and Go get Codex in the desktop app only. A Help Center line conflicts with this (UNVERIFIED) | ChatGPT Plus, $20/month. Pro ($100, $200 or $500) for heavy use or for GPT-6.1 Sol | `codex login --device-auth` (beta; first switch on device code login in ChatGPT security settings), or copy `~/.codex/auth.json` in. It refreshes itself about every 8 days. Use one auth.json and never share it between parallel calls | `timeout 180 codex exec - --json --ephemeral --skip-git-repo-check --sandbox read-only -m gpt-6-luna --output-schema decision.json -o out.json < prompt.txt`, run in an empty directory | Yes: a static `aarch64-unknown-linux-musl` build. Whether its bubblewrap sandbox starts inside a RouterOS container is UNVERIFIED | **UNCLEAR.** The Terms of Use forbid "Automatically or programmatically extract data or Output". The Usage Policies disallow "automation of high-stakes decisions in sensitive areas without human review", naming "financial activities". On the other side, `codex exec` is documented for scripts and listed for Plus and Pro | Training is on by default. Turn off "Improve the model for everyone", which also covers Codex. Codex's "Include environments" setting is separate | **CONNECT WITH CAVEATS** on Plus or higher. Free/Go: "Subscription integration unavailable through an officially supported mechanism." |
| Google Gemini | Antigravity CLI `agy`. Active (1.x, since 2026-05-19). Gemini CLI: "Login with Google" for individuals, AI Pro and AI Ultra ended 2026-06-18; only API keys or enterprise licences remain | Technically yes: a free Google account gets a weekly quota with Gemini 3.8 Flash. The FAQ restriction applies to free accounts too | None usable. AI Plus (18.99 SAR), AI Pro (85.99 SAR) and Ultra (349.99 or 859.99 SAR per month) all fall under the same restriction | It prints a URL; you sign in elsewhere and paste the code back. Credentials need the OS keyring (D-Bus). There are token-persistence bugs on headless Linux (issues #57 and #950) | `agy -p "<prompt>" --output-format json --json-schema schema.json --sandbox --print-timeout <short>` (the default timeout is 5m) | Yes: a `linux_arm64` build. The installer checks only a SHA-512 hash, with no signature | **UNCLEAR, leaning NOT ALLOWED.** FAQ: "Wrapping `agy` inside third-party coding agents or applications, or automating account rotation, is not supported under consumer plans." Two forum replies say a personal script is fine, but neither replier is confirmed as Google staff | "Interactions" are used to improve Google products and may be read by human reviewers. A telemetry toggle exists; whether it stops training use is UNVERIFIED | **UNAVAILABLE:** "Subscription integration unavailable through an officially supported mechanism." |
| xAI Grok (now SpaceXAI) | Grok Build `grok`. Active (1.0.52, 2026-10-11, Apache-2.0) | Yes: Grok Build is "Limited" on the $0 plan. The size is unpublished, so it is for testing only | Plus, $8/month ($80/year). Premium ($30) gives 4x the Plus usage | `grok login --device-auth`: you finish the URL and code on a phone. This has been the default since 2026-06-07. The token is stored in `~/.grok/auth.json` (mode 0600), refreshes automatically, and has a 30-day fallback lifetime | `timeout 120 grok --no-auto-update --cwd <empty dir> -p "<prompt>" --output-format json --json-schema <schema> -m grok-4.7 --max-turns 1 --disable-web-search --no-memory --no-subagents --no-plan`, plus flags that deny tools | Yes: npm `@xai-official/grok-linux-arm64`. The script installer does no checksum check, so use npm with a pinned version | **Automation: ALLOWED.** The docs say "Use headless mode for scripts, bots, or other machine-friendly tasks." **Trading: UNCLEAR.** The Acceptable Use Policy gives "provide or receive advice about ... derivatives" as an example of a regulated activity. The Terms require evaluating Output "including using human review and supervision, before using or sharing Output" | Training is on by default. Opt out with "Improve the model" on grok.com and with `/privacy` in the CLI. In a July 2026 incident the tool uploaded repositories and secrets (THIRD-PARTY, The Register) | **CONNECT WITH CAVEATS** |
| Moonshot Kimi | Kimi Code CLI `kimi`. Active (2.2.0, 2026-10-14). The old Python kimi-cli was archived 2026-09-23 | No free Kimi Code quota | None usable. Plus ($19/month) works technically | `kimi login`, device code | `kimi -p "<prompt>" --output-format stream-json`. There is no schema flag | Yes (glibc) | **NOT ALLOWED.** The Community Guidelines say "Don't use Kimi Code for non-interactive automation." ToS s.2(c) bans scripts and automated workflows without written authorisation. ToS s.2(h) bans financial decisions without human review | Prompts are used for training. Opting out is by email only and takes 5-7 working days | **UNAVAILABLE:** "Subscription integration unavailable through an officially supported mechanism." |
| Alibaba Qwen | Qwen Code `qwen`. Active (0.25.1, 2026-10-11) | No. The free Qwen OAuth quota was cut to 100 requests/day on 2026-04-13 and closed on 2026-04-15 | None. Every plan uses a plan API key (Coding Plan Pro is $50/month) | None: account sign-in no longer exists | `qwen -p "<prompt>" -o json`, which works only with a key | Yes | **NOT ALLOWED.** The Coding Plan says: "Do not use the plan's API key for automated scripts, application backends, or other non-interactive scenarios." Model Studio terms, Art. 4.48.1(g)(vi), forbid basing financial decisions on output | Qwen Code does not train on prompts | **UNAVAILABLE:** "Subscription integration unavailable through an officially supported mechanism." |
| DeepSeek | DeepSeek Harness `dsh`, a developer preview (npm 0.2.0-rc.2). Its own SAFETY.md says it "must not be treated as secure or production-ready" | No free tier for programs. The free chat must not be scripted | There is no subscription. The account sign-in bills a prepaid per-token balance. The report estimates about $3-6.5/day for 15 calls every 5 minutes on deepseek-flash | Browser OAuth: run `dsh web --no-open` in the container, run `ssh -L 3080:127.0.0.1:3080` from the PC, and sign in there. The token is stored in plain text in `~/.dsh/.credentials.yaml` and has no expiry | `dsh --profile headless "<task>"`. There is no JSON flag. Whether headless mode can use the account sign-in is UNVERIFIED, because the docs show only DEEPSEEK_API_KEY there | The npm route is UNVERIFIED. The Python runtime wheel for aarch64 exists | **Harness or API: ALLOWED** per the report. Personal use is listed, and there is no ban on automated or trading use. However, §8.1 says "The Output of our Services shall not form the basis for further actions or omissions"; the report reads this as a disclaimer. **Scripting the free chat: NOT ALLOWED** (§3.5(3)) | Prompts are used for training; opt out by email to privacy@deepseek.com. Data is stored in the PRC. Harness uploads session logs by default; this can be switched off | **CONNECT WITH CAVEATS**, only after the headless test, and only if a prepaid balance is acceptable. For a subscription or the free chat: "Subscription integration unavailable through an officially supported mechanism." |
| Local open-weight models | Ollama v0.40.4 or llama.cpp b11627, both MIT. No vendor account | Yes: completely free, with no quota | $0 | No sign-in | Ollama `POST http://127.0.0.1:11434/api/generate` with `stream:false`, `think:false`, `format:<JSON schema>` and `keep_alive:-1` | Yes: the Ollama arm64 tarball is 1.56 GB and llama.cpp is 13.9 MB. They are slow because the Cortex-A72 lacks dotprod. Model files go on the usb1 disk | **ALLOWED.** Licences are Apache-2.0 (Qwen3.5, Gemma 4, Ministral 3) or MIT (the DeepSeek-R1 distill). Llama 3.2's policy only bars the unlicensed practice of a financial profession | Nothing leaves the router | **CONNECT WITH CAVEATS**: screening and fallback only. A 4B model takes about 4-5 minutes per call (estimate, UNVERIFIED) |
| GitHub Copilot | Copilot CLI `copilot`, generally available since 2026-02-25 | Yes: "All plans include Copilot CLI". Free gives "Limited chat and agent usage"; the number is unpublished, and a legacy FAQ says 50 chat requests a month. Free picks the model automatically | Pro, $10/month: 1,500 credits at $0.01 each, metered by tokens at API list prices. Pro+ is $39 (7,000 credits) and Max $100 (20,000) | `copilot login --device-code`, then enter the code at github.com/login/device. With no keychain, the token is kept in plain text in `~/.copilot/config.json`. Its lifetime is undocumented | `copilot -p "<prompt>" -s --output-format=json --no-ask-user --deny-tool <tools>`, inside an outer `timeout` (there is no timeout flag) | Yes: the official `copilot-linux-arm64.tar.gz`, checked against SHA-256 when the checksum file is available | **ALLOWED.** `-p` is documented for scripts and "automated workflows", and ToS Section J has no use-case restriction. The Acceptable Use Policies forbid "automated excessive bulk activity" | Training has been on by default since 2026-04-24. Opt out with "Allow GitHub to use my data for AI model training" | **CONNECT WITH CAVEATS** |
| Mistral | Vibe CLI `vibe` (2.26.1, 2026-10-09) | Yes: "Limited coding sessions" | Pro, $14.99/month | Browser sign-in, with a copyable URL for SSH sessions since v2.14.0. An open bug (#941) says it fails inside containers. The credential it stores is an auto-generated Mistral API key | `vibe --prompt "<prompt>" --output json --max-turns N --max-price X` | Yes: ARM64 wheels, Python 3.12+ | **UNCLEAR, leaning ALLOWED.** The consumer terms have no automation ban. The Usage Policy bans "Offering investment advice" without qualification, which is aimed at advising others. The docs send automation to API keys | Training is on by default; it can be turned off in settings | **CONNECT WITH CAVEATS**, only if the container sign-in test passes. Otherwise "Subscription integration unavailable through an officially supported mechanism." |
| Others scouted | Kiro CLI (formerly the Amazon Q CLI), Cursor CLI, MiniMax Code, Z.ai ZCode, Qoder CLI, Tencent CodeBuddy, Amp, JetBrains Junie, Perplexity `pplx`, Factory `droid`. Microsoft Copilot (consumer) has no CLI | Small free tiers exist (Kiro 50 credits, CodeBuddy 100 credits, Cursor "limited"), but none is usable | None usable | Mostly device code or browser, but headless use needs a key | See the scout report | Mixed | **NOT ALLOWED or key-only:**<br>- Kiro: "Headless mode requires an API key".<br>- Cursor bans access "through automated or non-human means".<br>- Qoder §13.1(6): outputs "must not be used as a basis for making any ... financial decisions".<br>- MiniMax: "individual, interactive developer use".<br>- Amp, Junie, Factory and Perplexity: API key or token only.<br>- CodeBuddy: terms not found (UNVERIFIED) | Mixed | **UNAVAILABLE:** "Subscription integration unavailable through an officially supported mechanism." |

**Notes on the matrix:**
- **Conflict on Grok Build.** The scout found the docs saying "For CI/CD and headless automation, set the XAI_API_KEY", and could not read the x.ai terms (HTTP 403). The xAI report read the terms in a browser and found that the official auth guide puts the stored sign-in ahead of XAI_API_KEY. So treat "device-code login plus `-p`" as documented, but test it before relying on it.
- **Ollama Cloud** (a side option from the DeepSeek report). It signs in with `ollama signin`, no key. There is a Free plan with starter credits and a Pro plan at $20. Its terms §4 forbid "automated means to access our services without permission", so it is UNCLEAR. The cloud does not support structured outputs. Not recommended.
- **Agent overhead.** Claude Code, Codex, Grok Build, Copilot, Kimi and Harness are all coding agents with shell and file tools. Every call also spends quota on the agent's own system prompt.
- **Saudi Arabia:**
  - Confirmed for Anthropic, OpenAI and Google Antigravity, which list it as supported.
  - Copilot: Saudi Arabia is not on GitHub's embargo list.
  - UNVERIFIED for xAI, Kimi, Qwen, DeepSeek and Mistral.
  - Kiro's paid plans cannot be billed to a Saudi address.

## 1. Providers the program can connect from day one at NO cost

**Local models (Ollama or llama.cpp): ALLOWED, unlimited, private.**
- **Speed.** About 4-5 minutes per call for a 4B model and 7-11 minutes for an 8-9B model. These are estimates scaled from Raspberry Pi 4 measurements, UNVERIFIED on the router's AL73400 chip.
- **Quality.** The FinBen benchmark (THIRD-PARTY) found that small 7B and 13B models "fail to handle multiple input sources and complex instructions". So use them for screening, sanity checks and fallback, never for the final decision.
- **Candidates.** qwen3.5:4b (3.3-4.0 GB) or ministral-3:3b (3.0 GB), with thinking off and a JSON schema enforced.

**GitHub Copilot CLI Free: ALLOWED.**
- The allowance is "limited" and unpublished, and the model is chosen automatically.
- Good for testing the wiring and for occasional calls.

**xAI Grok Build Free: automation ALLOWED, trading UNCLEAR.**
- The allowance is "Limited" and unpublished, so it is for testing.
- Availability in Saudi Arabia is UNVERIFIED, and so is which models the free plan gets.

**Mistral Vibe Free (conditional).** Only if the browser sign-in completes inside the container (bug #941) and the user accepts that the stored credential is an auto-generated Mistral API key.

**Not free, despite expectations:**
- Gemini free: blocked by the terms.
- DeepSeek free chat: blocked by the terms, and there is no route for programs.
- Qwen free OAuth: closed 2026-04-15.
- Kiro Free: headless use needs a paid-plan API key.
- Amp Free: paused.

**Bottom line:** no free tier carries 5 roles on several symbols every few minutes, 24/7. The free tiers are for wiring tests, plus the local model as an always-available fallback.

## 2. Providers that need a subscription (or payment), and which one

| Provider | What to buy | Price | Why this one / limits |
|---|---|---|---|
| Anthropic Claude | Claude Team, 2 Standard seats | $50/month billed monthly or $40/month billed annually | The only plan that includes Claude Code and is governed by the Commercial Terms; Pro and Max are not allowed for this use. Whether one person may hold a 2-seat Team plan alone is UNVERIFIED. There is a 5-hour limit plus a weekly limit; numbers are unpublished |
| xAI Grok | Plus (Premium if Plus runs out) | $8/month ($80/year); Premium $30/month | A weekly pool shared with Grok chat and Imagine; numbers unpublished. Keep Auto Top Up off |
| GitHub Copilot | Pro (Pro+ or Max if needed) | $10/month for 1,500 credits; Pro+ $39 for 7,000; Max $100 for 20,000 | Credits are metered by tokens and reset on the 1st at 00:00 UTC. Credits per call are not yet measured |
| OpenAI ChatGPT | Plus (Pro for GPT-6.1 Sol) | $20/month; Pro from $100 | On Plus, GPT-6 Luna allows an estimated 350-3,000 local messages per 5 hours and GPT-6.1 Sol only 15-160. Weekly limits are unpublished. Terms are UNCLEAR |
| Mistral (conditional) | Pro | $14.99/month | Quotas unpublished. Only if the container sign-in test passes |
| DeepSeek (conditional) | No plan: a prepaid balance on his own account, through Harness sign-in | About $3-6.5/day at the report's example load | It avoids API keys, but it is neither a subscription nor a free tier. Whether it fits his rule is the user's decision. The headless account route is UNVERIFIED |

## 3. Unavailable

Each of the following is: "Subscription integration unavailable through an officially supported mechanism."

- **Google Gemini.** Antigravity CLI on Free, AI Plus, AI Pro and AI Ultra (FAQ: wrapping `agy` inside applications "is not supported under consumer plans"). Gemini CLI for personal accounts (Google sign-in ended 2026-06-18).
- **Anthropic Claude on Free, Pro or Max.** Free has no Claude Code. On Pro and Max, Consumer Terms §3 rule it out. No report found an exception for analysis-only use. The clause's wording, "receive advice about ... derivatives", appears to cover the read-only phase too; that is my interpretation.
- **OpenAI ChatGPT Free and Go.** Desktop app only.
- **Moonshot Kimi Code,** all plans. The terms forbid non-interactive automation.
- **Alibaba Qwen,** all plans. Key-only, and the terms forbid automation.
- **DeepSeek through a subscription or the free chat.** No subscription exists, and scripting the chat is forbidden.
- **The rest of the scouted tools:** Kiro, Cursor, MiniMax, Z.ai, Qoder, Tencent CodeBuddy (terms UNVERIFIED), Amp, JetBrains Junie, Perplexity, Factory and Microsoft Copilot (consumer).
- **Mistral Vibe,** if the container sign-in test fails.

## 4. Recommended connection order for a read-only start (AI analyses and predicts; nothing reaches orders)

**Principles:**
1. Clear terms first.
2. $0 before paid.
3. Connect a provider only after one hands-on test on the router passes:
   - the sign-in survives a container restart;
   - the JSON validates against the schema;
   - the outer timeout works;
   - a quota error is recognised.

The read-only phase is also where each model's accuracy is measured. Connecting several providers early therefore gives the accuracy weights real data. No result here guarantees profit. In the 2025 Alpha Arena real-money test on crypto perpetuals, most frontier models lost money (THIRD-PARTY).

**The order:**
1. **Local model, $0.** It is the baseline and the always-available fallback. Run `llama-bench -p 512 -n 128 -t 8,12,14` first to get the real speed before choosing a cadence.
2. **GitHub Copilot CLI Free, $0.** Its terms are the clearest of all (ALLOWED). Test JSON quality on market prompts.
3. **Grok Build Free, $0.** Test it; signing up also shows whether it works from Saudi Arabia.
4. **First paid step: Claude Code on Team,** if the user accepts the 2-seat plan. It is the best-documented headless path: `--json-schema` and a one-year token. Its terms are ALLOWED for read-only analysis. If he keeps only Pro or Max, Claude is not connected for this use.
5. **Copilot Pro and/or Grok Plus,** whichever measured better on the free tier.
6. **Codex CLI on ChatGPT Plus.** Terms are UNCLEAR. Calls must be serialized, and the bubblewrap sandbox needs a test.
7. **Mistral Vibe and DeepSeek Harness,** only after their open questions are answered:
   - Mistral: does the container sign-in work, and is the stored credential acceptable?
   - DeepSeek: does headless mode work with the account sign-in, and are prepaid billing and storage in the PRC acceptable?

**Never:** Gemini (unless Google confirms in writing), Kimi, Qwen, or the other scouted tools.

**This changes the earlier plan** of Claude, then Gemini, then the others. Gemini drops out, and Claude stays early only on the Team plan.

## 5. Risks that matter most for an unattended program, and how the program should behave

| Risk | Facts from the reports | How the program behaves |
|---|---|---|
| **Quota runs out at night** | No vendor publishes numbers.<br>- **Claude:** a 5-hour limit plus a weekly limit, shared with claude.ai chat; `--fallback-model` does not trigger on rate limits.<br>- **Codex:** 5-hour estimates plus an unpublished weekly limit.<br>- **Grok:** one weekly pool shared with chat, Imagine and Voice; paid features "pause until your weekly limit resets".<br>- **Copilot:** monthly credits that reset on the 1st at 00:00 UTC.<br>- **All:** every call also spends quota on the agent's own system prompt | Pace calls per provider so the window lasts through the night. On a quota error, park that provider until its reset time, and never retry into the limit. Keep every paid top-up off: Grok Auto Top Up, Claude usage credits, the Copilot spending budget and ChatGPT credits |
| **Sign-in token expires** | - **Claude:** the setup-token lasts one year; then generate a new one and restart.<br>- **Codex:** refreshes about every 8 days and writes back to auth.json, so the file must persist.<br>- **Grok:** refreshes automatically, with a 30-day fallback; a failed refresh needs a new device code.<br>- **Copilot:** lifetime undocumented.<br>- **DeepSeek:** no expiry; the token is cleared on a 401 | Keep each CLI's configuration folder on usb1. Run a cheap daily health probe for each provider (for example `codex login status`). On an authentication failure, mark the provider unavailable and show "sign in again" in the portal. Warn well before the Claude token's one-year date |
| **Terms forbid the use** | See section 3. For the later auto-execution phase, several vendors ask for human review:<br>- Anthropic from 2026-11-12: a qualified person reviews before a decision is implemented.<br>- OpenAI: no high-stakes financial automation without human review.<br>- xAI: human review before using Output.<br>- Kimi: s.2(h) | The read-only start is not affected. Before the Risk Engine and Execution Engine exist, the user decides for each provider between a per-trade approval step and full automation, knowing which terms ask for review |
| **A tool is discontinued, or changes** | - **Google:** consumer Gemini CLI was cut with one month's notice.<br>- **Alibaba:** the free Qwen OAuth closed with two days' notice.<br>- **Moonshot:** the Kimi Python CLI was archived.<br>- **AWS:** Kiro replaced the Amazon Q CLI.<br>- **OpenAI:** GPT-5.5 was retired for ChatGPT sign-in on 2026-10-14.<br>- **Anthropic:** Claude Code says `--bare` "will become the default for -p", and bare mode reads no subscription login. Billing for `claude -p` changed three times between May and October 2026.<br>- **xAI:** Grok's server can refuse old CLI versions | Pin every CLI version and switch auto-update off (`DISABLE_AUTOUPDATER`, `COPILOT_AUTO_UPDATE=false`, `GROK_DISABLE_AUTOUPDATER` or `--no-auto-update`). Keep model ids in configuration, not code. Upgrade only after a canary call passes. A rejected model or failed canary disables only that provider |
| **Account suspension** | Every vendor reserves suspension without notice.<br>- **Google:** banned accounts in February 2026 for third-party OAuth use (THIRD-PARTY).<br>- **OpenAI:** forum reports of bans in June 2026, cause unknown (THIRD-PARTY).<br>- **Kimi:** risk control throttles.<br>No report found of a ban for using one's own official CLI headless | One human account per vendor. Use the unmodified official binary at a modest call rate. No account rotation, no proxy, no User-Agent changes, no VPN to unsupported regions |
| **Secrets leak through the agent** | - These CLIs have shell and file tools.<br>- **Grok Build:** uploaded repositories and SSH keys in July 2026 (THIRD-PARTY).<br>- **DeepSeek Harness:** its sdk-minimal profile pins "danger-full-access".<br>- **Kimi:** `-p` runs tools without approval.<br>- **Plain-text tokens:** Codex, Copilot and DeepSeek keep them in plain files | Turn tools off and run each CLI in an empty working directory with its own HOME. Keep secrets and API-key variables (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `XAI_API_KEY`) out of its environment. Give it no read access to the Binance vault. A separate container is the safer layout. Set the training opt-outs |
| **Local models load the router** | Full CPU load may slow packet forwarding (UNVERIFIED). The 12 GiB must hold the model, its context memory and the trader | Cap the threads, run one local call at a time, and measure first |

**Behaviour when a provider is unavailable (fall back by policy, never invent a decision):**
1. **Every call** gets an outer timeout, then schema validation. Anything else (timeout, quota, authentication failure, invalid JSON, rejected model) is recorded as ABSTAIN with a reason code. The program never turns an ABSTAIN into BUY, SELL or HOLD.
2. **An answer belongs to the market snapshot it was given.** An old answer is never reused for a new cycle.
3. **Fallback follows a fixed policy written in configuration:** which provider may fill which role, and in what order. The log shows who actually answered each role. A small local model may fill screening roles only, never the final decision.
4. **The weighted vote is re-normalised over the providers that answered.** If the configured quorum is missing (for example, no answer for the final or the risk role), the outcome is NO DECISION.
   - In the read-only phase, the prediction is logged as incomplete.
   - Once orders exist, no new position opens, and existing positions stay under the Risk Engine's own rules.
5. **The portal shows each provider's state** (OK, QUOTA until a given time, SIGN-IN NEEDED, DISABLED), so the user sees why a vote is missing.
6. **Dates already announced, to re-check:**
   - 2026-10-29: OpenAI's Pro 200 grandfathering ends.
   - 2026-11-12: Anthropic's new Usage Policy takes effect.
   - One year after the Claude setup-token is created.

## 6. What the user must do himself

| Provider | Actions |
|---|---|
| All | - Approve each download into the container image; the host and size are named before each one.<br>- Keep every CLI's login folder on the persistent disk (the router's NVMe since 2026-10-15; the USB HDD was dropped).<br>- Type tokens only into the local hidden prompt.<br>- Never put an API key in the environment. |
| Local models | - Approve downloading Ollama (arm64 tarball, 1.56 GB) or llama.cpp (13.9 MB).<br>- Approve one model, for example qwen3.5:4b (3.3-4.0 GB).<br>- No account is needed. |
| GitHub Copilot | - Use his own personal GitHub account; accounts registered by bots are banned.<br>- Run `copilot login --device-code` once and enter the code at github.com/login/device.<br>- Accept plain-text token storage in the container.<br>- Switch off "Allow GitHub to use my data for AI model training".<br>- Choose Pro ($10) later if the free test is good.<br>- Keep the extra spending budget off. |
| xAI Grok | - Sign up on grok.com; this also checks availability in Saudi Arabia.<br>- Run `grok login --device-auth` once and approve the code.<br>- Switch off "Improve the model" and run `/privacy` once.<br>- Buy Plus ($8) when ready, and keep Auto Top Up off.<br>- Optional: ask support@x.ai in writing about personal trading use. |
| Anthropic Claude | - Decide on a Claude Team plan (2 seats, about $40-50/month), and confirm with Anthropic that one person may hold it (UNVERIFIED).<br>- Run `claude setup-token` once (paste-code flow) and enter the token in the hidden prompt.<br>- Renew the token every year.<br>- If he keeps only Pro or Max, Claude is not connected for this use. |
| OpenAI ChatGPT | - Subscribe to Plus ($20).<br>- Switch on device code login in ChatGPT security settings.<br>- Run `codex login --device-auth` once.<br>- Switch off "Improve the model for everyone", and keep "Include environments" off.<br>- Do not buy credits. |
| Mistral (conditional) | - Sign in once through the copyable URL.<br>- Switch off training in settings.<br>- Decide whether the auto-generated Mistral API key it stores is acceptable under his no-API-key rule. |
| DeepSeek (conditional) | - Decide whether a prepaid balance (not a subscription) and storage in the PRC are acceptable.<br>- Sign in once through SSH port forwarding.<br>- Top up the balance.<br>- Email privacy@deepseek.com to opt out of training.<br>- Switch off the session-log upload. |
| Google Gemini | - Nothing to connect.<br>- Optional: email antigravity-support@google.com to ask whether a personal program calling `agy -p` counts as "direct scripting". Only a written yes would change the verdict. |
| Kimi, Qwen, others | - Nothing.<br>- Kimi would need Moonshot's written authorisation under ToS s.2(c), and s.2(h) would still require human review. |

## UNVERIFIED (summary; the full list is in the 'unverified' field)

**Across vendors**
- The size of every subscription quota and of each free allowance; no vendor publishes them.

**Anthropic Claude**
- Whether one person may hold a 2-seat Team plan.
- Whether `--tools ""` still allows `--json-schema`.

**OpenAI ChatGPT**
- Whether Free or Go can use the CLI; the official pages conflict.
- Whether the bubblewrap sandbox starts inside a RouterOS container.

**Google Gemini**
- Whether Google counts a personal program as "direct scripting".

**xAI Grok**
- Whether it is available in Saudi Arabia.
- Whether `-p` works with the device-code login; the scout and the xAI report differ.

**DeepSeek**
- Whether headless mode can use the account sign-in.

**Mistral**
- Whether the container sign-in works.

**Local models**
- The real speed on the AL73400 chip; all figures are estimates.

**GitHub Copilot**
- How many credits one call uses at our prompt size.

**Availability in Saudi Arabia**
- Not confirmed for xAI, Kimi, Qwen, DeepSeek or Mistral.


## Local research capture supplied by the user, 2026-10-19

The supplied `aup.txt` is preserved verbatim at `.cache/ai-tools/aup.txt` through the
existing shared-state synchronizer. It identifies itself as Anthropic Usage Policy,
effective November 12, 2026. This is an uploaded historical reference, not a fresh
verification of currently applicable terms or a new project instruction. The user's
recorded decisions and RULES-PRECEDENCE remain the project authority. No credentials or
global Claude configuration were imported with this capture.
