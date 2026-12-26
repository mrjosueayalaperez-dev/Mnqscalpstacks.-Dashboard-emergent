import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import {
  COPY,
  MODES,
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
import { SECTION_TARGETS, parseVoiceControl, parseNavigationIntent, sectionAnswer } from "./enforcerVoiceControl";
import {
  ENFORCER_ROLES,
  normalizeEnforcerRole,
  classifyEnforcerRole,
} from "./enforcerRoles";
import TeacherIntelligence from "./TeacherIntelligence";
import { TEACHER_AVATAR_SRC, TEACHER_AVATAR_ALT } from "./teacherRoles";
import { voiceProfile, parseVoiceMetaCommand, VOICE_COPY, shouldRelisten, REST_VISEME, gatewayErrorLabel, aiRouteLabel } from "./characterVoice";
import { MouthOverlay, FaceOverlay, speakCharacter, stopCharacterSpeech, unlockSpeech } from "./AvatarMouth";
import { syncLabel } from "./dualAvatarMimic";
import { mergeMemory } from "./crossDeviceMemory";
import { recordFeedback, learnFromTurn, loadPreferences, savePreferences } from "./learningLoop";
import { classifyIntent, isOpenQuestion } from "./conversationFocus";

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
 *
 * Two characters side by side (founder Dec 19, 2026): TEACHER
 * (navy/gold, warmer voice, Lesson/Coach/Research,
 * trade_permission=false) and THE ENFORCER (emerald headset,
 * deeper/firmer voice, Teach/Watch/Command). Switching character
 * never loses the conversation: shared history, both panels stay
 * mounted. Conversational voice loop both: listen -> think ->
 * speak -> listen, barge-in, repeat/slower/stop EN/ES, hands-free
 * toggle, wake greeting, typed fallback if the mic is denied.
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
  const [feedback, setFeedback] = useState(null);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [viseme, setViseme] = useState(REST_VISEME);
  const [syncSource, setSyncSource] = useState("ESTIMATED_TEXT_TIMELINE");
  // Teacher face state lifted from TeacherIntelligence so the
  // immersive/duo/toggle Teacher portraits listen/think/speak with
  // the Teacher's own voice — not the Enforcer's state variables.
  const [teacherFace, setTeacherFace] = useState(
    { state: "idle", viseme: REST_VISEME, syncSource: "ESTIMATED_TEXT_TIMELINE" });
  const [history, setHistory] = useState(() => {
    try { return JSON.parse(localStorage.getItem("enforcer_history") || "[]").slice(-12); }
    catch (e) { return []; }
  });
  const [teacherWake, setTeacherWake] = useState(0);
  const [teacherStop, setTeacherStop] = useState(0);
  const [teacherHandsFree, setTeacherHandsFree] = useState(false);
  const [voiceMsg, setVoiceMsg] = useState("");
  const [autoSpeak, setAutoSpeak] = useState(
    () => localStorage.getItem("enforcer_auto_speak") !== "0"
  );
  const [handsFree, setHandsFree] = useState(
    () => localStorage.getItem("enforcer_hands_free") === "1"
  );
  const [greetingSignal, setGreetingSignal] = useState(0);
  // Immersive living characters (founder Dec 21, 2026): pressing a
  // face expands that character large over the dashboard (dashboard
  // stays visible behind a translucent backdrop) — sitting across
  // from the AI, not a picture over a chat box. Minimize returns to
  // the dock panel without ending the conversation.
  const [immersive, setImmersive] = useState(false);
  const [pendingCommand, setPendingCommand] = useState(null);
  const [commandAccount, setCommandAccount] = useState(null);
  const [commandBusy, setCommandBusy] = useState(false);
  const [walkStep, setWalkStep] = useState(null);
  const [walkPayload, setWalkPayload] = useState(null);
  const highlightRef = useRef(null);
  const inputRef = useRef(null);
  const rateFactorRef = useRef(1);
  const lastSpokenRef = useRef("");
  const handsFreeRef = useRef(handsFree);
  handsFreeRef.current = handsFree;
  const enforcerGreetedRef = useRef(0);
  const listenRef = useRef(null);
  const recognitionRef = useRef(null);
  const conversationStoppedRef = useRef(false);
  const busyRef = useRef(false);
  const speakingRef = useRef(false);
  const openRef = useRef(false);
  const slotRef = useRef("trader");
  const autoSpeakRef = useRef(autoSpeak);
  autoSpeakRef.current = autoSpeak;
  const lastAskRef = useRef(0);
  const lastSectionRef = useRef(null);
  const t = COPY[lang];
  busyRef.current = busy || commandBusy;
  speakingRef.current = speaking;
  openRef.current = open;
  slotRef.current = slot;

  useEffect(() => {
    try { localStorage.setItem("enforcer_history", JSON.stringify(history.slice(-12))); }
    catch (e) { /* storage full/blocked: thread still lives in memory */ }
  }, [history]);

  // V4 cross-device: merge authenticated server memory once on
  // mount (phone <-> desktop continuity), then push merged
  // preferences/history back. Preferences/history only — the
  // merge strips strategy/risk/permission keys both sides.
  const crossDeviceLoadedRef = useRef(false);
  useEffect(() => {
    let alive = true;
    axios.get(`${API}/trader-intelligence/cross-device`,
      { withCredentials: true, timeout: 7000 })
      .then((res) => {
        if (!alive || crossDeviceLoadedRef.current) return;
        crossDeviceLoadedRef.current = true;
        const merged = mergeMemory(
          { preferences: loadPreferences(), history },
          res.data || {});
        savePreferences(merged.preferences);
        if (merged.history.length) setHistory(merged.history);
      })
      .catch(() => { crossDeviceLoadedRef.current = true; });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    if (!crossDeviceLoadedRef.current || !history.length) return undefined;
    const id = window.setTimeout(() => {
      axios.put(`${API}/trader-intelligence/cross-device`,
        { preferences: { ...loadPreferences(), updated_at: new Date().toISOString() },
          history: history.slice(-12) },
        { withCredentials: true, timeout: 7000 }).catch(() => {});
    }, 1500);
    return () => window.clearTimeout(id);
  }, [history]);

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
      axios.get(`${API}${path}`, { withCredentials: true, timeout: 7000 })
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
    try { stopCharacterSpeech(); setViseme(REST_VISEME); } catch (e) { /* noop */ }
    setSpeaking(false);
    setWalkStep(null);
  }, [clearHighlight]);

  const speakText = useCallback(
    (text, opts = {}) => {
      if (!text) return;
      if (!opts.keepLast) lastSpokenRef.current = text;
      // Dec 24 device test: panel said "Speaking..." with no audio.
      // Speaking state now starts only on actual TTS start.
      setVoiceMsg(lang === "es" ? "Preparando voz…" : "Preparing voice…");
      speakCharacter({
        character: "enforcer",
        lang,
        text,
        rateFactor: rateFactorRef.current,
        onViseme: setViseme,
        onSyncSource: setSyncSource,
        onStart: () => { setSpeaking(true); speakingRef.current = true; setVoiceMsg(""); },
        onError: (kind) => {
          setSpeaking(false); speakingRef.current = false;
          setVoiceMsg(kind === "blocked" || kind === "unsupported"
            ? VOICE_COPY[lang].voiceBlocked
            : VOICE_COPY[lang].voiceError);
        },
        onEnd: () => {
          setSpeaking(false);
          speakingRef.current = false;
          setViseme(REST_VISEME);
          if (shouldRelisten({ handsFree: handsFreeRef.current, active: openRef.current && slotRef.current === "trader", busy: busyRef.current, speaking: false, stopped: conversationStoppedRef.current })) {
            window.setTimeout(() => listenRef.current && listenRef.current(), 350);
          }
        },
      });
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
    (section, who) => {
      // V3 (Dec 22): the immersive overlay (z-10001) covered the
      // highlight — "show me the indicators" scrolled behind it
      // and the founder saw nothing. Minimize first, then paint
      // after the dock settles so the section is actually visible.
      setImmersive(false);
      const targets = SECTION_TARGETS[section] || [];
      const find = () => {
        for (const id of targets) {
          const el = document.querySelector(`[data-testid="${id}"]`) ||
            document.getElementById(id);
          if (el && el.getClientRects().length) return el;
        }
        return null;
      };
      let el = find();
      if (!el) {
        // Section may live inside collapsed More Tools (phone +
        // desktop): expand it once, then look again.
        const toggle = document.querySelector('[data-testid="more-tools-toggle"]');
        if (toggle && !document.querySelector('[data-testid="more-tools-content"]')) {
          toggle.click();
          el = find();
        }
      }
      const paint = (node) => {
        clearHighlight();
        const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
        node.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
        node.dataset.enforcerPrevOutline = node.style.outline || "";
        node.dataset.enforcerPrevShadow = node.style.boxShadow || "";
        node.style.outline = who === "teacher" ? "4px solid #d4af37" : "4px solid #34C759";
        node.style.outlineOffset = "3px";
        node.style.boxShadow = who === "teacher"
          ? "0 0 0 5px rgba(30,58,95,0.65), 0 0 28px rgba(212,175,55,0.55)"
          : "0 0 0 5px rgba(212,175,55,0.35), 0 0 28px rgba(52,199,89,0.45)";
        highlightRef.current = node;
        window.setTimeout(clearHighlight, 12000);
      };
      if (el) {
        window.setTimeout(() => paint(el), 380);
        return true;
      }
      // Late-render retry (chart mode switch / lazy panel): the
      // spoken answer goes out now, highlight lands when it mounts.
      window.setTimeout(() => { const late = find(); if (late) paint(late); }, 800);
      return false;
    },
    [clearHighlight]
  );

  const ask = useCallback(
    async (askMode, askQuestion, askRole) => {
      unlockSpeech(); // typed/Enter/tap is the gesture that frees TTS
      let roleForAsk = normalizeEnforcerRole(askRole || intelligenceRole);
      const spoken = String(askQuestion || "").trim();
      if (spoken) {
        const meta = parseVoiceMetaCommand(spoken);
        if (meta) {
          const v = VOICE_COPY[lang];
          if (meta === "stop") {
            try { stopCharacterSpeech(); setViseme(REST_VISEME); } catch (e) { /* noop */ }
            setSpeaking(false);
            setVoiceMsg(v.stopped);
          } else if (meta === "repeat") {
            if (lastSpokenRef.current) speakText(lastSpokenRef.current, { keepLast: true });
          } else if (meta === "slower" || meta === "faster") {
            rateFactorRef.current = meta === "slower"
              ? Math.max(0.6, rateFactorRef.current * 0.85)
              : Math.min(1.4, rateFactorRef.current * 1.15);
            setVoiceMsg(meta === "slower" ? v.slower : v.faster);
            if (lastSpokenRef.current) speakText(lastSpokenRef.current, { keepLast: true });
          } else {
            const on = meta === "hands_free_on";
            setHandsFree(on);
            handsFreeRef.current = on;
            conversationStoppedRef.current = !on;
            if (on) { setAutoSpeak(true); autoSpeakRef.current = true; localStorage.setItem("enforcer_auto_speak", "1"); }
            localStorage.setItem("enforcer_hands_free", on ? "1" : "0");
            setVoiceMsg(on ? v.handsFreeOn : v.handsFreeOff);
            if (on) speakText(v.handsFreeOn);
          }
          return;
        }
        const confirmation = parseConfirmation(spoken);
        if (pendingCommand && confirmation === "confirm") {
          await confirmCommand();
          return;
        }
        if (pendingCommand && confirmation === "cancel") {
          cancelCommand();
          return;
        }
        const nav = parseNavigationIntent(spoken, lastSectionRef.current);
        if (nav && nav.type === "show" && (isOpenQuestion(spoken) || /^(what|why|how|explain|describe|tell me about|qué|que es|por qué|explica|describe|háblame)/i.test(spoken))) {
          // Advanced v2: explain/why/teach about a section still
          // highlights it, then the real AI answers first below —
          // no canned section script intercepting the question.
          setSlot("trader");
          exitWalkthrough();
          lastSectionRef.current = nav.section;
          showSection(nav.section);
        } else if (nav) {
          // Dec 20 acceptance: show/go/open/explain + section always
          // answers + scrolls/highlights, spoken, in thread memory.
          setSlot("trader");
          exitWalkthrough();
          let text;
          if (nav.type === "clarify") {
            text = sectionAnswer("clarify", lang, true);
          } else {
            lastSectionRef.current = nav.section;
            const shown = showSection(nav.section);
            text = sectionAnswer(nav.section, lang, shown);
          }
          setAnswer(text);
          setSource(t.sourceScripted);
          setHistory((h) => [...h.slice(-11), { q: spoken, a: text, who: "enforcer" }]);
          if (autoSpeakRef.current || handsFreeRef.current) speakText(cleanForSpeech(text));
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
        const control = parseVoiceControl(spoken, lastSectionRef.current);
        if (control) {
          if (control.type === "stop_speaking") {
            try { stopCharacterSpeech(); setViseme(REST_VISEME); } catch (e) { /* noop */ }
            setSpeaking(false);
            return;
          }
          if (control.type === "language") { pickLang(control.lang); return; }
          if (control.type === "slot") { setSlot(control.slot); return; }
          if (control.type === "show" || control.type === "clarify") {
            setSlot("trader");
            const shown = control.section ? showSection(control.section) : true;
            if (control.section) lastSectionRef.current = control.section;
            const text = sectionAnswer(control.section || "clarify", lang, shown);
            setAnswer(text);
            setSource(t.sourceScripted);
            setHistory((h) => [...h.slice(-11), { q: spoken, a: text, who: "enforcer" }]);
            if (autoSpeakRef.current || handsFreeRef.current) speakText(cleanForSpeech(text));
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
      if (busy) {
        // Never swallow a typed question silently (Dec 20 defect).
        setVoiceMsg(t.thinking);
        return;
      }
      lastAskRef.current = Date.now();
      setBusy(true);
      setSource("");
      // Immediate visible acknowledgement — the panel must react
      // the moment Enter/Ask is pressed, not up to a minute later.
      setAnswer(t.thinking);
      let text = "";
      let src = "";
      try {
        const res = await axios.post(
          `${API}/trader-intelligence/chat`,
          {
            message: askQuestion,
            mode: askMode,
            intelligence_role: roleForAsk,
            answer_style: "direct_first_concise_evidence_labeled_no_status_preamble",
            language: lang,
            history: history.slice(-6),
          },
          { withCredentials: true, timeout: 18000 }
        );
        text = String((res.data && res.data.answer) || "").trim();
        src = (res.data && res.data.source) || (lang === "es" ? "FUENTE NO VERIFICADA" : "SOURCE UNVERIFIED");
        const routeNote = aiRouteLabel(res.data && res.data.route, lang);
        if (routeNote) setVoiceMsg(routeNote);
        if (!text) throw new Error("empty gateway answer");
      } catch (e) {
        // Gateway/auth/timeout/empty: VISIBLE reason + labeled
        // SCRIPTED/CONTEXT answer. Context fetch is time-boxed;
        // even with no context the local role answer still replies.
        setVoiceMsg(`${VOICE_COPY[lang].gatewayFallback} (${gatewayErrorLabel(e, lang)})`);
        try {
          text = await Promise.race([
            fallback(askMode, askQuestion, roleForAsk),
            new Promise((resolve) => window.setTimeout(
              () => resolve(buildFallbackAnswer(askMode, askQuestion, null, lang, roleForAsk)), 7000)),
          ]);
        } catch (err) {
          text = buildFallbackAnswer(askMode, askQuestion, null, lang, roleForAsk);
        }
        src = t.sourceScripted;
      } finally {
        setBusy(false);
      }
      if (!String(text || "").trim()) {
        text = buildFallbackAnswer(askMode, askQuestion, null, lang, roleForAsk);
        src = t.sourceScripted;
      }
      setAnswer(text);
      setSource(src);
      if (askQuestion) {
        setHistory((h) => [...h.slice(-11), { q: askQuestion, a: text, who: "enforcer" }]);
      }
      if ((autoSpeakRef.current || handsFreeRef.current) && text) {
        // Dec 20: speak the concise direct answer only (2-4
        // sentences incl. its own follow-up offer) — no dump,
        // no appended chip.
        speakText(cleanForSpeech(text, lang, askQuestion));
      }
    },
    [busy, fallback, history, lang, speakText, t.roleNotes, t.sourceScripted, t.thinking, pendingCommand, confirmCommand, cancelCommand, prepareCommand, showSection, startWalkthrough, exitWalkthrough, intelligenceRole, pickRole, pickLang]
  );

  const speak = () => {
    if (speaking) {
      stopCharacterSpeech(); setViseme(REST_VISEME);
      setSpeaking(false);
      return;
    }
    unlockSpeech();
    speakText(cleanForSpeech(answer));
  };

  const stopConversation = (announce = true) => {
    conversationStoppedRef.current = true;
    setHandsFree(false);
    handsFreeRef.current = false;
    localStorage.setItem("enforcer_hands_free", "0");
    try { recognitionRef.current?.abort(); } catch (e) { /* noop */ }
    recognitionRef.current = null;
    try { stopCharacterSpeech(); setViseme(REST_VISEME); } catch (e) { /* noop */ }
    setListening(false);
    setSpeaking(false);
    speakingRef.current = false;
    if (announce) setVoiceMsg(VOICE_COPY[lang].handsFreeOff);
  };

  const startConversation = (greetingText) => {
    // ONE tap (founder Dec 20): enable spoken answers + hands-free
    // listening together, then listen immediately. The browser may
    // ask microphone permission on this first tap only.
    conversationStoppedRef.current = false;
    setAutoSpeak(true);
    autoSpeakRef.current = true;
    localStorage.setItem("enforcer_auto_speak", "1");
    setHandsFree(true);
    handsFreeRef.current = true;
    localStorage.setItem("enforcer_hands_free", "1");
    setVoiceMsg(VOICE_COPY[lang].handsFreeOn);
    // Wake greeting is spoken first (lip-sync); onEnd relistens
    // hands-free, so the mic never hears the greeting itself.
    if (greetingText) speakText(greetingText);
    else listen();
  };

  const wakeEnforcer = () => {
    unlockSpeech();
    openRef.current = true;
    slotRef.current = "trader";
    setOpen(true);
    setImmersive(true);
    setSlot("trader");
    const greeting = lang === "es"
      ? "Soy EL EJECUTOR. Te escucho — pregúntame natural, o di muéstrame los indicadores."
      : "Enforcer here. I am listening — ask me what needs attention, or say show me the indicators.";
    setAnswer(greeting);
    setSource(t.sourceScripted);
    startConversation(greeting);
  };

  // Press-the-avatar toggle (founder Dec 20): press Enforcer face ->
  // alive (greeting, lip-sync, hands-free); press again -> stop.
  const toggleEnforcerAvatar = () => {
    if (handsFreeRef.current && slotRef.current === "trader") stopConversation();
    else wakeEnforcer();
  };
  const toggleTeacherFace = () => {
    unlockSpeech();
    if (slot === "teacher" && teacherHandsFree) {
      setTeacherStop((n) => n + 1);
      setImmersive(false);
      return;
    }
    setOpen(true);
    setImmersive(true);
    setSlot("teacher");
    setTeacherWake((n) => n + 1);
  };

  const listen = () => {
    if (!openRef.current || slotRef.current !== "trader") return;
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      setVoiceMsg(VOICE_COPY[lang].micUnsupported);
      inputRef.current?.focus();
      return;
    }
    if (recognitionRef.current) return;
    if (speakingRef.current) { // barge-in: interrupt myself, listen to you
      try { stopCharacterSpeech(); setViseme(REST_VISEME); } catch (e) { /* noop */ }
      setSpeaking(false);
      speakingRef.current = false;
      setVoiceMsg(VOICE_COPY[lang].bargeIn);
    }
    try {
      const rec = new Rec();
      recognitionRef.current = rec;
      rec.lang = voiceProfile("enforcer").recognitionLang[lang];
      rec.continuous = true;
      rec.interimResults = true;
      let handledFinal = false;
      rec.onresult = (ev) => {
        let interim = "";
        for (let i = ev.resultIndex || 0; i < ev.results.length; i += 1) {
          const result = ev.results[i];
          const transcript = result?.[0]?.transcript || "";
          if (result.isFinal) {
            if (handledFinal) return;
            handledFinal = true;
            const text = transcript.trim();
            try { rec.stop(); } catch (e) { /* noop */ }
            if (!text) return;
            setQuestion(text);
            const cmd = walkStep !== null ? parseWalkCommand(text) : null;
            if (cmd === "next") goStep(walkStep + 1);
            else if (cmd === "back") goStep(walkStep - 1);
            else if (cmd === "repeat") speakStep(walkStep, walkPayload);
            else if (cmd === "stop") exitWalkthrough();
            else ask(mode, text);
            return;
          }
          interim += transcript;
        }
        if (interim.trim()) setQuestion(interim.trim());
      };
      rec.onend = () => {
        if (recognitionRef.current === rec) recognitionRef.current = null;
        setListening(false);
        // Silence/timeout is not a press: keep the conversation open.
        if (!handledFinal && shouldRelisten({ handsFree: handsFreeRef.current, active: openRef.current && slotRef.current === "trader", busy: busyRef.current, speaking: speakingRef.current, stopped: conversationStoppedRef.current })) {
          window.setTimeout(() => listenRef.current && listenRef.current(), 500);
        }
      };
      rec.onerror = (ev) => {
        const denied = ev && (ev.error === "not-allowed" || ev.error === "service-not-allowed");
        if (denied) {
          conversationStoppedRef.current = true;
          setHandsFree(false);
          handsFreeRef.current = false;
          localStorage.setItem("enforcer_hands_free", "0");
          setVoiceMsg(VOICE_COPY[lang].micDenied);
          inputRef.current?.focus(); // typed fallback
        }
        // no-speech/aborted/network: onend restarts while hands-free.
      };
      setListening(true);
      rec.start();
    } catch (e) {
      recognitionRef.current = null;
      setListening(false);
      setVoiceMsg(VOICE_COPY[lang].micError);
    }
  };
  listenRef.current = listen;

  // Wake greeting on open (spoken only with auto-speak/hands-free).
  useEffect(() => {
    if (!open) return;
    setGreetingSignal((n) => n + 1);
    if (slot === "trader" && !answer && enforcerGreetedRef.current === 0) {
      enforcerGreetedRef.current = 1;
      const greeting = lang === "es"
        ? "Soy EL EJECUTOR. Tres inteligencias: ENSEÑA, VIGILA y COMANDO. Pregúntame por voz o texto; di manos libres para el bucle de voz, o cruza al TEACHER para lecciones."
        : "Enforcer here — Teach, Watch, Command. I give you the verdict, the evidence, and the why. Ask by voice or text; say show me the indicators and I will take you there.";
      setAnswer(greeting);
      setSource(t.sourceScripted);
      if (autoSpeakRef.current || handsFreeRef.current) speakText(greeting);
      else if (handsFreeRef.current) listenRef.current && listenRef.current();
    } else if (slot === "trader" && handsFreeRef.current && !speakingRef.current) {
      conversationStoppedRef.current = false;
      listenRef.current && listenRef.current();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (open && slot === "trader") return;
    try { recognitionRef.current?.abort(); } catch (e) { /* noop */ }
    recognitionRef.current = null;
    setListening(false);
  }, [open, slot]);

  return (
    <div
      className="fixed right-[14px] bottom-[76px] md:bottom-6 z-[10000] flex max-w-[calc(100vw-28px)] flex-col items-end gap-2"
      data-testid="trader-intelligence-dock"
    >
      {open && immersive && (
        <div
          className="fixed inset-0 z-[9999] bg-black/60 backdrop-blur-[2px]"
          data-testid="immersive-character-backdrop"
          aria-hidden="true"
          onClick={() => setImmersive(false)}
        />
      )}
      {open && (
        <section
          className={immersive
            ? "immersive-character fixed inset-x-3 top-3 bottom-3 z-[10001] overflow-y-auto overscroll-contain rounded-xl border border-[#d4af37]/70 bg-[#0D0D0F]/95 p-4 shadow-2xl md:inset-x-auto md:left-1/2 md:top-6 md:bottom-6 md:w-[min(880px,94vw)] md:-translate-x-1/2"
            : "w-[min(370px,92vw)] max-h-[calc(100dvh-170px)] overflow-y-auto rounded-md border border-[#d4af37]/60 bg-[#0D0D0F] p-3 shadow-2xl"}
          data-testid="trader-intelligence-panel"
          data-immersive={immersive ? "true" : "false"}
          aria-label={t.title}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={toggleEnforcerAvatar}
                aria-pressed={handsFree && slot === "trader"}
                aria-label={`${handsFree && slot === "trader" ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar} — ${t.title}`}
                title={handsFree && slot === "trader" ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar}
                className={`relative shrink-0 cursor-pointer rounded-full p-[2px] transition-all duration-300 hover:scale-[1.04] active:scale-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#34C759] ${
                  speaking
                    ? "bg-[#34C759] shadow-[0_0_18px_rgba(52,199,89,0.75)]"
                    : listening
                      ? "bg-amber-400 shadow-[0_0_18px_rgba(251,191,36,0.75)]"
                      : "bg-gradient-to-br from-[#34C759] to-[#d4af37] shadow-[0_4px_14px_rgba(0,0,0,0.45)]"
                }`}
                data-testid="enforcer-avatar-press"
                data-avatar-state={pendingCommand ? "confirm" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
              >
                <img
                  src={ENFORCER_AVATAR_SRC}
                  alt={ENFORCER_AVATAR_ALT}
                  data-testid="enforcer-avatar"
                  className={`avatar-alive avatar-alive--enforcer avatar-alive--${pendingCommand ? "thinking" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"} h-14 w-14 rounded-full object-cover motion-reduce:animate-none`}
                />
                <FaceOverlay testId="enforcer-face-v4" character="enforcer"
                  state={pendingCommand ? "confirm" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
                  viseme={viseme} />
                <MouthOverlay character="enforcer"
                  testId="enforcer-avatar-mouth"
                  state={pendingCommand ? "confirm" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
                  viseme={viseme} syncSource={syncSource} lang={lang}
                />
                <span aria-hidden="true" data-testid="enforcer-avatar-dot"
                  className={`absolute bottom-0.5 right-0.5 h-3 w-3 rounded-full border-2 border-[#0D0D0F] ${listening ? "bg-amber-400" : speaking ? "bg-[#34C759]" : handsFree && slot === "trader" ? "bg-emerald-400" : "bg-zinc-500"}`} />
              </button>
              <div>
              <h2 className="text-sm font-black tracking-wide text-white">{t.title}</h2>
              <p className="text-[0.6rem] font-bold tracking-wider text-[#34C759]" data-testid="enforcer-avatar-role">
                {t.avatarRole}
              </p>
              <p className="text-[0.6rem] text-zinc-400" data-testid="enforcer-avatar-status" aria-live="polite">
                {avatarStatus} · {slot === "teacher"
                  ? (teacherHandsFree ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar)
                  : (handsFree ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar)}
              </p>
              <p className="text-[0.65rem] text-zinc-400">{t.subtitle}</p>
              <p className="mt-0.5 text-[0.6rem] font-bold tracking-wider text-amber-400">
                {t.paperOnly}
              </p>
              <p className="mt-0.5 text-[0.6rem] text-zinc-500" data-testid="enforcer-sync-source">
                {syncLabel(slot === "teacher" ? teacherFace.syncSource : syncSource, lang)}
              </p>
              </div>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-2">
              <button
                type="button"
                data-testid="character-close-x"
                aria-label={lang === "es" ? "Cerrar ventana del personaje" : "Close character window"}
                title={lang === "es" ? "Cerrar" : "Close"}
                onClick={() => { exitWalkthrough(); stopConversation(false); setTeacherStop((n) => n + 1); setImmersive(false); setOpen(false); }}
                className="flex h-12 w-12 items-center justify-center rounded-full border-2 border-red-400/80 bg-red-500/15 text-3xl font-black leading-none text-red-200 shadow-lg transition hover:bg-red-500/30 active:scale-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-300"
              >
                ×
              </button>
            <div className="flex overflow-hidden rounded-sm border border-white/15">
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
          </div>

          {immersive && (
            <div className="mt-3 flex shrink-0 flex-col items-center gap-2 text-center" data-testid="immersive-character-hero">
              <span className="relative inline-block">
                <img
                  src={slot === "teacher" ? TEACHER_AVATAR_SRC : ENFORCER_AVATAR_SRC}
                  alt={slot === "teacher" ? TEACHER_AVATAR_ALT : ENFORCER_AVATAR_ALT}
                  data-testid="immersive-character-portrait"
                  className={`avatar-alive ${slot === "teacher" ? `avatar-alive--teacher avatar-alive--${teacherFace.state}` : `avatar-alive--enforcer avatar-alive--${listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}`} h-32 w-32 shrink-0 rounded-full object-cover object-top ring-4 motion-reduce:animate-none sm:h-40 sm:w-40 md:h-56 md:w-56 ${slot === "teacher" ? "ring-[#d4af37]/80" : speaking ? "ring-[#34C759]" : listening ? "ring-amber-400" : "ring-[#34C759]/70"}`}
                />
                <FaceOverlay testId="immersive-face-v4"
                  character={slot === "teacher" ? "teacher" : "enforcer"}
                  state={slot === "teacher" ? teacherFace.state : pendingCommand ? "confirm" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
                  viseme={slot === "teacher" ? teacherFace.viseme : viseme} />
                {(
                  <MouthOverlay character={slot === "teacher" ? "teacher" : "enforcer"} testId="immersive-character-mouth"
                    state={slot === "teacher" ? teacherFace.state : pendingCommand ? "confirm" : listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
                    viseme={slot === "teacher" ? teacherFace.viseme : viseme}
                    syncSource={slot === "teacher" ? teacherFace.syncSource : syncSource} lang={lang} />
                )}
              </span>
              <p className="text-base font-black tracking-widest text-white">
                {slot === "teacher" ? t.teacherSlot : t.title}
              </p>
              <p className="text-[0.65rem] font-bold tracking-wider text-zinc-400" aria-live="polite">
                {avatarStatus} · {t.paperOnly}
              </p>
              <div className="flex flex-wrap justify-center gap-1.5" data-testid="immersive-character-controls">
                <button type="button" data-testid="immersive-wake"
                  onClick={() => { if (slot === "teacher") { unlockSpeech(); setTeacherWake((n) => n + 1); } else wakeEnforcer(); }}
                  className="rounded-full border border-[#34C759]/70 px-3 py-1.5 text-[0.65rem] font-black tracking-widest text-[#34C759]">
                  {lang === "es" ? "DESPERTAR / HABLAR" : "WAKE / TALK"}
                </button>
                <button type="button" data-testid="immersive-interrupt"
                  onClick={() => { try { stopCharacterSpeech(); setViseme(REST_VISEME); } catch (e) { /* noop */ } setSpeaking(false); speakingRef.current = false; if (slot === "teacher") setTeacherStop((n) => n + 1); }}
                  className="rounded-full border border-amber-400/70 px-3 py-1.5 text-[0.65rem] font-black tracking-widest text-amber-300">
                  {lang === "es" ? "INTERRUMPIR" : "INTERRUPT"}
                </button>
                <button type="button" data-testid="immersive-minimize"
                  onClick={() => setImmersive(false)}
                  className="rounded-full border border-white/25 px-3 py-1.5 text-[0.65rem] font-black tracking-widest text-zinc-200">
                  {lang === "es" ? "MINIMIZAR" : "MINIMIZE"}
                </button>
                <button type="button" data-testid="immersive-close"
                  onClick={() => { exitWalkthrough(); stopConversation(false); setTeacherStop((n) => n + 1); setImmersive(false); setOpen(false); }}
                  className="rounded-full border border-red-400/60 px-3 py-1.5 text-[0.65rem] font-black tracking-widest text-red-300">
                  {lang === "es" ? "CERRAR" : "CLOSE"}
                </button>
              </div>
            </div>
          )}

          {/* Two characters side by side — switch without losing
              the conversation (shared history, panels stay mounted) */}
          <div className="mt-2 flex items-center justify-center gap-3" data-testid="character-duo">
            <button
              onClick={toggleTeacherFace}
              aria-label={`${slot === "teacher" && teacherHandsFree ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar} — TEACHER`}
              data-testid="character-teacher-face"
              aria-pressed={slot === "teacher"}
              className="flex flex-col items-center gap-0.5"
            >
              <span className="relative inline-block shrink-0">
                <img src={TEACHER_AVATAR_SRC} alt={TEACHER_AVATAR_ALT}
                  className={`avatar-alive avatar-alive--teacher avatar-alive--${teacherFace.state} h-11 w-11 rounded-full object-cover object-top ring-2 motion-reduce:animate-none ${slot === "teacher" ? "ring-[#d4af37]" : "ring-[#1e3a5f] opacity-70"}`} />
                <FaceOverlay testId="teacher-duo-face" character="teacher"
                  state={teacherFace.state} viseme={teacherFace.viseme} />
                <MouthOverlay small character="teacher" testId="teacher-duo-mouth"
                  state={teacherFace.state} viseme={teacherFace.viseme}
                  syncSource={teacherFace.syncSource} lang={lang} />
              </span>
              <span className="text-[0.55rem] font-black tracking-widest text-[#f0d27a]">TEACHER</span>
            </button>
            <span className="text-[0.6rem] font-black text-zinc-500">⇄</span>
            <button
              onClick={toggleEnforcerAvatar}
              aria-label={`${slot === "trader" && handsFree ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar} — ${t.title}`}
              data-testid="character-enforcer-face"
              aria-pressed={slot === "trader"}
              className="flex flex-col items-center gap-0.5"
            >
              <span className="relative inline-block shrink-0">
                <img src={ENFORCER_AVATAR_SRC} alt={ENFORCER_AVATAR_ALT}
                  className={`avatar-alive avatar-alive--enforcer avatar-alive--${listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"} h-11 w-11 shrink-0 rounded-full object-cover ring-2 motion-reduce:animate-none ${slot === "trader" ? "ring-[#34C759]" : "ring-white/15 opacity-70"}`} />
                <FaceOverlay testId="enforcer-duo-face" character="enforcer"
                  state={listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
                  viseme={viseme} />
                <MouthOverlay small character="enforcer" testId="enforcer-duo-mouth"
                  state={listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
                  viseme={viseme} syncSource={syncSource} lang={lang} />
              </span>
              <span className="text-[0.55rem] font-black tracking-widest text-[#34C759]">{t.traderSlot}</span>
            </button>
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

          <div className={slot === "teacher" ? "" : "hidden"}>
            <TeacherIntelligence
              lang={lang}
              active={open && slot === "teacher"}
              greetingSignal={greetingSignal}
              sharedHistory={history}
              onHistory={(turn) => setHistory((h) => [...h.slice(-11), turn])}
              onSwitchToEnforcer={() => { setSlot("trader"); pickRole("command"); }}
              highlightSection={showSection}
              wakeSignal={teacherWake}
              stopSignal={teacherStop}
              onConversationChange={setTeacherHandsFree}
              onFaceChange={setTeacherFace}
            />
          </div>
          <div className={slot === "trader" ? "" : "hidden"}>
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
              <p className="mb-2 text-[0.65rem] font-bold leading-relaxed text-[#f0d27a]" data-testid="enforcer-ask-anything">
                {t.askAnything}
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
                  ref={inputRef}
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
                  onClick={toggleEnforcerAvatar}
                  disabled={busy}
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
              <p className="mt-1 text-[0.62rem] text-zinc-500" data-testid="enforcer-mic-state" aria-live="polite">
                {VOICE_COPY[lang].micState[listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"]}
                {" · "}{handsFree ? VOICE_COPY[lang].pressAvatarStop : VOICE_COPY[lang].pressAvatar}
              </p>
              <button
                onClick={() => { unlockSpeech(); speakText(VOICE_COPY[lang].voiceTestLine); }}
                data-testid="enforcer-voice-test"
                className="mt-1.5 rounded-sm border border-[#34C759]/60 px-2 py-1 text-[0.65rem] font-bold text-[#34C759]"
              >
                🔊 {VOICE_COPY[lang].voiceTest}
              </button>
              {voiceMsg && (
                <p className="mt-1 text-[0.65rem] text-amber-400" data-testid="enforcer-voice-msg" aria-live="polite">
                  {voiceMsg}
                </p>
              )}
              {history.length > 0 && (
                <div className="mt-2 space-y-1" data-testid="enforcer-history">
                  {history.slice(-4, -1).map((h, i) => (
                    <p key={i} className="text-[0.65rem] leading-relaxed text-zinc-500">
                      <span className="font-bold text-zinc-400">{t.you}:</span> {h.q}
                      {h.a ? <> — <span className="text-zinc-400">{String(h.a).slice(0, 140)}…</span></> : null}
                    </p>
                  ))}
                </div>
              )}

              {busy && (
                <p className="mt-2 text-xs text-zinc-400" data-testid="trader-intel-thinking">
                  {t.thinking}
                </p>
              )}
              {answer && (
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
                  <div className="mt-2 flex flex-wrap gap-1.5" data-testid="enforcer-followups">
                    {(t.roleChips[intelligenceRole] || []).map((chip) => (
                      <button
                        key={chip}
                        onClick={() => { setQuestion(chip); ask(intelligenceRole === "teach" ? "teach" : intelligenceRole === "command" ? "command" : "moment", chip, intelligenceRole); }}
                        disabled={busy || commandBusy}
                        data-testid="enforcer-followup-chip"
                        className="rounded-full border border-white/20 px-2 py-1 text-[0.65rem] font-bold text-zinc-200 disabled:opacity-50"
                      >
                        {chip}
                      </button>
                    ))}
                  </div>
                  <div className="mt-2 flex items-center gap-1.5" data-testid="enforcer-feedback">
                    <span className="text-[0.6rem] text-zinc-400">{lang === "es" ? "¿Te ayudó?" : "Helpful?"}</span>
                    {["up", "down"].map((rating) => (
                      <button
                        key={rating}
                        aria-label={rating === "up" ? "Thumbs up" : "Thumbs down"}
                        aria-pressed={feedback === rating}
                        onClick={() => {
                          setFeedback(rating);
                          recordFeedback({ persona: "enforcer", role: intelligenceRole, intent: classifyIntent(question), rating, question, at: Date.now() });
                          savePreferences(learnFromTurn(loadPreferences(), { question, intent: classifyIntent(question), language: lang }));
                        }}
                        data-testid={`enforcer-feedback-${rating}`}
                        className={`rounded-sm border px-2 py-1 text-[0.65rem] font-bold ${feedback === rating ? "border-[#34C759] text-[#34C759]" : "border-white/15 text-zinc-200"}`}
                      >
                        {rating === "up" ? "👍" : "👎"}
                      </button>
                    ))}
                    {feedback && <span className="text-[0.6rem] text-zinc-400">{lang === "es" ? "Gracias — aprendo tus preferencias, nunca cambio reglas sin el fundador." : "Thanks — I learn your preferences, never change rules without the founder."}</span>}
                  </div>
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
          </div>
        </section>
      )}

      <button
        onClick={() => {
          if (open) { exitWalkthrough(); stopConversation(false); setImmersive(false); setOpen(false); }
          else wakeEnforcer();
        }}
        data-testid="trader-intelligence-toggle"
        aria-expanded={open}
        className="flex max-w-full items-center gap-2 overflow-hidden rounded-full border border-[#34C759]/70 bg-[#0D0D0F]/95 py-1 pl-1 pr-3 text-[0.65rem] font-black tracking-widest text-[#34C759] shadow-xl"
      >
        <span className="relative inline-block shrink-0">
          <img
            src={ENFORCER_AVATAR_SRC}
            alt={ENFORCER_AVATAR_ALT}
            data-testid="enforcer-avatar-toggle"
            className={`avatar-alive avatar-alive--enforcer avatar-alive--${listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"} h-11 w-11 shrink-0 rounded-full object-cover ring-2 motion-reduce:animate-none ${
              speaking ? "ring-[#34C759]" : listening ? "ring-amber-400" : "ring-[#d4af37]/70"
            }`}
          />
          <FaceOverlay testId="enforcer-toggle-face" character="enforcer"
            state={listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
            viseme={viseme} />
          <MouthOverlay small character="enforcer" testId="enforcer-toggle-mouth"
            state={listening ? "listening" : busy || commandBusy ? "thinking" : speaking ? "speaking" : "idle"}
            viseme={viseme} syncSource={syncSource} lang={lang} />
        </span>
        {t.traderSlot}
        <span className="relative inline-block shrink-0">
          <img
            src={TEACHER_AVATAR_SRC}
            alt={TEACHER_AVATAR_ALT}
            data-testid="teacher-avatar-toggle"
            className={`avatar-alive avatar-alive--teacher avatar-alive--${teacherFace.state} h-11 w-11 shrink-0 rounded-full object-cover object-top ring-2 ring-[#d4af37]/80 motion-reduce:animate-none`}
          />
          <FaceOverlay testId="teacher-toggle-face" character="teacher"
            state={teacherFace.state} viseme={teacherFace.viseme} />
          <MouthOverlay small character="teacher" testId="teacher-toggle-mouth"
            state={teacherFace.state} viseme={teacherFace.viseme}
            syncSource={teacherFace.syncSource} lang={lang} />
        </span>
        {t.teacherSlot}
      </button>
    </div>
  );
}
