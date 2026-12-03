import { useEffect, useRef, useState } from "react";
import { PortalReadError } from "./api";
import type { PortalReadClient, ReadError } from "./api";
import { promotionHistoryAppend, promotionPinnedQuery, promotionQuery, promotionSourceText } from "./promotion";
import type { PromotionHistory, PromotionPage, PromotionQuery } from "./promotion";
import type { ObjectValue } from "./json";
import type { Locale } from "./i18n";
import { dictionary } from "./i18n";
import type { TimedRead } from "./freshness";

const ar = {
  title: "كتالوج الترقيات المسجل", note: "سجلات أصلية عند حد التدقيق المحفوظ. الموافقات الحالية تُقرأ منفصلة.",
  beginning: "قراءة بداية جديدة", refresh: "تحديث الصفحة عند الحد نفسه", limit: "السجلات في الصفحة (1–64)",
  notRead: "لم يُقرأ كتالوج الترقيات بعد.", snapshot: "قراءة تاريخية محفوظة", retained: "نسخة محفوظة؛ لم تُتحقق الحالة الحالية أثناء الانقطاع أو بعد فشل القراءة.",
  source: "تفاصيل السجل الأصلية", pageSource: "بيانات الصفحة الأصلية كاملة", cut: "حد التدقيق الأصلي", record: "السجل", count: "السجلات المعروضة",
  next: "الصفحة التالية", previous: "اللقطة السابقة", page: "الصفحة", cancel: "إلغاء القراءة", cancelled: "أُلغيت القراءة.",
  bad: "اختر عددًا صحيحًا من 1 إلى 64.", changed: "رفض المصدر المؤشر؛ ابدأ قراءة جديدة يدويًا.", limitError: "بلغت القراءة حد الحجم. خفّض العدد واقرأ يدويًا؛ بقيت اللقطة السابقة محفوظة.",
  query: "رفض المصدر الاستعلام.", omitted: "عدد اللقطات الأقدم التي لم تعد محفوظة محليًا:",
  navigation: "التالي يواصل حد التدقيق الأصلي. السابق يعرض لقطة محفوظة محليًا. تحديث الصفحة يبقي الحد؛ قراءة بداية جديدة تختار حدًا جديدًا.",
};
const en: { [K in keyof typeof ar]: string } = {
  title: "Recorded promotion catalogue", note: "Original records at the retained audit cut. Current approvals are read separately.",
  beginning: "Read a new beginning", refresh: "Refresh page at the same cut", limit: "Records per page (1–64)",
  notRead: "The promotion catalogue has not been read yet.", snapshot: "Retained historical read", retained: "Retained snapshot; current state has not been verified while disconnected or after a failed read.",
  source: "Original record details", pageSource: "Complete original page data", cut: "Original audit cut", record: "Record", count: "Displayed records",
  next: "Next page", previous: "Previous snapshot", page: "Page", cancel: "Cancel read", cancelled: "Read cancelled.",
  bad: "Choose an integer from 1 to 64.", changed: "The source refused the cursor. Begin a new read manually.", limitError: "The read reached its size bound. Lower the count and read manually; the previous snapshot is retained.",
  query: "The source refused the query.", omitted: "Older snapshots no longer retained locally:",
  navigation: "Next continues the original audit cut. Previous displays a locally retained snapshot. Refresh retains the cut; a new beginning selects a new cut.",
};
function originalId(item: ObjectValue): string | null {
  const registration = item.registration;
  if (registration === null || typeof registration !== "object" || Array.isArray(registration)) return null;
  return typeof registration.strategy_version_id === "string" ? registration.strategy_version_id : null;
}
/** Escaped canonical source retains all native fields, nulls, Decimal strings and integers. */
export function PromotionSnapshotView({ page, locale, unavailable = false }: { page: PromotionPage; locale: Locale; unavailable?: boolean }) {
  const a = locale === "ar" ? ar : en, t = dictionary(locale);
  return <section className="promotion-snapshot" aria-label={a.snapshot}>
    <div className="card">{unavailable && <p className="account-unknown">{a.retained}</p>}<h3>{a.cut}</h3><pre dir="ltr">{promotionSourceText(page.cut)}</pre><p>{a.count}: <bdi dir="ltr">{page.items.length.toString()}</bdi></p></div>
    <div className="card">{page.items.length === 0 ? <p className="empty-state">{t.empty}</p> : page.items.map((item, index) => <article className="learning-run" key={index}>
      <h3>{a.record} <bdi dir="ltr">{originalId(item) ?? (index + 1).toString()}</bdi></h3>
      <details className="learning-details"><summary>{a.source}</summary><pre dir="ltr">{promotionSourceText(item)}</pre></details>
    </article>)}<details className="learning-details"><summary>{a.pageSource}</summary><pre dir="ltr">{page.nativeText}</pre></details></div>
  </section>;
}
/** The same navigation rendered by the panel and its retention-bound control. */
export function PromotionNavigation({ history, locale, available, loading, previous, next }: {
  history: PromotionHistory<TimedRead<PromotionPage>>; locale: Locale; available: boolean; loading: boolean;
  previous: () => void; next: () => void;
}) {
  const a = locale === "ar" ? ar : en, page = history.snapshots[history.index]?.value ?? null;
  return <div className="card"><div className="pagination"><button onClick={previous} disabled={!available || loading || history.index === 0}>{a.previous}</button><span>{a.page} <bdi dir="ltr">{(history.omitted + BigInt(history.index) + 1n).toString()}</bdi></span><button onClick={next} disabled={!available || loading || page?.next === null || page === null}>{a.next}</button></div><p className="muted">{a.navigation}</p>{history.omitted > 0n && <p className="promotion-history-omitted">{a.omitted} <bdi dir="ltr">{history.omitted.toString()}</bdi></p>}</div>;
}
export function PromotionPanel({ client, locale, available }: { client: PortalReadClient; locale: Locale; available: boolean }) {
  const a = locale === "ar" ? ar : en, t = dictionary(locale);
  const [limit, setLimit] = useState("8"), [bad, setBad] = useState(false);
  const [history, setHistory] = useState<PromotionHistory<TimedRead<PromotionPage>>>({ snapshots: [], index: 0, omitted: 0n });
  const [loading, setLoading] = useState(false), [error, setError] = useState<ReadError | null>(null);
  const generation = useRef(0), inflight = useRef(false), page = history.snapshots[history.index]?.value ?? null;
  useEffect(() => () => { generation.current += 1; inflight.current = false; client.cancel(); }, [client]);
  useEffect(() => { if (!available) { generation.current += 1; inflight.current = false; client.cancel(); setLoading(false); } }, [available, client]);
  const read = async (query: PromotionQuery, mode: "beginning" | "next" | "refresh") => {
    if (!available || inflight.current) return;
    const own = ++generation.current; inflight.current = true; setLoading(true); setError(null); setBad(false);
    try {
      const result = await client.promotion(query);
      if (generation.current !== own || !available || document.hidden || !navigator.onLine) return;
      if (mode === "beginning") setHistory({ snapshots: [result], index: 0, omitted: 0n });
      else if (mode === "next") setHistory(previous => promotionHistoryAppend(previous, result));
      else setHistory(previous => ({ ...previous, snapshots: previous.snapshots.map((entry, i) => i === previous.index ? result : entry) }));
    } catch (caught) { if (generation.current === own) setError(caught instanceof PortalReadError ? caught.code : "INVALID_RESPONSE"); }
    finally { if (generation.current === own) { inflight.current = false; setLoading(false); } }
  };
  const requestedLimit = (): number | null => {
    if (!/^(?:[1-9]|[1-5][0-9]|6[0-4])$/.test(limit)) { setBad(true); return null; }
    return Number(limit);
  };
  const beginning = () => { const selected = requestedLimit(); if (selected !== null) void read(promotionQuery(selected), "beginning"); };
  const next = () => { const selected = requestedLimit(); if (selected !== null && page?.next) void read(promotionQuery(selected, page.next), "next"); };
  const refresh = () => { const selected = requestedLimit(); if (selected !== null && page) void read(promotionPinnedQuery(page, selected), "refresh"); };
  const previous = () => { if (!loading) { setHistory(current => current.index > 0 ? { ...current, index: current.index - 1 } : current); setError(null); setBad(false); } };
  const cancel = () => { generation.current += 1; inflight.current = false; client.cancel(); setLoading(false); setError("CANCELLED"); };
  const errors: Partial<Record<ReadError, string>> = { AUTH_REQUIRED: t.auth, INVALID_RESPONSE: t.invalid, DEADLINE: t.deadline, PAGE_CHANGED: a.changed, LIMIT: a.limitError, BAD_REQUEST: a.query, CANCELLED: a.cancelled };
  return <section className="promotion-panel" aria-label={a.title}>
    <div className="card"><h2>{a.title}</h2><p className="subtle-note">{a.note}</p><div className="table-controls"><label>{a.limit}<input type="number" min="1" max="64" step="1" value={limit} onChange={event => setLimit(event.target.value)} disabled={loading} /></label><button onClick={beginning} disabled={!available || loading}>{a.beginning}</button><button onClick={refresh} disabled={!available || loading || page === null}>{a.refresh}</button>{loading && <button onClick={cancel}>{a.cancel}</button>}</div>{bad && <p role="alert">{a.bad}</p>}<p role="status">{loading ? t.loading : error !== null ? errors[error] ?? t.failed : page === null ? a.notRead : a.snapshot}</p></div>
    {page !== null && <><PromotionSnapshotView page={page} locale={locale} unavailable={!available || error !== null} /><PromotionNavigation history={history} locale={locale} available={available} loading={loading} previous={previous} next={next} /></>}
  </section>;
}
