import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import OpportunityCenterV5 from "./OpportunityCenterV5";
import CoordinatedIntelligencePanel from "./CoordinatedIntelligencePanel";
import Phase6BriefingPanel from "./Phase6BriefingPanel";
import IntelligenceCorePanel from "./IntelligenceCorePanel";
import ResearchLabPanel from "./ResearchLabPanel";
import MissionControlPanel from "./MissionControlPanel";
import ScenarioEnginePanel from "./ScenarioEnginePanel";
import ChartTeachPanel from "./ChartTeachPanel";
import LivingIntelligencePanel from "./LivingIntelligencePanel";
import Phase12OptimizationPanel from "./Phase12OptimizationPanel";
import Phase17UnifiedOpsPanel from "./Phase17UnifiedOpsPanel";
import Phase19CertificationPanel from "./Phase19CertificationPanel";
import Phase15ReplayPanel from "./Phase15ReplayPanel";
import Phase16KnowledgePanel from "./Phase16KnowledgePanel";
import Phase13ReliabilityPanel from "./Phase13ReliabilityPanel";
import Phase14EvidencePanel from "./Phase14EvidencePanel";
import DualAvatarPnlPanel from "./DualAvatarPnlPanel";
import TradeMarkersPanel from "./TradeMarkersPanel";
const { diagnosticReport } = require("./phase13Reliability");
const { captureEvidenceCycle, evidencePacket } = require("./phase14Evidence");

const { journalEntries, overnightFromJournal, agentReportsFrom, feedFrom,
  coordinatedProps, decisionCenter, acceptanceStatus } = require("./phase11Integration");
import { ENFORCER_AVATAR_SRC } from "./enforcerAvatar";
import { TEACHER_AVATAR_SRC } from "./teacherRoles";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * Phase XI — Integrated Super Intelligence Command Center (Dec 23, 2026).
 * Wires the already-built panels (V5 Opportunity, Coordinated Intelligence,
 * Phase VI Briefing, Intelligence Core, Research Lab, Mission Control,
 * Scenario Engine, Chart TEACH, Living Intelligence) into Dashboard.js and
 * feeds them live backend evidence: operator/state, agent-context,
 * agent-reports, paper-bridge/journal, deployment, paper-bridge/status.
 * Every source is failure-isolated; a missing source leaves the panel on
 * its honest NO_*_SUPPLIED / UNVERIFIABLE default — nothing is fabricated,
 * delayed/proxy data is never labeled real-time CME, forecasts are not
 * signals, and no panel can place orders or modify risk. Paper only:
 * 1 MNQ, $369/trade, -$600 daily. Living Intelligence opens on click only
 * (floating overlay; charts stay visible), one speaker at a time.
 */
