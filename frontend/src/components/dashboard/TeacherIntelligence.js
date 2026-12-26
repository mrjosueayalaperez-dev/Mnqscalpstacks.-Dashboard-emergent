import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { TEACHER_URL, cleanForSpeech } from "./traderIntelligenceCopy";
import {
  TEACHER_ROLES,
  TEACHER_AVATAR_SRC,
  TEACHER_AVATAR_ALT,
  TEACHER_COPY,
  normalizeTeacherRole,
  classifyTeacherRole,
  isTeacherExecutionRequest,
  coachSectionFor,
  buildTeacherFallbackAnswer,
} from "./teacherRoles";
import { voiceProfile, parseVoiceMetaCommand, VOICE_COPY, shouldRelisten, REST_VISEME, gatewayErrorLabel, aiRouteLabel } from "./characterVoice";
import { MouthOverlay, FaceOverlay, speakCharacter, stopCharacterSpeech, unlockSpeech } from "./AvatarMouth";
import { syncLabel } from "./dualAvatarMimic";
import { recordFeedback } from "./learningLoop";
import { classifyIntent } from "./conversationFocus";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const ROLE_MODE = { lesson: "teach", coach: "tour", research: "research" };

/**
 * TEACHER three intelligences (founder Dec 19, 2026): distinct
 * navy/gold character beside the emerald Enforcer — 1 LESSON
 * (curriculum), 2 COACH (dashboard/training guide, highlights real
 * sections), 3 RESEARCH (concepts, evidence labels). Warmer voice
 * than the Enforcer; conversational voice loop (listen -> think ->
 * speak -> listen), barge-in, repeat/slower/stop, hands-free toggle,
 * typed fallback when the mic is denied.
 *
 * Primary: existing Render gateway POST /api/trader-intelligence/chat
 * with persona="teacher" (read-only, trade_permission=false, keys
 * server-side only). Fallback: expanded SCRIPTED/CONTEXT curriculum
 * answers, labeled. The Teacher NEVER buys/sells — execution
 * requests cross-link to THE ENFORCER Command desk.
 */
