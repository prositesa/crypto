import { useEffect, useRef, useState } from "react";
import { PortalReadError } from "./api";
import type { PortalReadClient, ReadError } from "./api";
import { dictionary } from "./i18n";
import type { Locale } from "./i18n";
import { LIBRARY_VERDICTS, libraryFilters, libraryFreshQuery, libraryHistoryQuery, libraryQuery, libraryReferenceQuery, libraryRowId } from "./library";
import type { LibraryCard, LibraryFilters, LibraryMethod, LibraryPage, LibraryQuery, LibraryResource, LibraryVerdict } from "./library";
import { strip_untrusted } from "./untrusted_text";

function Display({ value }: { value: string }) { return <bdi dir="ltr">{strip_untrusted(value).text}</bdi>; }
function Identity({ value }: { value: string }) { return <bdi dir="ltr">{value}</bdi>; }
type Reference = (resource: LibraryResource, id: string, batch?: bigint) => void;
function CanonReference({ resource, id, batch, select, label }: { resource: LibraryResource; id: string; batch?: bigint; select: Reference | undefined; label: string }) {
  return <a href="#library" className="library-reference" data-library-resource={resource} data-library-reference={id} onClick={event => { event.preventDefault(); select?.(resource, id, batch); }} aria-label={`${label}: ${id}`}><Identity value={id} /></a>;
}
function RuntimeMissing({ row, locale }: { row: LibraryCard | LibraryMethod; locale: Locale }) {
  return <div className="library-runtime-missing"><p>{dictionary(locale).libraryRuntimeMissing}</p><dl><div><dt>discussion_ids</dt><dd>{String(row.runtime_citations.discussion_ids)}</dd></div><div><dt>trial_ids</dt><dd>{String(row.runtime_citations.trial_ids)}</dd></div></dl></div>;
}
function CardRecord({ row, locale, select }: { row: LibraryCard; locale: Locale; select: Reference | undefined }) {
  const t = dictionary(locale);
  return <article className="card library-record" data-library-id={row.id}>
    <h3><Identity value={row.id} /> · <Display value={row.title} /></h3>
    <p className="library-source-english">{t.libraryEnglish}</p><p lang="en" dir="ltr" className="library-summary"><Display value={row.summary_en} /></p>
    <dl className="library-facts"><div><dt>{t.libraryDocument}</dt><dd><Display value={row.source.document} /></dd></div><div><dt>{t.libraryPages}</dt><dd><Display value={row.source.pages} /></dd></div><div><dt>{t.libraryVerdict}</dt><dd><Identity value={row.verdict} /></dd></div><div><dt>{t.libraryEvidence}</dt><dd><Display value={row.evidence_quality} /></dd></div><div><dt>{t.libraryKind}</dt><dd><Display value={row.kind} /></dd></div></dl>
    <h4>{t.libraryWarnings}</h4>{row.warnings.length === 0 ? <p>{t.empty}</p> : <ul lang="en" dir="ltr">{row.warnings.map((warning, i) => <li key={i}><Display value={warning} /></li>)}</ul>}
    {row.test_rule !== null && <details className="library-test-rule"><summary>{t.libraryTestRule}</summary><p lang="en" dir="ltr"><Display value={row.test_rule} /></p></details>}
    <h4>{t.libraryStaticLinks}</h4><div className="library-canon-links">{row.canon.home === null ? <p>{t.libraryNoHome}: <Display value={row.canon.not_rule_reason ?? ""} /></p> : <CanonReference resource="methods" id={row.canon.home} select={select} label={t.libraryMethods} />}{row.canon.also_cited_in.map(id => <span key={id}> · <CanonReference resource="methods" id={id} select={select} label={t.libraryMethods} /></span>)}</div>
    <RuntimeMissing row={row} locale={locale} />
    <details className="library-details"><summary>{t.libraryDetails}</summary><pre dir="ltr" lang="en">{row.details_json}</pre></details>
    <details className="library-canon-details"><summary>{t.libraryCanonDetails}</summary><pre dir="ltr" lang="en">{row.canon_details_json}</pre></details>
  </article>;
}
function MethodRecord({ row, locale, select }: { row: LibraryMethod; locale: Locale; select: Reference | undefined }) {
  const t = dictionary(locale);
  return <article className="card library-record" data-library-id={row.canonical_id}>
    <h3><Identity value={row.canonical_id} /> · <Display value={row.name} /></h3><p className="library-source-english">{t.libraryEnglish}</p><p lang="en" dir="ltr" className="library-summary"><Display value={row.brain_card} /></p>
    <dl className="library-facts"><div><dt>{t.libraryFamily}</dt><dd><Display value={row.family} /> · <Display value={row.subfamily} /></dd></div><div><dt>{t.libraryVerdict}</dt><dd><Identity value={row.verdict} /><p lang="en" dir="ltr"><Display value={row.verdict_reason} /></p></dd></div><div><dt>{t.libraryEvidence}</dt><dd><Display value={row.evidence_quality.grade} /><p lang="en" dir="ltr"><Display value={row.evidence_quality.note} /></p></dd></div></dl>
    <h4>{t.librarySourceRefs}</h4><ul className="library-source-refs">{row.sources.map((source, index) => <li key={index}>{source.card ? <CanonReference resource="cards" id={source.id} batch={source.batch} select={select} label={t.libraryCards} /> : <Identity value={source.id} />} · <Display value={source.pages} /> · <Display value={source.batch_verdict} /> · <Display value={source.role} />{source.evidence !== null && <> · <Display value={source.evidence} /></>}{source.note !== null && <p lang="en" dir="ltr"><Display value={source.note} /></p>}</li>)}</ul>
    <RuntimeMissing row={row} locale={locale} />
    <details className="library-details"><summary>{t.libraryDetails}</summary><pre dir="ltr" lang="en">{row.details_json}</pre></details>
  </article>;
}
/** This is a captured publication, never a claim of runtime use or readiness. */
export function LibrarySnapshotView({ page, locale, unavailable = false, select }: { page: LibraryPage; locale: Locale; unavailable?: boolean; select?: Reference }) {
  const t = dictionary(locale);
  return <section className="library-snapshot" aria-label={t.librarySnapshot}>
    {unavailable && <p className="library-retained">{t.libraryOffline}</p>}
    <p>{t.librarySnapshot}: <code>{page.version}</code></p><p>{page.resource === "cards" ? t.libraryCards : t.libraryMethods} · {t.libraryMatching}: <Identity value={page.total.toString()} /></p>
    <details className="library-captured-filters"><summary>{t.libraryCapturedFilters}</summary><dl>{Object.entries(page.filters).map(([key, value]) => <div key={key}><dt><bdi dir="ltr">{key}</bdi></dt><dd><Identity value={String(value)} /></dd></div>)}</dl></details>
    {page.rows.length === 0 ? <p className="empty">{t.empty}</p> : page.rows.map(row => row.rowType === "card" ? <CardRecord key={libraryRowId(row)} row={row} locale={locale} select={select} /> : <MethodRecord key={libraryRowId(row)} row={row} locale={locale} select={select} />)}
  </section>;
}
interface Form {
  resource: LibraryResource; q: string; id: string; batch: string; kind: string;
  verdict: LibraryVerdict | ""; evidence_quality: string; document: string; family: string; subfamily: string;
}
const initial = (): Form => ({ resource: "cards", q: "", id: "", batch: "", kind: "", verdict: "", evidence_quality: "", document: "", family: "", subfamily: "" });
function formQuery(form: Form, limit: string): LibraryQuery {
  if (!/^[1-9][0-9]*$/.test(limit) || Number(limit) > 128 || (form.batch !== "" && !/^[1-9][0-9]{0,18}$/.test(form.batch))) throw new Error("LIBRARY_QUERY_REFUSED");
  const optional = (value: string) => value === "" ? null : value;
  return libraryQuery(form.resource, libraryFilters({ id: optional(form.id), q: form.q, batch: form.resource === "cards" && form.batch !== "" ? BigInt(form.batch) : null, kind: optional(form.kind), verdict: form.verdict || null, evidence_quality: optional(form.evidence_quality), document: form.resource === "cards" ? optional(form.document) : null, family: form.resource === "methods" ? optional(form.family) : null, subfamily: form.resource === "methods" ? optional(form.subfamily) : null }), Number(limit));
}
function sameScope(query: LibraryQuery | null, page: LibraryPage | null): boolean {
  if (query === null || page === null || query.resource !== page.resource || (query.version !== null && query.version !== page.version)) return false;
  return (Object.keys(query.filters) as (keyof LibraryFilters)[]).every(key => query.filters[key] === page.filters[key]);
}
export function LibraryPanel({ client, locale, available }: { client: PortalReadClient; locale: Locale; available: boolean }) {
  // Root measured the largest published method row at 19362 bytes. Eight full
  // detail rows leave room under the original frame; the source still decides.
  const t = dictionary(locale), [form, setForm] = useState<Form>(initial), [limit, setLimit] = useState("8");
  const [page, setPage] = useState<LibraryPage | null>(null), [history, setHistory] = useState<LibraryQuery[]>([]);
  const [referenceVersion, setReferenceVersion] = useState<string | null>(null);
  const [loading, setLoading] = useState(false), [error, setError] = useState<ReadError | null>(null), [prepared, setPrepared] = useState(false);
  const generation = useRef(0), inflight = useRef(false);
  useEffect(() => () => { generation.current += 1; inflight.current = false; client.cancel(); }, [client]);
  useEffect(() => { if (!available) { generation.current += 1; inflight.current = false; client.cancel(); setLoading(false); } }, [available, client]);
  const queryForControls = () => {
    const query = formQuery(form, limit);
    return libraryQuery(query.resource, query.filters, query.limit, referenceVersion);
  };
  let current: LibraryQuery | null = null;
  try { current = queryForControls(); } catch { /* A manual read reports malformed controls. */ }
  const bound = sameScope(current, page);
  const read = async (query: LibraryQuery, previous: LibraryQuery[]) => {
    if (!available || inflight.current) return;
    const own = ++generation.current; inflight.current = true; setLoading(true); setError(null); setPrepared(false);
    try {
      const result = await client.library(query);
      if (generation.current === own && available && !document.hidden && navigator.onLine) { setPage(result.value); setHistory(previous); }
    } catch (caught) {
      if (generation.current === own) setError(caught instanceof PortalReadError ? caught.code : "INVALID_RESPONSE");
    } finally { if (generation.current === own) { inflight.current = false; setLoading(false); } }
  };
  const start = () => { try { void read(queryForControls(), []); } catch { setError("BAD_REQUEST"); } };
  const fresh = () => {
    if (!available || inflight.current) return;
    try {
      const query = libraryFreshQuery(queryForControls());
      setReferenceVersion(null); setPrepared(false); void read(query, []);
    } catch { setError("BAD_REQUEST"); }
  };
  const cancel = () => { generation.current += 1; inflight.current = false; client.cancel(); setLoading(false); setError("CANCELLED"); };
  const select: Reference = (resource, id, batch) => {
    if (inflight.current || page === null) return;
    const reference = libraryReferenceQuery(page, resource, id, batch ?? null);
    setReferenceVersion(reference.version);
    setForm({ ...initial(), resource: reference.resource, id: reference.filters.id ?? "", batch: reference.filters.batch?.toString() ?? "" }); setPrepared(true); setError(null);
  };
  const errorText = error === "AUTH_REQUIRED" ? t.auth : error === "INVALID_RESPONSE" ? t.invalid : error === "PAGE_CHANGED" ? t.libraryChanged : error === "LIMIT" ? t.libraryLimit : error === "BAD_REQUEST" ? t.libraryBadQuery : error === "DEADLINE" ? t.deadline : error === "CANCELLED" ? t.cancelled : t.failed;
  const field = (key: "q" | "id" | "batch" | "kind" | "evidence_quality" | "document" | "family" | "subfamily", label: string) => <label>{label}<input value={form[key]} dir="ltr" disabled={loading} onChange={e => setForm(previous => ({ ...previous, [key]: e.target.value }))} /></label>;
  return <section className="library-panel" aria-label={t.library}>
    <p className="subtle-note">{t.libraryMetadataOnly}</p>
    {referenceVersion !== null && <p className="library-reference-version">{t.libraryReferenceVersion}: <code>{referenceVersion}</code> · {t.libraryReferenceNote}</p>}
    <form className="library-controls" onSubmit={event => { event.preventDefault(); start(); }}>
      <div className="table-controls"><label>{t.libraryResource}<select value={form.resource} disabled={loading} onChange={event => setForm(previous => ({ ...initial(), resource: event.target.value === "methods" ? "methods" : "cards", q: previous.q }))}><option value="cards">{t.libraryCards}</option><option value="methods">{t.libraryMethods}</option></select></label>{field("q", t.librarySearch)}{field("id", t.libraryId)}<label>{t.libraryLimitLabel}<input type="number" min="1" max="128" step="1" value={limit} disabled={loading} onChange={event => setLimit(event.target.value)} /></label></div>
      <details className="library-filter-controls"><summary>{t.libraryCapturedFilters} · {t.libraryOptional}</summary><div className="table-controls">{field("kind", t.libraryKind)}<label>{t.libraryVerdict}<select value={form.verdict} disabled={loading} onChange={event => setForm(previous => ({ ...previous, verdict: event.target.value as LibraryVerdict | "" }))}><option value="">{t.all}</option>{LIBRARY_VERDICTS.map(verdict => <option key={verdict} value={verdict}>{verdict}</option>)}</select></label>{field("evidence_quality", t.libraryEvidence)}{form.resource === "cards" ? <>{field("batch", t.libraryBatch)}{field("document", t.libraryDocument)}</> : <>{field("family", t.libraryFamily)}{field("subfamily", t.librarySubfamily)}</>}</div></details>
      <div className="table-controls"><button type="submit" disabled={!available || loading}>{t.libraryRead}</button><button type="button" disabled={!available || loading} onClick={fresh}>{t.libraryFreshRead}</button>{loading && <button type="button" onClick={cancel}>{t.libraryCancel}</button>}
        <button type="button" disabled={!available || loading || !bound || history.length === 0} onClick={() => { const query = history.at(-1); if (query && page) void read(libraryHistoryQuery(page, query), history.slice(0, -1)); }}>{t.previous}</button>
        <button type="button" disabled={!available || loading || !bound || page?.next === null || page === null} onClick={() => { if (page?.next && current) void read(libraryQuery(page.resource, page.filters, current.limit, page.version, page.next.cursor), [...history, page.request]); }}>{t.libraryContinue}</button>
        <button type="button" disabled={!available || loading || !bound || page === null} onClick={() => { if (page && current) void read(libraryQuery(page.resource, page.filters, current.limit, page.version, page.request.cursor), history); }}>{t.libraryRetryPage}</button>
      </div>
    </form>
    <p className="library-read-status" role="status">{loading ? t.loading : error !== null ? errorText : prepared ? t.libraryPrepareReference : page === null ? t.libraryNotRead : t.librarySnapshot}</p>
    {page !== null && <LibrarySnapshotView page={page} locale={locale} unavailable={!available || error !== null} select={select} />}
  </section>;
}
