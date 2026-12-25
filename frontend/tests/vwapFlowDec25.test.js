const assert=require("assert");
const {analyzeVwapBands,rollingBandSeries}=require("../src/components/dashboard/vwapBands");
// Trending session 9:30 ET Dec 24 2026 = 14:30 UTC
const t0=Date.UTC(2026,11,24,14,30)/1000, bars=[];
for(let i=0;i<180;i++){const p=28000+i*2;bars.push({time:t0+i*60,open:p,high:p+3,low:p-3,close:p+1,volume:100});}
const r=analyzeVwapBands(bars,"MNQ");
assert(r.display_series.length>100,"per-candle display points");
const d=r.display_series, first=d[10], last=d[d.length-1];
assert(last.vwap-first.vwap>100,"band center flows up with candles, not static: "+first.vwap+"->"+last.vwap);
assert(last.upper1>first.upper1+100 && last.lower1>first.lower1+100,"green edges flow");
assert(last.upper2>first.upper2+100,"yellow edge flows");
// every point distinct time, ordered, green inside yellow
for(let i=1;i<d.length;i++)assert(d[i].time>d[i-1].time);
for(const s of d)assert(s.upper2>=s.upper1&&s.upper1>=s.vwap&&s.vwap>=s.lower1&&s.lower1>=s.lower2);
assert.strictEqual(r.can_place_orders,false);assert.strictEqual(r.execution,"NONE");
// downtrend flows down
const down=bars.map((b,i)=>({...b,open:29000-i*2,high:29003-i*2,low:28997-i*2,close:29001-i*2}));
const rd=rollingBandSeries(down,60);
assert(rd[rd.length-1].vwap<rd[10].vwap-100,"flows down too");
console.log("vwapFlowDec25 6/6 pass",first.vwap,"->",last.vwap);
