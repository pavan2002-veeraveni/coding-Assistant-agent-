import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck, Terminal } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export const LoginPage: React.FC = () => {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, username, password);
      }
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
      <div className="w-full max-w-md rounded-2xl border border-borderline bg-surface p-8 shadow-xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-500/20 text-sky-400">
            <Terminal className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-white">Agentic Coding Assistant</h1>
            <p className="text-xs text-slate-400">Topic 9 — Autonomous Debugging & Verification</p>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 gap-1 rounded-lg bg-canvas p-1">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`rounded-md py-1.5 text-xs font-medium transition ${
              mode === "login" ? "bg-panel text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`rounded-md py-1.5 text-xs font-medium transition ${
              mode === "register" ? "bg-panel text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="input"
              placeholder="developer@example.com"
            />
          </div>
          {mode === "register" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Username</label>
              <input
                type="text"
                required
                minLength={3}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="input"
                placeholder="dev_user"
              />
            </div>
          )}
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="input"
              placeholder="••••••••"
            />
          </div>
          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}
          <button type="submit" disabled={busy} className="btn-primary w-full">
            {busy ? "Authenticating..." : mode === "login" ? "Sign In" : "Register & Continue"}
          </button>
        </form>

        <div className="mt-6 space-y-2.5 rounded-lg border border-borderline bg-panel/60 p-3.5 text-xs">
          <div className="flex items-center gap-2 font-medium text-emerald-300">
            <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
            <span>Demo Admin Credentials</span>
          </div>
          <div className="space-y-1 font-mono text-[11px] text-slate-300">
            <div>
              <span className="text-slate-500">Email:</span> admin@topic9.local
            </div>
            <div>
              <span className="text-slate-500">Password:</span> ChangeMe123!
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setEmail("admin@topic9.local");
              setPassword("ChangeMe123!");
              setError("");
            }}
            className="btn-secondary w-full py-1.5 text-xs"
          >
            Fill Demo Credentials
          </button>
        </div>
      </div>
    </div>
  );
};
