import React, { useCallback, useEffect, useMemo, useState } from "react";
import axios from "axios";
import {
  COPY, PROVIDERS, ACCEPTANCE_QUESTIONS, buildContextPackage,
} from "./externalAiLogic";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * External AI Integration (founder Dec 19, 2026: KEEP AND EXPAND).
 * Bottom-of-dashboard independent consultation layer: ChatGPT / Grok /
 * Copilot consult from an approved, timestamped, secrets-free context
 * package built live from whitelisted read-only status fields.
 * Failure-isolated: if status sources fail, the package says
 * UNAVAILABLE honestly and the dashboard/paper/simulator continue.
 * No deploy/config/trade authority exists here, by construction.
 */
export default function ExternalAiIntegration() {
  const [lang, setLang] = useState(
    () => localStorage.getItem("external_ai_lang") || "en"
  );
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [generatedAt, setGeneratedAt] = useState(null);
  const t = COPY[lang] || COPY.en;

  const load = useCallback(async () => {
    setLoading(true);
    const get = (path) =>
      axios.get(`${API}${path}`, { withCredentials: true, timeout: 20000 })
        .then((r) => r.data)
        .catch(() => null);
    const [operator, agentContext, e2e] = await Promise.all([
      get("/operator/state"),
      get("/agent-context"),
      get("/e2e-proof"),
    ]);
    setPayload({ operator, agentContext, e2e });
    setGeneratedAt(new Date().toISOString());
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const pkg = useMemo(
    () => (generatedAt ? buildContextPackage(payload, generatedAt) : ""),
    [payload, generatedAt]
  );

  const pickLang = (code) => {
    setLang(code);
    localStorage.setItem("external_ai_lang", code);
  };

  const copyPackage = async () => {
    try {
      await navigator.clipboard.writeText(pkg);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch (e) { /* clipboard unavailable: text stays selectable below */ }
  };

  const downloadPackage = () => {
    const blob = new Blob([pkg], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "MNQ-EXTERNAL-AI-CONTEXT-PACKAGE.md";
    a.click();
    URL.revokeObjectURL(url);
  };

  const statusDown = payload && !payload.operator && !payload.agentContext;

  return (
    <section
      data-testid="external-ai-integration"
      className="rounded-xl border border-sky-500/30 bg-[#0D1117] p-4 text-white"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-bold tracking-wide">{t.title}</h2>
          <p className="text-xs text-white/60">{t.subtitle}</p>
          <p className="text-[11px] text-sky-300 mt-1 max-w-3xl">{t.boundary}</p>
        </div>
        <div className="flex gap-1">
          {["en", "es"].map((c) => (
            <button key={c} onClick={() => pickLang(c)}
              className={`px-2 py-1 rounded text-xs border ${lang === c ? "bg-sky-500 text-black" : "border-white/20 text-white/70"}`}>
              {c.toUpperCase()}
            </button>
          ))}
          <button onClick={load} disabled={loading}
            className="px-2 py-1 rounded text-xs border border-white/20 text-white/80">
            {t.refresh}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mt-3">
        {PROVIDERS.map((p) => (
          <a key={p.id} href={p.url} target="_blank" rel="noreferrer"
            data-testid={`external-ai-${p.id}`}
            className="px-3 py-1.5 rounded border border-sky-500/40 text-xs font-bold text-sky-200 hover:bg-sky-500/10">
            {t.openProvider} {p.name} ↗
          </a>
        ))}
      </div>
      <p className="text-[11px] text-white/50 mt-2">{t.pasteFirst}</p>

      <h3 className="text-sm font-semibold text-sky-200 mt-4">{t.packageTitle}</h3>
      <p className="text-[11px] text-white/50">{t.packageNote}</p>
      {generatedAt && (
        <p className="text-[11px] text-white/40 mt-1">
          {t.generated}: {generatedAt} [VERIFIED timestamp]
        </p>
      )}
      {loading && !payload && <p className="text-sm text-white/60 mt-2">{t.loading}</p>}
      {statusDown && <p className="text-sm text-amber-300 mt-2">{t.unavailable}</p>}

      <div className="flex flex-wrap gap-2 mt-2">
        <button onClick={copyPackage} disabled={!pkg}
          data-testid="external-ai-copy"
          className="px-3 py-1.5 rounded bg-sky-500 text-black text-xs font-bold disabled:opacity-40">
          {copied ? t.copied : t.copy}
        </button>
        <button onClick={downloadPackage} disabled={!pkg}
          data-testid="external-ai-download"
          className="px-3 py-1.5 rounded border border-white/20 text-xs font-bold text-white/80 disabled:opacity-40">
          {t.download}
        </button>
      </div>
      <textarea
        readOnly
        value={pkg}
        rows={10}
        data-testid="external-ai-package"
        className="w-full mt-2 bg-black/50 border border-white/10 rounded p-2 text-[11px] text-white/70 font-mono"
      />

      <h3 className="text-sm font-semibold text-sky-200 mt-4">{t.questions}</h3>
      <ol className="list-decimal ml-5 mt-1 space-y-0.5 text-xs text-white/70">
        {ACCEPTANCE_QUESTIONS.map((q, i) => <li key={i}>{q}</li>)}
      </ol>
    </section>
  );
}
