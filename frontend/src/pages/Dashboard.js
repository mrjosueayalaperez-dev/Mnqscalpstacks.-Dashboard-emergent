import React, { useState, useEffect, useCallback } from "react";
import axios from "axios";
import { Toaster, toast } from "sonner";
import SignalDashboard from "@/components/SignalDashboard";
import SafetySentinel from "@/components/SafetySentinel";
import HydroPilot from "@/components/HydroPilot";
import DualGate from "@/components/DualGate";
import SimulationTemple from "@/components/SimulationTemple";
import PerformanceEngine from "@/components/PerformanceEngine";
import KnowledgeVault from "@/components/KnowledgeVault";
import ExecutionHub from "@/components/ExecutionHub";
import AutoSignalEngine from "@/components/AutoSignalEngine";
import { FreemiumGate, AdBanner } from "@/components/FreemiumGate";
import { TradingViewPanel, MarketSidebar } from "@/components/PromoModules";
import LiveTerminalChart from "@/components/LiveTerminalChart";
import { Header } from "@/components/dashboard/Header";
import ExecutionPanel from "@/components/dashboard/ExecutionPanel";
import StudentTrainingPanel from "@/components/dashboard/StudentTrainingPanel";
import { isOperator, TRAINING_MODE_URL } from "@/components/dashboard/studentTrainingLogic";
import { useAuth } from "@/context/AuthContext";
import { MNQTracker } from "@/components/dashboard/MNQTracker";
import { Checklist } from "@/components/dashboard/Checklist";
import { AIAnalysis } from "@/components/dashboard/AIAnalysis";
import { PositionCalculator } from "@/components/dashboard/PositionCalculator";
import { ApexPnlJournal } from "@/components/dashboard/ApexPnlJournal";
import { AlertsPanel } from "@/components/dashboard/AlertsPanel";
import { MoreTools, BottomNav, SideRail, RiskDisclaimer } from "@/components/dashboard/MobileShell";
import { ReferralCard } from "@/components/ReferralCard";
import { CopilotChat } from "@/components/CopilotChat";
import OrderFlowChart from "@/components/dashboard/OrderFlowChart";
import DomPanel from "@/components/dashboard/DomPanel";
import FreeBanner from "@/components/dashboard/FreeBanner";
import AgentContextPanel from "@/components/dashboard/AgentContextPanel";
import TraderIntelligence from "@/components/dashboard/TraderIntelligence";
import ConnectOversight from "@/components/dashboard/ConnectOversight";
import ExternalAiIntegration from "@/components/dashboard/ExternalAiIntegration";
import Phase11CommandCenter from "@/components/dashboard/Phase11CommandCenter";
import SignalAlertsPanel from "@/components/dashboard/SignalAlertsPanel";
import OrbZonePanel from "@/components/dashboard/OrbZonePanel";
import MeanReversionPanel from "@/components/dashboard/MeanReversionPanel";
import HyperscalpPanel from "@/components/dashboard/HyperscalpPanel";
import IntelligenceChartPanel from "@/components/dashboard/IntelligenceChartPanel";
import RegimeDirectorPanel from "@/components/dashboard/RegimeDirectorPanel";
import MarketRegimePanel from "@/components/dashboard/MarketRegimePanel";
import AIScientistPanel from "@/components/dashboard/AIScientistPanel";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TOAST_OPTIONS = {
  style: {
    background: "#121212",
    border: "1px solid rgba(255,255,255,0.1)",
    color: "#fff",
  },
};

