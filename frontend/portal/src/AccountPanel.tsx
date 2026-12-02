import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { PortalReadError } from "./api";
import type { PortalReadClient, ReadError } from "./api";
import { ACCOUNT_KINDS, ACCOUNT_VENUES, accountObservationAgeMs, accountQuery } from "./account";
import type { AccountCell, AccountContinuation, AccountKind, AccountPage, AccountQuery, AccountRow, AccountVenue } from "./account";
import { dictionary } from "./i18n";
import type { Locale } from "./i18n";
import { expiryDelayMs, freshnessStatus } from "./freshness";
import type { ReadTiming } from "./freshness";
import { strip_untrusted } from "./untrusted_text";
import { StatementLinks } from "./statement_links";

const ar = {
  title: "سجلات الحساب الفعلي", balances: "الأرصدة حسب الأصل", income: "الدخل والرسوم", fills: "التنفيذات", orders: "ملاحظات الأوامر الحالية",
  read: "قراءة من البداية", from: "من تاريخ UTC — شامل", to: "إلى تاريخ UTC — غير شامل", window: "اختر تاريخين مرتبين. الفترة تشمل بداية التاريخ الأول وتستبعد بداية الثاني.",
  source: "هذه ملاحظات محفوظة من الحساب LIVE، وليست إقرارًا بصحة اتصال المنصة أو حماية المراكز. لا تُجمع الأصول المختلفة ولا تُحوّل إلى رصيد بالدولار.",
  storeRead: "وقت قراءة Store", observation: "وقت الملاحظة المحفوظة", observationAge: "عمر الملاحظة", unknownAge: "عمر غير معروف", observationOnly: "العمر محسوب من وقت الملاحظة المحفوظة؛ ليس مقياسًا لحداثة بيانات المنصة.",
  currentOrders: "كل صف يمثل الحالة الحالية المحفوظة للأمر عند قطع القراءة؛ هذه ليست قائمة تاريخ جميع تغيرات الأمر، ولا إثباتًا أن الأمر ما زال مفتوحًا في المنصة.",
  history: "سجل أحداث ضمن الفترة المختارة", missing: "مصادر منصات غير متاحة", cut: "قطع التدقيق الأصلي", rows: "عدد الصفوف", full: "فتح جميع قراءات الحساب", queryBad: "تحقق من المنصة والفترة المحددة.",
  changed: "تغيّر قطع السجل. ابدأ قراءة جديدة؛ لم يُعد استخدام cursor أو تنفيذ أي إجراء.", limit: "رفض المصدر حجم الصفحة. لم تُعرض صفحة مالية مبتورة.", cancelled: "أُلغيت القراءة. يمكنك بدؤها مجددًا.",
  yes: "نعم", no: "لا", noTotal: "لا يتوفر إجمالي موثق بين الأصول", pageLimit: "حد الصفحة 64 صفًا", displayZone: "عرض الوقت: الرياض؛ فلاتر الفترة: UTC", details: "الحقول الأصلية", readUnavailable: "لم تُقرأ هذه الصفحة بعد.",
};
const en: { [K in keyof typeof ar]: string } = {
  title: "Native LIVE account records", balances: "Balances by asset", income: "Income and fees", fills: "Fills", orders: "Current order observations",
  read: "Read from beginning", from: "From UTC date — inclusive", to: "To UTC date — exclusive", window: "Choose two ordered dates. The interval includes the start of the first date and excludes the start of the second.",
  source: "These are stored LIVE account observations. They establish neither venue connectivity nor position protection. Different assets are neither added together nor converted to USD equity.",
  storeRead: "Store read time", observation: "Stored observation time", observationAge: "Observation age", unknownAge: "Unknown age", observationOnly: "Age comes from the stored observation timestamp; it is not a venue-data freshness verdict.",
  currentOrders: "Each row is the stored current order state at the original read cut. This is not a history of all order changes or proof that an order remains open at the venue.",
  history: "Historical events inside the selected interval", missing: "Unavailable venue sources", cut: "Original audit cut", rows: "Rows", full: "Open all account reads", queryBad: "Check the venue and selected interval.",
  changed: "The source cut changed. Start a new read; no cursor was reused and no action was executed.", limit: "The source refused the page size. No truncated financial page was displayed.", cancelled: "The read was cancelled. You can start it again.",
  yes: "Yes", no: "No", noTotal: "No verified cross-asset total is available", pageLimit: "64 rows per page", displayZone: "Times: Riyadh; interval filters: UTC", details: "Original fields", readUnavailable: "This page has not been read yet.",
};
const fieldAr: Record<string, string> = {
  margin_asset: "أصل الهامش", wallet_balance: "رصيد المحفظة", available_balance: "المتاح", unrealized_pnl: "ربح/خسارة غير محققة", exchange_time_ms: "وقت المنصة",
  maker_fee: "رسوم صانع", taker_fee: "رسوم آخذ", fee_tier: "مستوى الرسوم", snapshot_id: "معرّف اللقطة", income_id: "معرّف الدخل", transaction_id: "معرّف المعاملة", income_type: "نوع الدخل",
  symbol: "الرمز الأصلي", asset: "الأصل", amount: "المبلغ", event_time_ms: "وقت الحدث", trade_id: "معرّف التنفيذ", order_id: "معرّف الأمر", client_id: "معرّف العميل", side: "الجانب", qty: "الكمية", price: "السعر",
  commission: "العمولة", commission_asset: "أصل العمولة", realized_pnl: "الربح/الخسارة المحققة", realized_pnl_asset: "أصل الربح/الخسارة", ownership: "الملكية", intent_id: "معرّف الطلب", algo_id: "معرّف الشرط", kind: "النوع",
  order_type: "نوع الأمر", tif: "صلاحية الأمر", trigger: "سعر التفعيل", reduce_only: "تقليل فقط", close_position: "إغلاق المركز", state: "الحالة المحفوظة", cum_qty: "الكمية المنفذة", average_price: "متوسط السعر", origin: "المصدر", last_exchange_T: "آخر وقت مسجل من المنصة",
};
const columns: Record<AccountKind, readonly string[]> = {
  balances: ["margin_asset", "wallet_balance", "available_balance", "unrealized_pnl", "exchange_time_ms"],
  income: ["event_time_ms", "income_type", "asset", "amount", "symbol"],
  fills: ["event_time_ms", "symbol", "side", "qty", "price", "commission", "commission_asset", "realized_pnl", "realized_pnl_asset", "ownership"],
  orders: ["symbol", "state", "side", "order_type", "tif", "qty", "price", "trigger", "cum_qty", "average_price", "reduce_only", "close_position", "last_exchange_T"],
};
function label(name: string, locale: Locale): string { return locale === "ar" ? fieldAr[name] ?? name : name.replaceAll("_", " "); }
function dateStart(value: string): bigint {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) throw new Error("QUERY");
  const time = Date.parse(`${value}T00:00:00.000Z`);
  if (!Number.isSafeInteger(time) || time < 0 || new Date(time).toISOString().slice(0, 10) !== value) throw new Error("QUERY");
  return BigInt(time);
}
function stamp(ms: bigint, locale: Locale): string {
  if (ms > 8_640_000_000_000_000n) return `${ms.toString()} ms UTC`;
  return new Intl.DateTimeFormat(locale === "ar" ? "ar-SA-u-nu-latn-ca-gregory" : "en-GB", { timeZone: "Asia/Riyadh", dateStyle: "medium", timeStyle: "medium" }).format(new Date(Number(ms)));
}
function Data({ children, trusted = false }: { children: ReactNode; trusted?: boolean }) { return <bdi dir="ltr">{!trusted && typeof children === "string" ? strip_untrusted(children).text : children}</bdi>; }
const AMOUNT_FIELDS = new Set(["wallet_balance", "available_balance", "unrealized_pnl", "maker_fee", "taker_fee", "amount", "qty", "price", "commission", "realized_pnl", "trigger", "cum_qty", "average_price"]);
function cell(value: AccountCell | undefined, name: string, locale: Locale): ReactNode {
  const t = dictionary(locale), a = locale === "ar" ? ar : en;
  if (value === null || value === undefined) return <span className="account-unknown">{t.unknown}</span>;
  if (typeof value === "boolean") return value ? a.yes : a.no;
  if (typeof value === "bigint") return <Data trusted>{name.endsWith("_ms") || name === "last_exchange_T" ? stamp(value, locale) : value.toString()}</Data>;
  return <Data trusted={AMOUNT_FIELDS.has(name)}>{value}</Data>;
}
interface ReadState { readonly status: "empty" | "loading" | "ready" | "failed"; readonly page: AccountPage | null; readonly timing: ReadTiming | null; readonly error: ReadError | null }
const empty = (): ReadState => ({ status: "empty", page: null, timing: null, error: null });

