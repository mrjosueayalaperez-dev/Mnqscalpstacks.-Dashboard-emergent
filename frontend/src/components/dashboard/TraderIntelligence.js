import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import {
  COPY,
  MODES,
  TEACHER_URL,
  WALKTHROUGH,
  WALK_TARGETS,
  WALK_CHIPS,
  buildFallbackAnswer,
  cleanForSpeech,
  parseWalkCommand,
  stepLiveLine,
} from "./traderIntelligenceCopy";
import { ENFORCER_AVATAR_SRC, ENFORCER_AVATAR_ALT } from "./enforcerAvatar";
import {
  parseEnforcerCommand,
  parseConfirmation,
  evaluateCommandRisk,
} from "./enforcerCommand";
import { SECTION_TARGETS, parseVoiceControl } from "./enforcerVoiceControl";
import {
  ENFORCER_ROLES,
  normalizeEnforcerRole,
  classifyEnforcerRole,
} from "./enforcerRoles";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * Trader Intelligence slot (founder two-intelligences, Dec 19, 2026).
 *
 * Three-in-one Enforcer (founder Dec 19, 2026): one distinct
 * emerald/gold avatar, three different agents/roles — 1 TEACH
 * (school/deep lesson), 2 WATCH (dashboard/market watch + research),
 * 3 COMMAND (search / buy / sell desk). TEACHER is separate:
 * M&Q University, education-only, its avatar tile below keeps its
 * sway. Clicky-pattern voice companion (listen, point/highlight,
 * explain in place), never screenshot-everything and never
 * autonomous clicking. EN/ES, text + voice.
 *
 * Primary: POST /api/trader-intelligence/chat (auth, rate-limited,
 * AI only from keys already in the backend env — no key in frontend).
 * Fallback: deterministic composition from the same read surfaces,
 * labeled SCRIPTED/CONTEXT. Command flow: a spoken/typed buy/sell
 * only PREPARES a paper/training card with visible risk checks; an
 * explicit confirmation submits solely to the isolated training
 * ledger (/api/training/order, 1 MNQ simulated, server price). No
 * broker routing, no Apex, no operator controls, no live
 * authority exists in this component, by construction.
 */
