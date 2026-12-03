import { ACCOUNT_VENUES } from "./account";
import type { AccountVenue } from "./account";
import type { Locale } from "./i18n";

// Primary support pages verified 2026-12-02 by the owning source record:
// official-statement-link-sources.json SHA256 fdc6653250dc9f985a88804dd3005a0d653fcef5d1e1785cc753677599ba1477.
// These fixed help URLs never consume account facts, queries, cursors or credentials.
const GUIDES = {
  BINANCE: { label: "Binance", href: "https://www.binance.com/en/support/faq/detail/e12bc83ec9ba4e96a076d2b4a4419182" },
  BYBIT: { label: "Bybit", href: "https://www.bybit.com/en/help-center/article/How-to-Self-Export-Account-Data" },
  OKX: { label: "OKX", href: "https://www.okx.com/en-gb/help/how-do-i-download-my-statements" },
  KRAKEN: { label: "Kraken", href: "https://support.kraken.com/articles/208267878-how-to-export-your-account-history" },
} as const satisfies Readonly<Record<AccountVenue, { readonly label: string; readonly href: string }>>;

export function StatementLinks({ venue, locale }: { venue: AccountVenue | "all"; locale: Locale }) {
  const ar = locale === "ar";
  const selected = ACCOUNT_VENUES.filter(item => venue === "all" || item === venue);
  return <details className="source-reference">
    <summary>{ar ? "أدلة كشف الحساب الرسمية" : "Official account statement guides"}</summary>
    <p>{ar ? "أدلة المنصات لعرض سجل الحساب أو تصديره عبر مواقعها." : "Venue guides to viewing or exporting account records on their websites."}</p>
    <ul>{selected.map(item => <li key={item}><a href={GUIDES[item].href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">
      <bdi>{GUIDES[item].label}</bdi>{ar ? " — دليل كشف الحساب (يفتح نافذة جديدة)" : " — account statement guide (opens in a new window)"}
    </a></li>)}</ul>
  </details>;
}
