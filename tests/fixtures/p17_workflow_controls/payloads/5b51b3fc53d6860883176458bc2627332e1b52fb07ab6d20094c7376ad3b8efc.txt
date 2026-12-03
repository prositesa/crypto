import { useEffect, useRef, useState } from "react";
import { PortalReadError } from "./api";
import type { PortalReadClient, ReadError } from "./api";
import { recoveryHistoryAppend, recoveryHistoryPrevious, recoveryQuery } from "./recovery";
import type { RecoveryHistory, RecoveryPage, RecoveryQuery, RecoveryRow } from "./recovery";
import type { Json } from "./json";
import type { Locale } from "./i18n";
import { dictionary } from "./i18n";
import { displayAgeMs } from "./freshness";
import type { TimedRead } from "./freshness";
import { strip_untrusted } from "./untrusted_text";

const ar = {
  title: "منشورات الاسترداد المسجلة — PAPER", beginning: "قراءة من البداية", refresh: "تحديث القراءة", limit: "منشورات في الصفحة (1–64)",
  note: "هذه منشورات تاريخية لدفتر PAPER. لا تبيّن حالة النظام أو حماية المراكز الآن.",
  paginationNote: "الصفحة التالية تتابع حدّي التدقيق وصندوق الصادر الأصليين. السابق يعرض لقطة محفوظة محليًا؛ تحديث قراءة البداية قد يلتقط حدّين جديدين.",
  capture: "وقت قراءة المصدر — UTC ns", cut: "الحدّان الأصليان للتدقيق وصندوق الصادر", localAge: "زمن طلب المتصفح شامل النقل حتى الآن", ageNote: "هذا زمن محلي للطلب، وليس عمر حقيقة المصدر أو حكمًا على صحة التشغيل.",
  last: "لقطة تاريخية محفوظة؛ الحالة الحالية غير معروفة أثناء الانقطاع أو فشل القراءة.", source: "تفاصيل المصدر الأصلية", observation: "المنشور", recoveryId: "معرّف الاسترداد الأصلي", publicationId: "معرّف النشر الأصلي", power: "أدلة بدء الطاقة المسجلة", outage: "سجل الانقطاع الأصلي", reasons: "أسباب UNKNOWN الأصلية", noReasons: "قائمة أسباب فارغة معروفة", nativeNull: "غير معروف (null أصلي)",
  notRead: "لم تُقرأ منشورات الاسترداد بعد.", badQuery: "اختر عددًا صحيحًا من 1 إلى 64.", limitError: "رفض المصدر الحجم. يمكنك خفض العدد ثم القراءة يدويًا؛ لم تُختصر البيانات ولم تُتخطَّ صفحة.", queryError: "رفض المصدر الاستعلام.", changed: "تغيّر مؤشر الصفحة. ابدأ قراءة جديدة يدويًا؛ لم تُجرَ إعادة محاولة.",
  cancel: "إلغاء القراءة", cancelled: "أُلغيت القراءة؛ لم تُجرَ إعادة محاولة.", previous: "اللقطة السابقة", next: "الصفحة التالية", page: "الصفحة", count: "المنشورات المعروضة", omitted: "عدد اللقطات الأقدم التي لم تعد محفوظة محليًا:", snapshot: "منشورات تاريخية مقروءة", yes: "نعم", no: "لا",
};
const en: { [K in keyof typeof ar]: string } = {
  title: "Recorded recovery publications — PAPER", beginning: "Read from beginning", refresh: "Refresh read", limit: "Publications per page (1–64)",
  note: "Historical PAPER publications. They do not show current system health or position protection.",
  paginationNote: "Next continues the original audit and outbox cuts. Previous displays a locally retained snapshot. Refreshing the beginning can capture new cuts.",
  capture: "Source read time — UTC ns", cut: "Original audit and outbox cuts", localAge: "Browser request elapsed including transport", ageNote: "Local request elapsed only; neither source-fact age nor a runtime-health verdict.",
  last: "Retained historical snapshot; current state is unknown while disconnected or after a failed read.", source: "Original source details", observation: "Publication", recoveryId: "Original recovery ID", publicationId: "Original publication ID", power: "Recorded power-start evidence", outage: "Original outage record", reasons: "Original UNKNOWN reasons", noReasons: "Known empty reason list", nativeNull: "Unknown (native null)",
  notRead: "Recovery publications have not been read yet.", badQuery: "Choose an integer from 1 to 64.", limitError: "The source refused the size. Lower it and read manually. No data was truncated and no page was skipped.", queryError: "The source refused the query.", changed: "The page cursor changed. Start a new read manually; no retry was made.",
  cancel: "Cancel read", cancelled: "The read was cancelled; no retry was made.", previous: "Previous snapshot", next: "Next page", page: "Page", count: "Displayed publications", omitted: "Older snapshots no longer retained locally:", snapshot: "Historical publications read", yes: "Yes", no: "No",
};
function SourceText({ value, trusted = false }: { value: string; trusted?: boolean }) {
  return <bdi dir="ltr">{trusted ? value : strip_untrusted(value).text}</bdi>;
}
/** Complete validated native facts; no source text becomes markup, a URL or an action. */
export function RecoverySourceValue({ value, locale }: { value: Json | undefined; locale: Locale }) {
  const a = locale === "ar" ? ar : en;
  if (value === null || value === undefined) return <span className="account-unknown">{a.nativeNull}</span>;
  if (typeof value === "boolean") return <>{value ? a.yes : a.no}</>;
  if (typeof value === "bigint" || typeof value === "number") return <SourceText value={value.toString()} trusted />;
  if (typeof value === "string") return <SourceText value={value} trusted={/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$/.test(value) || /^[0-9a-f]{64}$/.test(value)} />;
  if (Array.isArray(value)) return value.length === 0 ? <span className="muted">[]</span> : <ol className="learning-values">{value.map((item, index) => <li key={index}><RecoverySourceValue value={item} locale={locale} /></li>)}</ol>;
  return <dl className="learning-fields">{Object.entries(value).map(([key, item]) => <div key={key}><dt><bdi dir="ltr">{key}</bdi></dt><dd><RecoverySourceValue value={item} locale={locale} /></dd></div>)}</dl>;
}
function Publication({ row, locale }: { row: RecoveryRow; locale: Locale }) {
  const a = locale === "ar" ? ar : en, power = row.observation.power;
  return <article className="learning-run">
    <h3>{a.observation} <SourceText value={row.outboxSequence.toString()} trusted /></h3>
    <dl className="learning-summary"><div><dt>{a.recoveryId}</dt><dd><RecoverySourceValue value={row.observation.recovery_id} locale={locale} /></dd></div><div><dt>{a.publicationId}</dt><dd><RecoverySourceValue value={row.observation.publication_id} locale={locale} /></dd></div></dl>
    <p className="learning-label">{a.reasons}</p>{power !== null && power !== undefined && typeof power === "object" && !Array.isArray(power) ? Array.isArray(power.unknown) && power.unknown.length === 0 ? <p className="muted">{a.noReasons}</p> : <RecoverySourceValue value={power.unknown} locale={locale} /> : <RecoverySourceValue value={null} locale={locale} />}
    <details className="learning-details"><summary>{a.power}</summary><RecoverySourceValue value={power} locale={locale} /></details>
    <details className="learning-details"><summary>{a.outage}</summary><RecoverySourceValue value={row.observation.outage} locale={locale} /></details>
    <details className="learning-details"><summary>{a.source}</summary><RecoverySourceValue value={row.source} locale={locale} /></details>
  </article>;
}