export default function TraderIntelligence() {
  const [open, setOpen] = useState(false);
  const [slot, setSlot] = useState("trader");
  const [lang, setLang] = useState(
    () => localStorage.getItem("trader_intel_lang") || "en"
  );
  const [mode, setMode] = useState("summary");
  const [intelligenceRole, setIntelligenceRole] = useState(() =>
    normalizeEnforcerRole(localStorage.getItem("enforcer_role") || "watch")
  );
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [history, setHistory] = useState([]);
  const [voiceMsg, setVoiceMsg] = useState("");
  const [autoSpeak, setAutoSpeak] = useState(
    () => localStorage.getItem("enforcer_auto_speak") === "1"
  );
  const [pendingCommand, setPendingCommand] = useState(null);
  const [commandAccount, setCommandAccount] = useState(null);
  const [commandBusy, setCommandBusy] = useState(false);
  const [walkStep, setWalkStep] = useState(null);
  const [walkPayload, setWalkPayload] = useState(null);
  const highlightRef = useRef(null);
  const autoSpeakRef = useRef(autoSpeak);
  autoSpeakRef.current = autoSpeak;
  const lastAskRef = useRef(0);
  const t = COPY[lang];

  const pickLang = useCallback((code) => {
    setLang(code);
    localStorage.setItem("trader_intel_lang", code);
  }, []);

  const pickRole = useCallback((role) => {
    const next = normalizeEnforcerRole(role);
    setIntelligenceRole(next);
    localStorage.setItem("enforcer_role", next);
    setMode(next === "teach" ? "teach" : next === "command" ? "command" : "summary");
  }, []);

  const fetchPayload = useCallback(async () => {
    const get = (path) =>
      axios.get(`${API}${path}`, { withCredentials: true, timeout: 20000 })
        .then((r) => r.data)
        .catch(() => null);
    const [agentContext, gamma, operator, journal] = await Promise.all([
      get("/agent-context"),
      get("/gamma-context"),
      get("/operator/state"),
      get("/paper-bridge/journal?limit=20"),
    ]);
    return { agentContext, gamma, operator, journal };
  }, []);

  const fallback = useCallback(
    async (askMode, askQuestion, askRole) =>
      buildFallbackAnswer(
        askMode, askQuestion, await fetchPayload(), lang, askRole
      ),
    [fetchPayload, lang]
  );

  const clearHighlight = useCallback(() => {
    const el = highlightRef.current;
    if (el) {
      el.style.outline = el.dataset.enforcerPrevOutline || "";
      el.style.outlineOffset = "";
      el.style.boxShadow = el.dataset.enforcerPrevShadow || "";
      delete el.dataset.enforcerPrevOutline;
      delete el.dataset.enforcerPrevShadow;
      highlightRef.current = null;
    }
  }, []);

  const startWalkthrough = useCallback(
    async (restart = false) => {
      setMode("tour");
      const saved = restart
        ? 0
        : Math.min(
            Math.max(parseInt(localStorage.getItem("enforcer_walk_step") || "0", 10) || 0, 0),
            WALKTHROUGH[lang].length - 1
          );
      setWalkStep(saved);
      setWalkPayload(await fetchPayload());
    },
    [fetchPayload, lang]
  );

  const exitWalkthrough = useCallback(() => {
    clearHighlight();
    try { window.speechSynthesis?.cancel(); } catch (e) { /* noop */ }
    setSpeaking(false);
    setWalkStep(null);
  }, [clearHighlight]);

  const speakText = useCallback(
    (text) => {
      try {
        if (!text || !window.speechSynthesis) return;
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = lang === "es" ? "es-US" : "en-US";
        utter.rate = 0.98;
        const voices = window.speechSynthesis.getVoices() || [];
        const male = voices.find(
          (v) =>
            v.lang && v.lang.startsWith(lang) &&
            /male|david|daniel|jorge|diego|carlos/i.test(v.name)
        );
        if (male) utter.voice = male;
        utter.onend = () => setSpeaking(false);
        utter.onerror = () => setSpeaking(false);
        setSpeaking(true);
        window.speechSynthesis.speak(utter);
      } catch (e) {
        setSpeaking(false);
      }
    },
    [lang]
  );

  const speakStep = useCallback(
    (step, payload) => {
      const live = payload ? stepLiveLine(payload, lang, step) : "";
      speakText(
        cleanForSpeech(
          WALKTHROUGH[lang][step].title + ". " +
            (live ? live + ". " : "") + WALKTHROUGH[lang][step].body
        )
      );
    },
    [lang, speakText]
  );

  const goStep = useCallback(
    async (step) => {
      const clamped = Math.min(Math.max(step, 0), WALKTHROUGH[lang].length - 1);
      setWalkStep(clamped);
      localStorage.setItem("enforcer_walk_step", String(clamped));
      const payload = await fetchPayload(); // fresh live line each step
      setWalkPayload(payload);
      if (autoSpeakRef.current) speakStep(clamped, payload);
    },
    [fetchPayload, lang, speakStep]
  );

  // v2: scroll to + ring-highlight the real section for this step.
  useEffect(() => {
    if (walkStep === null) return undefined;
    clearHighlight();
    const targets = WALK_TARGETS[walkStep] || [];
    let el = null;
    for (const id of targets) {
      el = document.querySelector(`[data-testid="${id}"]`);
      if (el) break;
    }
    if (!el) return undefined;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    el.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
    el.dataset.enforcerPrevOutline = el.style.outline || "";
    el.dataset.enforcerPrevShadow = el.style.boxShadow || "";
    el.style.outline = "2px solid #34C759";
    el.style.outlineOffset = "3px";
    el.style.boxShadow = "0 0 0 4px rgba(212,175,55,0.35), 0 0 24px rgba(52,199,89,0.35)";
    highlightRef.current = el;
    return clearHighlight;
  }, [walkStep, clearHighlight]);


  const avatarStatus = pendingCommand
    ? t.statusConfirm
    : listening
      ? t.statusListening
      : busy || commandBusy
        ? t.statusThinking
        : speaking
          ? t.statusSpeaking
          : t.statusIdle;

  const prepareCommand = useCallback(
    async (command) => {
      setPendingCommand(command);
      setCommandAccount(null);
      setAnswer("");
      setSource("");
      try {
        const res = await axios.get(`${API}/training/me`, {
          withCredentials: true,
          timeout: 20000,
        });
        setCommandAccount(res.data || null);
      } catch (e) {
        setCommandAccount(null); // blocked honestly in risk checks
      }
      if (autoSpeakRef.current) {
        speakText(
          lang === "es"
            ? `Comando paper preparado: ${command.action} 1 MNQ. Revisa el riesgo y di confirmo paper, o cancela.`
            : `Paper command prepared: ${command.action} 1 MNQ. Review the risk checks, then say confirm paper, or cancel.`
        );
      }
    },
    [lang, speakText]
  );

  const cancelCommand = useCallback(() => {
    setPendingCommand(null);
    setCommandAccount(null);
    setAnswer(t.commandCancelled);
    setSource(t.sourceScripted);
  }, [t.commandCancelled, t.sourceScripted]);

  const confirmCommand = useCallback(async () => {
    if (!pendingCommand || commandBusy) return;
    const risk = evaluateCommandRisk(pendingCommand, commandAccount, lang);
    if (!risk.ok) {
      setAnswer(t.commandBlocked);
      setSource(t.sourceScripted);
      return;
    }
    setCommandBusy(true);
    try {
      // ONLY the isolated training ledger. Never the operator
      // endpoint, never a broker, never Apex.
      const res = await axios.post(
        `${API}/training/order`,
        {
          action: pendingCommand.action,
          qty: 1,
          sl_ticks: pendingCommand.slTicks,
          tp_ticks: pendingCommand.tpTicks,
        },
        { withCredentials: true, timeout: 30000 }
      );
      const row = (res.data && res.data.order) || {};
      const acct = (res.data && res.data.account) || {};
      const pos = acct.position || {};
      setAnswer(
        `${t.commandSent}\n${pendingCommand.action} 1 MNQ · fill ${row.fill_price ?? "—"} · ` +
          `position ${pos.side || "FLAT"} · session P&L $${acct.daily_pnl ?? "—"} · ` +
          `PAPER/TRAINING · broker_routed=false`
      );
      setSource("STUDENT_TRAINING");
      setPendingCommand(null);
      setCommandAccount(acct);
      if (autoSpeakRef.current) speakText(cleanForSpeech(t.commandSent));
    } catch (e) {
      const detail =
        (e && e.response && e.response.data && e.response.data.detail) ||
        (e && e.message) ||
        "unknown";
      setAnswer(`${t.commandFailed}: ${detail}`);
      setSource(t.sourceScripted);
    } finally {
      setCommandBusy(false);
    }
  }, [pendingCommand, commandBusy, commandAccount, lang, speakText,
      t.commandBlocked, t.commandFailed, t.commandSent, t.sourceScripted]);

  const showSection = useCallback(
    (section) => {
      clearHighlight();
      const targets = SECTION_TARGETS[section] || [];
      let el = null;
      for (const id of targets) {
        el = document.querySelector(`[data-testid="${id}"]`);
        if (el) break;
      }
      if (!el) return false;
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
      el.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
      el.dataset.enforcerPrevOutline = el.style.outline || "";
      el.dataset.enforcerPrevShadow = el.style.boxShadow || "";
      el.style.outline = "2px solid #34C759";
      el.style.outlineOffset = "3px";
      el.style.boxShadow = "0 0 0 4px rgba(212,175,55,0.35), 0 0 24px rgba(52,199,89,0.35)";
      highlightRef.current = el;
      window.setTimeout(clearHighlight, 6000);
      return true;
    },
    [clearHighlight]
  );

  const ask = useCallback(
    async (askMode, askQuestion, askRole) => {
      let roleForAsk = normalizeEnforcerRole(askRole || intelligenceRole);
      const spoken = String(askQuestion || "").trim();
      if (spoken) {
        const confirmation = parseConfirmation(spoken);
        if (pendingCommand && confirmation === "confirm") {
          await confirmCommand();
          return;
        }
        if (pendingCommand && confirmation === "cancel") {
          cancelCommand();
          return;
        }
        const routed = classifyEnforcerRole(spoken);
        if (routed && routed.kind === "role_switch") {
          pickRole(routed.role);
          setSlot("trader");
          setAnswer(t.roleNotes[routed.role]);
          setSource(t.sourceScripted);
          return;
        }
        if (routed) {
          roleForAsk = routed.role;
          setIntelligenceRole(routed.role);
          localStorage.setItem("enforcer_role", routed.role);
          if (routed.kind === "search") {
            askMode = "research";
            setMode("research");
          } else if (routed.role === "teach") {
            askMode = "teach";
            setMode("teach");
          } else if (routed.role === "command") {
            askMode = "command";
            setMode("command");
          }
        }
        const command = parseEnforcerCommand(spoken);
        if (command) {
          roleForAsk = "command";
          setIntelligenceRole("command");
          localStorage.setItem("enforcer_role", "command");
          setMode("command");
          await prepareCommand(command);
          return;
        }
        const control = parseVoiceControl(spoken);
        if (control) {
          if (control.type === "stop_speaking") {
            try { window.speechSynthesis?.cancel(); } catch (e) { /* noop */ }
            setSpeaking(false);
            return;
          }
          if (control.type === "language") { pickLang(control.lang); return; }
          if (control.type === "slot") { setSlot(control.slot); return; }
          if (control.type === "show") {
            setSlot("trader");
            const shown = showSection(control.section);
            setAnswer(
              shown
                ? (lang === "es"
                    ? `Te muestro: ${control.section}. Pregúntame qué significa o qué está pasando ahí.`
                    : `Showing you: ${control.section}. Ask me what it means or what is happening there.`)
                : (lang === "es"
                    ? `No encontré la sección ${control.section} en esta vista — nada inventado.`
                    : `I could not find the ${control.section} section in this view — nothing invented.`)
            );
            setSource(t.sourceScripted);
            return;
          }
          if (control.type === "mode") {
            setSlot("trader");
            roleForAsk = "watch";
            setIntelligenceRole("watch");
            localStorage.setItem("enforcer_role", "watch");
            if (control.mode === "tour") { startWalkthrough(); return; }
            exitWalkthrough();
            setMode(control.mode);
            // fall through to the grounded ask below with no question
            askMode = control.mode;
            askQuestion = "";
          }
        }
      }
      const now = Date.now();
      if (busy || now - lastAskRef.current < 1500) return; // client rate limit
      lastAskRef.current = now;
      setBusy(true);
      setSource("");
      let text = "";
      let src = "";
      try {
        const res = await axios.post(
          `${API}/trader-intelligence/chat`,
          {
            message: askQuestion,
            mode: askMode,
            intelligence_role: roleForAsk,
            language: lang,
            history: history.slice(-6),
          },
          { withCredentials: true, timeout: 45000 }
        );
        text = res.data.answer || "";
        src = res.data.source || "";
      } catch (e) {
        // Backend not deployed yet / AI unavailable / signed out:
        // honest SCRIPTED/CONTEXT from the same real read surfaces.
        text = await fallback(askMode, askQuestion, roleForAsk);
        src = t.sourceScripted;
      } finally {
        setBusy(false);
      }
      setAnswer(text);
      setSource(src);
      if (askQuestion) {
        setHistory((h) => [...h.slice(-5), { q: askQuestion, a: text }]);
      }
      if (autoSpeakRef.current && text) speakText(cleanForSpeech(text));
    },
    [busy, fallback, history, lang, speakText, t.roleNotes, t.sourceScripted, pendingCommand, confirmCommand, cancelCommand, prepareCommand, showSection, startWalkthrough, exitWalkthrough, intelligenceRole, pickRole, pickLang]
  );

  const speak = () => {
    if (speaking) {
      window.speechSynthesis?.cancel();
      setSpeaking(false);
      return;
    }
    speakText(cleanForSpeech(answer));
  };

  const listen = () => {
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      setVoiceMsg(t.voiceUnsupported);
      return;
    }
    if (listening) return;
    setVoiceMsg("");
    try {
      const rec = new Rec();
      rec.lang = lang === "es" ? "es-US" : "en-US";
      rec.interimResults = false;
      rec.onresult = (ev) => {
        const text = ev.results?.[0]?.[0]?.transcript || "";
        if (text) {
          const cmd = walkStep !== null ? parseWalkCommand(text) : null;
          if (cmd === "next") goStep(walkStep + 1);
          else if (cmd === "back") goStep(walkStep - 1);
          else if (cmd === "repeat") speakStep(walkStep, walkPayload);
          else if (cmd === "stop") exitWalkthrough();
          else {
            setQuestion(text);
            ask(mode, text);
          }
        }
      };
      rec.onend = () => setListening(false);
      rec.onerror = () => {
        setListening(false);
        setVoiceMsg(t.voiceError);
      };
      setListening(true);
      rec.start();
    } catch (e) {
      setListening(false);
    }
  };

  return (
    <div
      className="fixed right-[14px] bottom-[140px] md:bottom-[172px] z-40 flex flex-col items-end gap-2"
      data-testid="trader-intelligence-dock"
    >
      {open && (
        <section
          className="w-[min(370px,92vw)] max-h-[70vh] overflow-y-auto rounded-md border border-[#d4af37]/60 bg-[#0D0D0F] p-3 shadow-2xl"
          data-testid="trader-intelligence-panel"
          aria-label={t.title}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span
                className={`relative shrink-0 rounded-full p-[2px] ${
                  speaking
                    ? "bg-[#34C759] shadow-[0_0_18px_rgba(52,199,89,0.75)]"
                    : listening
                      ? "bg-amber-400 shadow-[0_0_18px_rgba(251,191,36,0.75)]"
                      : "bg-gradient-to-br from-[#34C759] to-[#d4af37]"
                }`}
                data-testid="enforcer-avatar-ring"
                data-avatar-state={pendingCommand ? "confirm" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
              >
                <img
                  src={ENFORCER_AVATAR_SRC}
                  alt={ENFORCER_AVATAR_ALT}
                  data-testid="enforcer-avatar"
                  className={`h-14 w-14 rounded-full object-cover ${
                    speaking ? "animate-pulse" : ""
                  } motion-reduce:animate-none`}
                />
              </span>
              <div>
              <h2 className="text-sm font-black tracking-wide text-white">{t.title}</h2>
              <p className="text-[0.6rem] font-bold tracking-wider text-[#34C759]" data-testid="enforcer-avatar-role">
                {t.avatarRole}
              </p>
              <p className="text-[0.6rem] text-zinc-400" data-testid="enforcer-avatar-status" aria-live="polite">
                {avatarStatus}
              </p>
              <p className="text-[0.65rem] text-zinc-400">{t.subtitle}</p>
              <p className="mt-0.5 text-[0.6rem] font-bold tracking-wider text-amber-400">
                {t.paperOnly}
              </p>
              </div>
            </div>
            <div className="flex shrink-0 overflow-hidden rounded-sm border border-white/15">
              {["en", "es"].map((code) => (
                <button
                  key={code}
                  onClick={() => pickLang(code)}
                  data-testid={`trader-intel-lang-${code}`}
                  aria-pressed={lang === code}
                  className={`px-2 py-1 text-[0.65rem] font-black ${
                    lang === code ? "bg-[#d4af37] text-black" : "text-zinc-400"
                  }`}
                >
                  {code.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {/* Two intelligence slots */}
          <div className="mt-2 grid grid-cols-2 gap-2" role="tablist">
            <button
              role="tab"
              aria-selected={slot === "teacher"}
              onClick={() => setSlot("teacher")}
              data-testid="intelligence-slot-teacher"
              className={`rounded-sm border px-2 py-1.5 text-[0.65rem] font-black tracking-widest ${
                slot === "teacher"
                  ? "border-[#d4af37] text-[#f0d27a]"
                  : "border-white/15 text-zinc-400"
              }`}
            >
              🎓 {t.teacherSlot}
            </button>
            <button
              role="tab"
              aria-selected={slot === "trader"}
              onClick={() => setSlot("trader")}
              data-testid="intelligence-slot-trader"
              className={`rounded-sm border px-2 py-1.5 text-[0.65rem] font-black tracking-widest ${
                slot === "trader"
                  ? "border-[#34C759] text-[#34C759]"
                  : "border-white/15 text-zinc-400"
              }`}
            >
              📊 {t.traderSlot}
            </button>
          </div>

          {slot === "teacher" ? (
            <div className="mt-3" data-testid="teacher-slot-body">
              <p className="text-xs leading-relaxed text-zinc-300">{t.teacherNote}</p>
              <a
                href={TEACHER_URL}
                target="_blank"
                rel="noreferrer"
                className="mt-2 inline-block rounded-sm bg-[#d4af37] px-3 py-1.5 text-xs font-black text-black"
                data-testid="teacher-slot-open"
              >
                {t.teacherOpen}
              </a>
            </div>
          ) : (
            <div className="mt-3" data-testid="trader-slot-body">
              <p className="mb-2 text-[0.65rem] leading-relaxed text-zinc-400" data-testid="enforcer-deeper-note">
                {t.deeperNote}
              </p>
              <div className="mb-2 grid grid-cols-3 gap-1.5" role="tablist" aria-label="Enforcer intelligences" data-testid="enforcer-roles">
                {ENFORCER_ROLES.map((role) => (
                  <button
                    key={role}
                    role="tab"
                    aria-selected={intelligenceRole === role}
                    onClick={() => { exitWalkthrough(); pickRole(role); }}
                    data-testid={`enforcer-role-${role}`}
                    className={`rounded-sm border px-1 py-1.5 text-[0.6rem] font-black tracking-wide ${
                      intelligenceRole === role
                        ? role === "command"
                          ? "border-amber-400 bg-amber-400/15 text-amber-300"
                          : "border-[#34C759] bg-[#34C759]/15 text-[#34C759]"
                        : "border-white/15 text-zinc-400"
                    }`}
                  >
                    {t.roles[role]}
                  </button>
                ))}
              </div>
              <p className="mb-2 text-[0.65rem] leading-relaxed text-zinc-300" data-testid="enforcer-role-note" aria-live="polite">
                {t.roleNotes[intelligenceRole]}
              </p>
              <div className="mb-2 flex flex-wrap gap-1.5" data-testid="enforcer-role-chips">
                {(t.roleChips[intelligenceRole] || []).map((chip) => (
                  <button
                    key={chip}
                    onClick={() => { setQuestion(chip); ask(intelligenceRole === "teach" ? "teach" : intelligenceRole === "command" ? "command" : "moment", chip, intelligenceRole); }}
                    disabled={busy || commandBusy}
                    data-testid="enforcer-role-chip"
                    className="rounded-full border border-[#d4af37]/50 px-2 py-1 text-[0.65rem] font-bold text-[#f0d27a] disabled:opacity-50"
                  >
                    {chip}
                  </button>
                ))}
              </div>
              {pendingCommand && (() => {
                const risk = evaluateCommandRisk(pendingCommand, commandAccount, lang);
                return (
                  <div
                    className="mb-2 rounded-md border border-amber-400/60 bg-amber-400/10 p-2.5"
                    data-testid="enforcer-command-confirm"
                    role="alertdialog"
                    aria-label={t.commandTitle}
                  >
                    <p className="text-xs font-black tracking-wide text-amber-300">
                      {t.commandTitle}: {pendingCommand.action} 1 MNQ
                    </p>
                    <p className="mt-0.5 text-[0.6rem] font-bold tracking-wider text-amber-400">
                      {t.commandPaper}
                    </p>
                    {pendingCommand.action !== "CLOSE" && (
                      <div className="mt-2 grid grid-cols-2 gap-2">
                        <label className="text-[0.65rem] font-bold text-zinc-300">
                          {t.commandStopTicks}
                          <input
                            type="number"
                            min="1"
                            max="738"
                            value={pendingCommand.slTicks}
                            onChange={(e) =>
                              setPendingCommand((c) => ({ ...c, slTicks: parseInt(e.target.value, 10) || 0 }))
                            }
                            data-testid="enforcer-command-sl"
                            className="mt-1 w-full rounded-sm border border-white/15 bg-black/60 px-2 py-1.5 text-xs text-white"
                          />
                        </label>
                        <label className="text-[0.65rem] font-bold text-zinc-300">
                          {t.commandTargetTicks}
                          <input
                            type="number"
                            min="1"
                            max="6000"
                            value={pendingCommand.tpTicks}
                            onChange={(e) =>
                              setPendingCommand((c) => ({ ...c, tpTicks: parseInt(e.target.value, 10) || 0 }))
                            }
                            data-testid="enforcer-command-tp"
                            className="mt-1 w-full rounded-sm border border-white/15 bg-black/60 px-2 py-1.5 text-xs text-white"
                          />
                        </label>
                      </div>
                    )}
                    {risk.plannedRiskUsd !== null && (
                      <p className="mt-1.5 text-[0.65rem] font-bold text-zinc-200" data-testid="enforcer-command-risk">
                        {t.commandPlannedRisk}: ${risk.plannedRiskUsd} / $369
                      </p>
                    )}
                    <ul className="mt-1.5 space-y-1" data-testid="enforcer-command-checks">
                      {risk.checks.map((c) => (
                        <li key={c.id} className={`text-[0.65rem] leading-relaxed ${c.ok ? "text-zinc-300" : "font-bold text-red-300"}`}>
                          {c.ok ? "✓" : "✕"} {c.detail}
                        </li>
                      ))}
                    </ul>
                    <p className="mt-1.5 text-[0.65rem] text-zinc-400">{t.commandSayConfirm}</p>
                    <div className="mt-2 flex gap-1.5">
                      <button
                        onClick={confirmCommand}
                        disabled={!risk.ok || commandBusy}
                        data-testid="enforcer-command-confirm-btn"
                        className="flex-1 rounded-sm bg-[#34C759] px-3 py-2 text-xs font-black text-black disabled:opacity-40"
                      >
                        {t.commandConfirm}
                      </button>
                      <button
                        onClick={cancelCommand}
                        disabled={commandBusy}
                        data-testid="enforcer-command-cancel-btn"
                        className="rounded-sm border border-white/20 px-3 py-2 text-xs font-bold text-zinc-200 disabled:opacity-40"
                      >
                        {t.commandCancel}
                      </button>
                    </div>
                  </div>
                );
              })()}
              {intelligenceRole === "watch" && (
              <div className="flex flex-wrap gap-1.5">
                {MODES.filter((m) => ["summary", "research", "tour", "moment"].includes(m)).map((m) => (
                  <button
                    key={m}
                    onClick={() => {
                      if (m === "tour") {
                        startWalkthrough();
                      } else {
                        exitWalkthrough();
                        setMode(m);
                        ask(m, m === "moment" ? question : "");
                      }
                    }}
                    disabled={busy}
                    data-testid={`trader-intel-mode-${m}`}
                    aria-pressed={mode === m}
                    className={`rounded-sm border px-2 py-1 text-[0.65rem] font-black tracking-wide disabled:opacity-50 ${
                      mode === m
                        ? "border-[#34C759] bg-[#34C759]/15 text-[#34C759]"
                        : "border-white/15 text-zinc-300"
                    }`}
                  >
                    {t.modes[m]}
                  </button>
                ))}
              </div>
              )}

              <div className="mt-2 flex gap-1.5">
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") ask(intelligenceRole === "teach" ? "teach" : intelligenceRole === "command" ? "command" : "moment", question, intelligenceRole);
                  }}
                  placeholder={t.rolePlaceholders[intelligenceRole] || t.placeholder}
                  maxLength={2000}
                  data-testid="trader-intel-input"
                  className="min-w-0 flex-1 rounded-sm border border-white/15 bg-black/60 px-2 py-1.5 text-xs text-white placeholder:text-zinc-500"
                />
                <button
                  onClick={listen}
                  disabled={busy || listening}
                  data-testid="trader-intel-voice"
                  aria-label={t.voice}
                  title={t.voice}
                  className="rounded-sm border border-white/15 px-2 py-1.5 text-xs text-zinc-200 disabled:opacity-50"
                >
                  {listening ? "…" : "🎙"}
                </button>
                <button
                  onClick={() => ask(intelligenceRole === "teach" ? "teach" : intelligenceRole === "command" ? "command" : "moment", question, intelligenceRole)}
                  disabled={busy}
                  data-testid="trader-intel-ask"
                  className="rounded-sm bg-[#34C759] px-3 py-1.5 text-xs font-black text-black disabled:opacity-50"
                >
                  {t.ask}
                </button>
              </div>
              {listening && (
                <p className="mt-1 text-[0.65rem] text-amber-400">{t.listening}</p>
              )}

              {walkStep !== null && (
                <div
                  className="mt-2 rounded-sm border border-[#34C759]/40 bg-black/50 p-2"
                  data-testid="enforcer-walkthrough"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[0.6rem] font-black tracking-widest text-[#34C759]">
                      {t.step} {walkStep + 1} {t.of} {WALKTHROUGH[lang].length}
                      {" · "}{t.walkShowing}
                    </p>
                    <button
                      onClick={exitWalkthrough}
                      data-testid="enforcer-walk-exit"
                      className="rounded-sm border border-white/15 px-2 py-0.5 text-[0.6rem] font-bold text-zinc-300"
                    >
                      ✕ {t.exitWalk}
                    </button>
                  </div>
                  <div className="mt-1.5 flex gap-1" data-testid="enforcer-walk-dots">
                    {WALKTHROUGH[lang].map((step, i) => (
                      <button
                        key={step.title}
                        onClick={() => goStep(i)}
                        aria-label={`${t.step} ${i + 1}: ${step.title}`}
                        aria-current={i === walkStep}
                        data-testid={`enforcer-walk-dot-${i}`}
                        className={`h-1.5 flex-1 rounded-full ${
                          i === walkStep ? "bg-[#34C759]" : i < walkStep ? "bg-[#d4af37]" : "bg-white/15"
                        }`}
                      />
                    ))}
                  </div>
                  <h3 className="mt-1 text-xs font-black text-white">
                    {WALKTHROUGH[lang][walkStep].title}
                  </h3>
                  <div data-testid="enforcer-walk-live">
                    <p className="mt-1 text-[0.65rem] font-bold text-amber-400">
                      {t.walkLive}
                    </p>
                    <p className="whitespace-pre-wrap text-xs leading-relaxed text-zinc-200">
                      {walkPayload ? stepLiveLine(walkPayload, lang, walkStep) : t.thinking}
                    </p>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-zinc-200">
                    {WALKTHROUGH[lang][walkStep].body}
                  </p>
                  <p className="mt-2 text-[0.6rem] font-bold tracking-wider text-zinc-400">
                    {t.walkAskStep}
                  </p>
                  <div className="mt-1 flex flex-wrap gap-1.5" data-testid="enforcer-walk-chips">
                    {(WALK_CHIPS[lang][walkStep] || []).map((chip) => (
                      <button
                        key={chip}
                        onClick={() => { setQuestion(chip); ask("moment", chip); }}
                        disabled={busy}
                        data-testid="enforcer-walk-chip"
                        className="rounded-full border border-[#d4af37]/50 px-2 py-1 text-[0.65rem] font-bold text-[#f0d27a] disabled:opacity-50"
                      >
                        {chip}
                      </button>
                    ))}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <button
                      onClick={() => goStep(walkStep - 1)}
                      disabled={walkStep === 0}
                      data-testid="enforcer-walk-back"
                      className="rounded-sm border border-white/15 px-2 py-1 text-[0.65rem] font-bold text-zinc-200 disabled:opacity-40"
                    >
                      ← {t.back}
                    </button>
                    <button
                      onClick={() => speakStep(walkStep, walkPayload)}
                      data-testid="enforcer-walk-speak"
                      className="rounded-sm border border-white/15 px-2 py-1 text-[0.65rem] font-bold text-zinc-200"
                    >
                      🔊 {t.speak}
                    </button>
                    <button
                      onClick={() => speakStep(walkStep, walkPayload)}
                      data-testid="enforcer-walk-repeat"
                      className="rounded-sm border border-white/15 px-2 py-1 text-[0.65rem] font-bold text-zinc-200"
                    >
                      ↻ {t.repeatStep}
                    </button>
                    <button
                      onClick={() => startWalkthrough(true)}
                      data-testid="enforcer-walk-restart"
                      className="rounded-sm border border-white/15 px-2 py-1 text-[0.65rem] font-bold text-zinc-200"
                    >
                      {t.restartWalk}
                    </button>
                    {walkStep < WALKTHROUGH[lang].length - 1 ? (
                      <button
                        onClick={() => goStep(walkStep + 1)}
                        data-testid="enforcer-walk-next"
                        className="rounded-sm bg-[#34C759] px-3 py-1 text-[0.65rem] font-black text-black"
                      >
                        {t.next} →
                      </button>
                    ) : (
                      <button
                        onClick={() => {
                          exitWalkthrough();
                          localStorage.setItem("enforcer_walk_step", "0");
                          setMode("moment");
                        }}
                        data-testid="enforcer-walk-done"
                        className="rounded-sm bg-[#34C759] px-3 py-1 text-[0.65rem] font-black text-black"
                      >
                        {t.ask} →
                      </button>
                    )}
                  </div>
                  <p className="mt-2 text-[0.6rem] text-zinc-500" data-testid="enforcer-walk-voice-hint">
                    🎙 {t.walkVoiceHint}
                  </p>
                </div>
              )}

              <label className="mt-2 flex items-center gap-1.5 text-[0.65rem] text-zinc-400">
                <input
                  type="checkbox"
                  checked={autoSpeak}
                  onChange={(e) => {
                    setAutoSpeak(e.target.checked);
                    localStorage.setItem(
                      "enforcer_auto_speak",
                      e.target.checked ? "1" : "0"
                    );
                  }}
                  data-testid="enforcer-auto-speak"
                />
                {t.autoSpeak}
              </label>
              {voiceMsg && (
                <p className="mt-1 text-[0.65rem] text-amber-400" data-testid="enforcer-voice-msg">
                  {voiceMsg}
                </p>
              )}
              {history.length > 0 && (
                <div className="mt-2 space-y-1" data-testid="enforcer-history">
                  {history.slice(0, -1).map((h, i) => (
                    <p key={i} className="text-[0.65rem] leading-relaxed text-zinc-500">
                      <span className="font-bold text-zinc-400">{t.you}:</span> {h.q}
                    </p>
                  ))}
                </div>
              )}

              {busy && (
                <p className="mt-2 text-xs text-zinc-400" data-testid="trader-intel-thinking">
                  {t.thinking}
                </p>
              )}
              {answer && !busy && (
                <div className="mt-2" data-testid="trader-intel-answer">
                  {source && (
                    <span
                      className={`inline-block rounded-sm px-1.5 py-0.5 text-[0.6rem] font-black tracking-wider ${
                        source === t.sourceScripted
                          ? "bg-amber-400/15 text-amber-400"
                          : "bg-[#34C759]/15 text-[#34C759]"
                      }`}
                      data-testid="trader-intel-source"
                    >
                      {source}
                    </span>
                  )}
                  <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-zinc-200">
                    {answer}
                  </p>
                  <button
                    onClick={speak}
                    data-testid="trader-intel-speak"
                    className="mt-2 rounded-sm border border-white/15 px-2 py-1 text-[0.65rem] font-bold text-zinc-200"
                  >
                    🔊 {speaking ? t.stopSpeak : t.speak}
                  </button>
                </div>
              )}
              <p className="mt-2 border-t border-white/5 pt-2 text-[0.6rem] leading-relaxed text-zinc-500">
                {t.disclaimer}
              </p>
            </div>
          )}
        </section>
      )}

      <button
        onClick={() => { if (open) exitWalkthrough(); setOpen((v) => !v); }}
        data-testid="trader-intelligence-toggle"
        aria-expanded={open}
        className="flex items-center gap-2 rounded-full border border-[#34C759]/70 bg-[#0D0D0F]/95 py-1 pl-1 pr-3 text-[0.65rem] font-black tracking-widest text-[#34C759] shadow-xl"
      >
        <img
          src={ENFORCER_AVATAR_SRC}
          alt={ENFORCER_AVATAR_ALT}
          data-testid="enforcer-avatar-toggle"
          className={`h-9 w-9 rounded-full object-cover ring-2 ${
            speaking ? "ring-[#34C759]" : listening ? "ring-amber-400" : "ring-[#d4af37]/70"
          }`}
        />
        {t.traderSlot} · {t.teacherSlot} 🎓
      </button>
    </div>
  );
}