export default function Phase11CommandCenter() {
  const [lang, setLang] = useState(
    () => localStorage.getItem("phase11_lang") || "en"
  );
  const [payload, setPayload] = useState(null);
  const latestRequest = useRef(0);
  const [diagnosticClock, setDiagnosticClock] = useState(Date.now);
  const [living, setLiving] = useState(null); // 'enforcer' | 'teacher' | null
  const es = lang === "es";

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    const get = (path) =>
      axios.get(`${API}${path}`, { withCredentials: true, timeout: 20000 })
        .then((r) => r.data);
    const next = await captureEvidenceCycle(get);
    if (requestId === latestRequest.current) {
      setDiagnosticClock(Date.now());
      setPayload(next);
    }
  }, []);

  useEffect(() => {
    load();
    // A previous request must not update a newer refresh or an unmounted panel.
    return () => { latestRequest.current += 1; };
  }, [load]);

  // Re-evaluate the age of cached evidence without another network request.
  useEffect(() => {
    const timer = setInterval(() => setDiagnosticClock(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);

  const pickLang = (code) => {
    setLang(code);
    localStorage.setItem("phase11_lang", code);
  };

  const entries = journalEntries(payload);
  const overnight = overnightFromJournal(entries);
  const reports = agentReportsFrom(payload);
  const feed = feedFrom(payload);
  const center = decisionCenter(payload, lang);
  const coordinated = coordinatedProps(payload);
  const evidence = evidencePacket(payload);
  const diagnostic = diagnosticReport(payload, { now: diagnosticClock });
  const date = new Date().toISOString().slice(0, 10);

  return (
    <section
      data-testid="phase11-command-center"
      className="rounded-xl border border-cyan-500/30 bg-[#0D1117] p-4 text-white"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-bold tracking-wide">
            {es ? "Fase XI — Centro de Comando de Superinteligencia Integrada"
                : "Phase XI — Integrated Super Intelligence Command Center"}
          </h2>
          <p className="text-xs text-white/60">
            {es ? "Evidencia en vivo del backend · solo paper · $369 / -$600 · sin autoridad de órdenes"
                : "Live backend evidence · paper only · $369 / -$600 · no order authority"}
          </p>
          <p className="text-[11px] text-cyan-300 mt-1" data-testid="phase11-status">
            {payload
              ? `${es ? "Diario observado" : "Journal observed"}: ${center.journalEntries}` +
                `${center.journalTotal !== null ? `/${center.journalTotal}` : ""}` +
                `${center.journalCoverage === "BOUNDED_TAIL" ? (es ? " (cola acotada)" : " (bounded tail)") : ""} · ` +
                `${es ? "Ejecuciones" : "Executions"}: ${center.executions} · ` +
                `${es ? "Salidas" : "Exits"}: ${center.exits} · ` +
                `Sim101: ${typeof center.sim101 === "string" ? center.sim101
                  : `compiled=${center.sim101.compiled} connected=${center.sim101.connected}`}`
              : (es ? "Cargando evidencia…" : "Loading evidence…")}
          </p>
        </div>
        <div className="flex gap-1">
          {["en", "es"].map((c) => (
            <button key={c} onClick={() => pickLang(c)}
              className={`px-2 py-1 rounded text-xs border ${lang === c ? "bg-cyan-500 text-black" : "border-white/20 text-white/70"}`}>
              {c.toUpperCase()}
            </button>
          ))}
          <button onClick={load}
            className="px-2 py-1 rounded text-xs border border-white/20 text-white/80">
            {es ? "Actualizar" : "Refresh"}
          </button>
        </div>
      </div>

      {/* Living Intelligence: click-to-open floating overlay, charts visible */}
      <div className="flex gap-2 mt-3">
        {["enforcer", "teacher"].map((c) => (
          <button key={c} data-testid={`phase11-open-${c}`}
            onClick={() => setLiving(living === c ? null : c)}
            className="px-3 py-1.5 rounded text-xs font-bold border border-cyan-500/40 text-cyan-200">
            {c === "enforcer" ? "Enforcer" : (es ? "Maestro" : "Teacher")}
          </button>
        ))}
      </div>
      {living && (
        <LivingIntelligencePanel key={living} character={living} lang={lang}
          portraitSrc={living === "teacher" ? TEACHER_AVATAR_SRC : ENFORCER_AVATAR_SRC} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-4">
        <OpportunityCenterV5 dailyPnl={center.dailyPnl} lang={lang} />
        <ScenarioEnginePanel feed={feed} lang={lang} />
        <CoordinatedIntelligencePanel
          journalEvents={coordinated.journalEvents}
          agentReports={coordinated.agentReports}
          feed={coordinated.feed} lang={lang} />
        <MissionControlPanel feed={feed} lang={lang} diagnostic={diagnostic} />
        <Phase13ReliabilityPanel report={diagnostic} lang={lang} />
        <Phase6BriefingPanel
          overnight={overnight} agentReports={reports} feed={feed} date={date} lang={lang} />
        <IntelligenceCorePanel
          overnight={overnight} feed={feed} date={date} lang={lang} />
        <ResearchLabPanel feed={feed} lang={lang} />
        <ChartTeachPanel agents={reports} connected={Boolean(payload && payload.agentContext)} />
        <Phase12OptimizationPanel feed={feed} lang={lang} agentReports={reports}
          findings={evidence.participants} timings={evidence.successfulTimings}
          timingScope="CLIENT_GET_ROUND_TRIP" />
        <Phase14EvidencePanel packet={evidence} lang={lang} />
        <Phase17UnifiedOpsPanel feed={feed} lang={lang} agentReports={reports} />
        <Phase19CertificationPanel lang={lang} />
        <DualAvatarPnlPanel lang={lang} journalEntries={entries} />
        <TradeMarkersPanel lang={lang} journalEntries={entries} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-4">
        <Phase15ReplayPanel lang={lang} />
        <Phase16KnowledgePanel lang={lang} />
      </div>

      {/* Founder Decision Center */}
      <div className="mt-4" data-testid="phase11-decision-center">
        <h3 className="text-sm font-semibold text-cyan-200">
          {es ? "Centro de Decisiones del Fundador" : "Founder Decision Center"}
        </h3>
        <ul className="text-xs mt-1 space-y-0.5 text-white/70">
          {center.pendingDecisions.map((d) => <li key={d}>• {d}</li>)}
        </ul>
        <details className="mt-2">
          <summary className="text-xs text-white/60 cursor-pointer">
            {es ? "Aceptación Fase XI (15 escenarios, estados honestos)"
                : "Phase XI acceptance (15 scenarios, honest states)"}
          </summary>
          <ul className="text-[11px] mt-1 space-y-0.5 text-white/60">
            {acceptanceStatus().map((a) => (
              <li key={a.id}>{a.id}. {a.item} — {a.status}</li>
            ))}
          </ul>
        </details>
        <p className="text-[11px] text-white/40 mt-2">
          {es ? "Protect first. Performance second. Knowledge Is the Legacy. Validación Zelator pendiente — no validado."
              : "Protect first. Performance second. Knowledge Is the Legacy. Zelator validation pending — not validated."}
        </p>
      </div>
    </section>
  );
}