export function AccountPanel({ client, locale, now, available, compact = false }: { client: PortalReadClient; locale: Locale; now: number; available: boolean; compact?: boolean }) {
  const t = dictionary(locale), a = locale === "ar" ? ar : en;
  const [kind, setKind] = useState<AccountKind>("balances");
  const [venue, setVenue] = useState<AccountVenue | "all">("all");
  const [from, setFrom] = useState(""), [to, setTo] = useState("");
  const [state, setState] = useState<ReadState>(empty);
  const [query, setQuery] = useState<AccountQuery | null>(null);
  const [current, setCurrent] = useState<AccountContinuation | null>(null);
  const [history, setHistory] = useState<(AccountContinuation | null)[]>([]);
  const [pageNumber, setPageNumber] = useState(1);
  const [queryError, setQueryError] = useState(false);
  const [ageGeneration, forceAge] = useState(0);
  const generation = useRef(0);
  useEffect(() => () => { generation.current += 1; client.cancel(); }, [client]);
  useEffect(() => {
    if (!available) {
      generation.current += 1; client.cancel();
      setState(previous => previous.status === "loading" ? empty() : previous);
    }
  }, [available, client]);
  const sample = Math.max(now, performance.now());
  useEffect(() => {
    if (state.page === null || state.timing === null) return;
    const currentSample = performance.now();
    const delays = state.page.rows.map(row => expiryDelayMs(accountObservationAgeMs(state.page!, row, state.timing, currentSample, available))).filter((delay): delay is number => delay !== null);
    if (delays.length === 0) return;
    const timer = setTimeout(() => forceAge(value => value + 1), Math.min(...delays));
    return () => clearTimeout(timer);
  }, [state.page, state.timing, available, now, ageGeneration]);
  const clear = () => {
    generation.current += 1; client.cancel(); setState(empty()); setHistory([]); setPageNumber(1); setCurrent(null); setQuery(null); setQueryError(false);
  };
  async function read(selected: AccountQuery, cursor: AccountContinuation | null) {
    const id = ++generation.current;
    setState({ status: "loading", page: null, timing: null, error: null });
    try {
      const response = await client.account(selected, cursor);
      if (id === generation.current) setState({ status: "ready", page: response.value, timing: response.timing, error: null });
    } catch (error) {
      if (id === generation.current) {
        const code = error instanceof PortalReadError ? error.code : "INVALID_RESPONSE";
        if (code === "PAGE_CHANGED") { setHistory([]); setCurrent(null); setPageNumber(1); setQuery(null); }
        setState({ status: "failed", page: null, timing: null, error: code });
      }
    }
  }
  const begin = () => {
    try {
      const events = kind === "income" || kind === "fills";
      const selected = accountQuery(kind, venue === "all" ? null : venue, events ? dateStart(from) : null, events ? dateStart(to) : null);
      setQueryError(false); setQuery(selected); setHistory([]); setPageNumber(1); setCurrent(null); void read(selected, null);
    } catch { clear(); setQueryError(true); }
  };
  const next = () => {
    if (query === null || state.page?.next == null) return;
    setHistory([...history.slice(-63), current]); setCurrent(state.page.next); setPageNumber(value => value + 1); void read(query, state.page.next);
  };
  const previous = () => {
    if (query === null || history.length === 0) return;
    const cursor = history[history.length - 1]!;
    setHistory(history.slice(0, -1)); setCurrent(cursor); setPageNumber(value => value - 1); void read(query, cursor);
  };
  const error = state.error === "AUTH_REQUIRED" ? t.auth : state.error === "PAGE_CHANGED" ? a.changed : state.error === "LIMIT" ? a.limit : state.error === "BAD_REQUEST" ? a.queryBad : state.error === "CANCELLED" ? a.cancelled : state.error === "DEADLINE" ? t.deadline : state.error === "INVALID_RESPONSE" ? t.invalid : t.failed;
  const events = kind === "income" || kind === "fills";
  return <section className="card account-panel" aria-label={a.title}>
    <div className="account-heading"><h2>{compact ? a.balances : a.title}</h2><span className="badge">LIVE · {t.readOnly}</span></div>
    <p className="muted">{a.source}</p>
    {!compact && <div className="account-tabs" aria-label={a.title}>{ACCOUNT_KINDS.map(item => <button type="button" key={item} aria-pressed={kind === item} onClick={() => { clear(); setKind(item); }}>{a[item]}</button>)}</div>}
    <form onSubmit={event => { event.preventDefault(); begin(); }} className="account-form">
      <div className="table-controls"><label>{t.venue}<select value={venue} onChange={event => { clear(); setVenue(event.target.value as AccountVenue | "all"); }}><option value="all">{t.all}</option>{ACCOUNT_VENUES.map(item => <option key={item}>{item}</option>)}</select></label>
        {events && <><label>{a.from}<input type="date" required min="1970-01-01" max="9999-12-31" value={from} onChange={event => { clear(); setFrom(event.target.value); }} /></label><label>{a.to}<input type="date" required min="1970-01-01" max="9999-12-31" value={to} onChange={event => { clear(); setTo(event.target.value); }} /></label></>}
        <button type="submit" disabled={state.status === "loading" || !available}>{a.read}</button></div>
      {events && <p className="muted">{a.window}</p>}
    </form>
    <p className="muted">{kind === "orders" ? a.currentOrders : events ? a.history : a.noTotal} · {a.pageLimit}</p>
    {queryError && <p className="message error" role="alert">{a.queryBad}</p>}
    <div aria-live="polite">{state.status === "loading" && <p className="read-status">{t.loading}</p>}{state.status === "failed" && <p className="message error">{error}</p>}</div>
    {state.page === null ? state.status === "empty" && <p className="empty">{a.readUnavailable}</p> : <>
      <p className="account-metadata">{a.storeRead}: <Data trusted>{stamp(state.page.asOfUtcNs / 1_000_000n, locale)}</Data> · {a.rows}: <Data>{state.page.rows.length}</Data></p>
      {state.page.missingVenues.length > 0 && <p className="message error">{a.missing}: <Data>{state.page.missingVenues.join(" · ")}</Data></p>}
      {state.page.rows.length === 0 ? <p className="empty">{t.empty}</p> : <div className="table-scroll" tabIndex={0} aria-label={a[kind]}><table>
        <caption>{a[kind]} · {a.displayZone}</caption><thead><tr><th scope="col">{t.venue}</th>{columns[kind].map(name => <th key={name} scope="col">{label(name, locale)}</th>)}<th scope="col">{a.observationAge}</th><th scope="col">{a.details}</th></tr></thead>
        <tbody>{state.page.rows.map(row => <AccountTableRow key={row.identity} row={row} page={state.page!} timing={state.timing} sample={sample} available={available} kind={kind} locale={locale} />)}</tbody>
      </table></div>}
      <p className="muted">{a.observationOnly}</p>
      <details className="source-reference"><summary>{a.cut}</summary><code>{state.page.cut.sequence.toString()} · {state.page.cut.rowHash}</code></details>
    </>}
    <div className="pagination"><button type="button" onClick={previous} disabled={!available || history.length === 0 || state.status === "loading"}>{t.previous}</button><span>{t.page} <Data>{pageNumber}</Data></span><button type="button" onClick={next} disabled={!available || state.page?.next == null || state.status === "loading"}>{t.next}</button></div>
    {!compact && <StatementLinks venue={venue} locale={locale} />}
    {compact && <a className="account-full-link" href="#accounts">{a.full}</a>}
  </section>;
}
function AccountTableRow({ row, page, timing, sample, available, kind, locale }: { row: AccountRow; page: AccountPage; timing: ReadTiming | null; sample: number; available: boolean; kind: AccountKind; locale: Locale }) {
  const a = locale === "ar" ? ar : en;
  const age = accountObservationAgeMs(page, row, timing, sample, available);
  const state = freshnessStatus(age);
  return <tr className={(!available || ((kind === "balances" || kind === "orders") && state !== "fresh")) ? "current-stale" : ""}>
    <th scope="row"><Data>{row.venue}</Data><small><Data>{row.segment}</Data></small></th>
    {columns[kind].map(name => <td key={name}>{cell(row.fields[name], name, locale)}</td>)}
    <td><span className="observation"><Data trusted>{age === null ? a.unknownAge : `${age.toString()} ms`}</Data><small>{a.observation}: <Data trusted>{stamp(row.observedUtcNs / 1_000_000n, locale)}</Data></small></span></td>
    <td><details className="account-fields"><summary>{a.details}</summary><dl>{Object.entries(row.fields).map(([name, value]) => <div key={name}><dt>{label(name, locale)}</dt><dd>{cell(value, name, locale)}</dd></div>)}</dl></details></td>
  </tr>;
}
