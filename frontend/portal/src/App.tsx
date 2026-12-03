import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { PortalReadClient, PortalReadError } from "./api";
import type { ReadError } from "./api";
import { dictionary } from "./i18n";
import type { Locale, TextKey } from "./i18n";
import { latestDiscussion } from "./protocol";
import type { BrainVote, Discussion, DiscussionPage, MarketDetail, MarketObservation, MarketPage } from "./protocol";
import type { DiscussionTiming } from "./discussion_timing";
import type { Json } from "./json";
import { CandleChart } from "./Chart";
import { AccountPanel } from "./AccountPanel";
import { PaperAccountLive } from "./PaperAccountLive";
import type { StreamPolicy } from "./stream";
import { LearningPanel } from "./LearningPanel";
import { RecoveryPanel } from "./RecoveryPanel";
import { SystemStatusPanel } from "./SystemStatusPanel";
import { LibraryPanel } from "./LibraryPanel";
import { PromotionPanel } from "./PromotionPanel";
import { strip_untrusted } from "./untrusted_text";
import { displayAgeMs, expiryDelayMs, freshnessStatus } from "./freshness";
import type { ReadTiming, TimedRead } from "./freshness";

// Initial candidate reuses the supplier's _TIMEOUT_S=5.0. Router qualification must
// measure the HTTP path before this value is accepted; no latency claim is made.
const client = new PortalReadClient(5_000);
// Exactly one extra browser cancellation lane, with the existing client configuration.
const paperClient = client.newReadLane();
const pages = ["home", "accounts", "markets", "positions", "brains", "opportunities", "learning", "library", "lab", "safety", "system"] as const;
type Page = typeof pages[number];
interface ReadState<T> { status: "unavailable" | "loading" | "ready" | "failed"; value: T | null; error: ReadError | null; timing: ReadTiming | null }
const absent = <T,>(): ReadState<T> => ({ status: "unavailable", value: null, error: null, timing: null });
function currentPage(): Page {
  const route = window.location.hash.slice(1);
  return pages.find(page => page === route) ?? "home";
}
function Digits({ children, trusted = false }: { children: ReactNode; trusted?: boolean }) { return <bdi dir="ltr">{!trusted && typeof children === "string" ? strip_untrusted(children).text : children}</bdi>; }
function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "paper" | "bad" | "good" }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
function Card({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}><h2>{strip_untrusted(title).text}</h2>{children}</section>;
}
function Empty({ children }: { children: ReactNode }) { return <p className="empty">{children}</p>; }
function errorText(error: ReadError | null): TextKey {
  return error === "AUTH_REQUIRED" ? "auth" : error === "INVALID_RESPONSE" ? "invalid" : error === "PAGE_CHANGED" ? "changed" : error === "DEADLINE" ? "deadline" : error === "CANCELLED" ? "cancelled" : "failed";
}
function ReadNotice({ state, locale }: { state: ReadState<unknown>; locale: Locale }) {
  const t = dictionary(locale);
  return state.status === "failed" ? <p className="message error">{t[errorText(state.error)]}</p> :
    state.status === "loading" ? <p className="read-status">{t.loading}</p> : null;
}
function recordedAt(ns: bigint | null, locale: Locale): string {
  if (ns === null) return dictionary(locale).unknown;
  return new Intl.DateTimeFormat(locale === "ar" ? "ar-SA-u-nu-latn-ca-gregory" : "en-GB", {
    timeZone: "Asia/Riyadh", dateStyle: "medium", timeStyle: "medium",
  }).format(new Date(Number(ns / 1_000_000n)));
}
function observedAge(observed: MarketObservation | null, elapsed: bigint | null): bigint | null {
  return observed === null || elapsed === null ? null : observed.sourceAgeMs + elapsed;
}
function Observation({ observed, elapsed, locale }: { observed: MarketObservation | null; elapsed: bigint | null; locale: Locale }) {
  const t = dictionary(locale);
  const age = observedAge(observed, elapsed);
  // Display threshold from P17 runtime.dash.stale_ms.mark; no trading gate is decided here.
  const stale = age === null || age >= 3_000n;
  return <span className={`observation${stale ? " stale" : ""}`}>
    <Digits>{observed?.value ?? "—"}</Digits>
    <small>{age === null ? t.unknown : <>{stale && `${t.stale} · `}{t.age} <Digits>{(age / 1000n).toString()}</Digits> {t.seconds}</>}</small>
  </span>;
}
function Quality({ value, sourceAgeMs, elapsed, locale }: { value: string; sourceAgeMs: bigint; elapsed: bigint | null; locale: Locale }) {
  const t = dictionary(locale);
  const age = elapsed === null ? null : sourceAgeMs + elapsed;
  const status = freshnessStatus(age);
  return <><Badge tone={status === "fresh" && ["FRESH", "QUIET"].includes(value) ? "neutral" : "bad"}><Digits>{status === "unknown" ? t.unknown : status === "stale" ? t.stale : value}</Digits></Badge><small>{t.age}: <Digits>{age?.toString() ?? "—"}</Digits> ms</small></>;
}
function ExchangeRecorded({ timing, locale }: { timing: DiscussionTiming; locale: Locale }) {
  const t = dictionary(locale), ms = timing.exchange_ms;
  if (ms === null) return <>{t.timingMissing} · <Digits>{timing.unavailable_reason}</Digits></>;
  // Intl dates have a smaller range than native int64 exchange milliseconds.
  return <Digits trusted>{ms <= 8_640_000_000_000_000n ? recordedAt(ms * 1_000_000n, locale) : `${ms} ms`}</Digits>;
}
function DiscussionSourceFacts({ value }: { value: Json }) {
  if (value === null) return <Digits>null</Digits>;
  if (typeof value !== "object") return <Digits trusted={typeof value === "bigint" || typeof value === "number"}>{String(value)}</Digits>;
  if (Array.isArray(value)) return value.length === 0 ? <Digits>[]</Digits> : <ol className="learning-values">{value.map((v, i) => <li key={i}><DiscussionSourceFacts value={v} /></li>)}</ol>;
  return <dl className="learning-fields">{Object.entries(value).map(([k, v]) => <div key={k}><dt><bdi dir="ltr">{k}</bdi></dt><dd><DiscussionSourceFacts value={v} /></dd></div>)}</dl>;
}
function discussionVoteSource(v: BrainVote): Json {
  return { role: v.role, provider: v.provider, account_id: v.accountId, request_id: v.requestId, stance: v.stance, objection_level: v.objection, structured_sha256: v.structuredHash };
}
function DiscussionFacts({ row, locale }: { row: Discussion; locale: Locale }) {
  const t = dictionary(locale);
  return <>
    {row.finalOrigin !== null && <><Badge tone="paper">{t.historicalPaperSelection}</Badge><p className="muted">{t.historicalPaperNote}</p></>}
    {row.opening !== null && <div className="decision-meta"><span>{t.recordedOpening}: <Digits trusted>{recordedAt(row.opening.at_utc_ns, locale)}</Digits></span><span>{t.openedExchange}: <ExchangeRecorded timing={row.opening.opened} locale={locale} /></span><span>{t.originalDeadline}: <Digits trusted>{recordedAt(row.opening.deadline.deadline_utc_ns, locale)}</Digits></span></div>}
    {row.published !== null && <div className="decision-meta"><span>{t.publishedExchange}: <ExchangeRecorded timing={row.published} locale={locale} /></span></div>}
    <details className="source-reference"><summary>{t.timingSourceDetails}</summary><DiscussionSourceFacts value={{
      episode_id: row.episodeId, cycle_id: row.cycleId, pack_ref: row.packRef, version: row.version,
      opening: row.opening as unknown as Json, decision_id: row.decisionId, source_record_hash: row.sourceRecordHash,
      at_utc_ns: row.recordedUtcNs, book: row.version === 1 ? null : row.book, published: row.published as unknown as Json,
      episode_opened_record_hash: row.episodeOpenedRecordHash, final_call_record_hash: row.finalCallRecordHash,
      final_origin: row.finalOrigin as unknown as Json, outcome: row.kind === null ? null : {
        pack_ref: row.packRef, symbol: row.symbol, kind: row.kind, action: row.action, source: row.source, reason: row.reason,
        final: row.finalVote === null ? null : discussionVoteSource(row.finalVote), votes: row.advisorVotes.map(discussionVoteSource),
        blocking: [...row.blocking], relieved_by: row.relievedBy,
      },
    }} /></details>
  </>;
}
export function DecisionList({ state, locale }: { state: ReadState<DiscussionPage>; locale: Locale }) {
  const t = dictionary(locale);
  return <>
    <p className="muted">{t.recordedHistory}</p><ReadNotice state={state} locale={locale} />
    {state.value === null ? <Empty>{t.noCurrentSource}</Empty> : state.value.rows.length === 0 ? <Empty>{t.empty}</Empty> :
      <ol className="decision-list">{state.value.rows.map(row => <li key={row.episodeId}>
        <div className="decision-top"><strong><Digits>{row.symbol}</Digits></strong>
          <Badge tone="paper">{row.book === "HYPOTHETICAL" ? t.hypothetical : row.book ?? t.bookUnknown}</Badge>
          <span>{row.kind === null ? row.opening === null ? t.noRecordedDecision : t.recordedOpening : row.kind === "NO_DECISION" ? t.noDecision : <Digits>{row.action}</Digits>}</span>
        </div>
        <DiscussionFacts row={row} locale={locale} />
        <div className="decision-meta"><span>{t.recorded}: <Digits trusted>{recordedAt(row.recordedUtcNs, locale)}</Digits></span>
          {row.reason !== null && <span>{t.reason}: <Digits>{row.reason}</Digits></span>}
          <span>{t.executionUnknown}</span>
        </div>
      </li>)}</ol>}
    {state.value !== null && <details className="source-reference"><summary>{t.sourceTip}</summary><code>{state.value.sourceTipHash}</code></details>}
  </>;
}
export function BrainDesk({ state, locale }: { state: ReadState<DiscussionPage>; locale: Locale }) {
  const t = dictionary(locale);
  const latest = latestDiscussion(state.value);
  return <>
    <p className="muted">{t.recordedHistory}</p>
    {latest === undefined ? <Empty>{t.noBrainSeats}</Empty> : <>
      <div className="brain-verdict"><span>{t.discussion}</span><strong><Digits>{latest.symbol}</Digits></strong>
        <Badge tone="paper">{latest.book === "HYPOTHETICAL" ? t.hypothetical : latest.book ?? t.bookUnknown}</Badge>
        <p><Digits>{latest.action ?? latest.reason ?? (latest.opening === null ? t.noRecordedDecision : t.recordedOpening)}</Digits></p>
        <small>{t.riskUnknown} · {t.executionUnknown}</small>
      </div>
      <DiscussionFacts row={latest} locale={locale} />
      {latest.votes.length === 0 ? <Empty>{t.noBrainSeats}</Empty> : <div className="brain-seats">{latest.votes.map((seat, index) => <article className={`brain-seat seat-${index % 4}`} key={`${seat.provider}:${seat.role}:${index}`}>
        <span className="seat-symbol" aria-hidden="true">✧</span><strong><Digits>{seat.provider}</Digits></strong>
        <span><Digits>{seat.role}</Digits></span><Badge><Digits>{seat.stance ?? latest.action ?? t.unknown}</Digits></Badge>
        {seat.objection !== null && <small><Digits>{seat.objection}</Digits></small>}
      </article>)}</div>}
    </>}
  </>;
}

