import React, { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { alertTitle, alertBody, newAlerts } from "./signalAlerts";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const SEEN_KEY = "mq_signal_alerts_seen_seq_v1";

/** Visible paper signal feed + browser notifications (Dec 24, 2026).
 * Founder: trades execute but no signals reach him. Polls the
 * journal-derived alert endpoint; new EXECUTION/EXIT/BLOCKED alerts
 * toast in-dashboard and, with his permission, fire a browser
 * notification (phone/desktop while dashboard/APK is open).
 * Paper only — this panel cannot place orders. */
export default function SignalAlertsPanel() {
  const [data, setData] = useState(null);
  const [lang, setLang] = useState("en");
  const [perm, setPerm] = useState(
    typeof Notification !== "undefined" ? Notification.permission : "unsupported");
  const first = useRef(true);

  useEffect(() => {
    let alive = true;
    let inFlight = false; // never stack polls on a saturated backend
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const r = await fetch(`${API}/paper-bridge/signal-alerts?limit=30`);
        if (!r.ok) return;
        const d = await r.json();
        if (!alive) return;
        setData(d);
        const seen = Number(localStorage.getItem(SEEN_KEY) || 0);
        const fresh = newAlerts(d.alerts, seen);
        if (!first.current) {
          fresh.forEach((a) => {
            toast(`${alertTitle(a, lang)} — ${alertBody(a, lang)}`);
            if (typeof Notification !== "undefined" &&
                Notification.permission === "granted") {
              new Notification(alertTitle(a, lang), { body: alertBody(a, lang) });
            }
          });
        }
        first.current = false;
        const maxSeq = Math.max(seen, ...(d.alerts || []).map((a) => a.seq || 0));
        localStorage.setItem(SEEN_KEY, String(maxSeq));
      } catch (e) { /* failure-isolated: dashboard continues */ }
      finally { inFlight = false; }
    };
    poll();
    const id = setInterval(poll, 30000);
    return () => { alive = false; clearInterval(id); };
  }, [lang]);

  const t = lang === "es"
    ? { title: "SEÑALES PAPER", enable: "Activar notificaciones",
        empty: "Sin señales todavía — entradas, salidas y bloqueadas aparecerán aquí.",
        routine: "rechazos rutinarios no alertados" }
    : { title: "PAPER SIGNALS", enable: "Enable notifications",
        empty: "No signals yet — entries, exits and blocked setups appear here.",
        routine: "routine rejections not alerted" };

  return (
    <div className="border border-white/10 bg-black/40 p-3 text-white">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <div className="flex gap-2">
          {perm === "default" && (
            <button className="text-xs underline" onClick={async () =>
              setPerm(await Notification.requestPermission())}>{t.enable}</button>)}
          <button className="text-xs underline"
            onClick={() => setLang(lang === "en" ? "es" : "en")}>
            {lang === "en" ? "ES" : "EN"}</button>
        </div>
      </div>
      {data && (
        <p className="mt-1 text-[0.65rem] text-zinc-400">
          {lang === "es" ? data.discord_note_es : data.discord_note_en}
          {" · "}{data.routine_rejections_not_alerted} {t.routine}
        </p>)}
      <ul className="mt-2 space-y-1 text-xs">
        {(data?.alerts || []).slice(0, 10).map((a) => (
          <li key={a.id} className="border-l-2 border-emerald-500 pl-2">
            <b>{alertTitle(a, lang)}</b> — {alertBody(a, lang)}
            <span className="text-zinc-500"> · {a.ts}</span>
          </li>))}
        {data && !data.alerts.length && <li className="text-zinc-400">{t.empty}</li>}
      </ul>
    </div>
  );
}
