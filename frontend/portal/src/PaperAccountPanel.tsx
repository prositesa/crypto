/** Controlled display of the selected PaperAccountFrame payload.
 * Public supplier: trader_domain/paper_account_read.py, SHA256 335ed9ad749ca71c17003347589acb760f4998f766e089dfbea4a7a9017dc72c.
 * The original connection owner supplies validated frames and read callbacks. No local transport,
 * timers, simulated balances, financial arithmetic, cursor fabrication or execution actions.
 */
import type { ReactNode } from "react";
import { dictionary } from "./i18n";
import type { Locale } from "./i18n";
import type { PaperAccountFrame, PaperAccountReadCut, PaperAccountSourceRef, PaperAmountView, PaperResultView } from "./paper_account";
import { strip_untrusted } from "./untrusted_text";
import type { PaperHistory } from "./paper_account_live";

export type PaperAccountViewStatus = "unread" | "loading" | "ready" | "unavailable" | "disconnected" | "failed";
export interface PaperAccountPanelProps {
  readonly frame: PaperAccountFrame | null;
  readonly locale: Locale;
  readonly status: PaperAccountViewStatus;
  readonly notice?: string | null;
  readonly history?: PaperHistory | null;
  readonly onRefresh?: () => void;
  readonly onNext?: () => void;
}
const ar = {
  title: "حساب PAPER", simulation: "PAPER — محاكاة", note: "أرصدة ومراكز وتنفيذات مسجلة من محرك المحاكاة الأصلي. ليست أموال LIVE ولا إثباتًا لحالة حماية المراكز.",
  refresh: "تحديث القراءة", next: "متابعة التغييرات", unread: "لم تصل قراءة حساب PAPER بعد.", ready: "آخر قراءة مكتملة من المصدر", unavailable: "مصدر حساب PAPER غير متاح الآن.",
  disconnected: "انقطع الاتصال بالمصدر.", retained: "هذه آخر لقطة مقروءة؛ الحالة الحالية غير معروفة حتى تصل قراءة جديدة.",
  uninitialized: "لم تُنشأ الحالة المالية الأصلية لهذا النطاق بعد؛ لا يُفترض رصيد صفري.",
  balances: "الأرصدة حسب الأصل والحوض", noTotal: "كل مبلغ بجانب أصله الأصلي؛ لا تُجمع العملات ولا يُحسب إجمالي محوّل.", noBalance: "لا توجد صفوف رصيد في هذه القراءة.",
  pool: "الحوض الأصلي", asset: "الأصل", wallet: "المحفظة", available: "المتاح", margin: "الهامش", realized: "ربح/خسارة محققة", unrealized: "ربح/خسارة غير محققة", commission: "العمولات", funding: "التمويل",
  scalar: "قيمة عددية غير متاحة", positions: "المراكز المحفوظة عند قطع القراءة", emptyPositions: "لا توجد صفوف مراكز في هذه القراءة.", key: "المعرّف الأصلي", quantity: "الكمية", signedQuantity: "الكمية الموقّعة", unit: "وحدة الكمية", entry: "سعر الدخول", mark: "سعر Mark المحفوظ", markTime: "وقت Mark المحفوظ", leverage: "الرافعة",
  orders: "تغييرات الأوامر المسجلة", orderNote: "هذه صفوف تاريخية لإضافة أو تحديث الأوامر، وليست إحصاءً لكل الأوامر المفتوحة. ترتيب المصدر محفوظ.", emptyOrders: "لا توجد تغييرات أوامر في هذه الصفحة.",
  kind: "النوع", order: "الأمر", client: "معرّف العميل", side: "الجانب", type: "نوع الأمر", state: "الحالة المسجلة", executed: "الكمية المنفذة", price: "السعر", trigger: "سعر التفعيل", updated: "وقت التحديث", marginAsset: "أصل الهامش",
  fills: "سجل التنفيذات", emptyFills: "لا توجد صفوف تنفيذ في هذه الصفحة.", trade: "التنفيذ", pnlAsset: "أصل الربح/الخسارة", commissionAsset: "أصل العمولة", eventTime: "وقت الحدث", gapReplay: "إعادة تشغيل فجوة",
  coverage: "تغطية المصدر المسجلة", complete: "مكتملة", incomplete: "غير مكتملة", results: "نتائج المحاكاة والفجوات", emptyResults: "لا توجد نتائج في هذه الصفحة.", quality: "الجودة الأصلية", from: "من UTC ns", through: "حتى UTC ns", gaps: "الفجوات غير المعادة في هذه النتيجة", noGaps: "لم يسجل المصدر فجوات غير معادة لهذه النتيجة.",
  savedEvent: "معرّف الحدث المحفوظ", savedSequence: "تسلسل الحدث المحفوظ", savedRevision: "المراجعة المحفوظة", processed: "وقت المعالجة UTC ns", restarted: "وقت الاستئناف UTC ns",
  source: "مراجع المصدر الأصلية", cut: "قطع القراءة الأصلي", venue: "المنصة", segment: "السوق", financialRevision: "المراجعة المالية", financialHash: "بصمة الحالة المالية", financialAsOf: "وقت الحالة المالية UTC ns", sourceSequence: "تسلسل المصدر", scopeHead: "مصدر حالة النطاق", financialSource: "مصدر الحالة المالية",
  sequence: "التسلسل", event: "معرّف الحدث", auditDatabase: "قاعدة التدقيق", auditSequence: "تسلسل التدقيق", auditHash: "بصمة التدقيق", payloadHash: "بصمة البيانات", revision: "المراجعة", transitionHash: "بصمة الانتقال", after: "بعد التسلسل", nextSequence: "تسلسل المتابعة", sourceBytes: "بايتات المصدر الأصلية", budgetBasis: "أساس حد المصدر",
  more: "توجد تغييرات أخرى عند هذا القطع.", noMore: "لا توجد صفحة تغييرات أخرى عند هذا القطع؛ اكتمال التغطية معروض مستقلًا.", yes: "نعم", no: "لا",
};
const en: { [K in keyof typeof ar]: string } = {
  title: "PAPER account", simulation: "PAPER — simulation", note: "Stored balances, positions and fills from the original simulation engine. These are neither LIVE funds nor proof of current position protection.",
  refresh: "Refresh read", next: "Continue changes", unread: "No PAPER account read has arrived yet.", ready: "Latest completed source read", unavailable: "The PAPER account source is currently unavailable.",
  disconnected: "The source connection was lost.", retained: "Last received snapshot; current state is unknown until another read arrives.",
  uninitialized: "The original financial state has not been initialized for this scope. No zero balance is assumed.",
  balances: "Balances by asset and pool", noTotal: "Every amount keeps its original asset coordinate. Currencies are not added or converted into a total.", noBalance: "No balance rows in this read.",
  pool: "Original pool", asset: "Asset", wallet: "Wallet", available: "Available cash", margin: "Margin", realized: "Realized P&L", unrealized: "Unrealized P&L", commission: "Commissions", funding: "Funding",
  scalar: "Scalar unavailable", positions: "Positions stored at the read cut", emptyPositions: "No position rows in this read.", key: "Original key", quantity: "Quantity", signedQuantity: "Signed quantity", unit: "Quantity unit", entry: "Entry price", mark: "Stored mark", markTime: "Stored mark time", leverage: "Leverage",
  orders: "Recorded order changes", orderNote: "Historical order inserts/updates, not a census of every open order. Original source order is retained.", emptyOrders: "No order changes in this page.",
  kind: "Kind", order: "Order", client: "Client ID", side: "Side", type: "Order type", state: "Recorded status", executed: "Executed quantity", price: "Price", trigger: "Trigger price", updated: "Update time", marginAsset: "Margin asset",
  fills: "Fill history", emptyFills: "No fill rows in this page.", trade: "Trade", pnlAsset: "P&L asset", commissionAsset: "Commission asset", eventTime: "Event time", gapReplay: "Gap replay",
  coverage: "Recorded source coverage", complete: "Complete", incomplete: "Incomplete", results: "Simulation results and gaps", emptyResults: "No results in this page.", quality: "Original quality", from: "From UTC ns", through: "Through UTC ns", gaps: "Unreplayed gaps in this result", noGaps: "The source recorded no unreplayed gaps for this result.",
  savedEvent: "Saved event ID", savedSequence: "Saved event sequence", savedRevision: "Saved revision", processed: "Processed UTC ns", restarted: "Restart UTC ns",
  source: "Original source references", cut: "Original read cut", venue: "Venue", segment: "Segment", financialRevision: "Financial revision", financialHash: "Financial state hash", financialAsOf: "Financial as-of UTC ns", sourceSequence: "Source sequence", scopeHead: "Scope state source", financialSource: "Financial state source",
  sequence: "Sequence", event: "Event ID", auditDatabase: "Audit database", auditSequence: "Audit sequence", auditHash: "Audit hash", payloadHash: "Payload hash", revision: "Revision", transitionHash: "Transition hash", after: "After sequence", nextSequence: "Continuation sequence", sourceBytes: "Original source bytes", budgetBasis: "Source budget basis",
  more: "More changes exist at this cut.", noMore: "No further changes page at this cut. Coverage completeness is shown separately.", yes: "Yes", no: "No",
};
function words(locale: Locale) { return locale === "ar" ? ar : en; }
/** Strip only untrusted display strings. Raw keys stay intact in the decoded payload. */
function SourceText({ value, locale }: { value: string | bigint | null; locale: Locale }) {
  if (value === null) return <span className="account-unknown">{dictionary(locale).unknown}</span>;
  return <bdi dir="ltr">{typeof value === "bigint" ? value.toString() : strip_untrusted(value).text}</bdi>;
}
function Amount({ amount, locale }: { amount: PaperAmountView; locale: Locale }) {
  if (amount.status !== "KNOWN") return <span className="account-unknown" data-amount-status={amount.status}>{amount.status === "SCALAR_UNAVAILABLE" ? words(locale).scalar : dictionary(locale).unknown}</span>;
  // The same exact-text + bidi isolation used by AccountPanel; never pass money through Number.
  return <bdi dir="ltr">{amount.value}</bdi>;
}
function Field({ label, children }: { label: string; children: ReactNode }) { return <div><dt>{label}</dt><dd>{children}</dd></div>; }
function SourceDetails({ source, locale, label }: { source: PaperAccountSourceRef | null; locale: Locale; label?: string }) {
  const a = words(locale);
  return <details className="source-reference"><summary>{label ?? a.source}</summary>{source === null ? <p className="account-unknown">{dictionary(locale).unknown}</p> : <dl className="learning-fields">
    <Field label={a.sequence}><SourceText value={source.sequence} locale={locale} /></Field><Field label={a.event}><SourceText value={source.event_id} locale={locale} /></Field><Field label={a.kind}><SourceText value={source.kind} locale={locale} /></Field>
    <Field label={a.auditSequence}><SourceText value={source.audit_sequence} locale={locale} /></Field><Field label={a.auditHash}><SourceText value={source.audit_sha256} locale={locale} /></Field><Field label={a.payloadHash}><SourceText value={source.payload_sha256} locale={locale} /></Field>
    <Field label={a.revision}><SourceText value={source.revision} locale={locale} /></Field><Field label={a.transitionHash}><SourceText value={source.transition_sha256} locale={locale} /></Field>
  </dl>}</details>;
}
function CutDetails({ cut, locale }: { cut: PaperAccountReadCut; locale: Locale }) {
  const a = words(locale);
  return <details className="source-reference"><summary>{a.cut}</summary><dl className="learning-fields">
    <Field label={a.venue}><SourceText value={cut.venue_id} locale={locale} /></Field><Field label={a.segment}><SourceText value={cut.segment} locale={locale} /></Field><Field label={a.sourceSequence}><SourceText value={cut.source_sequence} locale={locale} /></Field>
    <Field label={a.financialRevision}><SourceText value={cut.financial_revision} locale={locale} /></Field><Field label={a.financialHash}><SourceText value={cut.financial_sha256} locale={locale} /></Field><Field label={a.financialAsOf}><SourceText value={cut.financial_as_of_utc_ns} locale={locale} /></Field>
    <Field label={a.auditDatabase}><SourceText value={cut.audit_database} locale={locale} /></Field><Field label={a.auditSequence}><SourceText value={cut.audit_sequence} locale={locale} /></Field><Field label={a.auditHash}><SourceText value={cut.audit_sha256} locale={locale} /></Field>
  </dl><SourceDetails source={cut.scope_head} locale={locale} label={a.scopeHead} /><SourceDetails source={cut.financial_source} locale={locale} label={a.financialSource} /></details>;
}
function Result({ result, locale }: { result: PaperResultView; locale: Locale }) {
  const a = words(locale);
  return <article className="learning-run"><dl className="learning-summary"><Field label={a.quality}><SourceText value={result.quality} locale={locale} /></Field><Field label={a.coverage}>{result.coverage_complete ? a.complete : a.incomplete}</Field><Field label={a.from}><SourceText value={result.from_utc_ns} locale={locale} /></Field><Field label={a.through}><SourceText value={result.through_utc_ns} locale={locale} /></Field></dl>
    <SourceDetails source={result.source} locale={locale} /><details className="learning-details"><summary>{a.gaps}</summary>{result.unreplayed_gaps.length === 0 ? <p className="muted">{a.noGaps}</p> : result.unreplayed_gaps.map((gap, index) => <dl className="learning-fields" key={`${gap.saved_sequence}:${index}`}>
      <Field label={a.key}><SourceText value={gap.key} locale={locale} /></Field><Field label={a.savedEvent}><SourceText value={gap.saved_event_id} locale={locale} /></Field><Field label={a.savedSequence}><SourceText value={gap.saved_sequence} locale={locale} /></Field><Field label={a.savedRevision}><SourceText value={gap.saved_revision} locale={locale} /></Field><Field label={a.processed}><SourceText value={gap.processed_utc_ns} locale={locale} /></Field><Field label={a.restarted}><SourceText value={gap.restart_utc_ns} locale={locale} /></Field>
    </dl>)}</details></article>;
}