export function App({ paperPolicy = null }: { readonly paperPolicy?: StreamPolicy | null } = {}) {
  const [locale, setLocale] = useState<Locale>("ar");
  const [page, setPage] = useState<Page>(currentPage);
  const [tickNow, setNow] = useState(() => performance.now());
  const [displayAvailable, setDisplayAvailable] = useState(() => !document.hidden && navigator.onLine);
  const [decisions, setDecisions] = useState<ReadState<DiscussionPage>>(absent);
  const [market, setMarket] = useState<ReadState<MarketPage>>(absent);
  const [detail, setDetail] = useState<ReadState<MarketDetail | null>>(absent);
  const [search, setSearch] = useState("");
  const [venue, setVenue] = useState("all");
  const [selected, setSelected] = useState<string | null>(null);
  const [history, setHistory] = useState<{ after: string | null; revision: bigint | null }[]>([]);
  const [pageNumber, setPageNumber] = useState(1);
  const [notifications, setNotifications] = useState(false);
  const [paletteSearch, setPaletteSearch] = useState("");
  const request = useRef(0);
  const currentCursor = useRef<{ after: string | null; revision: bigint | null }>({ after: null, revision: null });
  const main = useRef<HTMLElement>(null);
  const palette = useRef<HTMLDialogElement>(null);
  const t = dictionary(locale);
  // Every publication/render uses a current sample; the one-second label tick
  // must not conceal request, parse or scheduling time.
  const now = Math.max(tickNow, performance.now());

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === "ar" ? "rtl" : "ltr";
    document.title = `${t[page]} · ${t.brand}`;
  }, [locale, page, t]);
  useEffect(() => {
    const changed = () => { setPage(currentPage()); main.current?.focus(); };
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  useEffect(() => {
    const command = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault(); palette.current?.showModal();
      }
    };
    window.addEventListener("keydown", command);
    return () => window.removeEventListener("keydown", command);
  }, []);
  useEffect(() => {
    const tick = setInterval(() => setNow(performance.now()), 1000);
    const visibility = () => {
      const suspended = document.hidden || !navigator.onLine;
      setDisplayAvailable(!suspended);
      setNow(performance.now());
      if (suspended) { request.current += 1; client.cancel(); }
    };
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("offline", visibility);
    window.addEventListener("online", visibility);
    return () => { clearInterval(tick); document.removeEventListener("visibilitychange", visibility); window.removeEventListener("offline", visibility); window.removeEventListener("online", visibility); client.cancel(); };
  }, []);

  async function load<T>(read: () => Promise<TimedRead<T>>, publish: (state: ReadState<T>) => void) {
    const generation = ++request.current;
    publish({ status: "loading", value: null, error: null, timing: null });
    try {
      const result = await read();
      if (generation === request.current) {
        setNow(performance.now());
        publish({ status: "ready", value: result.value, error: null, timing: result.timing });
      }
    } catch (error) {
      if (generation === request.current) publish({ status: "failed", value: null, error: error instanceof PortalReadError ? error.code : "INVALID_RESPONSE", timing: null });
    }
  }
  const readDecisions = () => void load(() => client.decisions(), setDecisions);
  const readMarkets = (after: string | null = null, revision: bigint | null = null) => {
    currentCursor.current = { after, revision };
    setSelected(null); setDetail(absent());
    void load(() => client.markets(after, revision), setMarket);
  };
  useEffect(() => {
    request.current += 1; client.cancel();
    setDecisions(absent()); setMarket(absent()); setDetail(absent()); setHistory([]); setPageNumber(1); setSelected(null);
    // Each page requests only its original bounded read. No background venue polling.
    if (page === "home" || page === "brains") readDecisions();
    if (page === "markets") readMarkets();
    return () => { request.current += 1; client.cancel(); };
  }, [page]);

  const refresh = () => {
    if (page === "home" || page === "brains") readDecisions();
    else if (page === "markets") { setHistory([]); setPageNumber(1); readMarkets(); }
  };
  const readPageAvailable = page === "home" || page === "brains" || page === "markets";
  const newest = latestDiscussion(decisions.value);
  const elapsed = displayAgeMs(0n, market.timing, now, displayAvailable);
  const detailElapsed = displayAgeMs(0n, detail.timing, now, displayAvailable);
  const currentCandleAge = displayAgeMs(
    detail.value?.candles.some(bar => !bar.closed) ? detail.value.candleAgeMs : null,
    detail.timing, now, displayAvailable,
  );
  const currentCandleStatus = freshnessStatus(currentCandleAge);
  useEffect(() => {
    const sample = performance.now();
    const candidates: (number | null)[] = [];
    const add = (age: bigint | null, timing: ReadTiming | null) => {
      candidates.push(expiryDelayMs(displayAgeMs(age, timing, sample, displayAvailable)));
    };
    for (const row of market.value?.rows ?? []) {
      add(row.mark?.sourceAgeMs ?? null, market.timing);
      add(row.last?.sourceAgeMs ?? null, market.timing);
      add(row.qualityAgeMs, market.timing);
    }
    if (detail.value !== null) {
      add(detail.value.row.mark?.sourceAgeMs ?? null, detail.timing);
      add(detail.value.row.qualityAgeMs, detail.timing);
      if (detail.value.candles.some(bar => !bar.closed)) add(detail.value.candleAgeMs, detail.timing);
    }
    const delays = candidates.filter((value): value is number => value !== null);
    if (delays.length === 0) return;
    const expiry = setTimeout(() => setNow(performance.now()), Math.min(...delays));
    return () => clearTimeout(expiry);
  }, [market.value, market.timing, detail.value, detail.timing, displayAvailable, tickNow]);
  const currentMarketRows = market.value?.rows.filter(row => row.symbol.toLowerCase().includes(search.toLowerCase()) && (venue === "all" || row.venue === venue));
  const previous = () => {
    if (history.length === 0) return;
    const nextHistory = history.slice(0, -1), entry = history[history.length - 1]!;
    setHistory(nextHistory); setPageNumber(value => value - 1); readMarkets(entry.after, entry.revision);
  };
  const next = () => {
    const value = market.value;
    if (value?.nextAfter === null || value === null) return;
    const target = { after: value.nextAfter, revision: value.revision };
    setHistory([...history.slice(-63), currentCursor.current]); setPageNumber(value => value + 1); readMarkets(target.after, target.revision);
  };
  let content: ReactNode;
  if (page === "home") content = <>
    <div className="summary-grid">{["accountEquity", "accountDay", "openRisk"].map(label => <section className="card summary" key={label}>
      <span>{t[label as TextKey]}</span><strong className="summary-value">—</strong><small>{t.aggregateMissing}</small>
    </section>)}</div>
    <AccountPanel client={client} locale={locale} now={now} available={displayAvailable} compact />
    <div className="two-column">
      <Card title={t.safety}><div className="limit-grid">{["dailyLoss", "openRisk", "fastBudget"].map(label => <div className="limit" key={label}><span className="ring" aria-label={t.unknown}>—</span><strong>{t[label as TextKey]}</strong></div>)}</div><p className="muted">{t.noRisk}</p></Card>
      <Card title={t.activity}><Empty>{t.activityUnknown}</Empty><div className="activity-empty" aria-hidden="true" /></Card>
    </div>
    <div className="two-column"><Card title={t.positions}><Empty>{t.positionsUnknown}</Empty><Badge>{t.protectionUnknown}</Badge></Card>
      <Card title={t.benchmark}><div className="benchmark-row"><span>{t.benchmarkDaily}</span><strong><Digits>10%</Digits></strong></div><div className="benchmark-row"><span>{t.benchmarkEquity}</span><strong><Digits>30,000,000 USD</Digits></strong></div><p className="muted">{t.percentageUnknown}</p><small>{t.benchmarkOnly}</small></Card></div>
    <div className="two-column"><Card title={t.brains}><BrainDesk state={decisions} locale={locale} /></Card><Card title={t.latestDecisions}><DecisionList state={decisions} locale={locale} /></Card></div>
  </>;
  else if (page === "accounts") content = <><AccountPanel client={client} locale={locale} now={now} available={displayAvailable} /><PaperAccountLive client={paperClient} locale={locale} available={displayAvailable} policy={paperPolicy} /><Card title={t.statements}><Empty>{t.statementsUnknown}</Empty></Card></>;
  else if (page === "brains") content = <><Card title={t.discussion}><BrainDesk state={decisions} locale={locale} /></Card><Card title={t.latestDecisions}><DecisionList state={decisions} locale={locale} /></Card></>;
  else if (page === "markets") content = <>
    <p className="subtle-note">{t.marketRead}</p><ReadNotice state={market} locale={locale} />
    <section className="card"><div className="table-controls"><label>{t.search}<input type="search" value={search} onChange={event => setSearch(event.target.value.slice(0, 128))} /></label>
      <label>{t.filterVenue}<select value={venue} onChange={event => setVenue(event.target.value)}><option value="all">{t.all}</option>{["USD_M", "BYBIT_LINEAR", "OKX_SWAP", "KRAKEN_PF"].map(value => <option key={value}>{value}</option>)}</select></label></div>
      <div className="table-scroll"><table><caption className="sr-only">{t.markets}</caption><thead><tr>{["symbol", "mark", "last", "change", "volume", "quality", "details"].map(key => <th key={key} scope="col">{t[key as TextKey]}</th>)}</tr></thead>
        <tbody>{currentMarketRows?.map(row => <tr key={`${row.venue}:${row.symbol}`}><th scope="row"><Digits>{row.symbol}</Digits><small><Digits>{row.venue}</Digits></small></th>
          <td><Observation observed={row.mark} elapsed={elapsed} locale={locale} /></td><td><Observation observed={row.last} elapsed={elapsed} locale={locale} /></td>
          <td className={(observedAge(row.last, elapsed) ?? 3_000n) >= 3_000n ? "stale" : row.change?.startsWith("-") ? "negative" : "signed-neutral"}><Digits>{row.change ?? "—"}{row.change !== null && "%"}</Digits><small>{t.age}: <Digits>{observedAge(row.last, elapsed)?.toString() ?? "—"}</Digits> ms</small></td><td className={(observedAge(row.last, elapsed) ?? 3_000n) >= 3_000n ? "stale" : ""}><Digits>{row.volume ?? "—"}</Digits><small><Digits>{row.quote}</Digits></small></td>
          <td><Quality value={row.quality} sourceAgeMs={row.qualityAgeMs} elapsed={elapsed} locale={locale} /></td>
          <td><button className="quiet" onClick={() => { setSelected(row.symbol); void load(() => client.detail(row.symbol), setDetail); }}>{t.details}<span className="sr-only"> {row.symbol}</span></button></td></tr>)}</tbody></table></div>
      {market.status === "ready" && currentMarketRows?.length === 0 && <Empty>{t.marketNoData}</Empty>}
      {market.value === null && market.status !== "loading" && <Empty>{t.noCurrentSource}</Empty>}
      <div className="pagination"><button onClick={previous} disabled={history.length === 0 || market.status === "loading"}>{t.previous}</button><span>{t.page} <Digits>{pageNumber}</Digits></span><button onClick={next} disabled={market.value?.nextAfter == null || market.status === "loading"}>{t.next}</button></div>
    </section>
    {selected !== null && <Card title={`${t.details} · ${selected}`}><ReadNotice state={detail} locale={locale} />
      {detail.status === "ready" && detail.value !== null ? <>
        <div className="detail-status"><Badge><Digits>{detail.value.selection}</Digits></Badge><Observation observed={detail.value.row.mark} elapsed={detailElapsed} locale={locale} /></div>
        <h3>{t.minuteChart}</h3><p className="muted">{t.closedHistory}</p>
        <p className={currentCandleStatus === "fresh" ? "muted" : "stale"}>{t.currentCandle}: {currentCandleStatus === "fresh" ? t.forming : currentCandleStatus === "stale" ? t.stale : t.unknown} · {t.age}: <Digits>{currentCandleAge?.toString() ?? "—"}</Digits> ms</p>
        <CandleChart candles={detail.value.candles} currentStatus={currentCandleStatus} locale={locale} /><p className="muted">{t.noNewStreams}</p>
        <div className="table-scroll"><table><caption>{t.closedHistory}</caption><thead><tr>{["recorded", "open", "high", "low", "close", "status"].map(key => <th scope="col" key={key}>{t[key as TextKey]}</th>)}</tr></thead><tbody>{detail.value.candles.slice(-8).map(bar => <tr className={!bar.closed && currentCandleStatus !== "fresh" ? "current-stale" : ""} key={bar.openMs.toString()}><td><Digits trusted>{recordedAt(bar.openMs * 1_000_000n, locale)}</Digits></td>{[bar.open, bar.high, bar.low, bar.close].map((value, index) => <td key={index}><Digits>{value}</Digits></td>)}<td>{bar.closed ? t.closedHistory : <>{t.forming} · {currentCandleStatus === "fresh" ? t.age : currentCandleStatus === "stale" ? t.stale : t.unknown} <Digits>{currentCandleAge?.toString() ?? "—"}</Digits> ms</>}</td></tr>)}</tbody></table></div>
      </> : detail.status !== "loading" && <Empty>{t.detailUnknown}</Empty>}
    </Card>}
    <Card title={t.manualOrders}><Empty>{t.orderUnknown}</Empty><button disabled>{t.readOnly}</button><p className="muted">{t.noLiveAssumption}</p></Card>
  </>;
  else if (page === "positions") content = <><Card title={t.positions}><Empty>{t.positionsUnknown}</Empty><p className="muted">{t.paperSeparate}</p></Card><Card title={t.statements}><Empty>{t.statementsUnknown}</Empty></Card></>;
  else if (page === "safety") content = <><Card title={t.safety}><Empty>{t.noRisk}</Empty><p className="muted">{t.safetyUnavailable}</p></Card><Card title={t.protection}><Empty>{t.protectionUnknown}</Empty></Card></>;
  else if (page === "learning") content = <><LearningPanel client={client} locale={locale} now={now} available={displayAvailable} /><PromotionPanel client={client} locale={locale} available={displayAvailable} /></>;
  else if (page === "library") content = <LibraryPanel client={client} locale={locale} available={displayAvailable} />;
  else if (page === "opportunities" || page === "lab") content = <Card title={t[page]}><Empty>{t[page === "opportunities" ? "noOpportunityData" : "noLabData"]}</Empty></Card>;
  else content = <><SystemStatusPanel client={client} locale={locale} available={displayAvailable} /><RecoveryPanel client={client} locale={locale} now={now} available={displayAvailable} /><div className="two-column">{["health", "dataArchive", "security", "audit", "settings", "updates"].map(key => <Card key={key} title={t[key as TextKey]}><Empty>{t.noSystemData}</Empty></Card>)}</div><Card title={t.safety}><p>{t.help}</p><p className="muted">{t.noSecret}</p></Card></>;

  return <>
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); main.current?.focus(); }}>{t.skip}</a>
    <aside className="sidebar" aria-label={t.workspace}><a href="#home" className="brand"><span className="brand-mark" aria-hidden="true">◈</span>{t.brand}</a><span className="nav-caption">{t.workspace}</span>
      <nav>{pages.map((item, index) => <a href={`#${item}`} key={item} aria-current={page === item ? "page" : undefined}><span className="nav-icon" aria-hidden="true">{["⌂", "▥", "↗", "▤", "✧", "⌕", "◌", "▤", "▦", "◇", "☷"][index]}</span>{t[item]}</a>)}</nav>
      <div className="sidebar-note"><span className="status-dot unknown-dot" /><p>{t.runtimeUnknown}</p><small>{t.noSecret}</small></div>
    </aside>
    <div className="workspace"><header className="topbar"><span className="page-breadcrumb">{t.brand}<span aria-hidden="true"> / </span><strong>{t[page]}</strong></span><div className="top-actions"><button className="quiet palette-trigger" aria-haspopup="dialog" onClick={() => palette.current?.showModal()}>{t.search} <kbd>Ctrl K</kbd></button><button className="quiet" onClick={() => setLocale(locale === "ar" ? "en" : "ar")} lang={locale === "ar" ? "en" : "ar"}>{t.language}</button><button className="quiet" aria-expanded={notifications} onClick={() => setNotifications(!notifications)}>{t.notification}</button><span className="avatar" aria-hidden="true">◈</span></div></header>
      {notifications && <section className="notification-panel" aria-label={t.notification}><h2>{t.notification}</h2><Empty>{t.notificationsUnknown}</Empty></section>}
      <div className="safety-bar"><div className="safety-actions"><button className="stop-button" disabled title={t.safetyUnavailable}>{t.stop}</button><button disabled title={t.safetyUnavailable}>{t.emergency}</button></div><span>{t.runtimeUnknown}</span><button className="go-button" disabled title={t.safetyUnavailable}>{t.goLive}</button></div>
      <main id="main-content" className="content" ref={main} tabIndex={-1}><div className="page-heading"><div><p className="eyebrow">{page === "home" ? t.greeting : t.workspace}</p><h1>{t[page]}</h1><p className="muted">{page === "home" ? t.overview : page === "brains" && newest ? newest.symbol : t.readOnly}</p></div>{readPageAvailable && <button onClick={refresh} className="refresh-button">↻ {t.refresh}</button>}</div>{content}<footer className="footer-note">{t.paperSeparate}</footer></main>
    </div>
    <nav className="mobile-nav" aria-label={t.workspace}>{["home", "markets", "positions", "brains"].map(item => <a href={`#${item}`} key={item} aria-current={page === item ? "page" : undefined}>{t[item as Page]}</a>)}<details className="mobile-more"><summary>{t.more}</summary><div>{["accounts", "opportunities", "learning", "library", "lab", "safety", "system"].map(item => <a href={`#${item}`} key={item} onClick={event => event.currentTarget.closest("details")?.removeAttribute("open")}>{t[item as Page]}</a>)}</div></details></nav>
    <dialog className="command-palette" ref={palette} aria-label={t.workspace}><form method="dialog"><div className="palette-header"><label>{t.workspace}<input autoFocus type="search" value={paletteSearch} onChange={event => setPaletteSearch(event.target.value.slice(0, 128))} /></label><button aria-label={t.close}>×</button></div></form><nav>{pages.filter(item => t[item].toLowerCase().includes(paletteSearch.toLowerCase())).map(item => <a key={item} href={`#${item}`} onClick={() => palette.current?.close()}>{t[item]}</a>)}</nav></dialog>
  </>;
}
