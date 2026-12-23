import { normalizeTicker, toggleTicker, tickerDisplay } from "../tickerSwitchLogic";
test("ticker switch MNQ ES honest display", () => {
  expect(normalizeTicker("ES")).toBe("ES");
  expect(normalizeTicker("NQ")).toBe("MNQ");
  expect(toggleTicker("MNQ")).toBe("ES");
  expect(toggleTicker("ES")).toBe("MNQ");
  const mnq = tickerDisplay("MNQ", { price: 27800, change: 10, change_percent: 0.1, day_high: 27900, day_low: 27700 });
  expect(mnq.price).toBe(27800); expect(mnq.executionSymbol).toBe("MNQ");
  const es = tickerDisplay("ES", { price: 27800 });
  expect(es.price).toBeNull(); // never relabel MNQ numbers as ES
  expect(es.status).toBe("AWAITING FEED");
  expect(es.feed).toMatch(/proxy/); expect(es.executionSymbol).toBe("MNQ");
});
