import * as Sentry from "@sentry/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";

// Error monitoring (D66). Only when VITE_SENTRY_DSN is set. @sentry/react v11 collects personal data by
// default, so every category is switched off explicitly: no user info/IP, cookies, headers, bodies (photos,
// voice, typed text), query strings (village searches) or stack variables.
const dsn = import.meta.env.VITE_SENTRY_DSN as string | undefined;
if (dsn) {
  Sentry.init({
    dsn,
    environment: (import.meta.env.VITE_SENTRY_ENVIRONMENT as string | undefined) ?? import.meta.env.MODE,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: { request: false, response: false },
      httpBodies: [],
      urlQueryParams: false,
      genAI: { inputs: false, outputs: false },
      stackFrameVariables: false,
    },
    beforeSend(event) {
      if (event.request?.url) event.request.url = event.request.url.split("?")[0];
      delete event.user;
      return event;
    },
  });
}

function Crashed() {
  return (
    <div className="p-6 text-center">
      <p className="text-lg font-semibold">ಏನೋ ತಪ್ಪಾಯಿತು · Something went wrong</p>
      <button className="mt-4 min-h-11 rounded-xl bg-stone-900 px-4 text-white" onClick={() => location.reload()}>
        ↻
      </button>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Sentry.ErrorBoundary fallback={<Crashed />}>
      <App />
    </Sentry.ErrorBoundary>
  </StrictMode>,
);
