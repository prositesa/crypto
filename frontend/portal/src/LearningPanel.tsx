import { useEffect, useRef, useState } from "react";
import { PortalReadError } from "./api";
import type { PortalReadClient, ReadError } from "./api";
import { learningQuery } from "./learning";
import type { LearningPage, LearningQuery, LearningRun } from "./learning";
import type { Json } from "./json";
import type { Locale } from "./i18n";
import { dictionary } from "./i18n";
import { displayAgeMs } from "./freshness";
import type { ReadTiming } from "./freshness";
import { strip_untrusted } from "./untrusted_text";

const ar = {
  title: "سجل التعلّم", read: "قراءة من البداية", limit: "عدد التجارب في الصفحة (1–64)", badQuery: "اختر عددًا صحيحًا من 1 إلى 64.",
  history: "تجارب تاريخية عند قطع التدقيق الأصلي", historyNote: "المراحل والأحكام هنا سجلات تاريخية؛ لا تعني أن التجربة نشطة الآن أو أن النظام جاهز للتداول. نتائج البحث وPAPER منفصلة عن المال الفعلي.",
  current: "لقطة التكيّف عند قراءة المصدر", currentNote: "هذه لقطة مستقلة عن القطع التاريخي للتجارب؛ قد تكون مراجع تدقيقها أحدث من ذلك القطع. لا تمنح هذه الصفحة صلاحية تغيير أو تفعيل.",
  capture: "وقت التقاط المصدر — UTC ns", cut: "حد تدقيق التجارب التاريخي", localAge: "زمن طلب المتصفح شامل النقل حتى الآن", ageNote: "زمن محلي للطلب؛ ليس عمر حدث المصدر ولا إقرارًا بصحة التشغيل.",
  lastSnapshot: "آخر لقطة مقروءة؛ حالتها الحالية غير معروفة أثناء الانقطاع", source: "تفاصيل المصدر الأصلية", run: "التجربة", stage: "المرحلة المسجلة", status: "الحالة المسجلة", reasons: "الأسباب الأصلية", missing: "أسباب المعلومات غير المتاحة", autopsy: "ربط Autopsy", noReasons: "لا أسباب مسجلة في هذا الحقل", notRead: "لم تُقرأ بيانات التعلّم بعد.",
  rejectedLimit: "رفض المصدر حجم الصفحة. يمكنك خفض العدد ثم بدء قراءة جديدة يدويًا؛ لم تُختصر البيانات ولم تُتخطّ أي صفحة.", rejectedQuery: "رفض المصدر الاستعلام. تحقق من العدد ثم ابدأ قراءة جديدة.",
  previous: "الصفحة السابقة", next: "الصفحة التالية", page: "الصفحة", count: "التجارب المعروضة", cancel: "إلغاء القراءة", cancelled: "أُلغيت القراءة؛ لم تُجرَ إعادة محاولة.", navigationBound: "وصل حد سجل التنقل المحلي؛ يمكنك الرجوع أو بدء قراءة جديدة.",
  pointer: "تدقيق مؤشر التكيّف الحالي", control: "تدقيق حدث التحكم الحالي", none: "غير متاح", yes: "نعم", no: "لا", milliseconds: "ms", snapshot: "قراءة محفوظة", nativeNull: "غير معروف (null أصلي)",
};
const en: { [K in keyof typeof ar]: string } = {
  title: "Learning records", read: "Read from beginning", limit: "Runs per page (1–64)", badQuery: "Choose an integer from 1 to 64.",
  history: "Historical runs at their original audit cut", historyNote: "Stages and verdicts are historical records. They establish neither current activity nor trading readiness. Research and PAPER results remain separate from real money.",
  current: "Adaptation snapshot captured by the source", currentNote: "This observation is separate from the historical run cut; its audit references may be newer. This page grants no change or activation authority.",
  capture: "Source capture time — UTC ns", cut: "Historical gate audit highwater", localAge: "Browser request elapsed including transport", ageNote: "Local request elapsed only; neither source-event age nor a runtime-health verdict.",
  lastSnapshot: "Last captured snapshot; current state is unknown while disconnected", source: "Original source details", run: "Run", stage: "Recorded stage", status: "Recorded status", reasons: "Original reasons", missing: "Reasons for unavailable information", autopsy: "Autopsy join", noReasons: "No reasons recorded in this field", notRead: "Learning data has not been read yet.",
  rejectedLimit: "The source refused the page size. Lower it and start a new read manually. No data was truncated and no page was skipped.", rejectedQuery: "The source refused the query. Check the limit and start a new read.",
  previous: "Previous page", next: "Next page", page: "Page", count: "Displayed runs", cancel: "Cancel read", cancelled: "The read was cancelled; no retry was made.", navigationBound: "The local navigation-history bound was reached. Go back or start a new read.",
  pointer: "Current adaptation pointer audit", control: "Current control-event audit", none: "Unavailable", yes: "Yes", no: "No", milliseconds: "ms", snapshot: "Captured read", nativeNull: "Unknown (native null)",
};
const DECIMAL_FIELDS = new Set(["alpha", "before", "after", "old", "new", "value", "n_eff", "statistic", "threshold", "e_value", "alpha_j", "cs_lower", "cs_upper", "episodes", "m", "m_state", "m_regime", "predicted_frequency_before", "predicted_frequency_after"]);
const FINITE_DECIMAL_TEXT = /^[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/;
function SourceText({ value, trusted = false }: { value: string; trusted?: boolean }) {
  return <bdi dir="ltr">{trusted ? value : strip_untrusted(value).text}</bdi>;
}
/** Validated metadata remains complete; no ref is turned into a URL or an action. */
function SourceValue({ value, locale, field = "", decimal = false }: { value: Json | undefined; locale: Locale; field?: string; decimal?: boolean }) {
  const a = locale === "ar" ? ar : en;
  if (value === null || value === undefined) return <span className="account-unknown">{a.nativeNull}</span>;
  if (typeof value === "boolean") return <>{value ? a.yes : a.no}</>;
  if (typeof value === "bigint" || typeof value === "number") return <SourceText value={value.toString()} trusted />;
  if (typeof value === "string") {
    // RefChange.old/new are arbitrary Ref text. A key alone never confers numeric trust.
    const trustedDecimal = (decimal || DECIMAL_FIELDS.has(field)) && FINITE_DECIMAL_TEXT.exec(value)?.[0] === value;
    return <SourceText value={value} trusted={trustedDecimal || /^[0-9a-f]{64}$/.test(value)} />;
  }
  if (Array.isArray(value)) return value.length === 0 ? <span className="muted">[]</span> : <ol className="learning-values">{value.map((item, index) => <li key={index}><SourceValue value={item} locale={locale} field={field} decimal={field === "measured" && index === 1 && !Array.isArray(item)} /></li>)}</ol>;
  return <dl className="learning-fields">{Object.entries(value).map(([key, item]) => <div key={key}><dt><bdi dir="ltr">{key}</bdi></dt><dd><SourceValue value={item} locale={locale} field={key} /></dd></div>)}</dl>;
}
export { SourceValue as LearningSourceValue };
function Reasons({ values, locale }: { values: readonly Json[]; locale: Locale }) {
  const a = locale === "ar" ? ar : en;
  return values.length === 0 ? <span className="muted">{a.noReasons}</span> : <ul className="learning-reasons">{values.map((v, i) => <li key={i}><SourceText value={v as string} /></li>)}</ul>;
}
function Run({ run, locale }: { run: LearningRun; locale: Locale }) {
  const t = dictionary(locale), a = locale === "ar" ? ar : en;
  return <article className="learning-run" data-run-id={run.run_id}>
    <h3>{a.run} <SourceText value={run.run_id} trusted /></h3>
    <dl className="learning-summary"><div><dt>{a.stage}</dt><dd>{run.stage === null ? t.unknown : <SourceText value={run.stage} />}</dd></div><div><dt>{a.status}</dt><dd>{run.status === null ? t.unknown : <SourceText value={run.status} />}</dd></div></dl>
    <p className="learning-label">{a.reasons}</p><Reasons values={run.original_reason_codes} locale={locale} />
    <p className="learning-label">{a.missing}</p><Reasons values={run.missing_reasons} locale={locale} />
    <p className="learning-autopsy">{a.autopsy}: <SourceText value={run.autopsy_reason as string} /> · {a.nativeNull}</p>
    <details className="learning-details"><summary>{a.source}</summary><SourceValue value={run} locale={locale} /></details>
  </article>;
}
interface State { status: "empty" | "loading" | "ready" | "failed"; page: LearningPage | null; timing: ReadTiming | null; error: ReadError | null }
const empty = (): State => ({ status: "empty", page: null, timing: null, error: null });

export function LearningPanel({ client, locale, now, available }: { client: PortalReadClient; locale: Locale; now: number; available: boolean }) {
  const t = dictionary(locale), a = locale === "ar" ? ar : en;
  const [limit, setLimit] = useState("64"), [queryError, setQueryError] = useState(false);
  const [state, setState] = useState<State>(empty), [history, setHistory] = useState<LearningQuery[]>([]);
  const [pageNumber, setPageNumber] = useState(1);
  const generation = useRef(0);
  useEffect(() => () => { generation.current += 1; client.cancel(); }, [client]);
  useEffect(() => {
    if (!available) {
      generation.current += 1; client.cancel();
      setState(previous => previous.status === "loading" ? empty() : previous);
    }
  }, [available, client]);
  const read = async (query: LearningQuery, previous: LearningQuery[], number: number) => {
    const current = ++generation.current;
    setState({ status: "loading", page: null, timing: null, error: null }); setQueryError(false);
    try {
      const result = await client.learning(query);
      if (generation.current !== current || !available || document.hidden || !navigator.onLine) return;
      setState({ status: "ready", page: result.value, timing: result.timing, error: null });
      setHistory(previous); setPageNumber(number);
    } catch (error) {
      if (generation.current !== current) return;
      setState({ status: "failed", page: null, timing: null, error: error instanceof PortalReadError ? error.code : "INVALID_RESPONSE" });
    }
  };
  const first = () => {
    if (!/^(?:[1-9]|[1-5][0-9]|6[0-4])$/.test(limit)) { setQueryError(true); return; }
    void read(learningQuery("", null, Number(limit)), [], 1);
  };
  const next = () => {
    const page = state.page;
    if (page === null || !page.hasMore || history.length >= 64) return;
    // Pin the initial page as well: going back never silently obtains a new historical cut.
    const current = learningQuery(page.query.afterRunId, page.gateAuditHighwater, page.query.limit);
    void read(learningQuery(page.nextCursor, page.gateAuditHighwater, page.query.limit), [...history, current], pageNumber + 1);
  };
  const previous = () => {
    const query = history.at(-1); if (query === undefined) return;
    void read(query, history.slice(0, -1), pageNumber - 1);
  };
  const cancel = () => { generation.current += 1; client.cancel(); setState({ status: "failed", page: null, timing: null, error: "CANCELLED" }); };
  const page = state.page, loading = state.status === "loading";
  const pageMetadata = page === null ? null : Object.fromEntries(Object.entries(page.source).filter(([key]) => !["runs", "adaptation_current", "adaptation_current_pointer_audit", "adaptation_current_control_event_audit"].includes(key)));
  const localAge = displayAgeMs(0n, state.timing, Math.max(now, performance.now()), available);
  const errors: Partial<Record<ReadError, string>> = { AUTH_REQUIRED: t.auth, INVALID_RESPONSE: t.invalid, DEADLINE: t.deadline, CANCELLED: a.cancelled, LIMIT: a.rejectedLimit, BAD_REQUEST: a.rejectedQuery };
  return <section className="learning-panel" aria-label={a.title}>
    <div className="card"><h2>{a.title}</h2><div className="table-controls"><label>{a.limit}<input type="number" min="1" max="64" step="1" value={limit} onChange={event => setLimit(event.target.value)} /></label><button onClick={first} disabled={!available || loading}>{a.read}</button>{loading && <button onClick={cancel}>{a.cancel}</button>}</div>
      {queryError && <p role="alert">{a.badQuery}</p>}<p className="subtle-note">{a.historyNote}</p>
      <p role="status">{loading ? t.loading : state.error !== null ? errors[state.error] ?? t.failed : page === null ? a.notRead : a.snapshot}</p>
    </div>
    {page !== null && <>
      <div className="card"><dl className="learning-summary"><div><dt>{a.capture}</dt><dd><SourceText value={page.capturedCoreUtcNs.toString()} trusted /></dd></div><div><dt>{a.cut}</dt><dd><SourceText value={page.gateAuditHighwater.toString()} trusted /></dd></div><div><dt>{a.localAge}</dt><dd>{localAge === null ? t.unknown : <><SourceText value={localAge.toString()} trusted /> {a.milliseconds}</>}</dd></div></dl><p className="muted">{a.ageNote}</p></div>
      <section className="card" aria-label={a.history}><h2>{a.history}</h2><p>{a.count}: <SourceText value={page.runs.length.toString()} trusted /></p>{page.runs.length === 0 ? <p className="empty-state">{t.empty}</p> : page.runs.map(run => <Run key={run.run_id} run={run} locale={locale} />)}<div className="pagination"><button onClick={previous} disabled={!available || loading || history.length === 0}>{a.previous}</button><span>{a.page} <SourceText value={pageNumber.toString()} trusted /></span><button onClick={next} disabled={!available || loading || !page.hasMore || history.length >= 64}>{a.next}</button></div>{history.length >= 64 && page.hasMore && <p>{a.navigationBound}</p>}</section>
      <section className="card" aria-label={a.current}><h2>{a.current}</h2><p className="muted">{a.currentNote}</p>{!available && <p className="account-unknown">{a.lastSnapshot}</p>}{page.adaptationCurrent === null ? <p className="empty-state">{t.unknown}</p> : <details className="learning-details"><summary>{a.source}</summary><SourceValue value={page.adaptationCurrent} locale={locale} /></details>}<details className="learning-details"><summary>{a.pointer}</summary><SourceValue value={page.source.adaptation_current_pointer_audit} locale={locale} /></details><details className="learning-details"><summary>{a.control}</summary><SourceValue value={page.source.adaptation_current_control_event_audit} locale={locale} /></details></section>
      <section className="card"><h2>{a.missing}</h2><Reasons values={page.source.missing_reasons as Json[]} locale={locale} /><details className="learning-details"><summary>{a.source}</summary><SourceValue value={pageMetadata} locale={locale} /></details></section>
    </>}
  </section>;
}
