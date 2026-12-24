import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Cpu, KeyRound } from "lucide-react";
import { apiRequest } from "../services/api";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

export const SettingsPage: React.FC = () => {
  const settingsQ = useQuery({
    queryKey: ["runtime-settings"],
    queryFn: () => apiRequest<Record<string, string | number | boolean>>("/settings/runtime"),
  });

  if (settingsQ.isLoading) return <LoadingState label="Loading runtime settings..." />;
  if (settingsQ.error || !settingsQ.data) return <ErrorState message={settingsQ.error?.message || "Failed to load settings."} />;

  const s = settingsQ.data;
  const entries = Object.entries(s);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Runtime & LLM Configuration</h1>
        <p className="text-sm text-slate-400">
          API keys stay strictly in your local <code className="font-mono text-sky-300">.env</code> file — never stored in PostgreSQL or exposed to the browser.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="card">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="h-4 w-4 text-sky-400" /> Google Gemini
            </span>
            <StatusBadge value={s.gemini_key_set ? "ok" : "SKIPPED"} />
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Default model: <code className="font-mono text-slate-200">gemini-2.5-flash</code>
          </p>
        </div>
        <div className="card">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="h-4 w-4 text-emerald-400" /> OpenAI
            </span>
            <StatusBadge value={s.openai_key_set ? "ok" : "SKIPPED"} />
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Default model: <code className="font-mono text-slate-200">gpt-4o-mini</code>
          </p>
        </div>
        <div className="card">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="h-4 w-4 text-amber-400" /> Anthropic Claude
            </span>
            <StatusBadge value={s.anthropic_key_set ? "ok" : "SKIPPED"} />
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Default model: <code className="font-mono text-slate-200">claude-3-5-sonnet-20241022</code>
          </p>
        </div>
      </div>

      <div className="card border-sky-500/30 space-y-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
          <KeyRound className="h-4 w-4 text-sky-400" /> How to Enable a Live LLM (e.g. Gemini)
        </h2>
        <p className="text-xs text-slate-300">
          Update <code className="font-mono text-sky-300">.env</code> in the project root and restart the FastAPI backend:
        </p>
        <pre className="overflow-x-auto rounded-lg border border-borderline bg-canvas p-3 font-mono text-xs text-emerald-300">{`LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash
GEMINI_API_KEY=<your-google-ai-studio-key>`}</pre>
      </div>

      <div className="card">
        <h2 className="mb-2 text-sm font-semibold text-white">All Non-Secret Runtime Parameters</h2>
        <div className="divide-y divide-borderline/60">
          {entries.map(([key, value]) => (
            <div key={key} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
              <span className="font-mono text-xs text-slate-400">{key}</span>
              {typeof value === "boolean" ? (
                <StatusBadge value={value ? "ok" : "SKIPPED"} />
              ) : (
                <span className="font-mono text-xs text-sky-300">{String(value)}</span>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