/** Rendering is controlled entirely by original read-owner props, with no local connection or cadence. */
export function PaperAccountPanel({ frame, locale, status, notice = null, onRefresh, onNext, history = null }: PaperAccountPanelProps) {
  const a = words(locale), t = dictionary(locale), loading = status === "loading";
  const retained = frame !== null && status !== "ready";
  const orders = history?.orders ?? frame?.orders ?? [], fills = history?.fills ?? frame?.fills ?? [], results = history?.results ?? frame?.results ?? [];
  const statusText = status === "loading" ? t.loading : status === "ready" ? a.ready : status === "unread" ? a.unread : status === "disconnected" ? a.disconnected : status === "failed" ? t.failed : a.unavailable;
  return <section className={`learning-panel${retained ? " current-stale stale" : ""}`} aria-label={a.title}>
    <div className="card"><div className="account-heading"><h2>{a.title}</h2><span className="badge paper">{a.simulation}</span></div><p className="subtle-note">{a.note}</p>
      <div className="table-controls"><button type="button" onClick={onRefresh} disabled={onRefresh === undefined || loading}>{a.refresh}</button><button type="button" onClick={onNext} disabled={onNext === undefined || loading || status !== "ready" || frame === null || !frame.has_more}>{a.next}</button></div>
      <p role="status" aria-live="polite">{statusText}</p>{notice !== null && <p className="account-unknown">{strip_untrusted(notice).text}</p>}{retained && <p className="account-unknown">{a.retained}</p>}
      {frame !== null && <><dl className="learning-summary"><Field label={a.venue}><SourceText value={frame.cut.venue_id} locale={locale} /></Field><Field label={a.segment}><SourceText value={frame.cut.segment} locale={locale} /></Field><Field label={a.financialRevision}><SourceText value={frame.cut.financial_revision} locale={locale} /></Field><Field label={a.financialAsOf}><SourceText value={frame.cut.financial_as_of_utc_ns} locale={locale} /></Field><Field label={a.coverage}>{frame.cut.coverage_complete ? a.complete : a.incomplete}</Field></dl>
        {!frame.initialized && <p className="account-unknown">{a.uninitialized}</p>}<CutDetails cut={frame.cut} locale={locale} /><details className="source-reference"><summary>{a.source}</summary><dl className="learning-fields"><Field label={a.after}><SourceText value={frame.after_sequence} locale={locale} /></Field><Field label={a.nextSequence}><SourceText value={frame.next_sequence} locale={locale} /></Field><Field label={a.sourceBytes}><SourceText value={frame.source_bytes} locale={locale} /></Field><Field label={a.budgetBasis}><SourceText value={frame.source_budget_basis} locale={locale} /></Field></dl></details>
      </>}
    </div>
    {frame !== null && <>
      <div className="card"><h2>{a.balances}</h2><p className="subtle-note">{a.noTotal}</p>{frame.balances.length === 0 ? <p className="empty">{a.noBalance}</p> : frame.balances.map((balance, index) => <article className="learning-run" key={`${balance.pool_id}:${balance.asset}:${index}`}>
        <h3><SourceText value={balance.asset} locale={locale} /></h3><p className="account-metadata">{a.pool}: <SourceText value={balance.pool_id} locale={locale} /></p><dl className="learning-summary">
          <Field label={a.wallet}><Amount amount={balance.wallet} locale={locale} /></Field><Field label={a.available}><Amount amount={balance.available_cash} locale={locale} /></Field><Field label={a.margin}><Amount amount={balance.margin} locale={locale} /></Field><Field label={a.realized}><Amount amount={balance.realized_pnl} locale={locale} /></Field><Field label={a.unrealized}><Amount amount={balance.unrealized_pnl} locale={locale} /></Field><Field label={a.commission}><Amount amount={balance.commissions} locale={locale} /></Field><Field label={a.funding}><Amount amount={balance.funding} locale={locale} /></Field>
        </dl></article>)}</div>
      <div className="card"><h2>{a.positions}</h2>{frame.positions.length === 0 ? <p className="empty">{a.emptyPositions}</p> : <div className="table-scroll" tabIndex={0} aria-label={a.positions}><table><thead><tr>{[a.key, a.signedQuantity, a.entry, a.mark, a.leverage, a.source].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead><tbody>{frame.positions.map((position, index) => <tr className={retained ? "current-stale" : ""} key={`${position.key}:${index}`}>
        <th scope="row"><SourceText value={position.key} locale={locale} /></th><td><Amount amount={position.signed_quantity} locale={locale} /><small><SourceText value={position.quantity_unit} locale={locale} /></small></td><td><Amount amount={position.entry_price} locale={locale} /></td><td><Amount amount={position.stored_mark} locale={locale} /><small>{a.markTime}: <SourceText value={position.stored_mark_utc_ns} locale={locale} /> UTC ns</small></td><td><SourceText value={position.leverage} locale={locale} /></td><td><SourceDetails source={position.source} locale={locale} /></td>
      </tr>)}</tbody></table></div>}</div>
      {history !== null && <p className="subtle-note" data-paper-history-window="64">{locale === "ar" ? "نافذة محلية لآخر 64 صفًا أصليًا لكل نوع، بترتيب وصول المصدر. قطع الصفحة ومراجعها أدناه تخص آخر صفحة أصلية فقط." : "Local window of the latest 64 original rows per kind, in source arrival order. The page cut and references below belong only to the last original page."}{Object.values(history.omitted).some(Boolean) && <strong>{locale === "ar" ? " حُذفت صفوف أقدم من نافذة العرض؛ هذه ليست كل المحفوظات." : " Earlier rows were omitted from the display window; this is not the complete history."}</strong>}</p>}
      <div className="card"><h2>{a.orders}</h2><p className="subtle-note">{a.orderNote}</p>{orders.length === 0 ? <p className="empty">{a.emptyOrders}</p> : <div className="table-scroll" tabIndex={0} aria-label={a.orders}><table><thead><tr>{[a.key, a.order, a.state, a.side, a.quantity, a.executed, a.price, a.trigger, a.marginAsset, a.updated, a.source].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead><tbody>{orders.map((order, index) => <tr key={`${order.source.sequence}:${order.order_id}:${index}`}>
        <th scope="row"><SourceText value={order.key} locale={locale} /></th><td><SourceText value={order.order_id} locale={locale} /><small><SourceText value={order.kind} locale={locale} /> · <SourceText value={order.order_type} locale={locale} /></small><small>{a.client}: <SourceText value={order.client_id} locale={locale} /></small></td><td><SourceText value={order.status} locale={locale} /></td><td><SourceText value={order.side} locale={locale} /></td><td><Amount amount={order.quantity} locale={locale} /><small><SourceText value={order.quantity_unit} locale={locale} /></small></td><td><Amount amount={order.executed_quantity} locale={locale} /></td><td><Amount amount={order.price} locale={locale} /></td><td><Amount amount={order.trigger_price} locale={locale} /></td><td><SourceText value={order.margin_asset} locale={locale} /></td><td><SourceText value={order.update_time_ms} locale={locale} /> UTC ms</td><td><SourceDetails source={order.source} locale={locale} /></td>
      </tr>)}</tbody></table></div>}</div>
      <div className="card"><h2>{a.fills}</h2>{fills.length === 0 ? <p className="empty">{a.emptyFills}</p> : <div className="table-scroll" tabIndex={0} aria-label={a.fills}><table><thead><tr>{[a.key, a.trade, a.side, a.quantity, a.price, a.commission, a.realized, a.eventTime, a.gapReplay, a.source].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead><tbody>{fills.map((fill, index) => <tr key={`${fill.source.sequence}:${fill.trade_id}:${index}`}>
        <th scope="row"><SourceText value={fill.key} locale={locale} /></th><td><SourceText value={fill.trade_id} locale={locale} /><small>{a.order}: <SourceText value={fill.order_id} locale={locale} /></small><small>{a.client}: <SourceText value={fill.client_id} locale={locale} /></small></td><td><SourceText value={fill.side} locale={locale} /></td><td><Amount amount={fill.quantity} locale={locale} /><small><SourceText value={fill.quantity_unit} locale={locale} /></small></td><td><Amount amount={fill.price} locale={locale} /></td><td><Amount amount={fill.commission} locale={locale} /><small>{a.commissionAsset}: <SourceText value={fill.commission_asset} locale={locale} /></small></td><td><Amount amount={fill.realized_pnl} locale={locale} /><small>{a.pnlAsset}: <SourceText value={fill.realized_pnl_asset} locale={locale} /></small></td><td><SourceText value={fill.event_time_ms} locale={locale} /> UTC ms</td><td>{fill.gap_replay ? a.yes : a.no}</td><td><SourceDetails source={fill.source} locale={locale} /></td>
      </tr>)}</tbody></table></div>}</div>
      <div className="card"><h2>{a.results}</h2>{results.length === 0 ? <p className="empty">{a.emptyResults}</p> : results.map((result, index) => <Result key={`${result.source.sequence}:${index}`} result={result} locale={locale} />)}<p className="muted">{frame.has_more ? a.more : a.noMore}</p></div>
    </>}
  </section>;
}
