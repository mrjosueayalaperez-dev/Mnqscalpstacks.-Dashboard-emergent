import React, { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { Activity, LogIn, UserPlus } from "lucide-react";
import { useAuth, formatApiErrorDetail } from "@/context/AuthContext";

export default function AuthPage() {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ email: "", password: "", name: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from || "/dashboard";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") {
        await login(form.email, form.password);
      } else {
        await register(form.email, form.password, form.name);
      }
      navigate(from, { replace: true });
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    }
    setBusy(false);
  };

  return (
    <div className="min-h-screen bg-[#0A0A0A] flex items-center justify-center px-4" data-testid="auth-page">
      <div className="w-full max-w-sm">
        <div className="flex items-center justify-center gap-2 mb-6">
          <Activity className="w-6 h-6 text-[#007AFF]" />
          <h1 className="text-lg font-black tracking-tight text-white">MNQ SCALP STACKS</h1>
        </div>

        <div className="bg-[#121212] border border-white/10 rounded-sm p-6">
          {/* Mode tabs */}
          <div className="flex gap-1 mb-5 bg-white/5 p-1 rounded-sm">
            <button
              onClick={() => { setMode("login"); setError(""); }}
              className={`flex-1 py-1.5 text-xs font-black tracking-wider rounded-sm transition-colors ${mode === "login" ? "bg-[#007AFF] text-white" : "text-zinc-400 hover:text-white"}`}
              data-testid="auth-tab-login"
            >
              SIGN IN
            </button>
            <button
              onClick={() => { setMode("register"); setError(""); }}
              className={`flex-1 py-1.5 text-xs font-black tracking-wider rounded-sm transition-colors ${mode === "register" ? "bg-[#007AFF] text-white" : "text-zinc-400 hover:text-white"}`}
              data-testid="auth-tab-register"
            >
              CREATE ACCOUNT
            </button>
          </div>

          {/* Google sign-in routed through the Emergent auth broker, which
              ended Dec 30, 2026. Hidden until a direct Google replacement
              ships; email/password login below is unaffected. */}
          <div
            className="mb-4 rounded-sm border border-white/10 bg-white/5 px-3 py-2 text-center"
            data-testid="auth-google-unavailable"
          >
            <p className="text-xs text-zinc-300">
              Google sign-in is temporarily unavailable. Please sign in with
              your email and password below.
            </p>
            <p className="mt-1 text-xs text-zinc-400">
              El inicio de sesión con Google no está disponible por el
              momento. Inicia sesión con tu correo y contraseña abajo.
            </p>
          </div>

          {/* Email form */}
          <form onSubmit={handleSubmit} className="space-y-3">
            {mode === "register" && (
              <input
                type="text"
                placeholder="Your name"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full text-sm"
                data-testid="auth-name-input"
              />
            )}
            <input
              type="email"
              required
              placeholder="Email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="w-full text-sm"
              data-testid="auth-email-input"
            />
            <input
              type="password"
              required
              placeholder="Password (min 6 characters)"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="w-full text-sm"
              data-testid="auth-password-input"
            />
            {error && (
              <p className="text-xs text-[#FF3B30] bg-[#FF3B30]/10 border border-[#FF3B30]/30 rounded-sm px-3 py-2" data-testid="auth-error">
                {error}
              </p>
            )}
            <button
              type="submit"
              disabled={busy}
              className="w-full flex items-center justify-center gap-2 py-2.5 bg-[#34C759] text-black text-sm font-black rounded-sm hover:bg-[#2DB84E] transition-colors disabled:opacity-50"
              data-testid="auth-submit-btn"
            >
              {mode === "login" ? <LogIn className="w-4 h-4" /> : <UserPlus className="w-4 h-4" />}
              {busy ? "Please wait…" : mode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>
        </div>

        <p className="text-center text-[0.65rem] text-zinc-600 mt-4">
          <a href="/" className="hover:text-zinc-400 transition-colors">← Back to landing page</a>
        </p>
      </div>
    </div>
  );
}
