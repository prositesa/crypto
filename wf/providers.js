export const meta = {
  name: 'ai-providers-research',
  description: 'Research every AI provider the trading program could use through an OFFICIAL subscription or free login (no API keys): tool, install on Linux arm64, sign-in, headless mode, quotas, terms for automated use; then one matrix with a recommendation',
  whenToUse: 'The user asked on 2026-10-15 to connect all AI providers from the start, without API keys, expecting some need no subscription',
  phases: [
    { title: 'Research', detail: 'one investigator per vendor, plus local open models and a scout for other free official tools' },
    { title: 'Synthesis', detail: 'one matrix and a connection order' },
  ],
}

const COMMON = `
CONTEXT: a private, single-user crypto futures trading program (Binance futures, read side built so far) whose decisions are made by AI models working together (roles: analyst, bull, bear, risk, final; weighted by each model's measured accuracy). It will run 24/7, unattended, inside a Linux container (Debian 13, arm64, 16 cores, about 12 GiB RAM for the container) on the user's MikroTik CCR2116 router at home in Saudi Arabia. The program calls each AI through the vendor's OFFICIAL command-line tool in a non-interactive (headless) mode, sending market data and receiving structured JSON; every few minutes, on a few symbols. The user REFUSES API keys: only official sign-in with his own account (a paid subscription or a free tier). His own specification says: use only officially supported mechanisms, and when a provider does not permit it, say exactly "Subscription integration unavailable through an officially supported mechanism." Secrets are never sent to any AI.
YOUR JOB: establish facts for your vendor, from the vendor's OWN pages first (documentation, pricing, help centre, terms of service, usage policy, official GitHub repository, official blog), third-party guides only as secondary evidence and marked as such. Use WebSearch and WebFetch. Today is 2026-10-15; things changed this year (for example Google stopped Gemini CLI for AI Pro and Ultra on 2026-06-18 and moved them to Antigravity CLI), so prefer the newest official statement and give dates. Do not install or download anything; do not create accounts; do not write files outside .cache/research/providers/ (and you need none). Every fact carries its source URL and whether it is OFFICIAL or THIRD-PARTY; anything you could not confirm is UNVERIFIED with the reason.
ANSWER FOR YOUR VENDOR: (1) the official tool for programmatic or terminal use and its current status (active, deprecated, renamed); (2) install on Linux arm64 (supported? how: package manager, npm, script, binary; what the install downloads); (3) sign-in methods: subscription login, free-tier login, device-code or browser flow (does it work on a headless server?), where the token is stored, how long it lasts; (4) a non-interactive mode: exact command, structured or JSON output, model selection, timeouts; (5) which plans include it and what they cost, the FREE options if any, and the quotas or rate limits per plan (requests per hour or day, tokens); (6) the terms: does the vendor allow calling its subscription tool from your own automated program, unattended, for analysing markets and making trading decisions for yourself? Quote the relevant clauses (consumer terms, usage policy, acceptable use, high-risk or financial-advice restrictions, automated-access clauses); say plainly ALLOWED, NOT ALLOWED or UNCLEAR; (7) data use: are prompts used for training on the free or paid tier, can it be switched off; (8) the risks: discontinuation history, regional availability in Saudi Arabia, account bans for automation; (9) your verdict: CONNECT (how), CONNECT WITH CAVEATS, or UNAVAILABLE (with the exact sentence above).
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: {
    vendor: { type: 'string' },
    verdict: { type: 'string' },
    tool: { type: 'string' },
    free_option: { type: 'string' },
    paid_plans: { type: 'string' },
    signin: { type: 'string' },
    headless: { type: 'string' },
    linux_arm64: { type: 'string' },
    terms: { type: 'string' },
    data_use: { type: 'string' },
    risks: strArr,
    sources: strArr,
    unverified: strArr,
    report: { type: 'string' },
  },
  required: ['vendor', 'verdict', 'tool', 'report', 'sources'],
}
async function run(label, prompt) {
  let r = await agent(prompt, { label, phase: 'Research', schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: 'Research', schema: OUT }) }
  return r
}

phase('Research')
const VENDORS = [
  ['anthropic', 'Anthropic: Claude and its official tool Claude Code (and any newer official headless or agent tool). Cover which Claude plans include Claude Code, whether a free plan includes any of it, the headless mode (for example claude -p with JSON output), and the consumer terms and usage policy for automated use and for financial decisions.'],
  ['openai', 'OpenAI: ChatGPT and its official terminal tool (Codex CLI or its current successor) signed in with a ChatGPT account. Cover which ChatGPT plans include it, whether the FREE ChatGPT plan includes any use of it today, the non-interactive mode (for example codex exec with JSON), quotas per plan, and the terms for automated use.'],
  ['google', 'Google: Gemini for individuals after 2026-06-18. Cover Antigravity CLI (and anything newer): whether a personal Google account (free) or Google AI Pro or Ultra can sign in, whether it has a non-interactive mode, Linux arm64 support, quotas, terms for automated use; also whether Gemini CLI still serves free personal accounts in any way. Be precise about what Google itself says.'],
  ['xai', 'xAI: Grok and its official terminal tool Grok Build (command grok). Cover grok login with SuperGrok or X Premium+, whether any free tier works, the headless mode (for example grok -p), Linux arm64 support, install method, quotas, terms for automated use.'],
  ['moonshot', 'Moonshot AI: Kimi and its official Kimi Code CLI (command kimi). Cover kimi login (device code) with a Kimi Code membership, whether any free quota exists, the headless mode, Linux arm64 support, install method, quotas, terms for automated use; note that the older kimi-cli is discontinued.'],
  ['alibaba', 'Alibaba: Qwen and its official Qwen Code CLI (and any official Qwen account sign-in with a free daily quota). Cover the free tier through a Qwen account sign-in, quotas, the headless mode, Linux arm64 support, install method, terms for automated use, availability for a user in Saudi Arabia, data use.'],
  ['deepseek-local', 'DeepSeek and local open-weight models. (a) DeepSeek: is there ANY official sign-in route for programs other than an API key (an official CLI, an official app integration)? If none, the verdict is UNAVAILABLE for a subscription route. (b) Local models with no account at all: Ollama (or llama.cpp) on Linux arm64 CPU-only (no GPU) with about 12 GiB RAM and 14 cores of a 2 GHz Annapurna Alpine v3 (Cortex-A72 class): which open-weight models fit (DeepSeek-R1 distills, Qwen3, Llama, Gemma, Mistral small), realistic tokens per second, how long a 1,500-token analysis would take, the model licences (commercial and personal use, any restriction on financial use), download sizes, and whether a model this small is useful for market analysis or only for quick screening.'],
  ['scout', 'Scout for OTHER official AI tools with a free or subscription sign-in usable from a Linux terminal in non-interactive mode, not covered by the others (examples to check: GitHub Copilot CLI with Copilot Free, Amazon Q Developer CLI or Kiro CLI with a free AWS Builder ID, Mistral (Le Chat or Mistral Vibe CLI), Microsoft Copilot, Perplexity, Zhipu GLM, MiniMax, and any other you find). For each, the same questions in brief, and a verdict. Exclude third-party wrappers that use unofficial routes.'],
]
const reports = await parallel(VENDORS.map(([label, brief]) => () => run(label, COMMON + '\nYOUR VENDOR: ' + brief)))

phase('Synthesis')
const ok = reports.filter(Boolean)
log('reports ' + ok.length + ' of ' + VENDORS.length)
const synthesis = await agent(COMMON + `
ROLE: Synthesiser. Merge the vendor reports below into ONE decision matrix for the user, without inventing anything they do not support. Columns: provider; official tool; free option (yes/no, what); cheapest paid plan that works and its price; sign-in on a headless server (how); headless mode (command); Linux arm64; terms for this use (ALLOWED / UNCLEAR / NOT ALLOWED with the clause); data use; verdict. Then: (1) the providers the program can connect from day one at NO cost, (2) those that need a subscription and which one, (3) those unavailable with the exact sentence, (4) a recommended connection order for a read-only start (the AI analyses and predicts; nothing reaches orders until the Risk Engine and the Execution Engine exist), (5) the risks that matter most for an unattended trading program (quotas running out at night, sign-in tokens expiring, terms forbidding automation, a tool being discontinued as Gemini CLI was) and how the program should behave when a provider is unavailable (fall back by policy, never invent a decision), (6) what the user must do himself for each (subscribe, sign in once, approve a device code). Mark every UNVERIFIED item. Put the matrix and all six parts in 'report'; set vendor to 'ALL'. Reports: ` + JSON.stringify(ok), { label: 'synthesis', phase: 'Synthesis', schema: OUT })
return { reports: ok, synthesis }
