import React, { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { toast } from "sonner";
import { GraduationCap, RotateCcw, ShieldCheck } from "lucide-react";
import useMnqLive from "@/components/operator/useMnqLive";
import { TRAINING_MODE_URL, trainingCopy } from "@/components/dashboard/studentTrainingLogic";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const fmt = (v) =>
  typeof v === "number"
    ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "—";
const money = (v) =>
  typeof v === "number" ? `${v >= 0 ? "+" : "-"}$${Math.abs(v).toFixed(2)}` : "—";

/**
 * StudentTrainingPanel (PR B, Dec 19, 2026) — what a student sees
 * where the operator ExecutionPanel used to render for everyone.
 *
 * Isolated by construction: it talks only to /api/training/* (the
 * caller's own per-student ledger, keyed by their session). It has
 * no operator endpoint, no arm, no flatten-all, no kill-switch.
 * Training fills are simulated at the server price; 1 MNQ;
 * $369 planned-risk cap; $600 daily max loss.
 */
export default function StudentTrainingPanel({ chartMode = "standard", onChartMode }) {
  const { tick, connected } = useMnqLive();
  const [lang, setLang] = useState("en");
  const [acct, setAcct] = useState(null);
  const [ledger, setLedger] = useState([]);
  const [busy, setBusy] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const t = trainingCopy(lang);

  const refresh = useCallback(async () => {
    try {
      const [me, led] = await Promise.all([
        axios.get(`${API}/training/me`, { withCredentials: true }),
        axios.get(`${API}/training/ledger?limit=10`, { withCredentials: true }),
      ]);
      setAcct(me.data);
      setLedger(led.data.entries || []);
      setUnavailable(false);
    } catch (e) {
      setUnavailable(true);
    }
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 10000);
    return () => clearInterval(id);
  }, [refresh]);

  const act = async (path, body, okMsg) => {
    setBusy(true);
    try {
      const { data } = await axios.post(`${API}${path}`, body, { withCredentials: true });
      if (data.account) setAcct(data.account);
      toast.success(okMsg);
      await refresh();
    } catch (e) {
      toast.error(e.response?.data?.detail || t.unavailable);
    }
    setBusy(false);
  };

  const pos = acct?.position;
  const up = (tick?.change ?? 0) >= 0;

  return (
    <div
      className="col-span-1 md:col-span-4 lg:col-span-12 bg-[#0D0D0F] border border-[#d4af37]/30 rounded-sm p-3 space-y-3"
      data-testid="student-training-panel"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <GraduationCap className="w-4 h-4 text-[#d4af37]" />
            <span className="text-xs font-black tracking-wider text-white">{t.title}</span>
            <span className="flex items-center gap-1 text-[0.55rem] font-black px-1.5 py-0.5 rounded-sm border border-[#d4af37]/40 text-[#d4af37]">
              <ShieldCheck className="w-3 h-3" /> {t.badge}
            </span>
          </div>
          <p className="text-[0.65rem] text-zinc-400 mt-1 max-w-2xl">{t.isolated}</p>
          <p className="text-[0.6rem] font-mono text-zinc-500 mt-0.5">{t.limits}</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-sm overflow-hidden border border-white/15" role="group" aria-label="Language">
            {["en", "es"].map((code) => (
              <button
                key={code}
                onClick={() => setLang(code)}
                aria-pressed={lang === code}
                className={`px-2 py-1 text-[0.6rem] font-black ${lang === code ? "bg-[#d4af37] text-black" : "text-zinc-400"}`}
                data-testid={`training-lang-${code}`}
              >
                {code.toUpperCase()}
              </button>
            ))}
          </div>
          <div className="text-right">
            <div className="flex items-center gap-1.5 justify-end">
              <span className="text-[0.55rem] uppercase tracking-[0.2em] text-zinc-500">MNQ</span>
              <span className={`w-1.5 h-1.5 rounded-full ${connected ? "bg-[#34C759] animate-pulse" : "bg-[#FF3B30]"}`} />
            </div>
            <span className={`font-mono font-black text-2xl ${up ? "text-[#34C759]" : "text-[#FF3B30]"}`} data-testid="training-live-price">
              {fmt(tick?.price)}
            </span>
          </div>
        </div>
      </div>

      {unavailable && (
        <p className="text-xs text-amber-300 border border-amber-300/30 bg-amber-300/5 rounded-sm px-3 py-2" data-testid="training-unavailable">
          {t.unavailable}
        </p>
      )}

      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[0.65rem] font-mono text-zinc-400">
        <span data-testid="training-position">
          {pos?.side
            ? `${pos.side} ${pos.qty} MNQ @ ${fmt(pos.avg_entry)} · SL ${fmt(pos.sl_price)} · TP ${fmt(pos.tp_price)} · ${money(pos.unrealized_pnl)}`
            : t.flat}
        </span>
        <span data-testid="training-daily-pnl">
          {t.daily}: <span className={acct && acct.daily_pnl < 0 ? "text-[#FF3B30] font-bold" : "text-[#34C759] font-bold"}>{money(acct?.daily_pnl)}</span>
          {" "}· {acct?.daily_trades ?? 0} {t.trades}
        </span>
      </div>

      {acct?.locked_out && (
        <p className="text-xs text-[#FF3B30] border border-[#FF3B30]/40 bg-[#FF3B30]/5 rounded-sm px-3 py-2" data-testid="training-locked">
          {t.locked}
        </p>
      )}

      <div className="grid grid-cols-2 gap-2">
        <button
          onClick={() => act("/training/order", { action: "BUY", qty: 1 }, `TRAINING · LONG 1 MNQ`)}
          disabled={busy || unavailable || !!pos?.side || acct?.locked_out}
          className="py-3 bg-[#34C759] hover:bg-[#2DB84E] text-black text-xs font-black tracking-wider rounded-sm transition-colors disabled:opacity-40"
          data-testid="training-buy-btn"
        >
          {t.buy}
        </button>
        <button
          onClick={() => act("/training/order", { action: "SELL", qty: 1 }, `TRAINING · SHORT 1 MNQ`)}
          disabled={busy || unavailable || !!pos?.side || acct?.locked_out}
          className="py-3 bg-[#FF3B30] hover:bg-[#E0352B] text-white text-xs font-black tracking-wider rounded-sm transition-colors disabled:opacity-40"
          data-testid="training-sell-btn"
        >
          {t.sell}
        </button>
      </div>
      <div className="flex gap-2">
        <button
          onClick={() => act("/training/order", { action: "CLOSE", qty: 1 }, "TRAINING · position closed")}
          disabled={busy || unavailable || !pos?.side}
          className="flex-1 py-2 bg-white/5 hover:bg-white/10 border border-white/15 text-zinc-200 text-xs font-black rounded-sm transition-colors disabled:opacity-40"
          data-testid="training-close-btn"
        >
          {t.close}
        </button>
        <button
          onClick={() => act("/training/reset", {}, "TRAINING · session reset")}
          disabled={busy || unavailable || !!pos?.side}
          className="flex-1 flex items-center justify-center gap-1 py-2 bg-white/5 hover:bg-white/10 border border-white/15 text-zinc-400 text-xs font-black rounded-sm transition-colors disabled:opacity-40"
          data-testid="training-reset-btn"
        >
          <RotateCcw className="w-3.5 h-3.5" /> {t.reset}
        </button>
      </div>

      <div data-testid="training-ledger">
        <p className="text-[0.6rem] font-black tracking-widest text-zinc-500">{t.ledger}</p>
        {ledger.length === 0 ? (
          <p className="text-[0.65rem] text-zinc-500 mt-1">{t.ledgerEmpty}</p>
        ) : (
          <ul className="mt-1 space-y-0.5">
            {ledger.map((row) => (
              <li key={row.id} className="flex flex-wrap gap-x-3 text-[0.6rem] font-mono text-zinc-400">
                <span className="text-zinc-300 font-bold">{row.action}</span>
                {typeof row.fill_price === "number" && <span>@ {fmt(row.fill_price)}</span>}
                {typeof row.exit_pnl === "number" && (
                  <span className={row.exit_pnl < 0 ? "text-[#FF3B30]" : "text-[#34C759]"}>{money(row.exit_pnl)}</span>
                )}
                <span>{row.ts ? new Date(row.ts).toLocaleString() : ""}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <a
        href={TRAINING_MODE_URL}
        target="_blank"
        rel="noreferrer"
        className="flex flex-wrap items-center justify-between gap-2 border border-[#007AFF]/40 bg-[#007AFF]/5 hover:bg-[#007AFF]/10 rounded-sm px-3 py-2 transition-colors"
        data-testid="training-mode-cta"
      >
        <span>
          <span className="block text-xs font-black text-white">{t.ctaTitle}</span>
          <span className="block text-[0.65rem] text-zinc-400">{t.ctaBody}</span>
        </span>
        <span className="text-[0.65rem] font-black text-[#007AFF] whitespace-nowrap">{t.ctaButton}</span>
      </a>
    </div>
  );
}
