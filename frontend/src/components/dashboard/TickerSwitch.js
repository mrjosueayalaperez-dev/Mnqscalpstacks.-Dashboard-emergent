import React from "react";
import { TICKERS, normalizeTicker } from "./tickerSwitchLogic";

/** MNQ | ES ticker pill — placed right next to the blue Delta/Volume
 *  chart-mode button in the execution strip (founder Dec 23, 2026).
 *  Display switch only: paper execution remains MNQ. */
export const TickerSwitch = ({ ticker, onChange }) => {
  const current = normalizeTicker(ticker);
  return (
    <div className="flex items-center rounded-full border border-white/15 bg-white/5 p-0.5 shrink-0"
      role="group" aria-label="Switch ticker display MNQ or ES" data-testid="ticker-switch">
      {TICKERS.map((t) => (
        <button key={t} type="button" onClick={() => onChange && onChange(t)}
          aria-pressed={current === t} data-testid={`ticker-switch-${t.toLowerCase()}`}
          title={t === "ES" ? "ES display — proxy chart, no ES tape yet · paper stays MNQ" : "MNQ display — delayed tape · paper MNQ"}
          className={`h-7 px-2.5 rounded-full text-[0.65rem] font-black tracking-wider transition-colors ${
            current === t ? "bg-[#FF9500] text-black" : "text-zinc-400 hover:text-white"}`}>
          {t}
        </button>
      ))}
    </div>
  );
};
export default TickerSwitch;