/** Same actual navigation used by the panel and its retained-window control. */
export function RecoveryNavigation({ history, locale, available, loading, previous, next }: {
  history: RecoveryHistory<TimedRead<RecoveryPage>>; locale: Locale; available: boolean; loading: boolean;
  previous: () => void; next: () => void;
}) {
  const a = locale === "ar" ? ar : en, page = history.snapshots[history.index]?.value ?? null;
  return <><div className="pagination"><button onClick={previous} disabled={!available || loading || history.index === 0}>{a.previous}</button><span>{a.page} <SourceText value={(history.omitted + BigInt(history.index) + 1n).toString()} trusted /></span><button onClick={next} disabled={!available || loading || page?.next === null || page === null}>{a.next}</button></div><p className="muted">{a.paginationNote}</p>{history.omitted > 0n && <p className="recovery-history-omitted">{a.omitted} <SourceText value={history.omitted.toString()} trusted /></p>}</>;
}
export function RecoveryPanel({ client, locale, now, available }: { client: PortalReadClient; locale: Locale; now: number; available: boolean }) {
  const t = dictionary(locale), a = locale === "ar" ? ar : en;
  const [limit, setLimit] = useState("64"), [badQuery, setBadQuery] = useState(false);
  const [history, setHistory] = useState<RecoveryHistory<TimedRead<RecoveryPage>>>({ snapshots: [], index: 0, omitted: 0n });
  const [loading, setLoading] = useState(false), [error, setError] = useState<ReadError | null>(null);
  const generation = useRef(0), snapshot = history.snapshots[history.index] ?? null, page = snapshot?.value ?? null;
  useEffect(() => () => { generation.current += 1; client.cancel(); }, [client]);
  useEffect(() => { if (!available) { generation.current += 1; client.cancel(); setLoading(false); } }, [available, client]);
  const read = async (query: RecoveryQuery, mode: "beginning" | "next" | "refresh") => {
    const current = ++generation.current; setLoading(true); setError(null); setBadQuery(false);
    try {
      const result = await client.recovery(query);
      if (generation.current !== current || !available || document.hidden || !navigator.onLine) return;
      if (mode === "beginning" || (mode === "refresh" && query.continuation === null)) setHistory({ snapshots: [result], index: 0, omitted: 0n });
      else if (mode === "next") setHistory(previous => recoveryHistoryAppend(previous, result));
      else setHistory(previous => ({ ...previous, snapshots: previous.snapshots.map((entry, i) => i === previous.index ? result : entry) }));
    } catch (caught) {
      if (generation.current === current) setError(caught instanceof PortalReadError ? caught.code : "INVALID_RESPONSE");
    } finally { if (generation.current === current) setLoading(false); }
  };
  const requestedLimit = (): number | null => {
    if (!/^(?:[1-9]|[1-5][0-9]|6[0-4])$/.test(limit)) { setBadQuery(true); return null; }
    return Number(limit);
  };
  const beginning = () => { const n = requestedLimit(); if (n !== null) void read(recoveryQuery(n), "beginning"); };
  const next = () => { const n = requestedLimit(); if (n !== null && page?.next) void read(recoveryQuery(n, page.next), "next"); };
  const refresh = () => { if (page !== null) void read(page.query, "refresh"); };
  const previous = () => { if (history.index > 0) { setHistory(current => recoveryHistoryPrevious(current)); setError(null); } };
  const cancel = () => { generation.current += 1; client.cancel(); setLoading(false); setError("CANCELLED"); };
  const errors: Partial<Record<ReadError, string>> = { AUTH_REQUIRED: t.auth, INVALID_RESPONSE: t.invalid, DEADLINE: t.deadline, PAGE_CHANGED: a.changed, LIMIT: a.limitError, BAD_REQUEST: a.queryError, CANCELLED: a.cancelled };
  const localAge = displayAgeMs(0n, snapshot?.timing ?? null, Math.max(now, performance.now()), available);
  return <section className="learning-panel" aria-label={a.title}>
    <div className="card"><h2>{a.title}</h2><p className="subtle-note">{a.note}</p><div className="table-controls"><label>{a.limit}<input type="number" min="1" max="64" step="1" value={limit} onChange={event => setLimit(event.target.value)} /></label><button onClick={beginning} disabled={!available || loading}>{a.beginning}</button><button onClick={refresh} disabled={!available || loading || page === null}>{a.refresh}</button>{loading && <button onClick={cancel}>{a.cancel}</button>}</div>{badQuery && <p role="alert">{a.badQuery}</p>}<p role="status">{loading ? t.loading : error !== null ? errors[error] ?? t.failed : page === null ? a.notRead : a.snapshot}</p></div>
    {page !== null && <><div className="card">{(!available || error !== null) && <p className="account-unknown">{a.last}</p>}<dl className="learning-summary"><div><dt>{a.capture}</dt><dd><SourceText value={page.asOfUtcNs.toString()} trusted /></dd></div><div><dt>{a.localAge}</dt><dd>{localAge === null ? t.unknown : <><SourceText value={localAge.toString()} trusted /> ms</>}</dd></div></dl><p className="muted">{a.ageNote}</p><details className="learning-details"><summary>{a.cut}</summary><RecoverySourceValue value={page.cut as unknown as Json} locale={locale} /></details></div>
      <div className="card"><p>{a.count}: <SourceText value={page.rows.length.toString()} trusted /></p>{page.rows.length === 0 ? <p className="empty-state">{t.empty}</p> : page.rows.map(row => <Publication key={row.outboxSequence.toString()} row={row} locale={locale} />)}<RecoveryNavigation history={history} locale={locale} available={available} loading={loading} previous={previous} next={next} /></div></>}
  </section>;
}
