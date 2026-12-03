import { Component, StrictMode } from "react";
import type { ErrorInfo, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./portal.css";

class DisplayBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(_error: Error, _info: ErrorInfo): void {
    // No private payload, account data or source text is sent to telemetry.
  }
  render() {
    return this.state.failed ? <main className="fatal-display" dir="rtl" lang="ar"><h1>تعذّر عرض البوابة</h1><p>أعد تحميل الصفحة. عند الطوارئ استخدم صفحة الصندوق الآمن أو تطبيق المنصة.</p></main> : this.props.children;
  }
}
const container = document.getElementById("portal-root");
if (container === null) throw new Error("PORTAL_ROOT_REQUIRED");
createRoot(container).render(<StrictMode><DisplayBoundary><App /></DisplayBoundary></StrictMode>);