export default function TeacherIntelligence({
  lang,
  active,
  greetingSignal,
  sharedHistory,
  onHistory,
  onSwitchToEnforcer,
  highlightSection,
  wakeSignal,
  stopSignal,
  onConversationChange,
  onFaceChange,
}) {
  const t = TEACHER_COPY[lang];
  const v = VOICE_COPY[lang];
  const [role, setRole] = useState(() =>
    normalizeTeacherRole(localStorage.getItem("teacher_role") || "lesson")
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
  const [voiceMsg, setVoiceMsg] = useState("");
  const [autoSpeak, setAutoSpeak] = useState(
    () => localStorage.getItem("teacher_auto_speak") !== "0"
  );
  const [handsFree, setHandsFree] = useState(
    () => localStorage.getItem("teacher_hands_free") === "1"
  );
  const inputRef = useRef(null);
  const rateFactorRef = useRef(1);
  const lastSpokenRef = useRef("");
  const handsFreeRef = useRef(handsFree);
  handsFreeRef.current = handsFree;
  const autoSpeakRef = useRef(autoSpeak);
  autoSpeakRef.current = autoSpeak;
  const greetedRef = useRef(0);
  const listenRef = useRef(null);
  const recognitionRef = useRef(null);
  const conversationStoppedRef = useRef(false);
  const busyRef = useRef(false);
  const speakingRef = useRef(false);
  const activeRef = useRef(active);
  busyRef.current = busy;
  speakingRef.current = speaking;
  activeRef.current = active;

  const pickRole = useCallback((next) => {
    const r = normalizeTeacherRole(next);
    setRole(r);
    localStorage.setItem("teacher_role", r);
  }, []);

  const speakText = useCallback(
    (text, opts = {}) => {
      if (!text) return;
      if (!opts.keepLast) lastSpokenRef.current = text;
      setVoiceMsg(lang === "es" ? "Preparando voz…" : "Preparing voice…");
      speakCharacter({
        character: "teacher",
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
          if (shouldRelisten({ handsFree: handsFreeRef.current, active: activeRef.current, busy: busyRef.current, speaking: false, stopped: conversationStoppedRef.current })) {
            window.setTimeout(() => listenRef.current && listenRef.current(), 350);
          }
        },
      });
    },
    [lang]
  );

  const stopSpeaking = useCallback(() => {
    stopCharacterSpeech();
    setSpeaking(false);
    setViseme(REST_VISEME);
  }, []);

  // Wake greeting on open (spoken only when auto-speak/hands-free).
  useEffect(() => {
    if (!active || !greetingSignal || greetedRef.current === greetingSignal) return;
    greetedRef.current = greetingSignal;
    if (!answer) {
      setAnswer(t.greeting);
      setSource(t.sourceScripted);
    }
    if (autoSpeakRef.current || handsFreeRef.current) {
      speakText(cleanForSpeech(t.greeting));
    } else if (handsFreeRef.current) {
      listenRef.current && listenRef.current();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, greetingSignal]);

  const ask = useCallback(
    async (askRole, askQuestion) => {
      unlockSpeech();
      let r = normalizeTeacherRole(askRole || role);
      const spoken = String(askQuestion || "").trim();
      if (spoken) {
        const meta = parseVoiceMetaCommand(spoken);
        if (meta === "stop") { stopSpeaking(); setVoiceMsg(v.stopped); return; }
        if (meta === "repeat") {
          if (lastSpokenRef.current) speakText(lastSpokenRef.current, { keepLast: true });
          return;
        }
        if (meta === "slower" || meta === "faster") {
          rateFactorRef.current = meta === "slower"
            ? Math.max(0.6, rateFactorRef.current * 0.85)
            : Math.min(1.4, rateFactorRef.current * 1.15);
          setVoiceMsg(meta === "slower" ? v.slower : v.faster);
          if (lastSpokenRef.current) speakText(lastSpokenRef.current, { keepLast: true });
          return;
        }
        if (meta === "hands_free_on" || meta === "hands_free_off") {
          const on = meta === "hands_free_on";
          setHandsFree(on);
          handsFreeRef.current = on;
          conversationStoppedRef.current = !on;
          if (on) { setAutoSpeak(true); autoSpeakRef.current = true; localStorage.setItem("teacher_auto_speak", "1"); }
          localStorage.setItem("teacher_hands_free", on ? "1" : "0");
          setVoiceMsg(on ? v.handsFreeOn : v.handsFreeOff);
          if (on) speakText(on ? v.handsFreeOn : v.handsFreeOff);
          return;
        }
        if (isTeacherExecutionRequest(spoken)) {
          // Teacher never buys/sells — cross-link to the Enforcer.
          setAnswer(t.toEnforcerNote);
          setSource(t.sourceScripted);
          if (autoSpeakRef.current || handsFreeRef.current) speakText(cleanForSpeech(t.toEnforcerNote));
          return;
        }
        const routed = classifyTeacherRole(spoken);
        if (routed) {
          r = routed.role;
          pickRole(routed.role);
          if (routed.kind === "role_switch") {
            setAnswer(t.roleNotes[routed.role]);
            setSource(t.sourceScripted);
            if (autoSpeakRef.current || handsFreeRef.current) speakText(cleanForSpeech(t.roleNotes[routed.role]));
            return;
          }
          if (routed.kind === "coach_show") {
            const section = coachSectionFor(spoken);
            const shown = section && highlightSection ? highlightSection(section, "teacher") : false;
            if (shown) {
              const text = buildTeacherFallbackAnswer("coach", spoken, null, lang);
              setAnswer(text);
              setSource(t.sourceScripted);
              if (autoSpeakRef.current || handsFreeRef.current) speakText(cleanForSpeech(text));
              return;
            }
            if (section) {
              setAnswer(t.coachNotFound);
              setSource(t.sourceScripted);
              return;
            }
          }
        }
      }
      if (busy) { setVoiceMsg(t.thinking); return; }
      setBusy(true);
      setSource("");
      setAnswer(t.thinking);
      let text = "";
      let src = "";
      try {
        const res = await axios.post(
          `${API}/trader-intelligence/chat`,
          {
            message: spoken,
            mode: ROLE_MODE[r],
            persona: "teacher",
            teacher_role: r,
            intelligence_role: "teach",
            answer_style: "direct_first_concise_evidence_labeled_no_status_preamble",
            language: lang,
            history: (sharedHistory || []).slice(-6),
          },
          { withCredentials: true, timeout: 18000 }
        );
        text = res.data.answer || "";
        src = res.data.source || (lang === "es" ? "FUENTE NO VERIFICADA" : "SOURCE UNVERIFIED");
        const routeNote = aiRouteLabel(res.data.route, lang);
        if (routeNote) setVoiceMsg(routeNote);
        if (!text) throw new Error("empty");
      } catch (e) {
        setVoiceMsg(`${VOICE_COPY[lang].gatewayFallback} (${gatewayErrorLabel(e, lang)})`);
        // Gateway/AI unavailable: labeled SCRIPTED/CONTEXT, expanded
        // curriculum — never dressed as AI, never invented context.
        let agentContext = null;
        if (r === "research") {
          try {
            const res = await axios.get(`${API}/agent-context`, {
              withCredentials: true, timeout: 20000,
            });
            agentContext = res.data;
          } catch (err) { agentContext = null; }
        }
        text = buildTeacherFallbackAnswer(r, spoken, { agentContext }, lang);
        src = t.sourceScripted;
      } finally {
        setBusy(false);
      }
      setAnswer(text);
      setSource(src);
      if (spoken && onHistory) onHistory({ q: spoken, a: text, who: "teacher" });
      if (autoSpeakRef.current || handsFreeRef.current) {
        // Dec 20: concise spoken summary only — direct answer
        // first, details on request, no appended chip.
        speakText(cleanForSpeech(text, lang, spoken));
      }
    },
    [busy, role, lang, sharedHistory, onHistory, pickRole, speakText, stopSpeaking,
     highlightSection, t, v]
  );

  const stopConversation = useCallback((announce = true) => {
    conversationStoppedRef.current = true;
    setHandsFree(false);
    handsFreeRef.current = false;
    localStorage.setItem("teacher_hands_free", "0");
    try { recognitionRef.current?.abort(); } catch (e) { /* noop */ }
    recognitionRef.current = null;
    stopSpeaking();
    setListening(false);
    if (announce) setVoiceMsg(v.handsFreeOff);
  }, [stopSpeaking, v]);

  const listen = useCallback(() => {
    if (!activeRef.current) return;
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      setVoiceMsg(v.micUnsupported);
      inputRef.current?.focus();
      return;
    }
    if (recognitionRef.current) return;
    if (speakingRef.current) {
      stopSpeaking();
      setVoiceMsg(v.bargeIn);
    }
    try {
      const rec = new Rec();
      recognitionRef.current = rec;
      rec.lang = voiceProfile("teacher").recognitionLang[lang];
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
            if (text) { setQuestion(text); ask(role, text); }
            return;
          }
          interim += transcript;
        }
        if (interim.trim()) setQuestion(interim.trim());
      };
      rec.onend = () => {
        if (recognitionRef.current === rec) recognitionRef.current = null;
        setListening(false);
        if (!handledFinal && shouldRelisten({ handsFree: handsFreeRef.current, active: activeRef.current, busy: busyRef.current, speaking: speakingRef.current, stopped: conversationStoppedRef.current })) {
          window.setTimeout(() => listenRef.current && listenRef.current(), 500);
        }
      };
      rec.onerror = (ev) => {
        const denied = ev && (ev.error === "not-allowed" || ev.error === "service-not-allowed");
        if (denied) {
          conversationStoppedRef.current = true;
          setHandsFree(false);
          handsFreeRef.current = false;
          localStorage.setItem("teacher_hands_free", "0");
          setVoiceMsg(v.micDenied);
          inputRef.current?.focus();
        }
      };
      setListening(true);
      rec.start();
    } catch (e) {
      recognitionRef.current = null;
      setListening(false);
      setVoiceMsg(v.micError);
    }
  }, [ask, lang, role, stopSpeaking, v]);

  const startConversation = useCallback((greetingText) => {
    conversationStoppedRef.current = false;
    setAutoSpeak(true);
    autoSpeakRef.current = true;
    localStorage.setItem("teacher_auto_speak", "1");
    setHandsFree(true);
    handsFreeRef.current = true;
    localStorage.setItem("teacher_hands_free", "1");
    setVoiceMsg(v.handsFreeOn);
    // Greeting is spoken first (lip-sync); onEnd relistens, so the
    // mic never hears the greeting itself.
    if (greetingText) speakText(greetingText);
    else listen();
  }, [listen, speakText, v]);

  // Press-the-avatar wake (founder Dec 20): press Teacher face ->
  // he comes alive: spoken greeting with lip-sync, then hands-free
  // listening. Press the face again -> conversation stops. No bar.
  const wakeConversation = useCallback(() => {
    unlockSpeech();
    setAnswer(t.greeting);
    setSource(t.sourceScripted);
    startConversation(cleanForSpeech(t.greeting));
  }, [startConversation, t]);
  const toggleAvatar = useCallback(() => {
    if (handsFreeRef.current) stopConversation();
    else wakeConversation();
  }, [stopConversation, wakeConversation]);
  useEffect(() => {
    if (onConversationChange) onConversationChange(handsFree);
  }, [handsFree, onConversationChange]);
  const wakeRef = useRef(0);
  useEffect(() => {
    if (!wakeSignal || wakeRef.current === wakeSignal) return;
    wakeRef.current = wakeSignal;
    wakeConversation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wakeSignal]);
  const stopRef = useRef(0);
  useEffect(() => {
    if (!stopSignal || stopRef.current === stopSignal) return;
    stopRef.current = stopSignal;
    stopConversation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stopSignal]);

  // Only the visible character holds the mic. Switching slots stops
  // this mic/speech; returning with hands-free persisted resumes it.
  useEffect(() => {
    if (!active) {
      try { recognitionRef.current?.abort(); } catch (e) { /* noop */ }
      recognitionRef.current = null;
      setListening(false);
      stopSpeaking();
      return;
    }
    if (handsFreeRef.current && !speakingRef.current) {
      conversationStoppedRef.current = false;
      const id = window.setTimeout(() => listenRef.current && listenRef.current(), 250);
      return () => window.clearTimeout(id);
    }
  }, [active, stopSpeaking]);

  listenRef.current = listen;

  const faceState = listening ? "listening" : busy ? "thinking" : speaking ? "speaking" : "idle";
  useEffect(() => {
    if (onFaceChange) onFaceChange({ state: faceState, viseme, syncSource });
  }, [faceState, viseme, syncSource, onFaceChange]);
  const status = listening ? t.statusListening : busy ? t.statusThinking
    : speaking ? t.statusSpeaking : t.statusIdle;
  const micState = v.micState[faceState] || v.micState.idle;

  return (
    <div className="mt-3" data-testid="teacher-slot-body">
      <style>{"@keyframes mqTeacherGlow{0%,100%{box-shadow:0 0 10px rgba(212,175,55,.55)}50%{box-shadow:0 0 26px rgba(212,175,55,.95)}}"}</style>
      <div className="flex items-center gap-2.5 rounded-md border border-[#1e3a5f] bg-[#0a1628] p-2.5" data-testid="teacher-character">
        <button
          type="button"
          onClick={toggleAvatar}
          aria-pressed={handsFree}
          aria-label={`${handsFree ? v.pressAvatarStop : v.pressAvatar} — ${t.name}`}
          title={handsFree ? v.pressAvatarStop : v.pressAvatar}
          className={`relative shrink-0 cursor-pointer rounded-full p-[2px] transition-all duration-300 hover:scale-[1.04] active:scale-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#d4af37] ${listening ? "shadow-[0_0_22px_rgba(251,191,36,0.55)]" : handsFree ? "shadow-[0_0_16px_rgba(212,175,55,0.35)]" : "shadow-[0_4px_14px_rgba(0,0,0,0.45)]"} ${
            listening ? "bg-amber-400" : speaking ? "bg-[#d4af37]" : "bg-gradient-to-br from-[#1e3a5f] to-[#d4af37]"
          }`}
          style={speaking ? { animation: "mqTeacherGlow 1.1s ease-in-out infinite" } : undefined}
          data-testid="teacher-avatar-press"
          data-avatar-state={faceState}
        >
          <img
            src={TEACHER_AVATAR_SRC}
            alt={TEACHER_AVATAR_ALT}
            data-testid="teacher-avatar"
            className={`avatar-alive avatar-alive--teacher avatar-alive--${faceState} h-14 w-14 rounded-full object-cover object-top motion-reduce:animate-none`}
          />
          <FaceOverlay testId="teacher-face-v4" state={faceState} character="teacher" viseme={viseme} />
          <MouthOverlay character="teacher" testId="teacher-avatar-mouth" state={faceState} viseme={viseme} syncSource={syncSource} lang={lang} />
          <span aria-hidden="true" data-testid="teacher-avatar-dot"
            className={`absolute bottom-0.5 right-0.5 h-3 w-3 rounded-full border-2 border-[#0a1628] ${listening ? "bg-amber-400" : speaking ? "bg-[#d4af37]" : handsFree ? "bg-emerald-400" : "bg-zinc-500"}`} />
        </button>
        <div className="min-w-0">
          <p className="text-sm font-black tracking-wide text-white">{t.name}</p>
          <p className="text-[0.6rem] font-bold tracking-wider text-[#f0d27a]" data-testid="teacher-avatar-role">{t.roleLine}</p>
          <p className="text-[0.6rem] text-zinc-400" data-testid="teacher-avatar-status" aria-live="polite">{status} · {micState} · {handsFree ? v.pressAvatarStop : v.pressAvatar}</p>
          <p className="text-[0.65rem] leading-relaxed text-zinc-400">{t.subtitle}</p>
          <p className="mt-0.5 text-[0.6rem] font-bold tracking-wider text-[#f0d27a]" data-testid="teacher-trade-permission">{t.paperOnly}</p>
          <p className="mt-0.5 text-[0.6rem] text-zinc-500" data-testid="teacher-sync-source">{syncLabel(syncSource, lang)}</p>
        </div>
      </div>

      <div className="mt-2 grid grid-cols-3 gap-1.5" role="tablist" aria-label="Teacher intelligences" data-testid="teacher-roles">
        {TEACHER_ROLES.map((r) => (
          <button
            key={r}
            role="tab"
            aria-selected={role === r}
            onClick={() => pickRole(r)}
            data-testid={`teacher-role-${r}`}
            className={`rounded-sm border px-1 py-1.5 text-[0.6rem] font-black tracking-wide ${
              role === r
                ? "border-[#d4af37] bg-[#1e3a5f]/60 text-[#f0d27a]"
                : "border-white/15 text-zinc-400"
            }`}
          >
            {t.roles[r]}
          </button>
        ))}
      </div>
      <p className="mt-2 text-[0.65rem] leading-relaxed text-zinc-300" data-testid="teacher-role-note" aria-live="polite">
        {t.roleNotes[role]}
      </p>
      <p className="mt-2 text-[0.65rem] font-bold leading-relaxed text-[#f0d27a]" data-testid="teacher-ask-anything">
        {t.askAnything}
      </p>
      <div className="mt-2 flex flex-wrap gap-1.5" data-testid="teacher-role-chips">
        {(t.roleChips[role] || []).map((chip) => (
          <button
            key={chip}
            onClick={() => { setQuestion(chip); ask(role, chip); }}
            disabled={busy}
            data-testid="teacher-role-chip"
            className="rounded-full border border-[#d4af37]/50 px-2 py-1 text-[0.65rem] font-bold text-[#f0d27a] disabled:opacity-50"
          >
            {chip}
          </button>
        ))}
      </div>

      <div className="mt-2 flex gap-1.5">
        <input
          ref={inputRef}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") ask(role, question); }}
          placeholder={t.placeholders[role]}
          maxLength={2000}
          data-testid="teacher-input"
          className="min-w-0 flex-1 rounded-sm border border-white/15 bg-black/60 px-2 py-1.5 text-xs text-white placeholder:text-zinc-500"
        />
        <button
          onClick={toggleAvatar}
          disabled={busy}
          data-testid="teacher-voice"
          aria-label={t.voice}
          title={t.voice}
          className={`rounded-sm border px-2 py-1.5 text-xs disabled:opacity-50 ${
            listening ? "border-amber-400 text-amber-300" : speaking ? "border-[#d4af37] text-[#f0d27a]" : "border-white/15 text-zinc-200"
          }`}
        >
          {listening ? "…" : "🎙"}
        </button>
        <button
          onClick={() => ask(role, question)}
          disabled={busy}
          data-testid="teacher-ask"
          className="rounded-sm bg-[#d4af37] px-3 py-1.5 text-xs font-black text-black disabled:opacity-50"
        >
          {t.ask}
        </button>
      </div>
      {listening && <p className="mt-1 text-[0.65rem] text-amber-400">{t.listening}</p>}

      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
        <label className="flex items-center gap-1.5 text-[0.65rem] text-zinc-400">
          <input
            type="checkbox"
            checked={autoSpeak}
            onChange={(e) => {
              setAutoSpeak(e.target.checked);
              localStorage.setItem("teacher_auto_speak", e.target.checked ? "1" : "0");
            }}
            data-testid="teacher-auto-speak"
          />
          {t.autoSpeak}
        </label>
      </div>
      <button
        onClick={() => { unlockSpeech(); speakText(VOICE_COPY[lang].voiceTestLine); }}
        data-testid="teacher-voice-test"
        className="mt-1.5 rounded-sm border border-[#d4af37]/60 px-2 py-1 text-[0.65rem] font-bold text-[#f0d27a]"
      >
        🔊 {VOICE_COPY[lang].voiceTest}
      </button>
      {voiceMsg && (
        <p className="mt-1 text-[0.65rem] text-amber-400" data-testid="teacher-voice-msg" aria-live="polite">{voiceMsg}</p>
      )}

      {busy && <p className="mt-2 text-xs text-zinc-400" data-testid="teacher-thinking">{t.thinking}</p>}
      {answer && (
        <div className="mt-2" data-testid="teacher-answer">
          {source && (
            <span
              className={`inline-block rounded-sm px-1.5 py-0.5 text-[0.6rem] font-black tracking-wider ${
                source === t.sourceScripted ? "bg-amber-400/15 text-amber-400" : "bg-[#1e3a5f] text-[#f0d27a]"
              }`}
              data-testid="teacher-source"
            >
              {source}
            </span>
          )}
          <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-zinc-200">{answer}</p>
          <div className="mt-2 flex flex-wrap gap-1.5" data-testid="teacher-followups">
            {(t.followUps[role] || []).map((chip) => (
              <button
                key={chip}
                onClick={() => { setQuestion(chip); ask(role, chip); }}
                disabled={busy}
                data-testid="teacher-followup-chip"
                className="rounded-full border border-white/20 px-2 py-1 text-[0.65rem] font-bold text-zinc-200 disabled:opacity-50"
              >
                {chip}
              </button>
            ))}
          </div>
          <div className="mt-2 flex items-center gap-1.5" data-testid="teacher-feedback">
            <span className="text-[0.6rem] text-zinc-400">{lang === "es" ? "¿Te ayudó?" : "Helpful?"}</span>
            {["up", "down"].map((rating) => (
              <button
                key={rating}
                aria-label={rating === "up" ? "Thumbs up" : "Thumbs down"}
                aria-pressed={feedback === rating}
                onClick={() => { setFeedback(rating); recordFeedback({ persona: "teacher", role, intent: classifyIntent(question), rating, question, at: Date.now() }); }}
                data-testid={`teacher-feedback-${rating}`}
                className={`rounded-sm border px-2 py-1 text-[0.65rem] font-bold ${feedback === rating ? "border-[#d4af37] text-[#f0d27a]" : "border-white/15 text-zinc-200"}`}
              >
                {rating === "up" ? "👍" : "👎"}
              </button>
            ))}
            {feedback && <span className="text-[0.6rem] text-zinc-400">{lang === "es" ? "Gracias — aprendo tus preferencias." : "Thanks — I learn your preferences."}</span>}
          </div>
          <button
            onClick={() => { unlockSpeech(); if (speaking) stopSpeaking(); else speakText(cleanForSpeech(answer)); }}
            data-testid="teacher-speak"
            className="mt-2 rounded-sm border border-white/15 px-2 py-1 text-[0.65rem] font-bold text-zinc-200"
          >
            🔊 {speaking ? t.stopSpeak : t.speak}
          </button>
        </div>
      )}

      <div className="mt-3 flex flex-wrap gap-1.5">
        <a
          href={TEACHER_URL}
          target="_blank"
          rel="noreferrer"
          className="rounded-sm bg-[#d4af37] px-3 py-1.5 text-xs font-black text-black"
          data-testid="teacher-slot-open"
        >
          {t.openUniversity}
        </a>
        <button
          onClick={onSwitchToEnforcer}
          data-testid="teacher-to-enforcer"
          className="rounded-sm border border-[#34C759]/70 px-3 py-1.5 text-xs font-black text-[#34C759]"
        >
          {t.toEnforcer}
        </button>
      </div>
      <p className="mt-2 border-t border-white/5 pt-2 text-[0.6rem] leading-relaxed text-zinc-500">{t.disclaimer}</p>
    </div>
  );
}
