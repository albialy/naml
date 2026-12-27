import { apiClient } from "./client";
import { useAuthStore } from "../store/authStore";

// Keep an uncertain submission's key across retry/reload without storing message text.
export async function postTask(body: unknown) {
  let zone: string | undefined
  try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone } catch {}
  body = {...(body as object), client_timezone:zone, utc_offset_minutes:-new Date().getTimezoneOffset()}
  const bytes = new TextEncoder().encode(JSON.stringify(body));
  const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), b => b.toString(16).padStart(2, "0")).join("");
  const storageKey = "naml-pending-requests:" + useAuthStore.getState().user?.id;
  type Entry = { key: string; expires: number };
  const read = (): Record<string, Entry> => {
    try { return Object.fromEntries(Object.entries(JSON.parse(sessionStorage.getItem(storageKey) || "{}") as Record<string,Entry>).filter(([, v]) => v.expires > Date.now())); }
    catch { return {}; }
  };
  const save = (entries: Record<string,Entry>) => { try { sessionStorage.setItem(storageKey, JSON.stringify(Object.fromEntries(Object.entries(entries).slice(-32)))); } catch {} };
  const entries = read();
  const entry = entries[digest] || { key: crypto.randomUUID(), expires: Date.now() + 86_400_000 };
  save({...entries, [digest]:entry});
  const clear = () => { const current = read(); delete current[digest]; save(current); };
  try {
    const result = await apiClient.post("/task", body, {headers:{"Idempotency-Key":entry.key}});
    clear();
    return result;
  } catch (error: any) {
    // Timeout/network/5xx can mean the server accepted the job but the reply was lost.
    if (error.response?.status >= 400 && error.response?.status < 500) clear();
    throw error;
  }
}