export default function Dashboard() {
  const { user } = useAuth();
  const operator = isOperator(user);
  const [mnqData, setMnqData] = useState(null);
  const [checklist, setChecklist] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [aiResult, setAiResult] = useState(null);
  const [lastUpdate, setLastUpdate] = useState(null);
  const [loading, setLoading] = useState({ mnq: false, ai: false });
  const [safeMode, setSafeMode] = useState(true);
  const [chartMode, setChartMode] = useState("standard");

  // Fetch functions
  const fetchMNQData = useCallback(async () => {
    setLoading((l) => ({ ...l, mnq: true }));
    try {
      const res = await axios.get(`${API}/futures/mnq`);
      setMnqData(res.data && typeof res.data === "object" ? res.data : null);
    } catch (e) {
      console.error("Error fetching MNQ:", e);
    }
    setLoading((l) => ({ ...l, mnq: false }));
  }, []);

  const fetchChecklist = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/checklist`, { withCredentials: true });
      setChecklist(Array.isArray(res.data) ? res.data : []);
    } catch (e) {
      console.error("Error fetching checklist:", e);
    }
  }, []);

  const fetchAlerts = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/alerts`);
      setAlerts(Array.isArray(res.data) ? res.data : []);
    } catch (e) {
      console.error("Error fetching alerts:", e);
    }
  }, []);

  const seedData = useCallback(async () => {
    try {
      await axios.post(`${API}/seed`);
      await fetchChecklist();
      toast.success("Data initialized!");
    } catch (e) {
      console.error("Error seeding:", e);
    }
  }, [fetchChecklist]);

  // Initial load + 30s auto-refresh
  useEffect(() => {
    const init = async () => {
      await Promise.all([fetchMNQData(), fetchChecklist(), fetchAlerts()]);
      setLastUpdate(new Date().toLocaleTimeString());
    };
    init();

    const interval = setInterval(() => {
      fetchMNQData();
      setLastUpdate(new Date().toLocaleTimeString());
    }, 30000);

    return () => clearInterval(interval);
  }, [fetchMNQData, fetchChecklist, fetchAlerts]);

  // Seed defaults when fresh database
  useEffect(() => {
    if (checklist.length === 0) {
      seedData();
    }
  }, [checklist.length, seedData]);

  // Action handlers
  const handleRefreshAll = async () => {
    await Promise.all([fetchMNQData(), fetchChecklist(), fetchAlerts()]);
    setLastUpdate(new Date().toLocaleTimeString());
    toast.success("Data refreshed!");
  };

  const handleToggleChecklist = async (id, completed) => {
    try {
      await axios.patch(`${API}/checklist/${id}?completed=${completed}`, null, { withCredentials: true });
      setChecklist((items) =>
        items.map((item) => (item.id === id ? { ...item, completed } : item))
      );
    } catch (e) {
      console.error("Error toggling:", e);
    }
  };

  const handleResetChecklist = async () => {
    try {
      await axios.post(`${API}/checklist/reset`, null, { withCredentials: true });
      await fetchChecklist();
      toast.success("Checklist reset");
    } catch (e) {
      console.error("Error resetting:", e);
    }
  };

  const handleAddChecklist = async (item) => {
    try {
      await axios.post(`${API}/checklist`, item, { withCredentials: true });
      await fetchChecklist();
    } catch (e) {
      console.error("Error adding checklist:", e);
    }
  };

  const handleAddAlert = async (alert) => {
    try {
      await axios.post(`${API}/alerts`, alert);
      await fetchAlerts();
      toast.success(`Alert set for ${alert.symbol}`);
    } catch (e) {
      console.error("Error adding alert:", e);
      toast.error("Failed to add alert");
    }
  };

  const handleDeleteAlert = async (id) => {
    try {
      await axios.delete(`${API}/alerts/${id}`);
      await fetchAlerts();
    } catch (e) {
      console.error("Error deleting alert:", e);
    }
  };

  const handleAIAnalyze = async (symbol, type) => {
    setLoading((l) => ({ ...l, ai: true }));
    setAiResult(null);
    try {
      const res = await axios.post(`${API}/ai/analyze`, { symbol, analysis_type: type });
      setAiResult(res.data);
    } catch (e) {
      console.error("Error analyzing:", e);
      toast.error("AI analysis failed");
    }
    setLoading((l) => ({ ...l, ai: false }));
  };

  return (
    <div className="min-h-screen bg-[#0A0A0A]" data-testid="trading-app">
      <Toaster
        position="bottom-center"
        toastOptions={TOAST_OPTIONS}
      />
      <Header onRefresh={handleRefreshAll} lastUpdate={lastUpdate} />

      <div className="lg:flex">
      <SideRail />
      <main className="flex-1 min-w-0 p-3 md:p-4">
        <div className="grid grid-cols-1 md:grid-cols-4 lg:grid-cols-12 gap-3 md:gap-4">
          {/* ROW -2: FREE vs $30,000 BANNER — top of the landing page, above all panels */}
          <div className="col-span-1 md:col-span-4 lg:col-span-12">
            <FreeBanner />
          </div>

          {/* TRAINING MODE CTA (PR B, Dec 19): University Training Mode is
              live — guided lessons first, then practice in this dashboard. */}
          <div className="col-span-1 md:col-span-4 lg:col-span-12">
            <a
              href={TRAINING_MODE_URL}
              target="_blank"
              rel="noreferrer"
              className="flex flex-wrap items-center justify-between gap-2 border border-[#007AFF]/40 bg-[#007AFF]/5 hover:bg-[#007AFF]/10 rounded-sm px-3 py-2 transition-colors"
              data-testid="training-mode-cta"
            >
              <span>
                <span className="block text-xs font-black text-white">
                  M&amp;Q UNIVERSITY — TRAINING MODE / MODO ENTRENAMIENTO
                </span>
                <span className="block text-[0.65rem] text-zinc-400">
                  Guided lessons + simulated charts, then your own isolated training ledger here. Free · education only · no profit promises.
                </span>
              </span>
              <span className="text-[0.65rem] font-black text-[#007AFF] whitespace-nowrap">
                OPEN TRAINING MODE →
              </span>
            </a>
          </div>

          {/* ROW -1: EXECUTION STRIP — ROLE GATE (PR B, Dec 19): the
              operator ExecutionPanel (arm/flatten/kill surfaces) renders
              ONLY for role=admin. Students get their isolated
              per-student training panel + ledger instead. */}
          <div id="exec-top" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14 grid grid-cols-1 md:grid-cols-4 lg:grid-cols-12 gap-3 md:gap-4">
            {operator ? (
              <ExecutionPanel
                checklistDone={checklist.filter((i) => i.completed).length}
                checklistTotal={checklist.length}
                chartMode={chartMode}
                onChartMode={setChartMode}
              />
            ) : (
              <StudentTrainingPanel chartMode={chartMode} onChartMode={setChartMode} />
            )}
            <RiskDisclaimer />
          </div>

          {/* ROW 0: MAIN CHART + DOM — Standard (TradingView) or order-flow view via
              blue-circle switcher (Standard/Footprint/Delta/Volume Profile/DOM).
              DOM panel sits beside the chart on desktop, collapsible under it on
              mobile (founder Dec 19). In full-width DOM mode the panel would
              duplicate the chart, so the chart takes all 12 columns instead. */}
          {/* Phone fix (Dec 19): chart + indicators FIRST on mobile so
              VWAP/EMA21/bubbles/volume are visible without scrolling
              past banner/CTA/execution panels. Desktop order unchanged. */}
          <div id="chart-section" className="order-[-1] md:order-none col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14 grid grid-cols-1 md:grid-cols-4 lg:grid-cols-12 gap-3 md:gap-4">
            <div className={`col-span-1 md:col-span-4 min-w-0 ${chartMode === "dom" ? "lg:col-span-12" : "lg:col-span-9"}`}>
              {chartMode === "standard" ? <LiveTerminalChart /> : <OrderFlowChart mode={chartMode} />}
            </div>
            {chartMode !== "dom" && <DomPanel />}
          </div>

          {/* ROW 1: SIGNAL ENGINE — prominent stats + live feed */}
          <div id="signals-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14 grid grid-cols-1 md:grid-cols-4 lg:grid-cols-12 gap-3 md:gap-4">
            <SignalDashboard />
          </div>

          {/* AGENT CONTEXT — A2/A4/A5/A7/A8/A9 read-only evidence, EN/ES */}
          <div id="agent-context-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <AgentContextPanel />
          </div>

          {/* MNQ AI CONNECT — COMMAND OVERSIGHT (Dec 19): read-only
              governance, protectors of the Command Center. Failure-isolated:
              dashboard/paper/simulator continue if Connect is unavailable. */}
          <div id="connect-oversight-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <ConnectOversight />
          </div>

          {/* PHASE XI — INTEGRATED SUPER INTELLIGENCE COMMAND CENTER
              (Dec 23, 2026): wires V5 Opportunity, Coordinated
              Intelligence, Phase VI Briefing, Intelligence Core,
              Research Lab, Mission Control, Scenario Engine, Chart
              TEACH and click-to-open Living Intelligence to live
              backend evidence. Failure-isolated, read-only, paper
              only $369/-$600, no order/risk authority. */}
          {/* PAPER SIGNALS (Dec 24, 2026): visible journal-derived
              entry/exit/blocked feed + browser notifications.
              Paper only, cannot place orders. */}
          <div id="signal-alerts-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <SignalAlertsPanel />
          </div>

          {/* ORB ZONE INTELLIGENCE (Dec 25, 2026): 9:30-9:45 ET
              opening range + zones, paper observe-only, DISPLAY-ONLY
              levels, delayed tape, cannot place orders. */}
          {/* REGIME DIRECTOR (Dec 25, 2026): A1 regime / A8 validator /
              A9 watch-only sentinel coordinate panels, conflict = WAIT,
              observe-only DISPLAY-ONLY, cannot place orders. */}
          <div id="regime-director-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <RegimeDirectorPanel />
          </div>

          {/* MARKET REGIME INTELLIGENCE (Dec 25, 2026): TREND/RANGE/
              BREAKOUT/REVERSAL, CHOPPY/CONFLICT = WAIT, six-panel
              priority/suppressed, journal counts, observe-only. */}
          <div id="market-regime-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <MarketRegimePanel />
          </div>

          {/* AI SCIENTIST v0.1 (Dec 26, 2026): research-only, reuses
              Phase VII Research Lab, Zelator FAIL/promotion BLOCKED
              shown honestly, tradePermission=false, no orders. */}
          <div id="ai-scientist-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <AIScientistPanel />
          </div>

          <div id="orb-zone-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <OrbZonePanel />
          </div>

          {/* MEAN-REVERSION INTELLIGENCE (Dec 25, 2026): stretched
              fade to balance, paper observe-only, DISPLAY-ONLY. */}
          <div id="mean-reversion-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <MeanReversionPanel />
          </div>

          {/* HYPERSCALP INTELLIGENCE (Dec 25, 2026): regime + level-first
              POC/VAH/VAL proxy, absorption/delta proxies labeled,
              no-level-no-trade, paper observe-only, DISPLAY-ONLY. */}
          <div id="hyperscalp-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <HyperscalpPanel />
          </div>

          {/* VISUAL INTELLIGENCE CHART (Dec 25, 2026): screenshot-style chart box, observe-only DISPLAY-ONLY delayed. */}
          <div id="intelligence-chart-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <IntelligenceChartPanel />
          </div>

          <div id="phase11-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <Phase11CommandCenter />
          </div>

          {/* AI COPILOT — streaming GPT chat with live desk context */}
          <div id="copilot-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <CopilotChat />
          </div>

          {/* ROW 2: DAILY CHECKLIST (prominent) + SUBSCRIPTION PLANS */}
          <div id="checklist-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14 grid grid-cols-1 md:grid-cols-4 lg:grid-cols-12 gap-3 md:gap-4">
            <Checklist
              items={checklist}
              onToggle={handleToggleChecklist}
              onReset={handleResetChecklist}
              onAdd={handleAddChecklist}
            />
            <FreemiumGate />
          </div>

          {/* SHARE & EARN — referral link strip */}
          <div id="referral-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <ReferralCard />
          </div>

          {/* Plans anchor for bottom nav */}
          <div id="plans-section" className="col-span-1 md:col-span-4 lg:col-span-12 h-0" />

          {/* MORE TOOLS — secondary panels collapsed for a clean home screen */}
          <MoreTools>
            <MNQTracker data={mnqData} loading={loading.mnq} />
            <DualGate safeMode={safeMode} onToggleSafe={setSafeMode} />
            <SimulationTemple />
            <MarketSidebar mnqData={mnqData} />
            <ExecutionHub mnqPrice={mnqData?.close || mnqData?.price} safeMode={safeMode} />
            <AutoSignalEngine mnqData={mnqData} />
            <HydroPilot />
            <PerformanceEngine />
            <AlertsPanel alerts={alerts} onAdd={handleAddAlert} onDelete={handleDeleteAlert} />
            <PositionCalculator />
            <ApexPnlJournal />
            <TradingViewPanel />
            <SafetySentinel />
            <AIAnalysis onAnalyze={handleAIAnalyze} loading={loading.ai} result={aiResult} />
            <KnowledgeVault />
            <RiskDisclaimer />
          </MoreTools>

          {/* EXTERNAL AI INTEGRATION (founder Dec 19: KEEP AND EXPAND) —
              bottom-of-dashboard independent consultation layer
              (ChatGPT/Grok/Copilot) fed only an approved, timestamped,
              secrets-free context package. No deploy/config/trade
              authority. Existing Copilot section above is untouched. */}
          <div id="external-ai-section" className="col-span-1 md:col-span-4 lg:col-span-12 scroll-mt-14">
            <ExternalAiIntegration />
          </div>

          <RiskDisclaimer />

          {/* Ad Placements (Free tier) */}
          <AdBanner position="bottom" />
        </div>
      </main>
      </div>

      {/* Two-intelligences dock (Dec 19): Teacher slot + Trader slot above
          the teacher avatar tile, whose sway is untouched. Read-only. */}
      <TraderIntelligence />

      {/* Mobile bottom navigation (replaces floating wallet FAB) */}
      <BottomNav />
      <div className="h-12 md:hidden" />
    </div>
  );
}
