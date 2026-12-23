// Offline adapter: exact supplied snapshot -> existing XIII + XIV functions.
// No fetch, API, credentials, broker commands, fake clock or fallback timestamp.
'use strict';
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(process.argv[2]);
const {diagnosticReport}=require(path.join(root,'frontend/src/components/dashboard/phase13Reliability.js'));
const {evidencePacket}=require(path.join(root,'frontend/src/components/dashboard/phase14Evidence.js'));
const p=JSON.parse(fs.readFileSync(0,'utf8'));
const at=p?.evidenceCapture?.completedAt;
if(typeof at!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/.test(at)||!Number.isFinite(Date.parse(at)))throw Error('Explicit historical capture timestamp required');
const diagnostic=diagnosticReport(p,{now:Date.parse(at)});
const packet=evidencePacket(p);
if(Date.parse(packet.captureCompletedAt)!==Date.parse(at))throw Error('Capture timestamp mismatch');
process.stdout.write(JSON.stringify({diagnostic,packet}));
