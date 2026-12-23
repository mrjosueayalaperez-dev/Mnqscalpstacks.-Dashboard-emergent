import { overlayForState } from '../chartOverlay';
import { agentStateCard } from '../agentStateCard';
const sig = { signal_id:'s1', side:'LONG', entry:27800, stop:27750, target:27900, setup_tier:'INNER', boundaries:{inner_high:27900,inner_low:27700,outer_high:28100,outer_low:27500} };
test('no invented TP1/TP2', () => {
  const o = overlayForState(sig, null);
  expect(o.levels.map(l=>l.key)).not.toContain('tp1');
  expect(o.levels.find(l=>l.key==='target').label).toContain('OFFICIAL');
});
test('validated TP drawn, filled replaces entry', () => {
  const o = overlayForState({...sig,tp1_validated:27850}, {open:true,signal_id:'s1',fill_price:27801});
  expect(o.levels.find(l=>l.key==='entry').price).toBe(27801);
  expect(o.levels.map(l=>l.key)).toContain('tp1');
});
test('closed removes stale overlay', () => {
  expect(overlayForState({...sig,status:'CLOSED'},null).staleRemoved).toBe(true);
});
test('agent card no fabrication', () => {
  expect(agentStateCard(null).available).toBe(false);
  expect(agentStateCard({id:'A5',status:'OK'}).tradePermission).toBe(false);
});
