import "@fontsource/tajawal/400.css";
import "@fontsource/tajawal/500.css";
import "@fontsource/tajawal/700.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

if (import.meta.env.VITE_RUM_ENABLED === "true") {
  const start = () => { void import("./lib/rum").then(m => m.startRum()); };
  if ("requestIdleCallback" in window) window.requestIdleCallback(start);
  else setTimeout(start, 2000);
}
