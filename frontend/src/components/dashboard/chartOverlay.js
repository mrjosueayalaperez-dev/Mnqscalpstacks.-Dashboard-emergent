// Strategy B chart overlay levels (Dec 22, 2026). Pure logic.
// TP1/TP2 drawn ONLY when strategy supplied validated values — never invented
// offsets. Proposed vs filled distinguished; closed removes live overlays.
export function buildOverlayLevels(signal, position) {
  if (!signal) return [];
  const filled = position && position.open && position.signal_id === signal.signal_id;
  const status = filled ? 'FILLED' : (signal.status || 'PROPOSED');
  const levels = [];
  const add = (key, label, price, kind) => {
    if (typeof price === 'number') levels.push({ key, label: `${label} ${price.toFixed(2)}`, price, kind, status, signal_id: signal.signal_id, tier: signal.setup_tier || null });
  };
  add('entry', filled ? 'ENTRY FILL' : 'ENTRY', filled ? position.fill_price : signal.entry, 'entry');
  add('stop', 'STOP LOSS', signal.stop, 'stop');
  add('target', 'TARGET (OFFICIAL)', signal.target, 'target');
  add('tp1', 'TP1 ANALYTICAL', signal.tp1_validated, 'tp');
  add('tp2', 'TP2 ANALYTICAL', signal.tp2_validated, 'tp');
  if (signal.boundaries) {
    add('inner_high', 'INNER HIGH', signal.boundaries.inner_high, 'inner');
    add('inner_low', 'INNER LOW', signal.boundaries.inner_low, 'inner');
    add('outer_high', 'OUTER HIGH', signal.boundaries.outer_high, 'outer');
    add('outer_low', 'OUTER LOW', signal.boundaries.outer_low, 'outer');
  }
  return levels;
}
export function overlayForState(signal, position) {
  if (!signal || ['CLOSED', 'REJECTED', 'EXPIRED'].includes(signal.status)) {
    return { levels: [], staleRemoved: true, status: signal ? signal.status : 'NONE' };
  }
  return { levels: buildOverlayLevels(signal, position), staleRemoved: false,
    direction: signal.side || null, signal_id: signal.signal_id,
    tier: signal.setup_tier || null, timestamp: signal.timestamp || null };
}
