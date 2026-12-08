import { onCLS, onINP, onLCP, onTTFB, type Metric } from "web-vitals";
import { useAuthStore } from "../store/authStore";

// Explicit build-time opt-in; sampled measurements contain no text or resource URLs.
export function startRum() {
  if (Math.random() > 0.1) return;
  const send = (metric: Metric) => {
    const token = useAuthStore.getState().token;
    if (!token) return;
    const route = location.pathname.split("/")[1] || "home";
    const known = ["home", "conversation", "history", "projects", "simulation", "browser", "settings", "admin"];
    void fetch("/api/telemetry/vitals", {
      method: "POST", keepalive: true,
      headers: {"Content-Type":"application/json", Authorization: "Bearer " + token},
      body: JSON.stringify({name:metric.name, value:metric.value, route:known.includes(route) ? route : "other"}),
    }).catch(() => {});
  };
  onCLS(send); onINP(send); onLCP(send); onTTFB(send);
}
