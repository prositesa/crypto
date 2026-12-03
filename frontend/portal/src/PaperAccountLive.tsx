/** Mounted account view; the only stream supplies dirty DATA, never financial values. */
import { useEffect, useRef, useState } from "react";
import type { PortalReadClient } from "./api";
import type { Locale } from "./i18n";
import type { StreamPolicy } from "./stream";
import { PaperAccountPanel } from "./PaperAccountPanel";
import { PaperAccountController, paperScopeKey } from "./paper_account_live";
import type { PaperLiveState } from "./paper_account_live";
export interface PaperAccountLiveProps {
  readonly client: PortalReadClient;
  readonly locale: Locale;
  readonly available: boolean;
  readonly policy: StreamPolicy | null;
}
const initial = (): PaperLiveState => ({ scopes: [], selected: null, frame: null, history: null, status: "unavailable", error: null, automatic: false });
export function PaperAccountLive({ client, locale, available, policy }: PaperAccountLiveProps) {
  const owner = useRef<PaperAccountController | null>(null);
  const [state, setState] = useState<PaperLiveState>(initial);
  useEffect(() => {
    const controller = new PaperAccountController(client, policy, setState);
    owner.current = controller;
    controller.start();
    return () => { if (owner.current === controller) owner.current = null; controller.stop(); };
  }, [client, policy]);
  useEffect(() => { if (!available) owner.current?.suspend(); }, [available]);
  const ar = locale === "ar";
  return <div className="paper-account-live">
    <div className="card">
      <h2>{ar ? "نطاق حساب PAPER من المصدر" : "PAPER account source scope"}</h2>
      {policy === null && <p className="account-unknown" role="status">{ar ? "التحديث التلقائي غير متاح: سياسة اتصال الخادم المعتمدة غير موصولة. القراءة اليدوية تعرض نتيجة الطلب فقط." : "Automatic updates unavailable: qualified server connection policy is not bound. Manual reads show only their request result."}</p>}
      <div className="table-controls">
        <button type="button" disabled={!available || state.status === "loading"} onClick={() => { void owner.current?.discover(); }}>{ar ? "قراءة النطاقات المتاحة" : "Read available scopes"}</button>
        <label>{ar ? "النطاق الأصلي" : "Original scope"}<select disabled={!available || state.scopes.length === 0} value={state.selected === null ? "" : paperScopeKey(state.selected)} onChange={event => owner.current?.select(state.scopes.find(scope => paperScopeKey(scope) === event.currentTarget.value) ?? null)}>
          <option value="">{ar ? "اختر نطاقًا مقروءًا" : "Choose a returned scope"}</option>
          {state.scopes.map(scope => <option key={paperScopeKey(scope)} value={paperScopeKey(scope)}>{scope.venue_id} / {scope.segment}</option>)}
        </select></label>
      </div>
      {state.scopes.length === 0 && state.status === "unread" && <p className="empty">{ar ? "لم يُرجع المصدر نطاقات PAPER متاحة؛ لا يُفترض حساب أو رصيد." : "The source returned no available PAPER scopes. No account or balance is assumed."}</p>}
      {state.error !== null && <p className="message error" role="status"><bdi dir="ltr">{state.error}</bdi></p>}
    </div>
    <PaperAccountPanel frame={state.frame} history={state.history} locale={locale} status={available ? state.status : "disconnected"} {...(available && state.selected !== null ? { onRefresh: () => owner.current?.refresh() } : {})} />
  </div>;
}
